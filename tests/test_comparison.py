from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from flickertrace.comparison import compare_reports, load_report
from flickertrace.errors import ReportError
from flickertrace.models import AnalysisBundle


def test_comparison_passes_identical_reports(analysis_bundle: AnalysisBundle) -> None:
    result = compare_reports(analysis_bundle.report, copy.deepcopy(analysis_bundle.report))
    assert result["ok"] is True
    assert all(gate["pass"] for gate in result["gates"])


def test_comparison_explains_regressions(analysis_bundle: AnalysisBundle) -> None:
    candidate = copy.deepcopy(analysis_bundle.report)
    candidate["metrics"]["observed_modulation_percent"] += 8
    candidate["metrics"]["observed_frequency_hz"] += 4
    candidate["confidence"]["score"] = 40
    result = compare_reports(analysis_bundle.report, candidate)
    assert result["ok"] is False
    assert [gate["name"] for gate in result["gates"] if not gate["pass"]] == [
        "modulation_increase",
        "observed_frequency_shift",
        "candidate_confidence",
    ]


def test_load_report_from_file_and_directory(
    tmp_path: Path, analysis_bundle: AnalysisBundle
) -> None:
    path = tmp_path / "report.json"
    path.write_text(json.dumps(analysis_bundle.report), encoding="utf-8")
    assert load_report(path)["tool"]["name"] == "flickertrace"
    assert load_report(tmp_path)["schema_version"] == "1.0"
    path.write_text("{}", encoding="utf-8")
    with pytest.raises(ReportError, match="not a supported"):
        load_report(path)
    path.write_text("not json", encoding="utf-8")
    with pytest.raises(ReportError, match="cannot read"):
        load_report(path)
