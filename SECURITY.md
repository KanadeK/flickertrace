# Security policy

## Supported versions

The latest tagged release receives security fixes.

## Report privately

Do not open a public issue for an exploitable decoder, path, HTML-injection, or integrity-bypass
problem. Use [GitHub private vulnerability reporting](https://github.com/KanadeK/flickertrace/security/advisories/new).
Include the affected version, platform, minimal reproduction, impact, and any suggested mitigation.

You should receive an acknowledgement within 7 days. We will coordinate validation, a fix, release,
and credit before public disclosure.

## Scope notes

FlickerTrace uses OpenCV to decode untrusted media. Vulnerabilities in OpenCV or codec backends may
need coordinated upstream reporting. The project makes no medical or safety certification; a wrong
interpretation without a software defect is a documentation issue, not a security vulnerability.
