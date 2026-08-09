"""Report-to-report regression comparison."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from flickertrace.errors import ReportError


def load_report(path: Path) -> dict[str, Any]:
    candidate = path / "report.json" if path.is_dir() else path
    try:
        report: dict[str, Any] = json.loads(candidate.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ReportError(f"cannot read report {candidate}: {error}") from error
    if (
        report.get("schema_version") != "1.0"
        or report.get("tool", {}).get("name") != "flickertrace"
    ):
        raise ReportError(f"not a supported FlickerTrace report: {candidate}")
    return report


def compare_reports(
    baseline: dict[str, Any],
    candidate: dict[str, Any],
    *,
    max_modulation_increase: float = 5.0,
    max_frequency_shift: float = 2.0,
    minimum_confidence_score: int = 55,
) -> dict[str, Any]:
    """Apply transparent thresholds and return every evaluated gate."""

    base_metrics = baseline["metrics"]
    candidate_metrics = candidate["metrics"]
    modulation_delta = (
        candidate_metrics["observed_modulation_percent"]
        - base_metrics["observed_modulation_percent"]
    )
    frequency_delta = abs(
        candidate_metrics["observed_frequency_hz"] - base_metrics["observed_frequency_hz"]
    )
    gates = [
        {
            "name": "modulation_increase",
            "pass": modulation_delta <= max_modulation_increase,
            "actual": round(modulation_delta, 4),
            "limit": max_modulation_increase,
            "unit": "percentage_points",
        },
        {
            "name": "observed_frequency_shift",
            "pass": frequency_delta <= max_frequency_shift,
            "actual": round(frequency_delta, 4),
            "limit": max_frequency_shift,
            "unit": "hz",
        },
        {
            "name": "candidate_confidence",
            "pass": candidate["confidence"]["score"] >= minimum_confidence_score,
            "actual": candidate["confidence"]["score"],
            "limit": minimum_confidence_score,
            "unit": "minimum_score",
        },
    ]
    return {
        "schema_version": "1.0",
        "ok": all(gate["pass"] for gate in gates),
        "baseline_source_sha256": baseline["source"]["sha256"],
        "candidate_source_sha256": candidate["source"]["sha256"],
        "gates": gates,
    }
