# SOC News Hub // Neon Frequency

**Open-source cybersecurity news dashboard, migrated from the accepted Phase 1.7 Community Edition to GitHub Pages.**

**Website:** https://CyberJay717.github.io/soc-news-hub/ (after deployment)

This edition preserves the original Phase 1.7 interface: synthwave/retro-80s design, source monitor, News, Threat Research, Advisories, Community Chatter, My Mix, Trending, watchlists, saved articles, read state, browser-local notes, muted sources/keywords, Markdown export, and CRT effects. It does **not** substitute the simplified starter interface.

## Architecture

- `site/index.html`: original Neon Frequency dashboard with GitHub Pages-compatible feed calls and profile backup controls.
- `sources.json`: shared public RSS/Atom source list (34 configured sources: 15 community, 8 news, 4 advisory, 7 research; original 19 source identities preserved). Stable source IDs preserved.
- `scripts/feedlib.py`: original Phase 1.7 feed parser, topic categorization, hostname safety and headline trend grouping (96-hour multi-source trends).
- `scripts/build_feed.py`: GitHub Actions snapshot generator with 14-day retention, up to 250 items **per source**, outage retention and URL deduplication.
- `site/data/feed.json`: generated, published feed snapshot. GitHub Actions commits this file to retain the rolling archive across workflow runs.
- `site/data/source-health.json`: bounded seven-day RSS collection reliability history, including parser yield and persistent maintenance alerts; automatically published alongside feed data.
- `.github/workflows/pages.yml`: scheduled hourly collection and GitHub Pages deployment. The schedule is **best effort** and may be delayed by GitHub.
- `docs/PROFILE_MIGRATION.md`: instructions for moving browser-local bookmarks and settings from the old localhost origin to GitHub Pages.
- `tests/test_build_feed.py`: 16 offline regression tests; no dependencies beyond Python 3.12.

### What changes compared with the localhost release?

| Phase 1.7 (localhost) | GitHub Pages edition |
| --- | --- |
| `server.py` exposes `GET /api/feed` | browser loads relative `./data/feed.json` |
| `GET /api/refresh` triggers Python immediately | CHECK FOR UPDATES reloads the last published snapshot; the scheduled Actions workflow performs new fetches |
| `POST/DELETE /api/sources` writes shared settings locally | source directory is read-only; contributors propose edits to `sources.json` through GitHub |
| personal browser `localStorage` on localhost | same storage keys on the Pages origin; optional export/import migration |
| localhost-only server | public static website; no passwords or SSO |

**No application sign-in.** All visitors can read the published feed archive. Saved articles, personal notes, watch terms, read history, and preferences stay in the visitor's browser and are not included in `feed.json`.

## Install in the existing GitHub repository

The starter repository `CyberJay717/soc-news-hub` already exists. **Do not run `git init` again**, and do not overwrite the `.git` folder. Make a clean checkout so you can review the changes before publishing:

```powershell
git clone https://github.com/CyberJay717/soc-news-hub.git
cd soc-news-hub
git switch -c migrate-community-pages
```

Extract this release ZIP somewhere else. Copy the **contents of `soc-news-hub-pages/`** into your checkout, overwriting matching source files. The following superseded starter files can then be removed:

```powershell
git rm site/app.js site/styles.css site/data/articles.json
```

Check the code and tests before opening a pull request:

```powershell
py -3 -m unittest discover -s tests -v
git status
git add .
git commit -m "feat: migrate original Neon Frequency Community Edition to GitHub Pages"
git push -u origin migrate-community-pages
```

Open the suggested GitHub pull-request URL. **Review the changed files for private data and confirm you have rights to publish the original internal project before merging.** For a direct upgrade instead of a pull request, copy into your current checkout on `main` and commit as usual.

## Configure Pages

In **Settings → Pages**, under **Build and deployment**, select **Source: GitHub Actions**. The `.github/workflows/pages.yml` workflow handles both feed collection and deployment.

After merging into `main`, go to **Actions → Refresh feeds and publish SOC News Hub → Run workflow** and confirm it completes. This performs the first external feed collection and deploys the site. GitHub Actions needs permission to push updated `site/data/feed.json`; if the commit step fails, check repository Actions permissions and branch protection policies.

## Local tests and preview

```powershell
py -3 -m unittest discover -s tests -v
py -3 -m http.server 8765 --directory site
```

Open http://localhost:8765/ . This shows the UI and the included **empty initial snapshot**. To populate it, use `py -3 scripts/build_feed.py` while connected to the Internet, then reload the preview. There is no server API in this release.

**Do not open `site/index.html` via `file://`**; use a local HTTP server so the `fetch` call works correctly.

## Retention and reliability

The collector captures up to 35 items per source per fetch (original parser behavior), retains articles for 14 days using their published timestamps (or first-seen timestamps when undated), caps saved items to 250 **per source**, and deduplicates outgoing links. If a feed fails, previously collected unexpired articles are preserved. On 429 responses the collector respects backoff across scheduled executions. The source monitor reports failures and quiet sources.

The feed snapshot is committed about once per hour, creating repository history and build activity; for a large, busy installation you may want a storage backend or an optimized history strategy later. GitHub Pages, Actions, RSS providers, and public feeds have their own usage limits and availability policies.

## Privacy, contributions and licensing

- Do not publish credentials, restricted datasets, internal service names, SOC event logs, or personal notes.
- Never put tokens in the static website. Feed source changes are reviewed in GitHub.
- All article content belongs to its original source. The app displays feed metadata and short excerpts, linking to the publisher for full coverage.
- Public GitHub Pages is **not** a private internal network application.
- This repository continues the MIT license from the starter. Verify ownership/authorization for any source code or assets before releasing them publicly.

Read [SECURITY.md](SECURITY.md), [CONTRIBUTING.md](CONTRIBUTING.md), and [profile migration instructions](docs/PROFILE_MIGRATION.md) before release.

## Phase A: Community source expansion

The nine new community RSS candidates, Hacker News fallback, HTTP retry discipline, and source-health fields are documented in [Community Expansion](docs/COMMUNITY_EXPANSION.md). Run `python scripts/audit_sources.py` to probe their live availability. `.github/workflows/community-audit.yml` also runs that audit when a PR changes sources or collector code. Candidates should be reviewed based on the actual GitHub Actions audit, not assumed healthy.

## Phase B: Professional source expansion

The new **Threat Research** dashboard channel separates original research from general news. Fourteen new candidate RSS/Atom feeds bring the total to 33 configured sources without changing previous source IDs or personal browser settings. See [Professional Feed Expansion](docs/PROFESSIONAL_EXPANSION.md) for all sources, verification status, and release gates. 

Run `python scripts/audit_professional_sources.py` for read-only live source health results. A dedicated PR validation workflow audits these sources on GitHub Actions before they are accepted for production. Not all publishers permit or reliably respond to automated clients; review any errors and remove or replace persistent failures.

## Source Monitor 2.0

The existing Source Monitor can now display observed seven-day collection success rates, per-source parser/retention counters, and persistent maintenance warnings. Quiet or empty research publishers remain informational. GitHub Actions displays a short maintenance summary after every scheduled feed build. This changes no article ranking, filters, personal browser settings, or source visibility. See [Source Monitor documentation](docs/SOURCE_MONITOR.md) for thresholds, data handling, and operational limitations.

## Huntress Cybersecurity Blog

The public Huntress Cybersecurity Blog RSS feed (`https://www.huntress.com/blog/rss.xml`) has been added to the **Research** channel. The existing News, Advisory, and Community channels are unchanged. The GitHub Actions professional-source audit validates its live RSS parsing and displays the fetch status in the job summary before production acceptance.
