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
        self.assertEqual(len(values),34)
        self.assertEqual(sum(s['type']=='Community' for s in values),15)
        self.assertTrue(all(len(s['id'])==16 for s in values))

    def test_professional_source_expansion_and_stable_existing_ids(self):
        values=b.load_sources()
        counts={kind:sum(s['type']==kind for s in values) for kind in ('News','Advisory','Community','Research')}
        self.assertEqual(counts, {'News':8,'Advisory':4,'Community':15,'Research':7})
        self.assertEqual(values[0]['id'],'9676afaed1a7332b')
        self.assertEqual(values[8]['id'],'d39cd672fa0c156e')
        self.assertEqual(values[18]['id'],'806000d03d7d1410')
        self.assertEqual(len({s['id'] for s in values}),34)

    def test_huntress_cybersecurity_blog_configured(self):
        sources=b.load_sources()
        huntress=next(s for s in sources if s['name']=='Huntress Cybersecurity Blog')
        self.assertEqual(huntress['type'],'Research')
        self.assertEqual(huntress['url'],'https://www.huntress.com/blog/rss.xml')
        self.assertEqual(huntress['id'],'d90e44ad7d8b72b4')

    def test_research_source_records_and_nav(self):
        source=feedlib.normalize_source({'name':'Independent Research','type':'Research','url':'https://example.org/research.xml'})
        self.assertEqual(source['type'],'Research')
        article=item(source,'example')
        feed=b.build_snapshot([source],{},[([article],{'status':'ok'})],NOW)
        self.assertEqual(feed['items'][0]['type'],'Research')
        html=(ROOT/'site'/'index.html').read_text(encoding='utf-8')
        self.assertIn('data-view="Research"',html)
        self.assertIn("'Research':['THREAT RESEARCH'",html)
        self.assertIn("x.type==='News'||x.type==='Research'",html)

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

    def test_stable_existing_ids_after_community_expansion(self):
        values=b.load_sources()
        self.assertEqual(values[8]['name'],'Hacker News — Cybersecurity')
        self.assertEqual(values[8]['id'],'d39cd672fa0c156e')
        self.assertIn('Lemmy — BlueTeamSec', {s['name'] for s in values})

    def test_transient_fetch_retries_then_returns_success(self):
        from unittest.mock import patch
        source=feedlib.normalize_source({'name':'Example','type':'Community','url':'https://example.com/feed'})
        failures=[([],{'status':'error','error':'HTTP 502: Bad Gateway'}),
                  ([],{'status':'ok','count':0,'health':'empty'})]
        delays=[]
        with patch.object(b.feedlib,'fetch',side_effect=failures) as mocked:
            result=b.collect_source(source,{},NOW,sleeper=delays.append)
        self.assertEqual(result[1]['status'],'ok')
        self.assertEqual(mocked.call_count,2)
        self.assertEqual(delays,[0.5])

    def test_429_not_retried(self):
        from unittest.mock import patch
        source=feedlib.normalize_source({'name':'Example','type':'Community','url':'https://example.com/feed'})
        with patch.object(b.feedlib,'fetch',return_value=([],{'status':'rate_limited'})) as mocked:
            res=b.collect_source(source,{},NOW,sleeper=lambda _:None)
        self.assertEqual(res[1]['status'],'rate_limited')
        self.assertEqual(mocked.call_count,1)

    def test_hacker_news_fallback_preserves_source_id(self):
        from unittest.mock import patch
        hn=next(s for s in b.load_sources() if s['name']=='Hacker News — Cybersecurity')
        fallback=([item(hn,'hn-fallback')], {'status':'ok','fetch_method':'hn_algolia_fallback'})
        with patch.object(b.feedlib,'fetch',return_value=([],{'status':'error','error':'HTTP 502: Bad Gateway'})) as first, patch.object(b.hn_fallback,'fetch',return_value=fallback) as second:
            result=b.collect_source(hn,{},NOW,sleeper=lambda _:None)
        self.assertEqual(first.call_count,3)
        self.assertEqual(second.call_count,1)
        self.assertEqual(result[0][0]['source_id'],hn['id'])

    def test_source_failure_streak_and_recovery(self):
        s=src('A','https://example.com/feed.xml')
        prev={'sources':[{'id':s['id'],'consecutive_failures':2,'last_success':NOW.isoformat()}]}
        result=b.build_snapshot([s],prev,[([] ,{'status':'error','error':'HTTP 502: Bad Gateway'})],NOW)
        self.assertEqual(result['sources'][0]['consecutive_failures'],3)
        self.assertEqual(result['sources'][0]['last_success'],NOW.isoformat())
        recovered=b.build_snapshot([s],result,[([],{'status':'ok','fetch_method':'rss'})],NOW)
        self.assertEqual(recovered['sources'][0]['consecutive_failures'],0)

    def test_hn_eligibility_is_narrow(self):
        import hn_fallback
        hn=next(s for s in b.load_sources() if s['name']=='Hacker News — Cybersecurity')
        self.assertTrue(hn_fallback.eligible(hn))
        self.assertFalse(hn_fallback.eligible({'url':'https://hnrss.org/newest?q=python','type':'Community'}))

    def test_output_and_original_design_contract(self):
        html=(ROOT/'site'/'index.html').read_text(encoding='utf-8')
        for marker in ['NEON FREQUENCY','Community chatter','My Mix','soc-news-saved-records-v1','soc-news-watch-v1','PROFILE BACKUP','./data/feed.json']:
            self.assertIn(marker,html)
        for old_route in ['/api/feed','/api/refresh','/api/sources','/api/me']:
            self.assertNotIn(old_route,html)
        payload=json.loads((ROOT/'site'/'data'/'feed.json').read_text())
        self.assertIsInstance(payload['items'],list)


if __name__=='__main__': unittest.main(verbosity=2)
