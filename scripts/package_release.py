"""Build GitHub Release assets plus a deterministic example evidence archive."""

from __future__ import annotations

import argparse
import base64
import copy
import gzip
import hashlib
import io
import os
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - exercised on Python 3.10 CI
    import tomli as tomllib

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
    add_bytes(archive, source.read_bytes(), destination, timestamp)


def add_bytes(
    archive: zipfile.ZipFile, payload: bytes, destination: str, timestamp: tuple[int, ...]
) -> None:
    info = zipfile.ZipInfo(destination, timestamp)  # type: ignore[arg-type]
    info.create_system = 3
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o100644 << 16
    archive.writestr(info, payload, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def normalize_text_payload(payload: bytes) -> bytes:
    """Normalize UTF-8 text without touching opaque binary data."""
    try:
        text = payload.decode("utf-8")
    except UnicodeDecodeError:
        return payload
    return text.replace("\r\n", "\n").replace("\r", "\n").encode()


def wheel_record_line(name: str, payload: bytes) -> str:
    digest = base64.urlsafe_b64encode(hashlib.sha256(payload).digest()).rstrip(b"=")
    return f"{name},sha256={digest.decode()},{len(payload)}"


def normalize_wheel(path: Path, epoch: int) -> None:
    """Rewrite a pure-Python wheel with stable content, modes, order, and RECORD."""
    with zipfile.ZipFile(path) as source:
        entries = source.infolist()
        payloads = {
            entry.filename: normalize_text_payload(source.read(entry))
            for entry in entries
            if not entry.is_dir()
        }
    if len(payloads) != sum(not entry.is_dir() for entry in entries):
        raise RuntimeError(f"wheel contains duplicate entries: {path.name}")
    record_names = [name for name in payloads if name.endswith(".dist-info/RECORD")]
    if len(record_names) != 1:
        raise RuntimeError(f"wheel must contain exactly one RECORD: {path.name}")
    record_name = record_names[0]
    payloads.pop(record_name)
    record_lines = [wheel_record_line(name, payloads[name]) for name in sorted(payloads)]
    record_lines.append(f"{record_name},,")
    payloads[record_name] = ("\n".join(record_lines) + "\n").encode()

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
            timestamp = zip_timestamp(epoch)
            with zipfile.ZipFile(temporary, "w") as destination:
                for name in sorted(payloads):
                    add_bytes(destination, payloads[name], name, timestamp)
        temporary_path.replace(path)
    except BaseException:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
        raise
    print(f"Normalized wheel metadata: {path.name}", flush=True)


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
                    payload: io.BytesIO | None = None
                    if original.isfile():
                        extracted = source.extractfile(original)
                        if extracted is None:
                            raise RuntimeError(f"cannot read sdist member: {original.name}")
                        normalized = normalize_text_payload(extracted.read())
                        member.size = len(normalized)
                        payload = io.BytesIO(normalized)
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

    wheels = sorted(DIST.glob("flickertrace-*.whl"))
    source_archives = sorted(DIST.glob("flickertrace-*.tar.gz"))
    if len(wheels) != 1 or len(source_archives) != 1:
        raise RuntimeError("expected exactly one wheel and one sdist")
    for wheel in wheels:
        normalize_wheel(wheel, epoch)
    for source_archive in source_archives:
        normalize_sdist(source_archive, epoch)
    run(
        [
            str(PYTHON),
            "-m",
            "twine",
            "check",
            *[str(path) for path in [*wheels, *source_archives]],
        ],
        env=environment,
    )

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
            for path in sorted(report.iterdir(), key=lambda item: item.name):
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
