"""Synthetic fixtures only: no invented fixture project is a real ranking."""

from argparse import Namespace
from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("trending", Path(__file__).parents[1] / "scripts/trending.py")
trending = importlib.util.module_from_spec(spec)
spec.loader.exec_module(trending)

HTML = '''<html><article class="Box-row"><h2><a href="/fixture/alpha-skill">alpha</a></h2>
<p>Video &amp; animation skill</p><a href="/fixture/alpha-skill/stargazers">1,234</a>
<span itemprop="programmingLanguage">Python</span><span>98 stars this week</span></article>
<article class="Box-row"><h2><a href="/fixture/beta">beta</a></h2><p>React frontend</p>
<a href="/fixture/beta/stargazers">0</a><span>120 stars this week</span></article>
<article class="Box-row"><h2><a href="/fixture/gamma">gamma</a></h2><p>A game</p></article></html>'''
RSS = '''<rss><channel><title>GitHub Weekly Trending Repositories</title>
<pubDate>Sat, 28 Nov 2026 08:37:38 GMT</pubDate>
<item><link>https://github.com/fixture/alpha-skill</link><description><![CDATA[Video skill<p>Full README ignored</p>]]></description></item>
<item><link>https://evil.example/fixture/other</link></item>
<item><link>https://github.com/fixture/alpha-skill</link></item>
<item><link>https://github.com/fixture/beta</link><description>Frontend</description></item>
</channel></rss>'''


class TrendingTests(unittest.TestCase):
    def test_github_preserves_order_and_distinguishes_zero_from_missing(self):
        rows, updated = trending.parse_github(HTML, "weekly")
        self.assertIsNone(updated)
        self.assertEqual([r["rank"] for r in rows], [1, 2, 3])
        self.assertEqual([r["stars_total"] for r in rows], [1234, 0, None])
        self.assertEqual([r["stars_in_period"] for r in rows], [98, 120, None])
        self.assertEqual(rows[0]["description"], "Video & animation skill")

    def test_rss_deduplicates_and_rejects_external_links(self):
        rows, updated = trending.parse_rss(RSS, "weekly")
        self.assertEqual(len(rows), 2)
        self.assertEqual(updated, "2026-11-28T08:37:38+00:00")
        self.assertEqual(rows[0]["description"], "Video skill")
        self.assertTrue(all(r["stars_total"] is None and r["stars_in_period"] is None for r in rows))

    def test_wrong_period_and_block_pages_fail(self):
        with self.assertRaises(trending.SourceError):
            trending.parse_rss(RSS, "monthly")
        with self.assertRaises(trending.SourceError):
            trending.parse_github("<html>Access denied</html>", "weekly")

    def test_real_feed_description_wrapped_in_paragraph(self):
        wrapped = RSS.replace('Video skill<p>Full README ignored</p>', '<p>Video &amp; animation skill</p><hr><p>README ignored</p>')
        rows, _ = trending.parse_rss(wrapped, "weekly")
        self.assertEqual(rows[0]["description"], "Video & animation skill")

    def test_filter_keeps_source_rank(self):
        rows, _ = trending.parse_github(HTML, "weekly")
        chosen, count = trending.select(rows, ["frontend", "game"], False, 1)
        self.assertEqual(count, 2)
        self.assertEqual(chosen[0]["rank"], 2)
        skills, _ = trending.select(rows, [], True, 10)
        self.assertEqual([r["rank"] for r in skills], [1])

    def test_old_snapshot_and_local_input_are_disclosed(self):
        source = {"kind": "rss", "transport": "local-file", "source_updated_at": "2026-11-28T08:37:38+00:00"}
        warnings = trending.freshness(source, datetime(2026, 12, 1, tzinfo=timezone.utc), 48)
        self.assertTrue(any("do not present it as current" in w for w in warnings))
        self.assertTrue(any("original retrieval time is unknown" in w for w in warnings))

    def test_fallback_records_first_source_failure(self):
        args = Namespace(input=None, source="auto", period="weekly", timeout=1)
        with patch.object(trending, "fetch", side_effect=[trending.SourceError("blocked"), RSS]):
            rows, source, attempts = trending.load(args, datetime.now(timezone.utc))
        self.assertEqual(len(rows), 2)
        self.assertEqual(source["kind"], "rss")
        self.assertEqual(attempts[0]["source"], "github")

    def test_enrichment_does_not_invent_period_gain(self):
        rows, _ = trending.parse_rss(RSS, "weekly")
        with patch.object(trending, "fetch", side_effect=[json.dumps({"stargazers_count": 42}), trending.SourceError("rate limited")]):
            warnings = trending.enrich(rows, 1)
        self.assertEqual(rows[0]["stars_total"], 42)
        self.assertIsNone(rows[0]["stars_in_period"])
        self.assertIsNone(rows[1]["stars_total"])
        self.assertTrue(any("rate limited" in w for w in warnings))

    def test_cli_offline_output_and_overwrite_protection(self):
        with tempfile.TemporaryDirectory() as temp:
            source, output = Path(temp) / "sample.xml", Path(temp) / "result.json"
            source.write_text(RSS, encoding="utf-8")
            args = ["--input", str(source), "--source", "rss", "--output", str(output)]
            self.assertEqual(trending.main(args), 0)
            data = json.loads(output.read_text(encoding="utf-8"))
            self.assertIsNone(data["source"]["retrieved_at"])
            with patch("sys.stderr"):
                self.assertEqual(trending.main(args), 1)
            self.assertEqual(data, json.loads(output.read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()
