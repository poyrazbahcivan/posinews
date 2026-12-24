# Security

## Reporting a vulnerability
Please use GitHub's private vulnerability reporting (Security tab, "Report a vulnerability").
Do not open a public issue for security problems.

## Design
- The API binds to 127.0.0.1 and is exposed only through a reverse tunnel; trusted hosts are enforced.
- Strict Content Security Policy: `default-src 'self'`, no inline script, no third-party origins.
- The server never fetches user-supplied URLs. Feed content is parsed as data and HTML-escaped on output.
- No accounts, cookies or analytics. Reader state lives in the browser's localStorage.
- Model weights are pinned by SHA-256 in `models/MANIFEST.json` and verified before the C engine is built.
- Training-time labelling calls ran with every model tool disabled, so feed text could not trigger actions.
