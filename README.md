# SOC News Hub · Neon Frequency (GitHub Pages starter)

An open-source, static-site foundation for a cybersecurity RSS + community news dashboard. The retro UI and feed pipeline work without a paid server. This is **a new GitHub Pages starter**, **not yet a faithful migration of the previously accepted internal SOC News Hub Community Edition**. To retain every accepted feature and all real feed configuration, port the actual current application into this structure after reviewing the source.

## Publish on GitHub Pages

1. Sign into GitHub and create a **public** repository named **`soc-news-hub`** at <https://github.com/new>. Do not choose a README, `.gitignore`, or license during creation; these are included here.
2. Extract this ZIP on your computer. In PowerShell, open the **extracted project directory** and run the Git commands below to upload the entire folder (including the hidden `.github` directory). If you prefer a graphical interface, you can use GitHub Desktop instead.

   ```powershell
   git init
   git branch -M main
   git remote add origin https://github.com/CyberJay717/soc-news-hub.git
   git add .
   git commit -m "Initial GitHub Pages starter"
   git push -u origin main
   ```
3. In the repository, open **Settings → Pages → Build and deployment → Source → GitHub Actions**.
4. Open **Actions → Refresh feeds and deploy Pages → Run workflow → Run workflow**. On first use, you may need to enable repository Actions. Verify that the test, fetch, and deployment steps pass.
5. Your site will be available at <https://CyberJay717.github.io/soc-news-hub/> once GitHub reports a successful deployment. This link will not work before creating and publishing the repository.

## How it works

```text
sources.json (public feed list)
      ↓
GitHub Actions, scheduled at minute 17 every hour (UTC)
      ↓
scripts/build_feed.py (RSS / Atom, dedupe, trim, 14 days, 250 per source)
      ↓
site/data/articles.json (committed rolling archive)
      ↓
GitHub Pages deploys the entire site/ folder
      ↓
Browser renders news + saved articles + notes + read state + watchlist
```

- **This is a public website.** No login, no central database and no private user sync.
- Visitor notes, saved article snapshots, read status and topic watchlist live in browser `localStorage`. Use the **Export personal data** and **Import personal data** controls for backups or moving devices.
- Public RSS feeds may block automated polling, change URL, redirect or return invalid XML. Failures are logged in GitHub Actions, and previously collected articles can remain for up to 14 days.
- GitHub Actions schedules are best-effort and may run late; GitHub may disable schedules for inactive public repositories after 60 days. Use the Actions tab to re-enable and run them manually.
- This workflow uses `GITHUB_TOKEN` to commit the updated public article archive to `main` and then publishes it with the GitHub Pages deployment action. If you later protect `main`, adjust the workflow for a dedicated data branch or repository rules.
- Browser refresh occurs hourly while the page is open, but actual news freshness depends on successful scheduled GitHub Actions runs.
- `sources.json` includes *starter feeds*, not your old `sources.json`; replace/merge only after reviewing the existing source config. Information Security Stack Exchange is included as a community feed; additional forum feeds can be added once validated.
- The app stores **short article previews** with attribution and links to the original publishers. Check feed terms and do not republish full protected content.

## Edit feeds

Edit [`sources.json`](./sources.json) on GitHub, or clone the repository, make a change and open a pull request. Each enabled source needs a stable `id`, a public HTTPS `url`, a `name`, and a `category` equal to `News` or `Community Chatter`.

**Do not publish** API keys, `.env` files, internal URLs, private SOC incident data, personal bookmarks/notes, or company-owned code unless you have the right to release it. Review all pre-existing app files before open-sourcing them.

## Develop locally

Run the automated tests:

```bash
python -m unittest discover -s tests -v
```

Refresh public feeds when you have network access:

```bash
python scripts/build_feed.py
```

Preview the site locally from the repository root:

```bash
python -m http.server 8000 --directory site
```

Then open <http://localhost:8000/>.

## Project files

| Path | Purpose |
|---|---|
| `site/index.html`, `site/styles.css`, `site/app.js` | Static site UI |
| `site/data/articles.json` | Rolling, public article archive |
| `sources.json` | Shared, public RSS configuration |
| `scripts/build_feed.py` | stdlib-only RSS/Atom ingestion |
| `.github/workflows/pages.yml` | Test, hourly feed update, GitHub Pages deploy |
| `tests/` | Offline parser and safety tests |
| `LICENSE`, `SECURITY.md`, `CONTRIBUTING.md` | Open-source project metadata |

## Licensing

This starter code is distributed under the MIT License. The license covers the project's code, **not** content linked from third-party publishers. Before incorporating code previously used for internal organizational purposes, verify that you own the copyright or have explicit permission to license and publish it.
