<p align="center">
  <img src="docs/assets/hero.svg" alt="FlickerTrace turns a phone slow-motion clip into an alias-aware evidence report" width="960">
</p>

# FlickerTrace

[![CI](https://github.com/KanadeK/flickertrace/actions/workflows/ci.yml/badge.svg)](https://github.com/KanadeK/flickertrace/actions/workflows/ci.yml)
[![CodeQL](https://github.com/KanadeK/flickertrace/actions/workflows/codeql.yml/badge.svg)](https://github.com/KanadeK/flickertrace/actions/workflows/codeql.yml)
[![Release](https://img.shields.io/github/v/release/KanadeK/flickertrace)](https://github.com/KanadeK/flickertrace/releases/latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-b5f36b.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10--3.13-75d8ff.svg)](pyproject.toml)

**Turn phone slow-motion video into an alias-aware light-flicker evidence bundle.**

FlickerTrace is an offline CLI for screening lamps, displays, studio lights, and illuminated
equipment with a video you can already record. It extracts a luminance trace, estimates the
dominant *observed* frequency, measures camera-luma modulation, scores capture confidence, and
lists the higher source frequencies that could alias to the same sampled peak.

It never turns a 240 FPS clip into a fake laboratory measurement. Every report carries the input
hash, capture assumptions, warnings, numeric evidence, and an integrity manifest.

[简体中文说明](docs/README.zh-CN.md) · [Capture guide](docs/capture-guide.md) ·
[Method and limits](docs/methodology.md) · [Troubleshooting](docs/troubleshooting.md)

## The missing workflow

People routinely point a phone's slow-motion camera at LEDs and screens, but a moving stripe is
not a frequency measurement. A 310 Hz source sampled at 240 FPS can appear at 70 Hz. Exposure,
rolling shutter, auto-brightness, clipping, and motion add more ambiguity.

The closest open-source projects found during the 2026-08-08 landscape review use a custom
phototransistor board, an event camera plus ROS, MATLAB simulation, synthetic signals, or video
de-strobing. We did not find a maintained project that combines ordinary phone video, automatic
ROI selection, alias-family reporting, capture confidence, portable evidence files, and regression
gates. The reproducible query log and comparison table live in [docs/research.md](docs/research.md).

No search can prove that no similar repository exists. FlickerTrace's novelty claim is limited to
that checked feature combination and search date.

## What is real today

- Video ingestion through OpenCV, with explicit FPS override, frame stepping, manual ROI, or a
  scored 4×4 automatic ROI grid.
- CSV/TSV ingestion for photodiode, lux-sensor, or already extracted `time_s,luma` traces.
- Linear detrending, Hann-window FFT, log-parabolic peak interpolation, top spectral peaks, robust
  p05/p95 modulation, RMS modulation, and a camera-only flicker-index proxy.
- Alias candidates generated from `n × sample_rate ± observed_peak`, up to a user-set ceiling.
- Evidence confidence based on peak SNR, duration, captured cycles, timestamp jitter, clipping,
  segment stability, and proximity to Nyquist.
- Script-free offline HTML, machine-readable JSON, raw trace CSV, spectrum CSV, and `SHA256SUMS`.
- Baseline/candidate comparison with CI-friendly exit codes and transparent thresholds.
- Seeded simulator that produces both a CSV and a ground-truth sidecar.
- Windows, macOS, and Linux CI; wheel/sdist packaging; deterministic example bundle; CodeQL.

## Quick start

Install the release wheel with `pipx`:

```bash
pipx install https://github.com/KanadeK/flickertrace/releases/download/v0.1.0/flickertrace-0.1.0-py3-none-any.whl
flickertrace doctor
```

Or work from a clone:

```bash
git clone https://github.com/KanadeK/flickertrace.git
cd flickertrace
python -m venv .venv
# Windows: .venv\Scripts\python -m pip install -e ".[dev]"
# macOS/Linux: .venv/bin/python -m pip install -e ".[dev]"
```

Generate a known alias case and analyze it:

```bash
flickertrace simulate example.csv --source-hz 310 --sample-rate 240 --duration 3
flickertrace analyze example.csv --output evidence
flickertrace verify evidence
```

Expected headline:

```text
High-confidence sampled peak at 70.00 Hz ...
Reminder: observed camera frequency can be an alias of a higher source frequency.
```

Analyze a phone clip:

```bash
flickertrace analyze lamp-240fps.mp4 --fps 240 --roi auto --output lamp-report
```

Use the container FPS when it is trustworthy; pass `--fps` when slow-motion playback metadata
stores 30/60 FPS instead of the sensor capture rate. Read the [capture guide](docs/capture-guide.md)
before interpreting a real clip.

## Evidence bundle

```text
lamp-report/
├── report.html       # human-readable, offline, no JavaScript
├── report.json       # stable schema v1.0
├── trace.csv         # time_s,luma used by the analyzer
├── spectrum.csv      # frequency_hz,amplitude_ratio
└── SHA256SUMS        # integrity coverage for all four files
```

FlickerTrace stores only the input **filename**, size, and SHA-256 in a report—not its absolute
path and not decoded frames. It does not upload anything.

## Compare two captures

Use the same phone, frame rate, exposure, geometry, brightness setting, and duration for both
captures:

```bash
flickertrace compare old-report new-report \
  --max-modulation-increase 5 \
  --max-frequency-shift 2 \
  --minimum-confidence 55
```

Exit `0` means every declared gate passed. Exit `4` means a gate failed; the JSON output says which
one and includes actual/limit values. A passing comparison is still not a safety certification.

## Honest interpretation

FlickerTrace reports an **observed camera peak**, not an unqualified source PWM frequency. The
alias table is a family of ideal uniformly sampled candidates, not a promise that every camera
artifact is modeled. Camera pipelines can average, sharpen, tone-map, drop, duplicate, or
timestamp frames incorrectly.

The tool deliberately does **not** calculate PstLM, SVM, or declare IEEE 1789 compliance from phone
video. Those require an appropriate calibrated measurement chain and exact waveform treatment.
See [docs/methodology.md](docs/methodology.md).

## Acceptance

From a clean clone with Python 3.10–3.13:

```bash
python -m pip install -e ".[dev]"
python scripts/verify.py
python scripts/package_release.py
python -m flickertrace analyze examples/alias-310hz-at-240fps.csv --output examples/generated --force
python -m flickertrace verify examples/generated
```

The full gate runs lint, formatting, strict typing, tests with branch coverage, build metadata
checks, a wheel smoke test, internal documentation links, secret scanning, and a deterministic
two-run report comparison. Expected exit code: `0`.

If a command fails, do not skip it. Follow the symptom-based repair flow in
[docs/troubleshooting.md](docs/troubleshooting.md), rerun the smallest failing command, then rerun
`python scripts/verify.py` from the beginning.

## Exit codes

| Code | Meaning |
| ---: | --- |
| `0` | Command completed; all requested gates passed |
| `2` | CLI syntax/argument error |
| `3` | Input or analysis error |
| `4` | Comparison regression or requested low-confidence failure |
| `5` | Report, manifest, or output-integrity error |

## Project map

See [docs/architecture.md](docs/architecture.md). The short version is deliberately boring:
capture adapters produce one `LightTrace`; the signal core never decodes video; the report layer
never changes metrics; the CLI only orchestrates these boundaries.

## Security and contributing

Read [SECURITY.md](SECURITY.md) before reporting a vulnerability and
[CONTRIBUTING.md](CONTRIBUTING.md) before sending a change. Reports are local files, but videos and
CSV inputs are untrusted: keep OpenCV current and run suspicious files in an isolated environment.

## License

[MIT](LICENSE) © 2026 KanadeK.
