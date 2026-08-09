# Acceptance contract

## Supported environment

- CPython 3.10–3.13
- Windows, macOS, or Linux
- No network access during analysis

## Commands

```bash
python -m pip install -e ".[dev]"
python scripts/verify.py
python scripts/package_release.py
python -m flickertrace analyze examples/alias-310hz-at-240fps.csv --output examples/generated --force
python -m flickertrace verify examples/generated
```

All commands must exit `0`.

## Observable assertions

- The committed 310 Hz / 240 FPS example produces an observed peak within 0.2 Hz of 70 Hz.
- `310` appears in `metrics.alias_candidates_hz`.
- The evidence directory contains exactly the five documented generated files (unrelated existing
  files are never deleted by `--force`).
- Modifying `trace.csv` causes verification to fail with exit code `5`.
- Comparing the sample report with itself exits `0`.
- A candidate report whose modulation rises by more than the declared threshold exits `4` and
  identifies the failing gate.
- A built wheel installs into a clean smoke environment and reports version `0.1.1`.
- Lint, format, strict typing, branch coverage ≥90%, package metadata, internal links, and secret
  scan pass.

## Release closure

A local green gate is not a release. Closure additionally requires:

- public GitHub repository at the exact tested commit;
- green required GitHub Actions on that commit;
- annotated `v0.1.1` tag;
- public GitHub Release with wheel, sdist, deterministic example bundle, and `SHA256SUMS`;
- downloaded assets matching published checksums and the local release baseline byte-for-byte;
- author/committer, shortlog, contributor API, and `Co-authored-by` audit;
- release notification sent only after those checks pass.
