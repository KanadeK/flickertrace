from __future__ import annotations

import hashlib
import importlib.util
import io
import tarfile
import zipfile
from pathlib import Path
from types import ModuleType

EPOCH = 1786233600


def load_packaging_script() -> ModuleType:
    path = Path(__file__).resolve().parents[1] / "scripts" / "package_release.py"
    spec = importlib.util.spec_from_file_location("flickertrace_package_release", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_wheel_normalization_is_cross_platform_and_idempotent(tmp_path: Path) -> None:
    packaging = load_packaging_script()
    wheel = tmp_path / "flickertrace-0.1.1-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        for name, payload in (
            ("flickertrace/demo.py", b"print('ok')\r\n"),
            ("flickertrace-0.1.1.dist-info/METADATA", b"Name: flickertrace\r\n\r\n"),
            ("flickertrace-0.1.1.dist-info/RECORD", b"stale\r\n"),
        ):
            info = zipfile.ZipInfo(name, (2025, 1, 2, 3, 4, 6))
            info.create_system = 0
            info.external_attr = 0o100666 << 16
            archive.writestr(info, payload)

    packaging.normalize_wheel(wheel, EPOCH)
    first_digest = digest(wheel)
    packaging.normalize_wheel(wheel, EPOCH)
    assert digest(wheel) == first_digest

    with zipfile.ZipFile(wheel) as archive:
        assert archive.namelist() == sorted(archive.namelist())
        assert archive.read("flickertrace/demo.py") == b"print('ok')\n"
        assert archive.read("flickertrace-0.1.1.dist-info/METADATA") == (b"Name: flickertrace\n\n")
        for info in archive.infolist():
            assert info.create_system == 3
            assert info.external_attr >> 16 == 0o100644
            assert info.date_time == (2026, 8, 9, 0, 0, 0)
        record_name = "flickertrace-0.1.1.dist-info/RECORD"
        payloads = {name: archive.read(name) for name in archive.namelist() if name != record_name}
        expected = [packaging.wheel_record_line(name, payloads[name]) for name in sorted(payloads)]
        expected.append(f"{record_name},,")
        assert archive.read(record_name).decode().splitlines() == expected


def test_sdist_normalization_is_cross_platform_and_idempotent(tmp_path: Path) -> None:
    packaging = load_packaging_script()
    sdist = tmp_path / "flickertrace-0.1.1.tar.gz"
    with tarfile.open(sdist, "w:gz") as archive:
        directory = tarfile.TarInfo("flickertrace-0.1.1")
        directory.type = tarfile.DIRTYPE
        directory.mode = 0o777
        directory.mtime = 12
        archive.addfile(directory)
        payload = b"Name: flickertrace\r\nVersion: 0.1.1\r\n"
        metadata = tarfile.TarInfo("flickertrace-0.1.1/PKG-INFO")
        metadata.size = len(payload)
        metadata.mode = 0o666
        metadata.mtime = 34
        metadata.uid = 1000
        metadata.gid = 1000
        archive.addfile(metadata, io.BytesIO(payload))

    packaging.normalize_sdist(sdist, EPOCH)
    first_digest = digest(sdist)
    packaging.normalize_sdist(sdist, EPOCH)
    assert digest(sdist) == first_digest
    assert int.from_bytes(sdist.read_bytes()[4:8], "little") == EPOCH

    with tarfile.open(sdist, "r:gz") as archive:
        members = archive.getmembers()
        assert [member.name for member in members] == sorted(member.name for member in members)
        assert all(member.mtime == EPOCH for member in members)
        assert all(member.uid == 0 and member.gid == 0 for member in members)
        assert members[0].mode == 0o755
        assert members[1].mode == 0o644
        extracted = archive.extractfile("flickertrace-0.1.1/PKG-INFO")
        assert extracted is not None
        assert extracted.read() == b"Name: flickertrace\nVersion: 0.1.1\n"
