from __future__ import annotations

import json
from pathlib import Path

import pytest

from flickertrace.analysis import analyze_path, load_trace
from flickertrace.errors import InputError, ReportError
from flickertrace.models import AnalysisBundle
from flickertrace.report import GENERATED_FILES, render_html, verify_bundle, write_bundle


def test_analysis_schema_is_privacy_bounded(
    synthetic_csv: Path, analysis_bundle: AnalysisBundle
) -> None:
    report = analysis_bundle.report
    assert report["schema_version"] == "1.0"
    assert report["source"]["name"] == synthetic_csv.name
    assert str(synthetic_csv.parent) not in json.dumps(report)
    assert report["source"]["sha256"]
    assert report["metrics"]["observed_frequency_hz"] == pytest.approx(70, abs=0.2)
    assert "medical/safety" in report["interpretation"]["scope"]


def test_write_and_verify_bundle(tmp_path: Path, analysis_bundle: AnalysisBundle) -> None:
    output = tmp_path / "report"
    written = write_bundle(analysis_bundle, output)
    assert {path.name for path in written} == {*GENERATED_FILES, "SHA256SUMS"}
    result = verify_bundle(output)
    assert result["ok"] is True
    assert result["verified_files"] == sorted(GENERATED_FILES)
    html = (output / "report.html").read_text(encoding="utf-8")
    assert "without false certainty" in html
    assert "Alias family" in html


def test_bundle_refuses_nonempty_directory(tmp_path: Path, analysis_bundle: AnalysisBundle) -> None:
    output = tmp_path / "report"
    output.mkdir()
    (output / "user-note.txt").write_text("keep me", encoding="utf-8")
    with pytest.raises(ReportError, match="not empty"):
        write_bundle(analysis_bundle, output)
    write_bundle(analysis_bundle, output, force=True)
    assert (output / "user-note.txt").read_text(encoding="utf-8") == "keep me"


def test_verify_detects_tampering(tmp_path: Path, analysis_bundle: AnalysisBundle) -> None:
    output = tmp_path / "report"
    write_bundle(analysis_bundle, output)
    (output / "trace.csv").write_text("tampered", encoding="utf-8")
    with pytest.raises(ReportError, match="hash mismatch"):
        verify_bundle(output)


def test_verify_rejects_missing_and_unexpected_manifest(
    tmp_path: Path, analysis_bundle: AnalysisBundle
) -> None:
    output = tmp_path / "report"
    output.mkdir()
    with pytest.raises(ReportError, match="missing"):
        verify_bundle(output)
    write_bundle(analysis_bundle, output, force=True)
    (output / "SHA256SUMS").write_text("abcd  ../escape\n", encoding="utf-8")
    with pytest.raises(ReportError, match="unexpected"):
        verify_bundle(output)


def test_input_path_errors(tmp_path: Path) -> None:
    with pytest.raises(InputError, match="does not exist"):
        analyze_path(tmp_path / "missing.csv")
    with pytest.raises(InputError, match="not a file"):
        load_trace(tmp_path)


def test_render_html_escapes_source_name(analysis_bundle: AnalysisBundle) -> None:
    analysis_bundle.report["source"]["name"] = "<script>alert(1)</script>.csv"
    rendered = render_html(analysis_bundle)
    assert "<script>alert" not in rendered
    assert "&lt;script&gt;" in rendered
