import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'scripts'))
import build_feed as b

NOW = datetime(2026, 11, 10, 13, 0, tzinfo=timezone.utc)
SOURCE = {'id': 'test', 'name': 'Test Source', 'category': 'News', 'enabled': True}


class FeedParserTests(unittest.TestCase):
    def test_rss(self):
        payload = b'''<rss version="2.0"><channel><item><title>Test &amp; Learn</title>
        <link>https://example.org/alert?utm_source=test</link><description>&lt;b&gt;Patch&lt;/b&gt; now</description>
        <pubDate>Tue, 10 Nov 2026 12:00:00 GMT</pubDate></item></channel></rss>'''
        found = b.parse_feed(payload, SOURCE, NOW)
        self.assertEqual(1, len(found))
        self.assertEqual('Test & Learn', found[0]['title'])
        self.assertEqual('Patch now', found[0]['summary'])

    def test_atom(self):
        payload = b'''<feed xmlns="http://www.w3.org/2005/Atom"><entry>
        <title>Updated toolkit</title><link href="https://example.org/post" rel="alternate" />
        <updated>2026-11-10T10:00:00Z</updated><summary>Useful update</summary></entry></feed>'''
        found = b.parse_feed(payload, SOURCE, NOW)
        self.assertEqual(1, len(found))
        self.assertEqual('Updated toolkit', found[0]['title'])

    def test_retention_deduplication_and_source_limits(self):
        first = {'title': 'Title', 'url': 'https://example.org/item?utm_source=ad',
                 'published_at': NOW.isoformat(), 'source_id': 'test', 'summary': ''}
        second = dict(first, url='https://example.org/item')
        old = dict(first, url='https://example.org/old',
                   published_at=(NOW - timedelta(days=15)).isoformat())
        found = b.curated_archive([first, old], [second], [SOURCE], NOW)
        self.assertEqual(1, len(found))
        self.assertEqual('https://example.org/item', found[0]['url'])

    def test_rejects_unsafe_urls(self):
        for url in ['javascript:alert(1)', 'http://example.org', 'https://127.0.0.1/x',
                    'https://localhost/feed', 'https://me:secret@example.org/feed']:
            self.assertIsNone(b.valid_web_url(url))
        self.assertEqual('https://example.org/feed', b.valid_web_url('https://example.org/feed'))


if __name__ == '__main__':
    unittest.main()
