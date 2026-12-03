#!/usr/bin/env python3
"""Read-only network audit for configured community feeds.

Outputs Markdown suitable for the GitHub Actions job summary. Does not change
sources.json, published feeds, or any provider's data. A failed third-party
endpoint is reported but does not by itself fail the PR checks.
"""
from __future__ import annotations
import concurrent.futures
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
import build_feed


def main():
    sources=[s for s in build_feed.load_sources() if s['type']=='Community']
    now=dt.datetime.now(dt.timezone.utc)
    def check(source):
        try:
            articles,status=build_feed.collect_source(source, {}, now)
            return source, len(articles), status
        except Exception as exc:
            return source, 0, {'status':'error', 'error':str(exc)[:140]}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(check,sources))
    print('# Community feed audit')
    print(f'Checked {now.isoformat()} (UTC) with public RSS/Atom feeds and HN fallback.\n')
    print('| Feed | HTTP/parser status | Articles parsed | Method | Details |')
    print('| --- | --- | ---: | --- | --- |')
    for source,count,status in results:
        name=source['name'].replace('|','/')
        state=status.get('status','unknown')
        method=status.get('fetch_method','rss')
        detail=(status.get('error') or status.get('health') or '')[:140].replace('|','/')
        print(f'| {name} | {state} | {count} | {method} | {detail} |')
    successful=sum(s.get('status')=='ok' for _,_,s in results)
    print(f'\n**Result: {successful}/{len(sources)} community feeds reachable.**')
    print('Failing sources require review; network and provider availability can change between checks.')


if __name__=='__main__':
    main()
