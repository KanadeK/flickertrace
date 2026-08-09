"""One-command local and CI release gate."""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import subprocess
import sys
import tempfile
import venv
import zipfile
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - exercised on Python 3.10 CI
    import tomli as tomllib

ROOT = Path(__file__).resolve().parents[1]
PYTHON = Path(sys.executable).resolve()
MARKDOWN_LINK = re.compile(r"\[[^\]]+\]\(([^)]+)\)")


def run(arguments: list[str], *, cwd: Path = ROOT, env: dict[str, str] | None = None) -> None:
    printable = " ".join(arguments)
    print(f"\n>>> {printable}", flush=True)
    subprocess.run(arguments, cwd=cwd, env=env, check=True)


def check_versions() -> None:
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    version = config["project"]["version"]
    init_text = (ROOT / "src/flickertrace/__init__.py").read_text(encoding="utf-8")
    citation = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    expected = f'__version__ = "{version}"'
    failures = []
    if expected not in init_text:
        failures.append("package __version__")
    if f"version: {version}" not in citation:
        failures.append("CITATION.cff")
    if f"## [{version}]" not in changelog:
        failures.append("CHANGELOG.md")
    if failures:
        raise RuntimeError("version mismatch: " + ", ".join(failures))
    print(f"Version consistency passed: {version}")


def check_links() -> None:
    failures: list[str] = []
    markdown_files = sorted(ROOT.glob("*.md")) + sorted((ROOT / "docs").rglob("*.md"))
    markdown_files += sorted((ROOT / "examples").glob("*.md"))
    for path in markdown_files:
        content = path.read_text(encoding="utf-8")
        for target in MARKDOWN_LINK.findall(content):
            target = target.strip().strip("<>")
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            relative = target.split("#", 1)[0]
            if not relative:
                continue
            resolved = (path.parent / relative).resolve()
            try:
                resolved.relative_to(ROOT)
            except ValueError:
                failures.append(f"{path.relative_to(ROOT)} -> outside repository: {target}")
                continue
            if not resolved.exists():
                failures.append(f"{path.relative_to(ROOT)} -> missing: {target}")
    if failures:
        raise RuntimeError("broken internal links:\n" + "\n".join(failures))
    print(f"Internal link check passed: {len(markdown_files)} Markdown files")


def compare_files(left: Path, right: Path) -> None:
    left_files = sorted(path.relative_to(left) for path in left.rglob("*") if path.is_file())
    right_files = sorted(path.relative_to(right) for path in right.rglob("*") if path.is_file())
    if left_files != right_files:
        raise RuntimeError("determinism check produced different file sets")
    for relative in left_files:
        if (left / relative).read_bytes() != (right / relative).read_bytes():
            raise RuntimeError(f"determinism check differs: {relative}")
    print(f"Determinism check passed: {len(left_files)} files are byte-identical")


def deterministic_report_check() -> None:
    with tempfile.TemporaryDirectory(prefix="flickertrace-determinism-") as temporary_name:
        temporary = Path(temporary_name)
        sample = temporary / "sample.csv"
        first = temporary / "first"
        second = temporary / "second"
        environment = os.environ.copy()
        environment["SOURCE_DATE_EPOCH"] = "1786233600"
        run(
            [
                str(PYTHON),
                "-m",
                "flickertrace",
                "simulate",
                str(sample),
                "--source-hz",
                "310",
                "--sample-rate",
                "240",
                "--seed",
                "20260808",
            ],
            env=environment,
        )
        for destination in (first, second):
            run(
                [
                    str(PYTHON),
                    "-m",
                    "flickertrace",
                    "analyze",
                    str(sample),
                    "--output",
                    str(destination),
                ],
                env=environment,
            )
        compare_files(first, second)


def package_checks() -> None:
    with tempfile.TemporaryDirectory(prefix="flickertrace-build-") as temporary_name:
        config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        version = config["project"]["version"]
        output = Path(temporary_name) / "dist"
        run([str(PYTHON), "-m", "build", "--outdir", str(output)])
        artifacts = sorted(output.iterdir())
        run([str(PYTHON), "-m", "twine", "check", *[str(path) for path in artifacts]])
        wheels = [path for path in artifacts if path.suffix == ".whl"]
        if len(wheels) != 1:
            raise RuntimeError("expected exactly one wheel")
        with zipfile.ZipFile(wheels[0]) as archive:
            metadata_names = [name for name in archive.namelist() if name.endswith("METADATA")]
            if len(metadata_names) != 1:
                raise RuntimeError("wheel metadata is missing or ambiguous")
            metadata = archive.read(metadata_names[0]).decode("utf-8")
            for expected in (
                "Name: flickertrace",
                f"Version: {version}",
                "Requires-Dist: numpy",
            ):
                if expected not in metadata:
                    raise RuntimeError(f"wheel metadata missing: {expected}")

        smoke = Path(temporary_name) / "smoke"
        venv.EnvBuilder(with_pip=True).create(smoke)
        smoke_python = smoke / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        run([str(smoke_python), "-m", "pip", "install", str(wheels[0])])
        run([str(smoke_python), "-m", "flickertrace", "--version"])
        run([str(smoke_python), "-m", "flickertrace", "doctor", "--json"])
        print(f"Wheel smoke passed: {wheels[0].name}")


def source_digest() -> str:
    digest = hashlib.sha256()
    for path in sorted((ROOT / "src").rglob("*.py")):
        digest.update(path.relative_to(ROOT).as_posix().encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true", help="skip build smoke and determinism")
    args = parser.parse_args()
    os.chdir(ROOT)
    check_versions()
    check_links()
    run([str(PYTHON), "-m", "ruff", "check", "."])
    run([str(PYTHON), "-m", "ruff", "format", "--check", "."])
    run([str(PYTHON), "-m", "mypy", "src"])
    run(
        [
            str(PYTHON),
            "-m",
            "pytest",
            "--cov=flickertrace",
            "--cov-branch",
            "--cov-report=term-missing",
        ]
    )
    run([str(PYTHON), "scripts/secret_scan.py"])
    if not args.quick:
        deterministic_report_check()
        package_checks()
    print(f"\nRelease gate passed. Source digest: {source_digest()}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except subprocess.CalledProcessError as error:
        print(f"\nFAILED: command exited {error.returncode}", file=sys.stderr)
        raise SystemExit(error.returncode) from error
    except Exception as error:
        print(f"\nFAILED: {error}", file=sys.stderr)
        raise SystemExit(1) from error
