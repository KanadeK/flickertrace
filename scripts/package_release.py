"""Build GitHub Release assets plus a deterministic example evidence archive."""

from __future__ import annotations

import argparse
import copy
import gzip
import hashlib
import os
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
from pathlib import Path

import tomllib

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
PYTHON = Path(sys.executable).resolve()


def run(arguments: list[str], *, env: dict[str, str]) -> None:
    print(">>> " + " ".join(arguments), flush=True)
    subprocess.run(arguments, cwd=ROOT, env=env, check=True)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def zip_timestamp(epoch: int) -> tuple[int, int, int, int, int, int]:
    moment = time.gmtime(max(epoch, 315532800))
    return (
        moment.tm_year,
        moment.tm_mon,
        moment.tm_mday,
        moment.tm_hour,
        moment.tm_min,
        moment.tm_sec,
    )


def add_file(
    archive: zipfile.ZipFile, source: Path, destination: str, timestamp: tuple[int, ...]
) -> None:
    info = zipfile.ZipInfo(destination, timestamp)  # type: ignore[arg-type]
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o100644 << 16
    archive.writestr(info, source.read_bytes())


def normalize_sdist(path: Path, epoch: int) -> None:
    """Rewrite an sdist with stable tar metadata and a stable gzip header."""
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w+b",
            prefix=f".{path.name}.",
            suffix=".tmp",
            dir=path.parent,
            delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
            with (
                tarfile.open(path, "r:gz") as source,
                gzip.GzipFile(
                    filename="",
                    mode="wb",
                    compresslevel=9,
                    fileobj=temporary,
                    mtime=epoch,
                ) as compressed,
                tarfile.open(
                    fileobj=compressed, mode="w|", format=tarfile.PAX_FORMAT
                ) as destination,
            ):
                for original in sorted(source.getmembers(), key=lambda item: item.name):
                    member = copy.copy(original)
                    member.mtime = epoch
                    member.uid = 0
                    member.gid = 0
                    member.uname = ""
                    member.gname = ""
                    member.pax_headers = {}
                    member.devmajor = 0
                    member.devminor = 0
                    if member.isdir():
                        member.mode = 0o755
                    elif member.isfile():
                        member.mode = 0o644
                    else:
                        member.mode = 0o777
                    payload = source.extractfile(original) if original.isfile() else None
                    destination.addfile(member, payload)
        temporary_path.replace(path)
    except BaseException:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
        raise
    print(f"Normalized sdist metadata: {path.name}", flush=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-build", action="store_true")
    args = parser.parse_args()
    config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    version: str = config["project"]["version"]
    epoch = int(os.environ.get("SOURCE_DATE_EPOCH", "1786233600"))
    environment = os.environ.copy()
    environment["SOURCE_DATE_EPOCH"] = str(epoch)
    DIST.mkdir(exist_ok=True)

    known_patterns = (
        "flickertrace-*.whl",
        "flickertrace-*.tar.gz",
        "flickertrace-v*-example.zip",
        "SHA256SUMS",
    )
    for pattern in known_patterns:
        for path in DIST.glob(pattern):
            path.unlink()

    if not args.skip_build:
        run([str(PYTHON), "-m", "build", "--outdir", str(DIST)], env=environment)

    for source_archive in sorted(DIST.glob("flickertrace-*.tar.gz")):
        normalize_sdist(source_archive, epoch)

    with tempfile.TemporaryDirectory(prefix="flickertrace-release-") as temporary_name:
        temporary = Path(temporary_name)
        sample = temporary / "alias-310hz-at-240fps.csv"
        report = temporary / "report"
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
                "--duration",
                "3",
                "--modulation",
                "35",
                "--noise",
                "1",
                "--seed",
                "20260808",
            ],
            env=environment,
        )
        run(
            [
                str(PYTHON),
                "-m",
                "flickertrace",
                "analyze",
                str(sample),
                "--output",
                str(report),
            ],
            env=environment,
        )
        archive_path = DIST / f"flickertrace-v{version}-example.zip"
        timestamp = zip_timestamp(epoch)
        with zipfile.ZipFile(archive_path, "w") as archive:
            add_file(
                archive,
                sample,
                f"flickertrace-v{version}-example/input/{sample.name}",
                timestamp,
            )
            truth = sample.with_suffix(sample.suffix + ".truth.json")
            add_file(
                archive,
                truth,
                f"flickertrace-v{version}-example/input/{truth.name}",
                timestamp,
            )
            for path in sorted(report.iterdir()):
                add_file(
                    archive,
                    path,
                    f"flickertrace-v{version}-example/evidence/{path.name}",
                    timestamp,
                )
            add_file(
                archive,
                ROOT / "examples/README.md",
                f"flickertrace-v{version}-example/README.md",
                timestamp,
            )

    artifacts = sorted(
        path for path in DIST.iterdir() if path.is_file() and path.name != "SHA256SUMS"
    )
    checksums = "\n".join(f"{sha256(path)}  {path.name}" for path in artifacts) + "\n"
    (DIST / "SHA256SUMS").write_text(checksums, encoding="utf-8", newline="\n")
    print("Release assets:")
    for path in [*artifacts, DIST / "SHA256SUMS"]:
        print(f"  {path.name} ({path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
