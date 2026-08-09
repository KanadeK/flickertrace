from __future__ import annotations

import json
from pathlib import Path

import pytest

from flickertrace.cli import EXIT_INTEGRITY, EXIT_REGRESSION, main


def test_cli_simulate_analyze_verify_compare(tmp_path: Path, capsys: object) -> None:
    csv_path = tmp_path / "sample.csv"
    assert main(["simulate", str(csv_path), "--source-hz", "310", "--sample-rate", "240"]) == 0
    assert csv_path.exists()
    assert b"\r\n" not in csv_path.with_suffix(".csv.truth.json").read_bytes()

    report_dir = tmp_path / "report"
    assert main(["analyze", str(csv_path), "-o", str(report_dir), "--json"]) == 0
    output = capsys.readouterr().out  # type: ignore[attr-defined]
    summary = json.loads(output.splitlines()[-1])
    assert summary["ok"] is True
    assert summary["observed_frequency_hz"] == pytest.approx(70.0, abs=0.2)

    assert main(["verify", str(report_dir)]) == 0
    assert main(["compare", str(report_dir), str(report_dir)]) == 0


def test_cli_expected_errors_are_stable(tmp_path: Path, capsys: object) -> None:
    assert main(["analyze", str(tmp_path / "missing.csv"), "-o", str(tmp_path / "out")]) == 3
    assert "does not exist" in capsys.readouterr().err  # type: ignore[attr-defined]
    assert main(["verify", str(tmp_path / "missing-report")]) == EXIT_INTEGRITY


def test_cli_comparison_failure_exit(tmp_path: Path, synthetic_csv: Path, capsys: object) -> None:
    baseline = tmp_path / "baseline"
    candidate = tmp_path / "candidate"
    assert main(["analyze", str(synthetic_csv), "-o", str(baseline)]) == 0
    assert main(["analyze", str(synthetic_csv), "-o", str(candidate)]) == 0
    report_path = candidate / "report.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    report["metrics"]["observed_modulation_percent"] += 20
    report_path.write_text(json.dumps(report), encoding="utf-8")
    assert main(["compare", str(baseline), str(candidate)]) == EXIT_REGRESSION
    capsys.readouterr()  # type: ignore[attr-defined]


def test_cli_doctor_json(capsys: object) -> None:
    assert main(["doctor", "--json"]) == 0
    result = json.loads(capsys.readouterr().out)  # type: ignore[attr-defined]
    assert result["ok"] is True
    assert result["opencv"]
