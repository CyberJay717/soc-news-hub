"""Read-only Hacker News search fallback when the public hnrss bridge is unavailable.

HN Algolia is a third-party, unauthenticated search service; its availability is
not guaranteed. Always link to the original Hacker News discussion thread.
"""
from __future__ import annotations
import datetime as dt
import hashlib
import json
import re
import urllib.parse
import urllib.request

import feedlib

HN_SEARCH = 'https://hn.algolia.com/api/v1/search_by_date'
MAX_HITS = 35


def eligible(source: dict) -> bool:
    url = urllib.parse.urlsplit(source.get('url', ''))
    return (source.get('type') == 'Community' and url.hostname == 'hnrss.org'
            and url.path.rstrip('/') == '/newest'
            and 'cybersecurity' in urllib.parse.parse_qs(url.query).get('q', []))


def fetch(source: dict) -> tuple[list[dict], dict]:
    """Return Phase 1.7-compatible feed records from recent HN story results."""
    if not eligible(source):
        raise ValueError('Algolia fallback is restricted to the Hacker News cybersecurity feed')
    params = urllib.parse.urlencode({'query': 'cybersecurity', 'tags': 'story',
                                     'hitsPerPage': str(MAX_HITS)})
    endpoint = f'{HN_SEARCH}?{params}'
    feedlib.public_host(endpoint)
    request = urllib.request.Request(endpoint, headers={
        'User-Agent': 'SOC-News-Hub-Pages/1.1 (public community feed)',
        'Accept': 'application/json'})
    opener = urllib.request.build_opener(feedlib.CheckedRedirect)
    with opener.open(request, timeout=12) as response:
        if int(response.headers.get('Content-Length', '0')) > feedlib.MAX_BYTES:
            raise ValueError('HN API response too large')
        raw = response.read(feedlib.MAX_BYTES + 1)
        if len(raw) > feedlib.MAX_BYTES:
            raise ValueError('HN API response too large')
    payload = json.loads(raw)
    hits = payload.get('hits') if isinstance(payload, dict) else None
    if not isinstance(hits, list):
        raise ValueError('HN API response has no hits array')
    items = []
    for hit in hits[:MAX_HITS]:
        if not isinstance(hit, dict):
            continue
        object_id = str(hit.get('objectID', ''))
        if not object_id.isdigit():
            continue
        title = feedlib.clean(hit.get('title') or hit.get('story_title') or '')[:240]
        if not title:
            continue
        # HN thread URL, not the outbound publisher link: keep the discussion.
        url = f'https://news.ycombinator.com/item?id={object_id}'
        date = feedlib.date_iso(hit.get('created_at'))
        if not date:
            continue
        external = hit.get('url') or ''
        hostname = urllib.parse.urlsplit(external).hostname or ''
        summary = f'Hacker News discussion · {hit.get("num_comments") or 0} comments'
        if hostname:
            summary += f' · linked site: {hostname[:100]}'
        topics = [key for key, expression in feedlib.TOPICS.items()
                  if re.search(expression, title, re.I)]
        items.append({'id': hashlib.sha256((source['name'] + '|' + url).encode()).hexdigest()[:20],
                      'title': title, 'summary': summary[:270], 'url': url,
                      'source': source['name'], 'source_id': source['id'],
                      'type': source['type'], 'date': date,
                      'topics': topics or ['General']})
    latest = max((item['date'] for item in items), default=None)
    return items, {'status': 'ok', 'health': 'healthy' if items else 'empty',
                   'count': len(items), 'latest_article': latest,
                   'fetch_method': 'hn_algolia_fallback',
                   'entries_seen': min(len(hits), MAX_HITS),
                   'rejected_entries': max(0, min(len(hits), MAX_HITS) - len(items))}
