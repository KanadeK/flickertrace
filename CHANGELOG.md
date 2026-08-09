# Changelog

All notable changes follow [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions
follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.1] - 2026-08-09

### Fixed

- Canonicalize wheel entry order, modes, timestamps, UTF-8 newlines, and `RECORD` hashes.
- Canonicalize sdist text payloads in addition to tar and gzip metadata.
- Emit simulator truth sidecars and comparison output with explicit LF newlines on every platform.
- Order example-bundle entries by their exact names so Windows and Linux emit identical ZIP bytes.
- Materialize FFT outputs as explicit float64 arrays for strict typing across NumPy releases.
- Add direct idempotence tests for Windows/Linux wheel and sdist normalization.
- Keep the release and verification scripts runnable on Python 3.10 via a conditional TOML parser.
- Upgrade official GitHub Actions to their current Node.js runtime generations.

## [0.1.0] - 2026-08-08

### Added

- Phone-video and luminance-CSV capture adapters with manual or automatic ROI.
- Alias-aware spectral analysis, capture confidence, and honest camera-only metrics.
- Offline HTML/JSON/CSV evidence bundles with SHA-256 verification.
- Report comparison gates and seeded synthetic-data generator.
- Cross-platform tests, strict quality gate, deterministic release packaging, and bilingual docs.

[0.1.1]: https://github.com/KanadeK/flickertrace/releases/tag/v0.1.1
[0.1.0]: https://github.com/KanadeK/flickertrace/releases/tag/v0.1.0
