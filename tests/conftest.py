from __future__ import annotations

from pathlib import Path

import pytest

from flickertrace.analysis import analyze_path
from flickertrace.models import AnalysisBundle
from flickertrace.simulation import write_simulation


@pytest.fixture
def synthetic_csv(tmp_path: Path) -> Path:
    path = tmp_path / "alias.csv"
    write_simulation(
        path,
        source_frequency_hz=310.0,
        sample_rate_hz=240.0,
        duration_s=3.0,
        modulation_percent=35.0,
        noise_percent=0.5,
        seed=42,
    )
    return path


@pytest.fixture
def analysis_bundle(synthetic_csv: Path) -> AnalysisBundle:
    return analyze_path(synthetic_csv, max_source_hz=1000)
