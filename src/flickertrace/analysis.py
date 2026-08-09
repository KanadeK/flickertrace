"""High-level analysis orchestration and report schema assembly."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from flickertrace import __version__
from flickertrace.capture import read_csv_trace, read_video_trace, sha256_file
from flickertrace.errors import InputError
from flickertrace.models import AnalysisBundle, LightTrace
from flickertrace.signal import analyze_signal

CSV_SUFFIXES = {".csv", ".tsv", ".txt"}


def _generated_at() -> str:
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    if epoch:
        try:
            moment = datetime.fromtimestamp(int(epoch), tz=timezone.utc)
        except ValueError:
            moment = datetime.now(tz=timezone.utc)
    else:
        moment = datetime.now(tz=timezone.utc)
    return moment.isoformat(timespec="seconds").replace("+00:00", "Z")


def load_trace(
    path: Path,
    *,
    fps_override: float | None = None,
    roi: str = "auto",
    max_frames: int | None = None,
    frame_step: int = 1,
) -> LightTrace:
    """Route an input path to the strict CSV or OpenCV adapter."""

    if not path.exists():
        raise InputError(f"input does not exist: {path}")
    if not path.is_file():
        raise InputError(f"input is not a file: {path}")
    if path.suffix.lower() in CSV_SUFFIXES:
        return read_csv_trace(path, fps_override=fps_override)
    return read_video_trace(
        path,
        fps_override=fps_override,
        roi=roi,
        max_frames=max_frames,
        frame_step=frame_step,
    )


def analyze_path(
    path: str | Path,
    *,
    fps_override: float | None = None,
    roi: str = "auto",
    max_frames: int | None = None,
    frame_step: int = 1,
    min_hz: float = 1.0,
    max_source_hz: float = 2000.0,
) -> AnalysisBundle:
    """Analyze a path and return a stable, machine-readable report contract."""

    input_path = Path(path).expanduser().resolve()
    trace = load_trace(
        input_path,
        fps_override=fps_override,
        roi=roi,
        max_frames=max_frames,
        frame_step=frame_step,
    )
    result = analyze_signal(
        trace.timestamps_s,
        trace.values,
        min_hz=min_hz,
        max_source_hz=max_source_hz,
        capture_warnings=trace.warnings,
    )
    analyzed_trace = LightTrace(
        timestamps_s=result.timestamps_s,
        values=result.values,
        sample_rate_hz=float(result.metrics["effective_sample_rate_hz"]),
        source_kind=trace.source_kind,
        source_path=trace.source_path,
        capture=trace.capture,
        warnings=trace.warnings,
    )
    report: dict[str, Any] = {
        "schema_version": "1.0",
        "tool": {"name": "flickertrace", "version": __version__},
        "generated_at": _generated_at(),
        "source": {
            "name": input_path.name,
            "kind": trace.source_kind,
            "size_bytes": input_path.stat().st_size,
            "sha256": sha256_file(input_path),
        },
        "capture": trace.capture,
        "metrics": result.metrics,
        "confidence": result.confidence,
        "spectrum_peaks": result.peaks,
        "warnings": result.warnings,
        "interpretation": {
            "headline": _headline(result.confidence["level"], result.metrics),
            "alias_note": (
                "Values in alias_candidates_hz produce the same sampled peak under ideal uniform "
                "sampling. Camera exposure, rolling shutter, and image processing can add more "
                "ambiguity."
            ),
            "scope": (
                "This is a camera-based screening result, not a calibrated photometric measurement "
                "or a medical/safety certification."
            ),
        },
        "method": {
            "trace": "spatial mean luminance per sampled frame",
            "detrending": "least-squares linear trend removal",
            "window": "Hann",
            "frequency_estimator": "real FFT with log-parabolic peak interpolation",
            "modulation": "robust p05/p95 camera-luma modulation",
            "confidence": "rule-based capture and spectral evidence score",
        },
    }
    return AnalysisBundle(report=report, trace=analyzed_trace, spectrum=result.spectrum)


def _headline(level: str, metrics: dict[str, Any]) -> str:
    observed = metrics["observed_frequency_hz"]
    modulation = metrics["observed_modulation_percent"]
    return (
        f"{level.capitalize()}-confidence sampled peak at {observed:.2f} Hz with "
        f"{modulation:.1f}% observed camera-luma modulation."
    )
