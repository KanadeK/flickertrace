"""Verify a downloaded GitHub Release directory against SHA256SUMS."""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    root = args.directory.resolve()
    manifest = root / "SHA256SUMS"
    if not manifest.is_file():
        print("SHA256SUMS is missing", file=sys.stderr)
        return 1
    failures = []
    verified = []
    for line in manifest.read_text(encoding="utf-8").splitlines():
        expected, name = line.split("  ", 1)
        if Path(name).name != name:
            failures.append(f"unsafe filename: {name}")
            continue
        path = root / name
        if not path.is_file():
            failures.append(f"missing: {name}")
        elif digest(path) != expected:
            failures.append(f"hash mismatch: {name}")
        else:
            verified.append(name)
    if failures:
        print("\n".join(failures), file=sys.stderr)
        return 1
    print(f"Verified {len(verified)} release assets")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
