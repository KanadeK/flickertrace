from __future__ import annotations

import csv
from pathlib import Path

import cv2
import numpy as np
import pytest

from flickertrace.capture import parse_roi, read_csv_trace, read_video_trace
from flickertrace.errors import InputError


def _write_csv(path: Path, header: list[str], rows: list[list[object]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def test_read_time_csv_and_semicolon_detection(tmp_path: Path) -> None:
    path = tmp_path / "trace.csv"
    path.write_text(
        "time_s;luminance\n" + "\n".join(f"{index / 100};{100 + index}" for index in range(30)),
        encoding="utf-8",
    )
    trace = read_csv_trace(path)
    assert trace.source_kind == "csv"
    assert trace.sample_rate_hz == pytest.approx(100)
    assert trace.values[-1] == 129


def test_read_frame_csv_requires_and_uses_fps(tmp_path: Path) -> None:
    path = tmp_path / "frames.csv"
    _write_csv(path, ["frame", "brightness"], [[index, 120] for index in range(30)])
    with pytest.raises(InputError, match="requires --fps"):
        read_csv_trace(path)
    trace = read_csv_trace(path, fps_override=240)
    assert trace.timestamps_s[-1] == pytest.approx(29 / 240)


@pytest.mark.parametrize(
    ("header", "rows", "message"),
    [
        (["time_s", "other"], [[index, 3] for index in range(30)], "luminance column"),
        (["luma"], [[3] for _ in range(30)], "time_s"),
        (["time_s", "luma"], [[index, "bad"] for index in range(30)], "non-numeric"),
        (["time_s", "luma"], [[index, 3] for index in range(10)], "fewer than 24"),
    ],
)
def test_invalid_csv_inputs(
    tmp_path: Path, header: list[str], rows: list[list[object]], message: str
) -> None:
    path = tmp_path / "bad.csv"
    _write_csv(path, header, rows)
    with pytest.raises(InputError, match=message):
        read_csv_trace(path)


def test_parse_roi() -> None:
    assert parse_roi("10,20,30,40", 100, 100) == (10, 20, 30, 40)
    with pytest.raises(InputError, match="four integers"):
        parse_roi("10,20", 100, 100)
    with pytest.raises(InputError, match="exceeds"):
        parse_roi("90,90,20,20", 100, 100)


def test_real_video_extraction(tmp_path: Path) -> None:
    path = tmp_path / "pulse.avi"
    fps = 60.0
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, (64, 48), True)
    if not writer.isOpened():
        pytest.skip("OpenCV build has no MJPG writer")
    for index in range(180):
        level = int(120 + 45 * np.sin(2 * np.pi * 10 * index / fps))
        frame = np.full((48, 64, 3), level, dtype=np.uint8)
        writer.write(frame)
    writer.release()

    trace = read_video_trace(path, roi="auto")
    assert len(trace.values) == 180
    assert trace.sample_rate_hz == pytest.approx(60)
    assert trace.capture["roi_mode"] == "auto-grid"
    assert trace.capture["sampled_frame_count"] == 180

    manual = read_video_trace(path, roi="0,0,32,24", max_frames=60, frame_step=2)
    assert len(manual.values) == 60
    assert manual.sample_rate_hz == pytest.approx(30)
    assert manual.capture["roi_mode"] == "manual"

    overridden = read_video_trace(path, fps_override=120, max_frames=30)
    assert overridden.sample_rate_hz == 120
    assert any("overrides" in warning for warning in overridden.warnings)


def test_video_argument_validation(tmp_path: Path) -> None:
    missing = tmp_path / "missing.mp4"
    with pytest.raises(InputError, match="could not open"):
        read_video_trace(missing)
    with pytest.raises(InputError, match="at least 24"):
        read_video_trace(missing, max_frames=2)
    with pytest.raises(InputError, match="frame-step"):
        read_video_trace(missing, frame_step=0)
