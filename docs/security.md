# Security model

FlickerTrace is local-first and does not contain network clients. Its main trust boundary is input
decoding.

- Treat videos and CSV files as untrusted.
- OpenCV and its codec backends parse complex binary formats; keep dependencies patched and use an
  isolated account or container for suspicious files.
- Reports omit absolute input paths and decoded frames by default.
- HTML reports contain no JavaScript and escape input-controlled display text.
- Manifest filenames are an allowlist; verification will not follow arbitrary paths.
- Output `--force` overwrites only known generated filenames and preserves unrelated files.

See [../SECURITY.md](../SECURITY.md) for private reporting.
