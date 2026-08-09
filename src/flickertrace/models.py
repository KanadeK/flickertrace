"""Small data contracts shared across capture, analysis, and reporting."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

FloatArray = NDArray[np.float64]


@dataclass(slots=True)
class LightTrace:
    """A uniformly or near-uniformly sampled light-intensity trace."""

    timestamps_s: FloatArray
    values: FloatArray
    sample_rate_hz: float
    source_kind: str
    source_path: Path
    capture: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


@dataclass(slots=True)
class Spectrum:
    """Frequency-domain evidence retained for CSV and HTML output."""

    frequencies_hz: FloatArray
    amplitudes: FloatArray


@dataclass(slots=True)
class AnalysisBundle:
    """The report plus numeric evidence needed to render an output bundle."""

    report: dict[str, Any]
    trace: LightTrace
    spectrum: Spectrum
