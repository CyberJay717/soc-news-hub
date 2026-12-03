#!/usr/bin/env python3
"""Build a rolling, GitHub Pages-compatible feed snapshot from public RSS/Atom.

The script writes only site/data/feed.json. GitHub Actions commits that file so
retained articles survive across fresh, ephemeral workflow runners.
"""
from __future__ import annotations
import concurrent.futures
import datetime as dt
import json
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import feedlib
import hn_fallback

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'site' / 'data' / 'feed.json'
SOURCES = ROOT / 'sources.json'
RETENTION_DAYS = 14
MAX_PER_SOURCE = 250


def now_utc() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def iso(value):
    try:
        if not isinstance(value, str) or not value:
            return None
        d = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
        return d.replace(tzinfo=dt.timezone.utc) if d.tzinfo is None else d.astimezone(dt.timezone.utc)
    except ValueError:
        return None


def article_date(item):
    # Undated items expire based on when they were first seen; never invent a
    # publication date for the visible UI.
    return iso(item.get('date')) or iso(item.get('first_seen'))


def canonical_url(url: str):
    # Match Phase 1.7 URL deduplication. URL query parameters can represent
    # tracking tokens; they are ignored for a stable display entry.
    return url.split('?', 1)[0].rstrip('/')


def valid_article(a):
    if not isinstance(a, dict):
        return False
    u = a.get('url')
    if not isinstance(u, str):
        return False
    try:
        parsed = urlsplit(u)
        if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password:
            return False
    except ValueError:
        return False
    return isinstance(a.get('id'), str) and isinstance(a.get('title'), str) and isinstance(a.get('source_id'), str)


def load_sources(path=SOURCES):
    configured = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(configured, list) or len(configured) > feedlib.MAX_SOURCES:
        raise ValueError('sources.json must be an array of up to 40 sources')
    normalized = [feedlib.normalize_source(s) for s in configured]
    if len({x['id'] for x in normalized}) != len(normalized):
        raise ValueError('Duplicate feed URL in sources.json')
    if len({x['name'].casefold() for x in normalized}) != len(normalized):
        raise ValueError('Duplicate feed name in sources.json')
    for given, norm in zip(configured, normalized):
        if 'id' in given and given['id'] != norm['id']:
            raise ValueError('Source ID does not match its URL: '+norm['name'])
    return normalized


def load_previous(path=OUTPUT):
    try:
        payload = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(payload, dict) or not isinstance(payload.get('items'), list):
            return {'items': [], 'sources': []}
        return payload
    except (OSError, ValueError, UnicodeDecodeError):
        return {'items': [], 'sources': []}


def build_snapshot(configured, previous, fetched, timestamp=None):
    """Return the full Phase 1.7 API-compatible JSON contract, fully offline.

    `fetched` is a list of `(items, status)` pairs, corresponding to the sources.
    """
    now = timestamp or now_utc()
    checked = now.isoformat()
    if len(fetched) != len(configured):
        raise ValueError('Source results length mismatch')
    min_date = now - dt.timedelta(days=RETENTION_DAYS)
    allowed_ids = {s['id'] for s in configured}
    previous_sources = {x.get('id'): x for x in previous.get('sources', []) if isinstance(x, dict)}
    old_items = {}
    for a in previous.get('items', []):
        if not valid_article(a) or a['source_id'] not in allowed_ids:
            continue
        item = dict(a)
        item.pop('trend_id', None)
        item.pop('trend_sources', None)
        item.pop('trend_mentions', None)
        if article_date(item) and article_date(item) >= min_date:
            old_items[(item['source_id'], canonical_url(item['url']))] = item
    all_mentions = []
    source_rows = []
    by_source = {}
    for source, (new_items, status) in zip(configured, fetched):
        prev = previous_sources.get(source['id'], {})
        if not isinstance(new_items, list) or not isinstance(status, dict):
            raise ValueError('Invalid collector result')
        per_source = {key[1]: obj for key, obj in old_items.items() if key[0] == source['id']}
        old_urls = set(per_source)
        fetched_urls = set()
        accepted = new_count = repeats = 0
        for raw in new_items:
            if not valid_article(raw) or raw['source_id'] != source['id']:
                continue
            item = dict(raw)
            key = canonical_url(item['url'])
            old = per_source.get(key, {})
            item['first_seen'] = old.get('first_seen') or checked
            if article_date(item) is None or article_date(item) < min_date:
                continue
            accepted += 1
            if key in fetched_urls:
                repeats += 1
            else:
                fetched_urls.add(key)
                if key not in old_urls:
                    new_count += 1
            # Newly fetched source metadata replaces retained copies for matching URLs.
            per_source[key] = item
            all_mentions.append(item)
        ordered = sorted((a for a in per_source.values() if article_date(a) and article_date(a) >= min_date),
                         key=lambda a: (article_date(a), a.get('first_seen') or ''), reverse=True)[:MAX_PER_SOURCE]
        by_source[source['id']] = ordered
        latest = max((iso(a.get('date')) for a in ordered if iso(a.get('date'))), default=None)
        row = {**source, **status}
        row['count'] = len(ordered)
        # The existing count is the 14-day retained article count.
        row['fetched_items'] = len(new_items) if status.get('status') == 'ok' else 0
        row['accepted_items'] = accepted
        row['rejected_entries'] = max(0, int(status.get('rejected_entries') or 0))
        row['new_items'] = new_count
        row['duplicate_items'] = repeats
        row['last_checked'] = checked
        row['last_success'] = checked if status.get('status') == 'ok' else prev.get('last_success')
        deferred = (status.get('status') == 'rate_limited' and
                    str(status.get('error') or '').startswith('Rate limited; waiting'))
        row['consecutive_failures'] = (0 if status.get('status') == 'ok'
                                       else int(prev.get('consecutive_failures') or 0) +
                                       (0 if deferred else 1))
        row['fetch_method'] = status.get('fetch_method', 'rss')
        row['latest_article'] = latest.isoformat() if latest else None
        if status.get('status') == 'rate_limited':
            try:
                backoff = max(3600, min(int(status.get('retry_after_seconds', 0)), 86400))
            except (ValueError, TypeError):
                backoff = 3600
            row['retry_at'] = (now + dt.timedelta(seconds=backoff)).isoformat()
        if status.get('status') == 'ok':
            row['health'] = 'empty' if not ordered else 'undated' if not latest else 'quiet' if (now-latest).total_seconds() > feedlib.STALE_HOURS*3600 else 'healthy'
        source_rows.append(row)
    # Present identical outgoing URLs only once, retaining the configured-source order.
    display_by_url = {}
    for source in configured:
        for article in by_source[source['id']]:
            key = canonical_url(article['url'])
            if key not in display_by_url:
                display_by_url[key] = dict(article)
    displayed = sorted(display_by_url.values(), key=lambda a: (article_date(a) or min_date, a['id']), reverse=True)
    # Cross-source trending uses newly fetched independent mentions plus retained
    # unique stories. Do not count multiple updates from one source twice.
    unique_coverage = {(a['source_id'], canonical_url(a['url'])): a for a in displayed}
    for a in all_mentions:
        unique_coverage[(a['source_id'], canonical_url(a['url']))] = a
    # Add retained cross-source duplicates that were hidden by global display deduplication.
    for stories in by_source.values():
        for a in stories:
            unique_coverage.setdefault((a['source_id'], canonical_url(a['url'])), a)
    trending = feedlib.coverage_trends(list(unique_coverage.values()), displayed)
    return {
        'items': displayed,
        'trending': trending,
        'trend_window_hours': feedlib.TREND_WINDOW_HOURS,
        'stale_hours': feedlib.STALE_HOURS,
        'sources': source_rows,
        'checked': checked,
        'refreshing': False,
        'retention_days': RETENTION_DAYS,
        'max_articles_per_source': MAX_PER_SOURCE,
    }


TRANSIENT_ERRORS = ('HTTP 408:', 'HTTP 500:', 'HTTP 502:', 'HTTP 503:',
                    'HTTP 504:', 'timed out', 'Temporary failure')


def collect_source(source, prior, started_at, sleeper=time.sleep):
    """Respect 429 backoff, retry transient bridge outages, then fall back for HN.

    No retry on permission errors, malformed feeds, or rate-limit responses.
    """
    if prior.get('status') == 'rate_limited' and (iso(prior.get('retry_at')) or started_at) > started_at:
        return [], {'status':'rate_limited','health':'rate_limited','count':0,
                    'error':'Rate limited; waiting for upstream backoff',
                    'retry_after_seconds':int((iso(prior['retry_at']) - started_at).total_seconds())}
    result = feedlib.fetch(source)
    for delay in (0.5, 1.0):
        status = result[1]
        if status.get('status') != 'error' or not any(
                marker.lower() in status.get('error', '').lower() for marker in TRANSIENT_ERRORS):
            break
        sleeper(delay)
        result = feedlib.fetch(source)
    if result[1].get('status') == 'error' and hn_fallback.eligible(source):
        try:
            result = hn_fallback.fetch(source)
        except (ValueError, OSError, TimeoutError, KeyError, TypeError) as exc:
            original = result[1].get('error', 'bridge unavailable')
            return [], {'status': 'error', 'health': 'error', 'count': 0,
                        'error': (original + '; HN fallback: ' + str(exc))[:140]}
    return result


def build():
    configured = load_sources()
    previous = load_previous()
    old_status = {x.get('id'): x for x in previous.get('sources', []) if isinstance(x, dict)}
    started_at = now_utc()
    def collect(source):
        return collect_source(source, old_status.get(source['id'], {}), started_at)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        fetched = list(pool.map(collect, configured))
    result = build_snapshot(configured, previous, fetched)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUTPUT.with_suffix('.json.tmp')
    tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    os.replace(tmp, OUTPUT)
    import source_health
    monitoring = source_health.update(source_health.load(), result['sources'],
                                      now_utc())
    source_health.save(monitoring)
    success = sum(x['status'] == 'ok' for x in result['sources'])
    print(f'Collected {len(result["items"])} unique articles across {len(configured)} sources; {success} sources reachable.')
    for row in result['sources']:
        if row.get('status') != 'ok':
            print(f'  WARN: {row["name"]}: {row.get("status")} — {row.get("error", "unknown error")}')
    if configured and not success and not result['items']:
        print('WARN: No feed success and no retained stories. Site will show source health until a feed becomes available.')


if __name__ == '__main__':
    build()
