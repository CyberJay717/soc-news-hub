#!/usr/bin/env python3
"""Nonmutating network audit of News, Advisory and Research RSS/Atom feeds.

Runs in the pull-request workflow. Always report observed HTTP / parser
failures; do not write to site/data/feed.json or gate unrelated CI tests.
"""
from __future__ import annotations
import concurrent.futures
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
import build_feed


def main():
    sources=[s for s in build_feed.load_sources() if s['type']!='Community']
    now=dt.datetime.now(dt.timezone.utc)
    def check(src):
        try:
            entries,status=build_feed.collect_source(src, {}, now)
            return src,len(entries),status
        except Exception as exc:
            return src,0,{'status':'error','error':str(exc)[:140]}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(check,sources))
    print('# News, advisory & research feed audit\n')
    print(f'Checked {now.isoformat()} (UTC). Audited {len(results)} feeds.\n')
    print('| Type | Feed | Status | Parsed | Latest/health | Details |')
    print('| --- | --- | --- | ---: | --- | --- |')
    for src,count,status in results:
        name=src['name'].replace('|','/')
        detail=(status.get('error') or status.get('fetch_method') or '')[:140].replace('|','/')
        print(f"| {src['type']} | {name} | {status.get('status','unknown')} | {count} | {status.get('health','unknown')} | {detail} |")
    ok=sum(status.get('status')=='ok' for _,_,status in results)
    productive=sum(status.get('status')=='ok' and n>0 for _,n,status in results)
    print(f'\n**Reachable: {ok}/{len(results)}. Producing entries: {productive}/{len(results)}.**')
    print('Statuses may change. A 200 response with zero entries does not prove the source is useful.')


if __name__=='__main__':
    main()
