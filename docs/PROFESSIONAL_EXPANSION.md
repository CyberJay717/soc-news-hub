# Phase B — News, Advisory and Threat Research

Candidate expansion of SOC News Hub. The 19 accepted Phase A sources remain
unchanged. The new Research source type gets a separate Threat Research
navigation channel; the summary counter displays News + Research, without
changing existing saved article IDs or user preferences.

## Added candidates

| Source | Category | Feed URL |
| --- | --- | --- |
| The Record | News | https://therecord.media/feed |
| Dark Reading | News | https://www.darkreading.com/rss.xml |
| SecurityWeek | News | https://www.securityweek.com/feed/ |
| The Register — Security | News | https://www.theregister.com/security/headlines.atom |
| CyberScoop | News | https://cyberscoop.com/feed/ |
| CISA Cybersecurity Advisories | Advisory | https://www.cisa.gov/cybersecurity-advisories/all.xml |
| UK NCSC | Advisory | https://www.ncsc.gov.uk/api/1/services/v1/all-rss-feed.xml |
| Fortinet Outbreak Alerts | Advisory | https://filestore.fortinet.com/fortiguard/rss/outbreakalert.xml |
| The DFIR Report | Research | https://thedfirreport.com/feed/ |
| Google Threat Intelligence | Research | https://cloudblog.withgoogle.com/topics/threat-intelligence/rss/ |
| Cisco Talos | Research | https://blog.talosintelligence.com/rss/ |
| Unit 42 | Research | https://unit42.paloaltonetworks.com/feed/ |
| Volexity Threat Research | Research | https://www.volexity.com/feed/ |
| SANS Internet Storm Center | Research | https://isc.sans.edu/rssfeed.xml |

The initial GitHub-hosted source audit returned `Feed too large` for Elastic Security Labs (over the 2 MB RSS size limit). Instead of loosening the collector safety limit, the candidate was replaced with the research-focused Google Threat Intelligence feed. Confirm its reachability in the latest PR audit.

## Operational acceptance

1. Run Python 3.12 offline tests in the PR; verify 33 sources and no duplicate IDs.
2. Review the GitHub Actions professional-source-audit job summary. Confirm feeds
   return actual RSS/Atom entries, not only HTTP 200 or a redirect to HTML.
3. Investigate blocked, non-HTTPS, empty, stale or malformed feeds. Replace or
   exclude long-term failing sources before merging. Don't hide a failure by
   marking an empty feed as healthy.
4. After user approval and merge, confirm the regular Pages job succeeds,
   inspect site/data/feed.json for category counts and errors, then test the
   Research channel, search/filtering, and personal settings on the live site.

This phase uses public feed URLs, not full-text scraping. Read article bodies
from the original publishers. Keep the 14-day retention / 250-per-source
limits and 96-hour multi-source trends.
