from __future__ import annotations

import numpy as np
import pytest

from flickertrace.errors import AnalysisError
from flickertrace.signal import alias_candidates, analyze_signal, fold_frequency
from flickertrace.simulation import simulate_trace


def test_fold_frequency_and_alias_family() -> None:
    assert fold_frequency(310, 240) == pytest.approx(70)
    assert fold_frequency(70, 240) == pytest.approx(70)
    candidates, count = alias_candidates(70, 240, 800)
    assert 70 in candidates
    assert 310 in candidates
    assert 550 in candidates
    assert count >= 6


def test_analyze_signal_recovers_alias_and_modulation() -> None:
    times, values, _ = simulate_trace(
        source_frequency_hz=310,
        sample_rate_hz=240,
        duration_s=3,
        modulation_percent=30,
        noise_percent=0.2,
        seed=7,
    )
    result = analyze_signal(times, values, max_source_hz=800)
    assert result.metrics["observed_frequency_hz"] == pytest.approx(70, abs=0.2)
    assert result.metrics["observed_modulation_percent"] == pytest.approx(30, abs=3)
    assert 310 in result.metrics["alias_candidates_hz"]
    assert result.confidence["level"] == "high"
    assert result.metrics["spectral_snr_db"] > 20
    assert result.peaks[0]["frequency_hz"] == pytest.approx(70, abs=0.2)


def test_irregular_timestamps_are_resampled() -> None:
    times, values, _ = simulate_trace(
        source_frequency_hz=18,
        sample_rate_hz=120,
        duration_s=3,
        modulation_percent=20,
        noise_percent=0,
        seed=1,
    )
    times[100:] += 0.003
    result = analyze_signal(times, values)
    assert result.metrics["observed_frequency_hz"] == pytest.approx(18, abs=0.4)
    assert any("resampled" in warning for warning in result.warnings)


def test_low_quality_signal_is_not_overclaimed() -> None:
    rng = np.random.default_rng(4)
    times = np.arange(48, dtype=np.float64) / 60
    values = 120 + rng.normal(0, 8, size=len(times))
    result = analyze_signal(times, values)
    assert result.confidence["level"] in {"low", "moderate"}
    assert result.confidence["reasons"]


@pytest.mark.parametrize(
    ("times", "values", "message"),
    [
        (np.arange(10, dtype=float), np.ones(10), "at least 24"),
        (np.arange(24, dtype=float), np.ones(23), "different lengths"),
        (np.arange(24, dtype=float), np.zeros(24), "mean luminance"),
    ],
)
def test_invalid_signals_raise(times: np.ndarray, values: np.ndarray, message: str) -> None:
    with pytest.raises(AnalysisError, match=message):
        analyze_signal(times, values)


def test_non_increasing_timestamps_raise() -> None:
    times = np.arange(24, dtype=np.float64)
    times[8] = times[7]
    with pytest.raises(AnalysisError, match="strictly increasing"):
        analyze_signal(times, np.ones(24))


def test_invalid_fold_sample_rate() -> None:
    with pytest.raises(ValueError, match="positive"):
        fold_frequency(10, 0)
