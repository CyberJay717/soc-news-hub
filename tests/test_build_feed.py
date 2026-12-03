"""Offline tests: no upstream network requests and no third-party dependencies."""
import datetime as dt
import json
import sys
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import build_feed as b
import feedlib

UTC=dt.timezone.utc
NOW=dt.datetime(2026,12,3,16,0,tzinfo=UTC)


def src(name,url):
    return feedlib.normalize_source({'name':name,'type':'News','url':url})


def item(s,ident,age_hours=2,url=None,dated=True):
    return {'id':ident,'title':'Patching Important Router Authentication Bypass',
        'summary':'Vulnerability in routers','url':url or f'https://example.org/article/{ident}',
        'source':s['name'],'source_id':s['id'],'type':s['type'],
        'date':(NOW-dt.timedelta(hours=age_hours)).isoformat() if dated else None,
        'topics':['Vulnerabilities']}


class PageCollectorTests(unittest.TestCase):
    def test_real_config_stable_source_ids(self):
        values=b.load_sources()
        self.assertEqual(len(values),10)
        self.assertEqual(sum(s['type']=='Community' for s in values),6)
        self.assertTrue(all(len(s['id'])==16 for s in values))

    def test_preserves_14_days_and_per_source_250(self):
        s=src('A','https://example.com/feed.xml')
        fresh=[item(s,f'item{i}',age_hours=i*.8) for i in range(280)]
        result=b.build_snapshot([s],{},[(fresh,{'status':'ok'})],NOW)
        self.assertEqual(len(result['items']),250)
        self.assertEqual(len(result['sources']),1)
        self.assertEqual(result['retention_days'],14)
        self.assertEqual(result['max_articles_per_source'],250)

    def test_expired_items_and_removed_sources_are_excluded(self):
        s=src('A','https://example.com/feed.xml')
        other=src('B','https://example.net/feed.xml')
        previous={'items':[item(s,'expired',age_hours=24*15),item(other,'removed',age_hours=1),item(s,'kept',age_hours=1)]}
        result=b.build_snapshot([s],previous,[([],{'status':'error','error':'offline'})],NOW)
        self.assertEqual([x['id'] for x in result['items']],['kept'])
        self.assertEqual(result['sources'][0]['status'],'error')

    def test_new_and_old_feed_items_merge(self):
        s=src('A','https://example.com/feed.xml')
        previous={'items':[item(s,'older',age_hours=20)]}
        result=b.build_snapshot([s],previous,[([item(s,'newer')],{'status':'ok'})],NOW)
        self.assertEqual(len(result['items']),2)
        self.assertEqual(result['sources'][0]['count'],2)

    def test_undated_uses_first_seen_for_expiry(self):
        s=src('A','https://example.com/feed.xml')
        old=item(s,'undated',dated=False)
        old['first_seen']=(NOW-dt.timedelta(days=16)).isoformat()
        result=b.build_snapshot([s],{'items':[old]},[([],{'status':'error'})],NOW)
        self.assertEqual(result['items'],[])
        result=b.build_snapshot([s],{},[([item(s,'new-undated',dated=False)],{'status':'ok'})],NOW)
        self.assertIsNone(result['items'][0]['date'])
        self.assertEqual(result['items'][0]['first_seen'],NOW.isoformat())

    def test_global_duplicate_does_not_lose_cross_source_trending(self):
        a=src('A','https://example.com/feed.xml');c=src('C','https://example.net/feed.xml')
        shared='https://example.org/shared-story'
        first=item(a,'abc',url=shared);second=item(c,'def',url=shared)
        # Fixed timestamp and current time are allowed to differ for trend
        # calculations in the test; use NOW based on runtime clock.
        live=dt.datetime.now(UTC)
        first['date']=(live-dt.timedelta(hours=1)).isoformat()
        second['date']=(live-dt.timedelta(hours=1)).isoformat()
        result=b.build_snapshot([a,c],{},[([first],{'status':'ok'}),([second],{'status':'ok'})],live)
        self.assertEqual(len(result['items']),1)
        self.assertEqual(len(result['trending']),1)
        self.assertEqual(result['items'][0]['trend_sources'],2)

    def test_original_source_validation_rejects_private_hosts(self):
        for url in ['http://example.com/feed','https://localhost/feed','https://127.0.0.1/private','https://192.168.1.1/feed']:
            with self.subTest(url=url),self.assertRaises(ValueError):
                feedlib.normalize_source({'name':'Test','url':url})

    def test_output_and_original_design_contract(self):
        html=(ROOT/'site'/'index.html').read_text(encoding='utf-8')
        for marker in ['NEON FREQUENCY','Community chatter','My Mix','soc-news-saved-records-v1','soc-news-watch-v1','PROFILE BACKUP','./data/feed.json']:
            self.assertIn(marker,html)
        for old_route in ['/api/feed','/api/refresh','/api/sources','/api/me']:
            self.assertNotIn(old_route,html)
        payload=json.loads((ROOT/'site'/'data'/'feed.json').read_text())
        self.assertIsInstance(payload['items'],list)


if __name__=='__main__': unittest.main(verbosity=2)
