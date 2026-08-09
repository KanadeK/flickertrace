"""Seeded synthetic traces for tutorials, diagnostics, and regression tests."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import numpy as np

from flickertrace.errors import InputError, ReportError
from flickertrace.signal import fold_frequency


def simulate_trace(
    *,
    source_frequency_hz: float,
    sample_rate_hz: float,
    duration_s: float,
    modulation_percent: float,
    noise_percent: float,
    seed: int,
    drift_hz: float = 0.0,
) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any], dict[str, Any]]:
    """Generate a positive camera-luma signal with optional linear frequency drift."""

    if source_frequency_hz <= 0 or sample_rate_hz <= 0 or duration_s <= 0:
        raise InputError("frequency, sample rate, and duration must be positive")
    if not 0 <= modulation_percent < 100:
        raise InputError("modulation percent must be in [0, 100)")
    if noise_percent < 0:
        raise InputError("noise percent cannot be negative")
    sample_count = round(sample_rate_hz * duration_s)
    if sample_count < 24:
        raise InputError("simulation needs at least 24 samples")
    times = np.arange(sample_count, dtype=np.float64) / sample_rate_hz
    phase = 2 * np.pi * (source_frequency_hz * times + 0.5 * drift_hz * times**2 / duration_s)
    depth = modulation_percent / 100
    rng = np.random.default_rng(seed)
    values = 128 * (1 + depth * np.sin(phase) + 0.08 * depth * np.sin(2 * phase + 0.3))
    values += rng.normal(0, 128 * noise_percent / 100, size=sample_count)
    values = np.clip(values, 0.01, 254.99)
    truth = {
        "schema_version": "1.0",
        "generator": "flickertrace",
        "source_frequency_hz": source_frequency_hz,
        "sample_rate_hz": sample_rate_hz,
        "expected_observed_alias_hz": round(fold_frequency(source_frequency_hz, sample_rate_hz), 6),
        "duration_s": duration_s,
        "modulation_percent": modulation_percent,
        "noise_percent": noise_percent,
        "drift_hz": drift_hz,
        "seed": seed,
    }
    return times, values, truth


def write_simulation(
    output_path: Path,
    *,
    source_frequency_hz: float,
    sample_rate_hz: float,
    duration_s: float,
    modulation_percent: float,
    noise_percent: float,
    seed: int,
    drift_hz: float = 0.0,
    force: bool = False,
) -> tuple[Path, Path]:
    """Write a CSV plus truth sidecar, refusing accidental overwrite by default."""

    output = output_path.expanduser().resolve()
    truth_path = output.with_suffix(output.suffix + ".truth.json")
    if (output.exists() or truth_path.exists()) and not force:
        raise ReportError("simulation output exists; choose another path or pass --force")
    output.parent.mkdir(parents=True, exist_ok=True)
    times, values, truth = simulate_trace(
        source_frequency_hz=source_frequency_hz,
        sample_rate_hz=sample_rate_hz,
        duration_s=duration_s,
        modulation_percent=modulation_percent,
        noise_percent=noise_percent,
        seed=seed,
        drift_hz=drift_hz,
    )
    with output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["time_s", "luma"])
        writer.writerows(
            (f"{timestamp:.9f}", f"{value:.9f}")
            for timestamp, value in zip(times, values, strict=True)
        )
    truth_path.write_text(
        json.dumps(truth, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return output, truth_path
