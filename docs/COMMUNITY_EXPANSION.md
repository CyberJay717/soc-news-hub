# Community source expansion — Phase A

This is a community restoration candidate, not a production acceptance claim.
The original 10 feed URLs and IDs are unchanged; nine candidate public feeds
were added to sources.json and community_feeds.json. The dashboard still
consumes its existing site/data/feed.json contract, and browser-local settings
keep their original keys.

## New community candidates

| Source | Provider | Public endpoint |
| --- | --- | --- |
| BlueTeamSec | Lemmy | https://infosec.pub/feeds/c/blueteamsec.xml?sort=New |
| Cybersecurity | Lemmy | https://infosec.pub/feeds/c/cybersecurity.xml?sort=New |
| Zeek Community | Discourse | https://community.zeek.org/latest.rss |
| Suricata Forum | Discourse | https://forum.suricata.io/posts.rss |
| Elastic Security Discussions | Discourse | https://discuss.elastic.co/c/security/83.rss |
| Reverse Engineering Stack Exchange | Stack Exchange | https://reverseengineering.stackexchange.com/feeds |
| oss-security | SecLists | https://seclists.org/rss/oss-sec.rss |
| Full Disclosure | SecLists | https://seclists.org/rss/fulldisclosure.rss |
| NANOG — Network Operations | SecLists mailing list | https://seclists.org/rss/nanog.rss |

The PR audit on December 3 showed that Infosec.Exchange #dfir returned zero posts despite a successful fetch. The candidate was replaced with NANOG's public network-operations archive, covering routing, abuse containment, and infrastructure issues relevant to network-centric SOC teams. The legacy #infosec source remains unchanged even though it was also empty in that audit.

## HN RSS bridge resilience

hnrss.org may fail with HTTP 502. The collector retries only short-lived
network errors (408, 500, 502, 503, 504, timeouts) twice, at 0.5s and 1s.
HTTP 429 and other errors are not retried. If the Hacker News cybersecurity
bridge still fails, a read-only hn.algolia.com query for recent stories
serves a backup. Fallback entries link to the Hacker News discussion thread,
not the external news article. The original source ID remains unchanged.

Algolia is a separate third-party search service, not a guaranteed official
availability channel. If it fails too, the collector preserves existing
unexpired articles and shows a source error.

## Reliability and acceptance

* python -m unittest discover -s tests -v checks source IDs, rolling retention,
  retry and fallback behavior, rate-limit discipline, and source recovery.
* python scripts/audit_sources.py performs real public network requests and
  produces a Markdown health table for community feeds. CI runs it on the PR.
* An external feed returning 502, 403 or 429 is not a reason to break unit
  tests. Its real state must be reviewed before merging, with low-quality
  candidates removed or held separately if necessary.
* Status now includes consecutive_failures and fetch_method for each source.
  It retains last_success to show intermittent outages.
* Continue monitoring GitHub Actions after the merge: a successful Pages
  deployment alone does not prove every third-party feed remains reachable.

The published site is static. Don't put API keys, personal data or private
feeds in sources.json or in the browser app.
