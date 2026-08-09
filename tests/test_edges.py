from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from flickertrace.analysis import _generated_at
from flickertrace.capture import _choose_auto_roi, parse_roi, read_csv_trace
from flickertrace.cli import EXIT_REGRESSION, main
from flickertrace.errors import AnalysisError, InputError, ReportError
from flickertrace.models import AnalysisBundle
from flickertrace.report import _points, _spectrum_points, verify_bundle, write_bundle
from flickertrace.signal import (
    _estimate_frequency,
    _local_peaks,
    _quadratic_peak,
    alias_candidates,
    analyze_signal,
)
from flickertrace.simulation import simulate_trace, write_simulation


def _rewrite_manifest_hash(directory: Path, name: str) -> None:
    target = directory / name
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    manifest = directory / "SHA256SUMS"
    lines = manifest.read_text(encoding="utf-8").splitlines()
    updated = [f"{digest}  {name}" if line.endswith(f"  {name}") else line for line in lines]
    manifest.write_text("\n".join(updated) + "\n", encoding="utf-8")


@pytest.mark.parametrize(
    "arguments",
    [
        {"source_frequency_hz": 0, "sample_rate_hz": 240, "duration_s": 3},
        {
            "source_frequency_hz": 10,
            "sample_rate_hz": 240,
            "duration_s": 3,
            "modulation_percent": 100,
        },
        {"source_frequency_hz": 10, "sample_rate_hz": 240, "duration_s": 3, "noise_percent": -1},
        {"source_frequency_hz": 10, "sample_rate_hz": 10, "duration_s": 1},
    ],
)
def test_simulation_rejects_invalid_inputs(arguments: dict[str, float]) -> None:
    defaults: dict[str, float | int] = {
        "source_frequency_hz": 10,
        "sample_rate_hz": 240,
        "duration_s": 3,
        "modulation_percent": 20,
        "noise_percent": 1,
        "seed": 1,
    }
    defaults.update(arguments)
    with pytest.raises(InputError):
        simulate_trace(**defaults)  # type: ignore[arg-type]


def test_simulation_refuses_overwrite(tmp_path: Path) -> None:
    output = tmp_path / "sample.csv"
    kwargs = {
        "source_frequency_hz": 10.0,
        "sample_rate_hz": 120.0,
        "duration_s": 2.0,
        "modulation_percent": 20.0,
        "noise_percent": 0.0,
        "seed": 1,
    }
    write_simulation(output, **kwargs)
    with pytest.raises(ReportError, match="exists"):
        write_simulation(output, **kwargs)
    write_simulation(output, **kwargs, force=True)


def test_csv_fallback_rows_and_validation(tmp_path: Path) -> None:
    path = tmp_path / "raw.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["luma"])
        writer.writerows([[100 + index] for index in range(30)])
    trace = read_csv_trace(path, fps_override=100)
    assert trace.timestamps_s[-1] == pytest.approx(0.29)
    with pytest.raises(InputError, match="positive"):
        read_csv_trace(path, fps_override=0)

    empty = tmp_path / "empty.csv"
    empty.write_text("", encoding="utf-8")
    with pytest.raises(InputError, match="header"):
        read_csv_trace(empty, fps_override=10)

    duplicate = tmp_path / "duplicate.csv"
    duplicate.write_text(
        "time_s,luma\n" + "\n".join(f"{index // 2},{100 + index}" for index in range(30)),
        encoding="utf-8",
    )
    with pytest.raises(InputError, match="strictly increasing"):
        read_csv_trace(duplicate)
    with pytest.raises(InputError, match="cannot read"):
        read_csv_trace(tmp_path, fps_override=10)


def test_roi_and_auto_selection_edges() -> None:
    with pytest.raises(InputError, match="non-negative"):
        parse_roi("-1,0,10,10", 100, 100)
    traces = np.full((30, 2), 100.0)
    traces[:, 1] += np.sin(np.linspace(0, 2 * np.pi, 30)) * 0.2
    assert _choose_auto_roi(traces, [(0, 0, 10, 10), (10, 0, 10, 10)]) == 0


def test_signal_private_boundaries_and_invalid_values() -> None:
    assert alias_candidates(-1, 100, 100) == ([], 0)
    frequencies = np.array([0.0, 1.0, 2.0])
    flat = np.array([1.0, 1.0, 1.0])
    assert _quadratic_peak(frequencies, flat, 0) == 0
    assert _quadratic_peak(frequencies, flat, 1) == 1
    assert _local_peaks(np.array([0.0, 1.0]), np.array([0.0, 1.0]), 1) == []
    assert _estimate_frequency(np.ones(24), 24, 100) == 0
    times = np.arange(24, dtype=np.float64)
    values = np.ones(24)
    values[3] = np.nan
    with pytest.raises(AnalysisError, match="NaN"):
        analyze_signal(times, values)
    with pytest.raises(AnalysisError, match="no FFT bins"):
        analyze_signal(times, np.ones(24), min_hz=100)


def test_low_confidence_penalties_and_cli_gate(tmp_path: Path) -> None:
    times = np.arange(48, dtype=np.float64) / 60
    values = np.ones(48, dtype=np.float64)
    result = analyze_signal(times, values)
    assert result.confidence["level"] == "low"
    assert any("noise floor" in reason for reason in result.confidence["reasons"])
    assert any("clipped" in reason for reason in result.confidence["reasons"])

    csv_path = tmp_path / "constant.csv"
    csv_path.write_text(
        "time_s,luma\n" + "\n".join(f"{index / 60},1" for index in range(48)),
        encoding="utf-8",
    )
    assert (
        main(
            [
                "analyze",
                str(csv_path),
                "--output",
                str(tmp_path / "report"),
                "--fail-on-low-confidence",
            ]
        )
        == EXIT_REGRESSION
    )


def test_report_manifest_error_variants(tmp_path: Path, analysis_bundle: AnalysisBundle) -> None:
    invalid_line = tmp_path / "invalid-line"
    write_bundle(analysis_bundle, invalid_line)
    (invalid_line / "SHA256SUMS").write_text("invalid\n", encoding="utf-8")
    with pytest.raises(ReportError, match="invalid manifest"):
        verify_bundle(invalid_line)

    missing = tmp_path / "missing"
    write_bundle(analysis_bundle, missing)
    (missing / "report.html").unlink()
    with pytest.raises(ReportError, match="missing"):
        verify_bundle(missing)

    incomplete = tmp_path / "incomplete"
    write_bundle(analysis_bundle, incomplete)
    lines = (incomplete / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    (incomplete / "SHA256SUMS").write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
    with pytest.raises(ReportError, match="complete generated"):
        verify_bundle(incomplete)


@pytest.mark.parametrize(
    ("mutation", "message"), [("json", "invalid"), ("schema", "schema"), ("tool", "identify")]
)
def test_report_json_validation(
    tmp_path: Path, analysis_bundle: AnalysisBundle, mutation: str, message: str
) -> None:
    output = tmp_path / mutation
    write_bundle(analysis_bundle, output)
    report_path = output / "report.json"
    if mutation == "json":
        report_path.write_text("not json", encoding="utf-8")
    else:
        report = json.loads(report_path.read_text(encoding="utf-8"))
        if mutation == "schema":
            report["schema_version"] = "999"
        else:
            report["tool"]["name"] = "other"
        report_path.write_text(json.dumps(report), encoding="utf-8")
    _rewrite_manifest_hash(output, "report.json")
    with pytest.raises(ReportError, match=message):
        verify_bundle(output)


def test_report_render_helpers_and_output_file(
    tmp_path: Path, analysis_bundle: AnalysisBundle
) -> None:
    assert _points(np.array([]), 10, 10) == ""
    assert _spectrum_points(np.array([0.0]), np.array([0.0])) == ""
    output = tmp_path / "not-a-directory"
    output.write_text("occupied", encoding="utf-8")
    with pytest.raises(ReportError, match="not a directory"):
        write_bundle(analysis_bundle, output)


def test_compare_output_and_doctor_text(
    tmp_path: Path, analysis_bundle: AnalysisBundle, capsys: pytest.CaptureFixture[str]
) -> None:
    baseline = tmp_path / "baseline"
    write_bundle(analysis_bundle, baseline)
    comparison = tmp_path / "comparison.json"
    assert main(["compare", str(baseline), str(baseline), "--output", str(comparison)]) == 0
    assert comparison.exists()
    assert main(["compare", str(baseline), str(baseline), "--output", str(comparison)]) == 5
    assert main(["doctor"]) == 0
    assert "opencv:" in capsys.readouterr().out


def test_generated_at_honors_and_recovers_from_epoch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "1786233600")
    assert _generated_at() == "2026-08-09T00:00:00Z"
    monkeypatch.setenv("SOURCE_DATE_EPOCH", "invalid")
    assert _generated_at().endswith("Z")
