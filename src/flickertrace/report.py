"""Offline evidence bundle rendering and integrity verification."""

from __future__ import annotations

import csv
import hashlib
import html
import json
import os
import tempfile
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import numpy as np

from flickertrace.errors import ReportError
from flickertrace.models import AnalysisBundle

GENERATED_FILES = ("report.json", "trace.csv", "spectrum.csv", "report.html")


def _atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        temporary.replace(path)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def _csv_text(rows: Iterable[Iterable[Any]]) -> str:
    import io

    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerows(rows)
    return output.getvalue()


def _points(values: np.ndarray[Any, Any], width: int, height: int) -> str:
    if len(values) == 0:
        return ""
    indices = np.linspace(0, len(values) - 1, min(len(values), 500)).astype(int)
    sampled = values[indices].astype(float)
    low = float(np.min(sampled))
    high = float(np.max(sampled))
    span = max(high - low, 1e-12)
    coordinates = []
    for position, value in enumerate(sampled):
        x = position * width / max(len(sampled) - 1, 1)
        y = height - (value - low) * height / span
        coordinates.append(f"{x:.2f},{y:.2f}")
    return " ".join(coordinates)


def _spectrum_points(frequencies: np.ndarray[Any, Any], amplitudes: np.ndarray[Any, Any]) -> str:
    if len(frequencies) <= 1:
        return ""
    mask = frequencies <= min(float(frequencies[-1]), 500.0)
    values = np.log10(np.maximum(amplitudes[mask], 1e-8))
    return _points(values, 920, 210)


def render_html(bundle: AnalysisBundle) -> str:
    """Render a self-contained, script-free evidence report."""

    report = bundle.report
    metrics = report["metrics"]
    confidence = report["confidence"]
    source = report["source"]
    aliases = metrics["alias_candidates_hz"]
    alias_rows = "".join(
        f"<tr><td>{index + 1}</td><td>{value:.3f} Hz</td></tr>"
        for index, value in enumerate(aliases)
    )
    warning_items = "".join(f"<li>{html.escape(item)}</li>" for item in report["warnings"])
    reason_items = "".join(f"<li>{html.escape(item)}</li>" for item in confidence["reasons"])
    waveform = _points(bundle.trace.values, 920, 210)
    spectrum = _spectrum_points(bundle.spectrum.frequencies_hz, bundle.spectrum.amplitudes)
    status_class = html.escape(confidence["level"])
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>FlickerTrace report — {html.escape(source["name"])}</title>
  <style>
    :root {{ color-scheme: dark; --ink:#eaf4ed; --muted:#9bb0a2; --line:#294336;
      --panel:#102019; --accent:#b5f36b; --warn:#ffc466; --bg:#07110c; }}
    * {{ box-sizing:border-box; }} body {{ margin:0; background:radial-gradient(circle at 80% -10%,#23432e,transparent 38%),var(--bg); color:var(--ink); font:15px/1.55 ui-monospace,SFMono-Regular,Consolas,monospace; }}
    main {{ width:min(1080px,calc(100% - 32px)); margin:0 auto; padding:48px 0 72px; }}
    .eyebrow {{ color:var(--accent); text-transform:uppercase; letter-spacing:.16em; }}
    h1 {{ font:700 clamp(34px,7vw,72px)/.95 system-ui,sans-serif; margin:12px 0; letter-spacing:-.05em; }}
    h2 {{ font:650 22px/1.2 system-ui,sans-serif; margin:0 0 18px; }}
    .lede {{ color:var(--muted); max-width:76ch; font-size:17px; }}
    .grid {{ display:grid; grid-template-columns:repeat(4,1fr); gap:12px; margin:32px 0; }}
    .card,.panel {{ border:1px solid var(--line); background:color-mix(in srgb,var(--panel) 92%,transparent); border-radius:14px; box-shadow:0 16px 44px #0004; }}
    .card {{ padding:18px; }} .card b {{ display:block; font:700 26px/1.1 system-ui,sans-serif; margin-top:8px; }}
    .label {{ color:var(--muted); font-size:12px; text-transform:uppercase; letter-spacing:.08em; }}
    .panel {{ padding:24px; margin:14px 0; overflow:hidden; }}
    svg {{ width:100%; height:auto; border-radius:8px; background:#08130d; }}
    polyline {{ fill:none; stroke:var(--accent); stroke-width:2; vector-effect:non-scaling-stroke; }}
    .spectrum polyline {{ stroke:#75d8ff; }}
    .high {{ color:var(--accent); }} .moderate {{ color:var(--warn); }} .low {{ color:#ff8585; }}
    table {{ width:100%; border-collapse:collapse; }} th,td {{ padding:9px 10px; text-align:left; border-bottom:1px solid var(--line); }}
    code {{ color:var(--accent); }} footer {{ margin-top:38px; color:var(--muted); }}
    @media(max-width:760px) {{ .grid {{ grid-template-columns:repeat(2,1fr); }} main {{ width:min(100% - 20px,1080px); padding-top:28px; }} }}
  </style>
</head>
<body><main>
  <div class="eyebrow">FlickerTrace / evidence bundle v{html.escape(report["schema_version"])}</div>
  <h1>Sampled light,<br>without false certainty.</h1>
  <p class="lede">{html.escape(report["interpretation"]["headline"])} The observed peak is a property of this camera capture; aliases remain plausible until a calibrated sensor or a higher sampling rate rules them out.</p>
  <section class="grid">
    <div class="card"><span class="label">Observed peak</span><b>{metrics["observed_frequency_hz"]:.2f} Hz</b></div>
    <div class="card"><span class="label">Modulation</span><b>{metrics["observed_modulation_percent"]:.1f}%</b></div>
    <div class="card"><span class="label">Spectral SNR</span><b>{metrics["spectral_snr_db"]:.1f} dB</b></div>
    <div class="card"><span class="label">Confidence</span><b class="{status_class}">{html.escape(confidence["level"])} / {confidence["score"]}</b></div>
  </section>
  <section class="panel"><h2>Camera-luma trace</h2><svg viewBox="0 0 920 210" role="img" aria-label="Luminance over time"><polyline points="{waveform}"/></svg></section>
  <section class="panel spectrum"><h2>Normalized spectrum (up to 500 Hz)</h2><svg viewBox="0 0 920 210" role="img" aria-label="Frequency spectrum"><polyline points="{spectrum}"/></svg></section>
  <section class="panel"><h2>Why the confidence is {html.escape(confidence["level"])}</h2><ul>{reason_items}</ul></section>
  <section class="panel"><h2>Alias family</h2><p>{html.escape(report["interpretation"]["alias_note"])}</p><table><thead><tr><th>#</th><th>Plausible ideal source frequency</th></tr></thead><tbody>{alias_rows}</tbody></table><p class="label">Showing {len(aliases)} of {metrics["alias_candidate_count"]} candidates up to {metrics["alias_search_ceiling_hz"]:.0f} Hz.</p></section>
  <section class="panel"><h2>Capture warnings</h2><ul>{warning_items or "<li>None recorded.</li>"}</ul></section>
  <section class="panel"><h2>Evidence identity</h2><table><tbody>
    <tr><th>Input</th><td>{html.escape(source["name"])}</td></tr><tr><th>SHA-256</th><td><code>{source["sha256"]}</code></td></tr>
    <tr><th>Samples</th><td>{metrics["sample_count"]}</td></tr><tr><th>Effective rate</th><td>{metrics["effective_sample_rate_hz"]:.3f} Hz</td></tr>
    <tr><th>Generated</th><td>{html.escape(report["generated_at"])}</td></tr></tbody></table></section>
  <footer>{html.escape(report["interpretation"]["scope"])} Verify this directory with <code>flickertrace verify .</code></footer>
</main></body></html>"""


def _digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_bundle(bundle: AnalysisBundle, output_dir: Path, *, force: bool = False) -> list[Path]:
    """Write a deterministic set of known files without deleting unrelated content."""

    output_dir = output_dir.expanduser().resolve()
    if output_dir.exists() and not output_dir.is_dir():
        raise ReportError(f"output path is not a directory: {output_dir}")
    if output_dir.exists() and any(output_dir.iterdir()) and not force:
        raise ReportError("output directory is not empty; choose another path or pass --force")
    output_dir.mkdir(parents=True, exist_ok=True)

    report_json = json.dumps(bundle.report, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    trace_rows = [["time_s", "luma"]]
    trace_rows.extend(
        [f"{timestamp:.9f}", f"{value:.9f}"]
        for timestamp, value in zip(bundle.trace.timestamps_s, bundle.trace.values, strict=True)
    )
    spectrum_rows = [["frequency_hz", "amplitude_ratio"]]
    spectrum_rows.extend(
        [f"{frequency:.9f}", f"{amplitude:.12f}"]
        for frequency, amplitude in zip(
            bundle.spectrum.frequencies_hz, bundle.spectrum.amplitudes, strict=True
        )
    )
    payloads = {
        "report.json": report_json,
        "trace.csv": _csv_text(trace_rows),
        "spectrum.csv": _csv_text(spectrum_rows),
        "report.html": render_html(bundle),
    }
    written: list[Path] = []
    for name, content in payloads.items():
        destination = output_dir / name
        _atomic_write_text(destination, content)
        written.append(destination)
    manifest_lines = [f"{_digest(output_dir / name)}  {name}" for name in GENERATED_FILES]
    manifest = output_dir / "SHA256SUMS"
    _atomic_write_text(manifest, "\n".join(manifest_lines) + "\n")
    written.append(manifest)
    return written


def verify_bundle(output_dir: Path) -> dict[str, Any]:
    """Verify the manifest, schema, and expected file set of a report directory."""

    directory = output_dir.expanduser().resolve()
    manifest_path = directory / "SHA256SUMS"
    if not manifest_path.is_file():
        raise ReportError("SHA256SUMS is missing")
    try:
        lines = manifest_path.read_text(encoding="utf-8").splitlines()
    except OSError as error:
        raise ReportError(f"cannot read SHA256SUMS: {error}") from error
    verified: list[str] = []
    for line_number, line in enumerate(lines, start=1):
        try:
            expected, name = line.split("  ", 1)
        except ValueError as error:
            raise ReportError(f"invalid manifest line {line_number}") from error
        if name not in GENERATED_FILES:
            raise ReportError(f"unexpected manifest entry: {name}")
        path = directory / name
        if not path.is_file():
            raise ReportError(f"manifest file is missing: {name}")
        actual = _digest(path)
        if actual != expected:
            raise ReportError(f"hash mismatch: {name}")
        verified.append(name)
    if set(verified) != set(GENERATED_FILES):
        raise ReportError("manifest does not cover the complete generated file set")
    try:
        report = json.loads((directory / "report.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ReportError(f"report.json is invalid: {error}") from error
    if report.get("schema_version") != "1.0":
        raise ReportError("unsupported report schema version")
    if report.get("tool", {}).get("name") != "flickertrace":
        raise ReportError("report does not identify FlickerTrace")
    return {
        "ok": True,
        "verified_files": sorted(verified),
        "source_sha256": report["source"]["sha256"],
        "schema_version": report["schema_version"],
    }
