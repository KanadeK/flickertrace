"""Argparse CLI with stable commands and machine-friendly outputs."""

from __future__ import annotations

import argparse
import json
import platform
import sys
from collections.abc import Sequence
from pathlib import Path

import cv2
import numpy as np

from flickertrace import __version__
from flickertrace.analysis import analyze_path
from flickertrace.comparison import compare_reports, load_report
from flickertrace.errors import FlickerTraceError, ReportError
from flickertrace.report import verify_bundle, write_bundle
from flickertrace.simulation import write_simulation

EXIT_INPUT = 3
EXIT_REGRESSION = 4
EXIT_INTEGRITY = 5


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="flickertrace",
        description="Alias-aware light flicker screening from phone video or luminance CSV.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    analyze = subparsers.add_parser("analyze", help="analyze a video or luminance CSV")
    analyze.add_argument("input", type=Path)
    analyze.add_argument("--output", "-o", type=Path, required=True)
    analyze.add_argument(
        "--fps", type=float, help="override video FPS or define frame-based CSV FPS"
    )
    analyze.add_argument("--roi", default="auto", help="auto or x,y,width,height in pixels")
    analyze.add_argument("--max-frames", type=int)
    analyze.add_argument("--frame-step", type=int, default=1)
    analyze.add_argument("--min-hz", type=float, default=1.0)
    analyze.add_argument("--max-source-hz", type=float, default=2000.0)
    analyze.add_argument("--force", action="store_true")
    analyze.add_argument(
        "--fail-on-low-confidence",
        action="store_true",
        help="exit 4 after writing a valid report when confidence is low",
    )
    analyze.add_argument("--json", action="store_true", help="print result summary as JSON")

    simulate = subparsers.add_parser(
        "simulate", help="create a seeded synthetic CSV and truth file"
    )
    simulate.add_argument("output", type=Path)
    simulate.add_argument("--source-hz", type=float, default=310.0)
    simulate.add_argument("--sample-rate", type=float, default=240.0)
    simulate.add_argument("--duration", type=float, default=3.0)
    simulate.add_argument("--modulation", type=float, default=35.0)
    simulate.add_argument("--noise", type=float, default=1.0)
    simulate.add_argument("--drift-hz", type=float, default=0.0)
    simulate.add_argument("--seed", type=int, default=20260808)
    simulate.add_argument("--force", action="store_true")

    verify = subparsers.add_parser("verify", help="verify an evidence bundle manifest")
    verify.add_argument("report_directory", type=Path)

    compare = subparsers.add_parser("compare", help="compare candidate report with a baseline")
    compare.add_argument("baseline", type=Path)
    compare.add_argument("candidate", type=Path)
    compare.add_argument("--max-modulation-increase", type=float, default=5.0)
    compare.add_argument("--max-frequency-shift", type=float, default=2.0)
    compare.add_argument("--minimum-confidence", type=int, default=55)
    compare.add_argument("--output", type=Path)

    doctor = subparsers.add_parser("doctor", help="show runtime and decoder diagnostics")
    doctor.add_argument("--json", action="store_true")
    return parser


def _run_analyze(args: argparse.Namespace) -> int:
    bundle = analyze_path(
        args.input,
        fps_override=args.fps,
        roi=args.roi,
        max_frames=args.max_frames,
        frame_step=args.frame_step,
        min_hz=args.min_hz,
        max_source_hz=args.max_source_hz,
    )
    written = write_bundle(bundle, args.output, force=args.force)
    summary = {
        "ok": True,
        "observed_frequency_hz": bundle.report["metrics"]["observed_frequency_hz"],
        "observed_modulation_percent": bundle.report["metrics"]["observed_modulation_percent"],
        "confidence": bundle.report["confidence"],
        "output": str(args.output.resolve()),
        "files": [path.name for path in written],
    }
    if args.json:
        print(json.dumps(summary, sort_keys=True))
    else:
        print(bundle.report["interpretation"]["headline"])
        print(f"Evidence bundle: {args.output.resolve()}")
        print("Reminder: observed camera frequency can be an alias of a higher source frequency.")
    if args.fail_on_low_confidence and bundle.report["confidence"]["level"] == "low":
        return EXIT_REGRESSION
    return 0


def _run_simulate(args: argparse.Namespace) -> int:
    output, truth = write_simulation(
        args.output,
        source_frequency_hz=args.source_hz,
        sample_rate_hz=args.sample_rate,
        duration_s=args.duration,
        modulation_percent=args.modulation,
        noise_percent=args.noise,
        drift_hz=args.drift_hz,
        seed=args.seed,
        force=args.force,
    )
    print(f"Synthetic trace: {output}")
    print(f"Ground truth: {truth}")
    return 0


def _run_verify(args: argparse.Namespace) -> int:
    result = verify_bundle(args.report_directory)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


def _run_compare(args: argparse.Namespace) -> int:
    result = compare_reports(
        load_report(args.baseline),
        load_report(args.candidate),
        max_modulation_increase=args.max_modulation_increase,
        max_frequency_shift=args.max_frequency_shift,
        minimum_confidence_score=args.minimum_confidence,
    )
    rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        if args.output.exists():
            raise ReportError("comparison output already exists")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8", newline="\n")
    print(rendered, end="")
    return 0 if result["ok"] else EXIT_REGRESSION


def _run_doctor(args: argparse.Namespace) -> int:
    diagnostics = {
        "ok": True,
        "flickertrace": __version__,
        "python": platform.python_version(),
        "platform": platform.platform(),
        "numpy": np.__version__,
        "opencv": cv2.__version__,
        "video_backends": [
            name
            for name, attribute in (
                ("ffmpeg", "CAP_FFMPEG"),
                ("msmf", "CAP_MSMF"),
                ("gstreamer", "CAP_GSTREAMER"),
            )
            if hasattr(cv2, attribute)
        ],
    }
    if args.json:
        print(json.dumps(diagnostics, sort_keys=True))
    else:
        for key, value in diagnostics.items():
            print(f"{key}: {value}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point; expected domain errors stay concise and actionable."""

    args = _parser().parse_args(argv)
    try:
        if args.command == "analyze":
            return _run_analyze(args)
        if args.command == "simulate":
            return _run_simulate(args)
        if args.command == "verify":
            return _run_verify(args)
        if args.command == "compare":
            return _run_compare(args)
        if args.command == "doctor":
            return _run_doctor(args)
    except FlickerTraceError as error:
        print(f"flickertrace: {error}", file=sys.stderr)
        return EXIT_INTEGRITY if isinstance(error, ReportError) else EXIT_INPUT
    return EXIT_INPUT


if __name__ == "__main__":
    raise SystemExit(main())
