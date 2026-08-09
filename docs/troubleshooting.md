# Troubleshooting and repair flow

Use the smallest failing command first. After it passes, rerun `python scripts/verify.py` from the
beginning so a local workaround does not hide a release failure.

## Installation fails

1. Confirm `python --version` is 3.10–3.13.
2. Recreate only this repository's virtual environment; do not alter system Python.
3. Upgrade packaging tools inside the environment:

   ```bash
   python -m pip install --upgrade pip setuptools wheel
   python -m pip install -e ".[dev]"
   ```

4. If OpenCV installation fails, check that the Python architecture and wheel architecture match.
   On a platform without a prebuilt wheel, use a supported Python release or build OpenCV according
   to its official instructions.
5. Run `python -m flickertrace doctor --json` and attach the output to an issue.

## Video cannot be opened

1. Confirm the path and file permissions.
2. Try a short H.264 MP4 or MJPEG AVI exported by a trusted encoder.
3. Run `flickertrace doctor` to record the OpenCV version and available backends.
4. Convert a copy to a broadly supported format; keep the original and record the conversion
   command because transcoding can change frame timing and luma.
5. If CSV analysis works but video does not, open an issue with `doctor` output, container/codec,
   OS, and a non-sensitive minimal clip.

## Wrong or implausible frequency

1. Check the report's `effective_sample_rate_hz` and `nyquist_hz`.
2. Verify whether the video metadata is playback FPS or sensor FPS; use `--fps` only with known
   capture-rate evidence.
3. Record at a higher FPS and longer duration.
4. Lock exposure and disable interpolation/HDR processing.
5. Use a stable manual ROI and tripod.
6. Compare repeated captures. If the observed peak moves, treat the result as inconclusive.
7. Use a photodiode measurement when an exact source frequency matters.

## Low confidence

Read `confidence.reasons` and `warnings` in `report.json`:

- low SNR → reduce ambient changes, choose a brighter non-clipped ROI, record longer;
- too few cycles → record longer;
- timestamp jitter → use a camera mode/container with fixed real FPS;
- clipping → lower exposure or move to a diffuse surface;
- segment drift → lock the camera and let automatic exposure settle;
- near Nyquist → increase sample rate.

Do not use `--fail-on-low-confidence` as a substitute for repairing a capture; it only turns the
existing evidence quality into an explicit CI gate.

## Manifest verification fails

`flickertrace verify report-dir` must fail after any generated file changes.

1. If the directory came from someone else, obtain it again through a trusted channel.
2. If you intentionally regenerated a report, distribute the new complete directory—not a mix of
   old and new files.
3. Never hand-edit `SHA256SUMS` to silence the failure.

## Test or packaging gate fails

Run the printed failing command directly. Common sequence:

```bash
ruff check .
ruff format --check .
mypy src
pytest --cov=flickertrace --cov-branch --cov-report=term-missing
python -m build
python -m twine check dist/*
```

Apply the smallest code or documentation fix, rerun that command, then rerun
`python scripts/verify.py`. Do not publish a tag from a partially green gate.
