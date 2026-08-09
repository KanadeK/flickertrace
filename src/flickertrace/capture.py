"""CSV and video capture adapters."""

from __future__ import annotations

import csv
import hashlib
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from flickertrace.errors import InputError
from flickertrace.models import LightTrace

LUMA_COLUMNS = ("luma", "luminance", "brightness", "intensity", "value")
TIME_COLUMNS = ("time_s", "timestamp_s", "seconds", "time", "timestamp")
FRAME_COLUMNS = ("frame", "frame_index", "index", "sample")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _column(fieldnames: Sequence[str], candidates: tuple[str, ...]) -> str | None:
    normalized = {name.strip().lower(): name for name in fieldnames}
    for candidate in candidates:
        if candidate in normalized:
            return normalized[candidate]
    return None


def read_csv_trace(path: Path, *, fps_override: float | None = None) -> LightTrace:
    """Read time/luma or frame/luma CSV data with strict numeric validation."""

    if fps_override is not None and fps_override <= 0:
        raise InputError("--fps must be positive")
    try:
        sample = path.read_text(encoding="utf-8-sig")[:4096]
    except OSError as error:
        raise InputError(f"cannot read input: {error}") from error
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel_tab if path.suffix.lower() == ".tsv" else csv.excel

    timestamps: list[float] = []
    values: list[float] = []
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle, dialect=dialect)
            if not reader.fieldnames:
                raise InputError("CSV input has no header row")
            luma_column = _column(reader.fieldnames, LUMA_COLUMNS)
            time_column = _column(reader.fieldnames, TIME_COLUMNS)
            frame_column = _column(reader.fieldnames, FRAME_COLUMNS)
            if luma_column is None:
                raise InputError("CSV needs a luminance column: " + ", ".join(LUMA_COLUMNS))
            if time_column is None and frame_column is None and fps_override is None:
                raise InputError("CSV needs time_s, frame, or an explicit --fps value")
            for row_number, row in enumerate(reader, start=2):
                try:
                    values.append(float(row[luma_column]))
                    if time_column is not None:
                        timestamps.append(float(row[time_column]))
                    elif frame_column is not None:
                        if fps_override is None:
                            raise InputError("frame-based CSV input requires --fps")
                        timestamps.append(float(row[frame_column]) / fps_override)
                    else:
                        assert fps_override is not None
                        timestamps.append((row_number - 2) / fps_override)
                except (TypeError, ValueError) as error:
                    raise InputError(f"non-numeric CSV value on row {row_number}") from error
    except OSError as error:
        raise InputError(f"cannot read input: {error}") from error

    if len(values) < 24:
        raise InputError("CSV contains fewer than 24 data rows")
    time_array = np.asarray(timestamps, dtype=np.float64)
    value_array = np.asarray(values, dtype=np.float64)
    if np.any(np.diff(time_array) <= 0):
        raise InputError("CSV timestamps or frame indices must be strictly increasing")
    inferred_rate = 1 / float(np.median(np.diff(time_array)))
    return LightTrace(
        timestamps_s=time_array,
        values=value_array,
        sample_rate_hz=inferred_rate,
        source_kind="csv",
        source_path=path,
        capture={
            "adapter": "csv",
            "rows": len(values),
            "fps_override": fps_override,
        },
    )


def parse_roi(text: str, width: int, height: int) -> tuple[int, int, int, int]:
    """Parse x,y,width,height pixel coordinates."""

    try:
        x, y, roi_width, roi_height = (int(part.strip()) for part in text.split(","))
    except (ValueError, TypeError) as error:
        raise InputError("ROI must be four integers: x,y,width,height") from error
    if x < 0 or y < 0 or roi_width <= 0 or roi_height <= 0:
        raise InputError("ROI coordinates must be non-negative with positive width and height")
    if x + roi_width > width or y + roi_height > height:
        raise InputError(f"ROI exceeds the {width}x{height} video frame")
    return x, y, roi_width, roi_height


def _grid_rois(
    width: int, height: int, columns: int = 4, rows: int = 4
) -> list[tuple[int, int, int, int]]:
    rois: list[tuple[int, int, int, int]] = [(0, 0, width, height)]
    for row in range(rows):
        y0 = round(row * height / rows)
        y1 = round((row + 1) * height / rows)
        for column in range(columns):
            x0 = round(column * width / columns)
            x1 = round((column + 1) * width / columns)
            rois.append((x0, y0, x1 - x0, y1 - y0))
    return rois


def _choose_auto_roi(traces: np.ndarray, rois: list[tuple[int, int, int, int]]) -> int:
    low = np.percentile(traces, 5, axis=0)
    high = np.percentile(traces, 95, axis=0)
    means = np.mean(traces, axis=0)
    modulation = (high - low) / np.maximum(high + low, 1e-9)
    brightness_weight = np.clip(means / 64.0, 0.05, 1.0)
    saturation_penalty = np.where(means > 248, 0.05, 1.0)
    scores = modulation * brightness_weight * saturation_penalty
    scores[means < 2] = -1
    best = int(np.argmax(scores))
    if best != 0 and scores[best] < max(scores[0] * 1.15, 0.004):
        return 0
    return best


def read_video_trace(
    path: Path,
    *,
    fps_override: float | None = None,
    roi: str = "auto",
    max_frames: int | None = None,
    frame_step: int = 1,
) -> LightTrace:
    """Decode video frames and extract a spatially averaged luminance trace."""

    if fps_override is not None and fps_override <= 0:
        raise InputError("--fps must be positive")
    if max_frames is not None and max_frames < 24:
        raise InputError("--max-frames must be at least 24")
    if frame_step < 1:
        raise InputError("--frame-step must be at least 1")

    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        raise InputError("OpenCV could not open the video; see docs/troubleshooting.md")
    try:
        reported_fps = float(capture.get(cv2.CAP_PROP_FPS))
        fps = fps_override or reported_fps
        if not np.isfinite(fps) or fps <= 0:
            raise InputError("video has no usable FPS metadata; pass --fps explicitly")
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
        reported_frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        if width <= 0 or height <= 0:
            raise InputError("video reports an invalid frame size")

        auto = roi.strip().lower() == "auto"
        rois = _grid_rois(width, height) if auto else [parse_roi(roi, width, height)]
        roi_traces: list[list[float]] = [[] for _ in rois]
        timestamps: list[float] = []
        clipped_pixels = 0
        total_pixels = 0
        motion_values: list[float] = []
        previous_thumbnail: np.ndarray[Any, np.dtype[np.float32]] | None = None
        decoded_frames = 0
        sampled_frames = 0

        while True:
            success, frame = capture.read()
            if not success:
                break
            decoded_frames += 1
            if (decoded_frames - 1) % frame_step != 0:
                continue
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            for index, (x, y, roi_width, roi_height) in enumerate(rois):
                region = gray[y : y + roi_height, x : x + roi_width]
                roi_traces[index].append(float(np.mean(region)))
            clipped_pixels += int(np.count_nonzero((gray <= 1) | (gray >= 254)))
            total_pixels += int(gray.size)

            thumbnail = cv2.resize(gray, (32, 18), interpolation=cv2.INTER_AREA).astype(np.float32)
            thumbnail -= float(np.mean(thumbnail))
            if previous_thumbnail is not None:
                motion_values.append(float(np.mean(np.abs(thumbnail - previous_thumbnail)) / 255.0))
            previous_thumbnail = thumbnail

            timestamp_ms = float(capture.get(cv2.CAP_PROP_POS_MSEC))
            fallback_time = sampled_frames * frame_step / fps
            timestamps.append(timestamp_ms / 1000 if timestamp_ms > 0 else fallback_time)
            sampled_frames += 1
            if max_frames is not None and sampled_frames >= max_frames:
                break
    finally:
        capture.release()

    if sampled_frames < 24:
        raise InputError("video yielded fewer than 24 sampled frames")
    time_array = np.asarray(timestamps, dtype=np.float64)
    if np.any(np.diff(time_array) <= 0):
        time_array = np.arange(sampled_frames, dtype=np.float64) * frame_step / fps

    trace_matrix = np.asarray(roi_traces, dtype=np.float64).T
    chosen_index = _choose_auto_roi(trace_matrix, rois) if auto else 0
    chosen_roi = rois[chosen_index]
    warnings: list[str] = []
    motion_score = float(np.median(motion_values)) if motion_values else 0.0
    clipping_ratio = clipped_pixels / max(total_pixels, 1)
    duration_s = float(time_array[-1] - time_array[0])
    if motion_score > 0.035:
        warnings.append(
            "Frame content changed substantially; use a tripod and lock focus/exposure to reduce "
            "false peaks."
        )
    if clipping_ratio > 0.08:
        warnings.append("Many pixels are clipped; lower exposure or choose a different ROI.")
    if duration_s < 2:
        warnings.append("Capture is shorter than the recommended two seconds.")
    if fps_override is not None and reported_fps > 0 and abs(fps_override - reported_fps) > 0.5:
        warnings.append("Explicit FPS overrides the container metadata.")

    return LightTrace(
        timestamps_s=time_array,
        values=trace_matrix[:, chosen_index],
        sample_rate_hz=fps / frame_step,
        source_kind="video",
        source_path=path,
        capture={
            "adapter": "opencv-video",
            "frame_width": width,
            "frame_height": height,
            "reported_fps": round(reported_fps, 6),
            "fps_override": fps_override,
            "effective_fps": round(fps / frame_step, 6),
            "reported_frame_count": reported_frames,
            "decoded_frame_count": decoded_frames,
            "sampled_frame_count": sampled_frames,
            "frame_step": frame_step,
            "roi_mode": "auto-grid" if auto else "manual",
            "roi_pixels": {
                "x": chosen_roi[0],
                "y": chosen_roi[1],
                "width": chosen_roi[2],
                "height": chosen_roi[3],
            },
            "auto_roi_candidate_count": len(rois) if auto else 1,
            "motion_score": round(motion_score, 6),
            "clipped_pixel_ratio": round(clipping_ratio, 6),
        },
        warnings=warnings,
    )
