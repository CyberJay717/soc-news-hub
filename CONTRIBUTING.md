# Contributing

Thanks for helping maintain SOC News Hub.

- Please open an issue describing proposed changes before large pull requests.
- For new public feeds, edit `sources.json` with a stable ID, name, HTTPS URL,
  and category of `News` or `Community Chatter`.
- Do not add paywalled, internal, authenticated, or private feeds.
- Follow upstream publishers' terms; the site stores attribution and short
  previews linking to the original story, not full article copies.
- Run `python -m unittest discover -s tests -v` before submitting a PR.
- Avoid client-side injection: treat RSS titles, descriptions, and URLs as untrusted.
