# Contributing to SOC News Hub

Thanks for helping maintain the open-source security news dashboard.

1. Open an issue describing the bug, source change, or feature.
2. Create a branch from `main`, make your change, and run `python -m unittest discover -s tests -v`.
3. Open a pull request describing behavior changes and tests.
4. For RSS/Atom changes, edit `sources.json` (up to 40 public HTTPS feeds). The ID is the first 16 characters of `sha256(url.lower())` and must be stable. The current collector supports News, Advisory, and Community types.
5. Never commit secrets, internal URLs, private subscriber content or locally exported profile backups. Feed URLs should be public and may be subject to source-specific terms or rate limits.

Scheduled feed updates are automated. Browser-local preferences are intentionally never shared with the public repository.
