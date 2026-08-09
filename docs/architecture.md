# Architecture

```text
video / CSV
    │
    ▼
capture.py ──► LightTrace ──► signal.py ──► metrics + spectrum
                                           │
                                           ▼
analysis.py ── stable report schema ──► report.py ── evidence bundle
                                           │
                                           └── comparison.py

cli.py only parses arguments, maps exit codes, and calls these boundaries.
```

## Boundaries

- `capture.py`: untrusted input decoding, ROI selection, timestamps, and capture diagnostics. It
  cannot interpret standards or write reports.
- `models.py`: the small `LightTrace`, `Spectrum`, and `AnalysisBundle` contracts.
- `signal.py`: pure numeric analysis. It does not know video codecs, files, or HTML.
- `analysis.py`: routing plus schema assembly. Absolute input paths are intentionally discarded.
- `report.py`: atomic writes, script-free HTML, raw evidence CSVs, and SHA-256 verification. It does
  not recompute metrics.
- `comparison.py`: transparent report-to-report gates.
- `simulation.py`: seeded synthetic traces plus truth sidecars.
- `cli.py`: user interface and stable exit codes.

This separation keeps the most error-prone claims—the difference between sampled and source
frequency—inside one tested numeric core.
