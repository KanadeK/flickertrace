# Contributing

Thanks for improving FlickerTrace. The central product rule is simple: never present a
camera-sampled peak as a certain source frequency.

## Setup

```bash
python -m venv .venv
python -m pip install -e ".[dev]"
python scripts/verify.py
```

Use a focused branch, add tests for behavior changes, update the method/limitations when a metric
changes, and keep reports offline and privacy-bounded. Synthetic fixtures must include the exact
generator parameters or a documented provenance path.

## Pull requests

- Explain the user problem and the evidence behind the change.
- Include acceptance commands and expected output.
- Preserve stable exit codes and schema fields unless the change is explicitly versioned.
- Run the complete verification script.
- Do not add health, safety, or standards-compliance claims without a valid measurement model and
  primary-source support.

By participating, you agree to the [Code of Conduct](CODE_OF_CONDUCT.md).
