# Source Monitor 2.0 — source-quality observability

This is ingestion-health monitoring, NOT a relevance rank or a publisher
credibility score. No story ordering, reading history, saved notes, filters,
source visibility, My Frequencies or Trend Radar behavior is changed.

## Architecture

The existing GitHub Actions feed collector updates a separate public JSON
file at site/data/source-health.json. It contains publicly configured source
IDs, names, recent fetch outcomes, parser yield and retained article counts.

The monitoring history does NOT contain article bodies, user tracking,
credentials, personal preferences, notes or client-side reading data.

Each source retains seven days of observed checks, capped at 200 samples.
A sample consists of timestamp, status, parsed items, rejected entries, newly
added entries, retained entries and repeated URLs. New installations begin
with one observation: seven days of success are never fabricated.

The article archive remains 14 days / 250 per source. Trending stays at
96 hours. The existing GitHub Pages workflow publishes both JSON snapshots.

## Diagnostics

- Fetch reliability: successful actual attempts / all actual attempts seen
  in the observed seven-day window. Upstream backoff deferrals are recorded
  but are NOT counted as attempted fetches; real HTTP 429 responses are.
- Parsed: items successfully parsed in this fetch, up to 35 per source.
- Rejected: feed entries with unusable title or HTTPS URLs in the parsed
  window. This measures format integrity, not content accuracy.
- New: valid, within-retention URLs not previously in that source archive.
- Repeated: duplicate URLs inside the same source fetch.
- Retained: number of currently stored 14-day articles for the source.
- Quiet: reachable source with no recent dated items (72-hour existing
  cutoff); this is informational, not an outage.
- Empty: successful fetch with no retained items; informational by itself.

## Maintenance classification

- Healthy: fetch succeeds and article freshness is normal.
- Quiet/empty: fetch succeeds but publication volume is low or zero.
  Research-oriented feeds may legitimately remain quiet.
- Degraded: a current fetch failed, or observed reliability falls below
  90% after at least 12 attempts, or three successful fetches contain RSS
  entries but all are rejected.
- Failed: three or more consecutive failed fetch attempts.
- Rate limited: the upstream provider returned 429 or its cooldown is
  respected. No retry is attempted during the cooldown.

Maintenance alerts are shown for three consecutive failures, three
successfully fetched but entirely unusable entry sets, or an observed success
rate below 80% after at least 12 actual attempts. One transient 502 does not
create a maintenance alert. Quiet publishers never create an alert solely
for being quiet.

Alerts appear in the existing Source Monitor sidebar and GitHub Actions
deployment job summary. They are advisory only: no source is automatically
removed, no article is hidden, and feed publication continues.

No extra server, database, monitoring provider, email webhook, or account
connection is required. Failure to load the optional history JSON cannot
prevent the main article feed from rendering.
