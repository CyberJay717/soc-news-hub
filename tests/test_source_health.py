"""No-network acceptance tests for seven-day source collection observability."""
import datetime as dt
import json
import sys
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import source_health as h
import build_feed as feed
import feedlib

NOW=dt.datetime(2026,12,3,19,0,tzinfo=dt.timezone.utc)


def sample(status="ok",failures=0,health="healthy",**overrides):
    src=feedlib.normalize_source({"name":"Test News","type":"News","url":"https://example.org/feed.xml"})
    data={**src,"status":status,"health":health,"last_checked":NOW.isoformat(),
          "last_success":NOW.isoformat() if status=="ok" else None,
          "consecutive_failures":failures,"fetched_items":8,
          "rejected_entries":0,"new_items":2,"count":12,"duplicate_items":1}
    data.update(overrides)
    return data


class HealthHistoryTests(unittest.TestCase):
    def test_first_check_is_not_invented_seven_day_uptime(self):
        result=h.update({},[sample()],NOW)
        record=result["sources"][0]
        self.assertEqual((record["attempts"],record["successful_checks"]),(1,1))
        self.assertEqual(record["success_rate"],100.0)
        self.assertEqual(record["last"]["new"],2)
        self.assertIsNone(record["alert"])
        self.assertEqual(len(record["checks"]),1)

    def test_three_failures_trigger_alert_then_success_recovers(self):
        previous={}
        for hour,status in [(0,"ok"),(1,"error"),(2,"error"),(3,"error")]:
            when=NOW+dt.timedelta(hours=hour)
            row=sample(status=status,failures=hour,
                       last_checked=when.isoformat(),error="HTTP 502: Bad Gateway")
            previous=h.update(previous,[row],when)
        last=previous["sources"][0]
        self.assertEqual(last["condition"],"failed")
        self.assertEqual(last["attempts"],4)
        self.assertEqual(last["successful_checks"],1)
        self.assertIn("Repeated fetch failures",last["alert"])
        when=NOW+dt.timedelta(hours=4)
        recovered=h.update(previous,[sample(last_checked=when.isoformat())],when)["sources"][0]
        self.assertTrue(recovered["recovered"])
        self.assertIsNone(recovered["alert"])
        self.assertEqual(recovered["consecutive_failures"],0)

    def test_deferred_rate_limit_does_not_count_as_attempt(self):
        prior=h.update({},[sample()],NOW)
        later=NOW+dt.timedelta(hours=1)
        paused=sample(status="rate_limited",failures=0,health="rate_limited",
                      error="Rate limited; waiting for upstream backoff",
                      last_checked=later.isoformat())
        result=h.update(prior,[paused],later)["sources"][0]
        self.assertEqual(result["checks"][-1][1],"backoff")
        self.assertEqual((result["attempts"],result["successful_checks"]),(1,1))
        self.assertEqual(result["success_rate"],100.0)

    def test_old_checks_retired_sources_and_future_entries_are_dropped(self):
        r=sample()
        entries=[[(NOW-dt.timedelta(days=8)).isoformat(),"error",0,0,0,0,0],
                 [(NOW-dt.timedelta(hours=2)).isoformat(),"ok",4,0,2,8,1],
                 [(NOW+dt.timedelta(days=1)).isoformat(),"ok",4,0,2,8,1]]
        prior={"sources":[{"id":r["id"],"checks":entries},{"id":"removed","checks":entries}]}
        new=h.update(prior,[r],NOW)
        self.assertEqual(len(new["sources"]),1)
        self.assertEqual(len(new["sources"][0]["checks"]),2)

    def test_unusable_entries_alert_is_not_an_http_error(self):
        prior={}
        for hour in range(3):
            when=NOW+dt.timedelta(hours=hour)
            current=sample(health="empty",fetched_items=0,rejected_entries=7,
                           last_checked=when.isoformat(),new_items=0,count=0)
            prior=h.update(prior,[current],when)
        current=prior["sources"][0]
        self.assertEqual(current["condition"],"degraded")
        self.assertIn("none were usable",current["alert"])

    def test_single_502_is_only_degraded_not_persistent_alert(self):
        record=h.update({},[sample(status="error",failures=1,error="HTTP 502: Bad Gateway")],NOW)["sources"][0]
        self.assertEqual(record["condition"],"degraded")
        self.assertIsNone(record["alert"])

    def test_snapshot_quality_counters_keep_article_contract(self):
        src=feedlib.normalize_source({"name":"Other","type":"News","url":"https://example.org/other.xml"})
        date=(NOW-dt.timedelta(hours=1)).isoformat()
        def article(id,url):
            return {"id":id,"title":"Technical advisory","url":url,"source":src["name"],
                    "source_id":src["id"],"type":"News","summary":"Detailed issue",
                    "date":date,"topics":["General"]}
        a=article("a","https://example.org/news/a")
        twin=article("a2","https://example.org/news/a")
        b=article("b","https://example.org/news/b")
        old={"items":[a]}
        snapshot=feed.build_snapshot([src],old,[([a,twin,b],{"status":"ok","rejected_entries":1})],NOW)
        record=snapshot["sources"][0]
        self.assertEqual(record["count"],2)
        self.assertEqual(record["fetched_items"],3)
        self.assertEqual(record["accepted_items"],3)
        self.assertEqual(record["new_items"],1)
        self.assertEqual(record["duplicate_items"],1)
        self.assertEqual(record["rejected_entries"],1)

    def test_existing_dashboard_and_privacy_contract_untouched(self):
        html=(ROOT/"site/index.html").read_text(encoding="utf-8")
        for marker in ('7-DAY COLLECTION DIAGNOSTICS','source-health.json',
                       'soc-news-saved-records-v1','data-view="Research"',
                       'data-view="Community"','My Mix'):
            self.assertIn(marker,html)
        schema=json.loads((ROOT/"site/data/source-health.json").read_text(encoding="utf-8"))
        self.assertIsInstance(schema["sources"],list)


if __name__=="__main__":
    unittest.main()
