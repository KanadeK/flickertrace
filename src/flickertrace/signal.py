"""Deterministic temporal-light-modulation signal analysis."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np

from flickertrace.errors import AnalysisError
from flickertrace.models import FloatArray, Spectrum


@dataclass(slots=True)
class SignalResult:
    """Computed metrics and the spectrum used to derive them."""

    metrics: dict[str, Any]
    confidence: dict[str, Any]
    peaks: list[dict[str, float]]
    warnings: list[str]
    spectrum: Spectrum
    timestamps_s: FloatArray
    values: FloatArray


def fold_frequency(actual_hz: float, sample_rate_hz: float) -> float:
    """Fold a source frequency into the first Nyquist zone."""

    if sample_rate_hz <= 0:
        raise ValueError("sample_rate_hz must be positive")
    folded = abs(((actual_hz + sample_rate_hz / 2) % sample_rate_hz) - sample_rate_hz / 2)
    return float(folded)


def alias_candidates(
    observed_hz: float, sample_rate_hz: float, max_source_hz: float
) -> tuple[list[float], int]:
    """Return plausible source frequencies that share the observed discrete alias."""

    if observed_hz < 0 or sample_rate_hz <= 0 or max_source_hz <= 0:
        return [], 0
    candidates: set[float] = set()
    max_band = math.ceil(max_source_hz / sample_rate_hz) + 1
    for band in range(max_band + 1):
        center = band * sample_rate_hz
        for candidate in (center - observed_hz, center + observed_hz):
            if 0 < candidate <= max_source_hz + 1e-9:
                candidates.add(round(float(candidate), 6))
    ordered = sorted(candidates)
    return ordered[:16], len(ordered)


def _validate_trace(timestamps_s: FloatArray, values: FloatArray) -> None:
    if len(timestamps_s) != len(values):
        raise AnalysisError("timestamps and luminance values have different lengths")
    if len(values) < 24:
        raise AnalysisError("at least 24 samples are required; capture a longer clip")
    if not np.all(np.isfinite(timestamps_s)) or not np.all(np.isfinite(values)):
        raise AnalysisError("the trace contains NaN or infinite values")
    if np.any(np.diff(timestamps_s) <= 0):
        raise AnalysisError("timestamps must be strictly increasing")
    if float(np.mean(values)) <= 0:
        raise AnalysisError("mean luminance must be positive")


def _quadratic_peak(frequencies: FloatArray, amplitudes: FloatArray, index: int) -> float:
    """Sub-bin parabolic interpolation around an FFT magnitude peak."""

    if index <= 0 or index >= len(amplitudes) - 1:
        return float(frequencies[index])
    left = math.log(max(float(amplitudes[index - 1]), 1e-15))
    center = math.log(max(float(amplitudes[index]), 1e-15))
    right = math.log(max(float(amplitudes[index + 1]), 1e-15))
    denominator = left - 2 * center + right
    if abs(denominator) < 1e-15:
        return float(frequencies[index])
    offset = 0.5 * (left - right) / denominator
    bin_width = float(frequencies[1] - frequencies[0])
    return float(frequencies[index] + offset * bin_width)


def _estimate_frequency(values: FloatArray, sample_rate_hz: float, min_hz: float) -> float:
    centered = values - np.mean(values)
    windowed = centered * np.hanning(len(centered))
    amplitudes: FloatArray = np.asarray(np.abs(np.fft.rfft(windowed)), dtype=np.float64)
    frequencies: FloatArray = np.asarray(
        np.fft.rfftfreq(len(centered), d=1 / sample_rate_hz), dtype=np.float64
    )
    valid = frequencies >= min_hz
    if not np.any(valid):
        return 0.0
    valid_indices = np.flatnonzero(valid)
    peak_index = int(valid_indices[int(np.argmax(amplitudes[valid]))])
    return _quadratic_peak(frequencies, amplitudes, peak_index)


def _local_peaks(
    frequencies: FloatArray, amplitudes: FloatArray, min_hz: float, limit: int = 5
) -> list[dict[str, float]]:
    if len(amplitudes) < 3:
        return []
    indices = (
        np.flatnonzero((amplitudes[1:-1] > amplitudes[:-2]) & (amplitudes[1:-1] >= amplitudes[2:]))
        + 1
    )
    indices = indices[frequencies[indices] >= min_hz]
    ranked = sorted(indices.tolist(), key=lambda idx: float(amplitudes[idx]), reverse=True)
    return [
        {
            "frequency_hz": round(_quadratic_peak(frequencies, amplitudes, index), 4),
            "amplitude_ratio": round(float(amplitudes[index]), 6),
        }
        for index in ranked[:limit]
    ]


def _resample_if_needed(
    timestamps_s: FloatArray, values: FloatArray
) -> tuple[FloatArray, FloatArray, float, float, bool]:
    deltas = np.diff(timestamps_s)
    median_delta = float(np.median(deltas))
    if median_delta <= 0:
        raise AnalysisError("could not infer a positive sampling interval")
    sample_rate_hz = 1 / median_delta
    jitter_ratio = float(np.sqrt(np.mean((deltas - median_delta) ** 2)) / median_delta)
    needs_resample = jitter_ratio > 0.002
    if not needs_resample:
        return timestamps_s, values, sample_rate_hz, jitter_ratio, False
    sample_count = round((timestamps_s[-1] - timestamps_s[0]) * sample_rate_hz) + 1
    uniform_times = np.linspace(float(timestamps_s[0]), float(timestamps_s[-1]), sample_count)
    uniform_values = np.interp(uniform_times, timestamps_s, values)
    return uniform_times, uniform_values, sample_rate_hz, jitter_ratio, True


def analyze_signal(
    timestamps_s: FloatArray,
    values: FloatArray,
    *,
    min_hz: float = 1.0,
    max_source_hz: float = 2000.0,
    capture_warnings: list[str] | None = None,
) -> SignalResult:
    """Analyze a light trace without pretending camera samples are a calibrated meter."""

    _validate_trace(timestamps_s, values)
    times, samples, sample_rate_hz, jitter_ratio, resampled = _resample_if_needed(
        timestamps_s.astype(np.float64), values.astype(np.float64)
    )
    duration_s = float(times[-1] - times[0])
    if duration_s <= 0:
        raise AnalysisError("trace duration must be positive")

    mean_luma = float(np.mean(samples))
    x_axis = np.linspace(-1.0, 1.0, len(samples))
    slope, intercept = np.polyfit(x_axis, samples, 1)
    detrended = samples - (slope * x_axis + intercept)
    normalized = detrended / max(mean_luma, 1e-12)
    window = np.hanning(len(normalized))
    amplitudes: FloatArray = np.asarray(
        2 * np.abs(np.fft.rfft(normalized * window)) / max(float(np.sum(window)), 1e-12),
        dtype=np.float64,
    )
    frequencies: FloatArray = np.asarray(
        np.fft.rfftfreq(len(normalized), d=1 / sample_rate_hz), dtype=np.float64
    )

    valid = (frequencies >= min_hz) & (frequencies <= sample_rate_hz / 2)
    if not np.any(valid):
        raise AnalysisError("no FFT bins remain above the requested minimum frequency")
    valid_indices = np.flatnonzero(valid)
    peak_index = int(valid_indices[int(np.argmax(amplitudes[valid]))])
    observed_hz = _quadratic_peak(frequencies, amplitudes, peak_index)
    peak_amplitude = float(amplitudes[peak_index])

    guard = max(2, round(1.5 / max(float(frequencies[1] - frequencies[0]), 1e-9)))
    noise_mask = valid.copy()
    noise_mask[max(0, peak_index - guard) : peak_index + guard + 1] = False
    noise_values = amplitudes[noise_mask]
    noise_floor = float(np.median(noise_values)) if len(noise_values) else 1e-12
    snr_db = 20 * math.log10(max(peak_amplitude, 1e-12) / max(noise_floor, 1e-12))

    low = float(np.percentile(samples, 5))
    high = float(np.percentile(samples, 95))
    observed_modulation = 100 * (high - low) / max(high + low, 1e-12)
    rms_modulation = 100 * float(np.std(detrended)) / max(mean_luma, 1e-12)
    positive_area = float(np.trapezoid(np.maximum(samples - mean_luma, 0), times))
    total_area = float(np.trapezoid(np.maximum(samples, 0), times))
    flicker_index_proxy = positive_area / max(total_area, 1e-12)

    segment_frequencies: list[float] = []
    for segment in np.array_split(samples, 3):
        if len(segment) >= 24:
            segment_frequencies.append(_estimate_frequency(segment, sample_rate_hz, min_hz))
    if segment_frequencies and observed_hz > 0:
        stability_pct = (
            100
            * float(np.std(segment_frequencies))
            / max(float(np.mean(segment_frequencies)), 1e-12)
        )
    else:
        stability_pct = 100.0

    candidates, candidate_count = alias_candidates(
        round(observed_hz, 4), round(sample_rate_hz, 6), max_source_hz
    )
    cycle_count = observed_hz * duration_s
    clipping_ratio = float(np.mean((samples <= 1) | (samples >= 254)))
    nyquist_ratio = observed_hz / max(sample_rate_hz / 2, 1e-12)

    score = 100
    reasons: list[str] = []
    if snr_db < 8:
        score -= 50
        reasons.append("spectral peak is close to the noise floor")
    elif snr_db < 15:
        score -= 25
        reasons.append("spectral peak has limited separation from noise")
    if duration_s < 1:
        score -= 30
        reasons.append("capture is shorter than one second")
    elif duration_s < 2:
        score -= 15
        reasons.append("capture is shorter than the recommended two seconds")
    if cycle_count < 5:
        score -= 20
        reasons.append("fewer than five observed cycles were captured")
    if jitter_ratio > 0.02:
        score -= 25
        reasons.append("sampling timestamps are irregular")
    elif jitter_ratio > 0.005:
        score -= 10
        reasons.append("sampling timestamps have measurable jitter")
    if clipping_ratio > 0.05:
        score -= 25
        reasons.append("more than five percent of trace samples are clipped")
    elif clipping_ratio > 0.01:
        score -= 10
        reasons.append("some trace samples are clipped")
    if stability_pct > 10:
        score -= 25
        reasons.append("dominant frequency changes across capture segments")
    elif stability_pct > 4:
        score -= 10
        reasons.append("dominant frequency has moderate segment-to-segment drift")
    if nyquist_ratio > 0.92:
        score -= 20
        reasons.append("peak is too close to Nyquist for a stable estimate")

    score = max(0, min(score, 100))
    level = "high" if score >= 80 else "moderate" if score >= 55 else "low"
    if not reasons:
        reasons.append("capture length, peak separation, and segment stability are strong")

    warnings = list(capture_warnings or [])
    if resampled:
        warnings.append("Irregular timestamps were linearly resampled before FFT analysis.")
    if candidate_count > 1:
        warnings.append(
            "Camera sampling is alias-prone: the observed peak is not proof of the source "
            "frequency."
        )
    if nyquist_ratio > 0.92:
        warnings.append("The observed peak is near Nyquist; record at a higher frame rate.")
    if observed_modulation > 90:
        warnings.append(
            "Very deep modulation may include camera clipping or auto-exposure behavior."
        )

    metrics: dict[str, Any] = {
        "observed_frequency_hz": round(observed_hz, 4),
        "observed_modulation_percent": round(observed_modulation, 3),
        "rms_modulation_percent": round(rms_modulation, 3),
        "camera_flicker_index_proxy": round(flicker_index_proxy, 6),
        "spectral_snr_db": round(snr_db, 3),
        "mean_luma": round(mean_luma, 4),
        "p05_luma": round(low, 4),
        "p95_luma": round(high, 4),
        "duration_s": round(duration_s, 6),
        "sample_count": len(samples),
        "effective_sample_rate_hz": round(sample_rate_hz, 6),
        "nyquist_hz": round(sample_rate_hz / 2, 6),
        "timestamp_jitter_ratio": round(jitter_ratio, 8),
        "segment_frequency_spread_percent": round(stability_pct, 3),
        "segment_frequencies_hz": [round(value, 4) for value in segment_frequencies],
        "clipped_sample_ratio": round(clipping_ratio, 6),
        "alias_candidates_hz": candidates,
        "alias_candidate_count": candidate_count,
        "alias_search_ceiling_hz": round(max_source_hz, 3),
    }
    confidence: dict[str, Any] = {"level": level, "score": score, "reasons": reasons}
    peaks = _local_peaks(frequencies, amplitudes, min_hz)

    return SignalResult(
        metrics=metrics,
        confidence=confidence,
        peaks=peaks,
        warnings=warnings,
        spectrum=Spectrum(frequencies.astype(np.float64), amplitudes.astype(np.float64)),
        timestamps_s=times.astype(np.float64),
        values=samples.astype(np.float64),
    )
