"""Behavioral tests; network/model/SMTP calls are mocked, no real emails."""

from datetime import datetime, timezone
from email import policy
from email.parser import BytesParser
import importlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
digest = importlib.import_module("digest")
trending = importlib.import_module("trending")

NOW = datetime(2026, 12, 1, 8, tzinfo=timezone.utc)
PROFILES = digest.read_profiles(digest.ROOT / "templates/profiles.json")


def snapshot():
    return {"period": "weekly", "source_count": 3, "warnings": [],
            "source": {"kind": "github", "transport": "network", "url": "https://github.com/trending?since=weekly",
                       "source_updated_at": None, "retrieved_at": trending.iso(NOW)},
            "projects": [trending.project("fixture/video-skill", 2, 'Video skill <script>alert("x")</script>'),
                         trending.project("fixture/audit", 5, "Security code review"),
                         trending.project("fixture/app", 9, "React frontend") ]}


def smtp_env():
    return {"SMTP_HOST": "smtp.example.invalid", "SMTP_USERNAME": "sender@example.invalid",
            "SMTP_PASSWORD": "fixture-secret", "MAIL_TO": "reader@example.invalid"}


class DigestTests(unittest.TestCase):
    def test_beijing_clock_crosses_day_boundary_and_handles_missing_time(self):
        self.assertEqual(digest.clock_text("2026-12-01T20:30:00+00:00"), "2026-12-02 04:30:00 北京时间")
        self.assertEqual(digest.clock_text(None), "来源未提供")

    def test_clock_works_with_ascii_only_locale_formatter(self):
        # Reproduce Windows 3.10 strftime rejecting a localized format string,
        # even when the process stdout itself is UTF-8.
        class LocaleDate:
            def astimezone(self, tz):
                return self

            def strftime(self, fmt):
                fmt.encode("ascii")
                return "2026-12-01 16:00:00"

        with patch.object(trending, "timestamp", return_value=LocaleDate()):
            self.assertEqual(digest.clock_text("fixture"), "2026-12-01 16:00:00 北京时间")

    def test_four_templates_are_disabled_and_distinct(self):
        self.assertEqual(len(PROFILES), 4)
        self.assertTrue(all(not p["enabled"] for p in PROFILES.values()))
        self.assertEqual(len({p["cron_utc"] for p in PROFILES.values()}), 4)

    def test_interest_filters_and_preserved_rank(self):
        expected = {"weekly-video": [2], "weekly-security": [5], "weekly-skills": [2]}
        for key, ranks in expected.items():
            data = digest.prepare(snapshot(), PROFILES[key], NOW)
            self.assertEqual([r["rank"] for r in data["projects"]], ranks)

    def test_wrong_period_fails(self):
        with self.assertRaises(ValueError):
            digest.prepare(snapshot(), PROFILES["daily-dev"], NOW)

    def test_html_escapes_source_text_and_keeps_unknown_stars(self):
        data = digest.prepare(snapshot(), PROFILES["weekly-skills"], NOW)
        subject, text, html = digest.render(data, PROFILES["weekly-skills"], NOW)
        self.assertIn("2026-12-01", subject)
        self.assertIn("原榜 #2", text)
        self.assertIn("累计 Star 未知", text)
        self.assertIn("&lt;script&gt;", html)
        self.assertNotIn('<script>', html)
        self.assertIn("未调用模型", text)

    def test_preview_eml_contains_no_real_addresses_or_passwords(self):
        data = digest.prepare(snapshot(), PROFILES["weekly-skills"], NOW)
        msg = digest.make_message(*digest.render(data, PROFILES["weekly-skills"], NOW))
        raw = msg.as_bytes()
        parsed = BytesParser(policy=policy.default).parsebytes(raw)
        self.assertEqual(parsed["To"], "preview@example.invalid")
        self.assertEqual(parsed.get_body(preferencelist=("html",)).get_content_type(), "text/html")
        self.assertNotIn(b"fixture-secret", raw)

    def test_stale_unknown_or_future_mirrors_cannot_send(self):
        data = snapshot()
        self.assertFalse(digest.unsafe_snapshot(data, NOW))
        data["source"].update(kind="rss", source_updated_at="2026-11-20T00:00:00+00:00")
        self.assertTrue(digest.unsafe_snapshot(data, NOW))
        data["source"]["source_updated_at"] = None
        self.assertTrue(digest.unsafe_snapshot(data, NOW))
        data["source"]["source_updated_at"] = "2026-12-10T00:00:00+00:00"
        self.assertTrue(digest.unsafe_snapshot(data, NOW))

    def test_smtp_config_and_header_injection_rejection(self):
        env = smtp_env()
        self.assertEqual(digest.smtp_settings(env)["port"], 465)
        env["SMTP_MODE"] = "plain"
        with self.assertRaises(ValueError):
            digest.smtp_settings(env)
        with self.assertRaises(ValueError):
            digest.addresses("reader@example.invalid\nBcc: bad@example.invalid")

    def test_ssl_authenticates_and_sends_multipart_message(self):
        settings = digest.smtp_settings(smtp_env())
        with patch.object(digest.smtplib, "SMTP_SSL") as factory:
            client = factory.return_value.__enter__.return_value
            client.send_message.return_value = {}
            digest.send("Test", "Text", "<p>HTML</p>", settings)
            client.login.assert_called_once_with(settings["username"], settings["password"])
            message = client.send_message.call_args.args[0]
            self.assertEqual(message["To"], "reader@example.invalid")
            self.assertTrue(message.is_multipart())

    def test_starttls_precedes_credentials(self):
        env = smtp_env()
        env["SMTP_MODE"] = "starttls"
        with patch.object(digest.smtplib, "SMTP") as factory:
            client = factory.return_value.__enter__.return_value
            client.send_message.return_value = {}
            digest.send("Test", "Text", "<p>HTML</p>", digest.smtp_settings(env))
            names = [c[0] for c in client.method_calls]
            self.assertLess(names.index("starttls"), names.index("login"))

    def test_smtp_errors_hide_sensitive_response_and_do_not_retry(self):
        settings = digest.smtp_settings(smtp_env())
        with patch.object(digest.smtplib, "SMTP_SSL", side_effect=RuntimeError(settings["password"])) as factory:
            with self.assertRaises(ValueError) as raised:
                digest.send("Test", "Text", "HTML", settings)
            self.assertNotIn(settings["password"], str(raised.exception))
            factory.assert_called_once()

    def test_partial_recipient_rejection_is_failure(self):
        with patch.object(digest.smtplib, "SMTP_SSL") as factory:
            client = factory.return_value.__enter__.return_value
            client.send_message.return_value = {"fixture": (550, b"rejected")}
            with self.assertRaises(ValueError):
                digest.send("Test", "Text", "HTML", digest.smtp_settings(smtp_env()))

    def test_scheduled_disabled_templates_do_not_fetch_or_send(self):
        with patch.object(digest, "collect") as collect, patch.object(digest, "send") as send:
            self.assertEqual(digest.main(["--scheduled-cron", PROFILES["weekly-skills"]["cron_utc"], "--send"]), 0)
            collect.assert_not_called()
            send.assert_not_called()

    def test_enabled_schedule_routes_only_matching_template(self):
        profiles = json.loads(json.dumps(PROFILES))
        profiles["weekly-skills"]["enabled"] = True
        with tempfile.TemporaryDirectory() as td:
            config = Path(td) / "profiles.json"
            config.write_text(json.dumps(profiles), encoding="utf-8")
            with patch.object(digest, "collect", return_value=snapshot()) as collect, patch.object(digest, "send") as send:
                result = digest.main(["--config", str(config), "--scheduled-cron", profiles["weekly-skills"]["cron_utc"],
                                      "--output-dir", str(Path(td) / "out")])
                self.assertEqual(result, 0)
                self.assertEqual(collect.call_args.args[0]["title"], profiles["weekly-skills"]["title"])
                collect.assert_called_once()
                send.assert_not_called()

    def test_offline_preview_is_network_free_and_never_sends(self):
        with tempfile.TemporaryDirectory() as td:
            inp = Path(td) / "input.json"
            inp.write_text(json.dumps(snapshot()), encoding="utf-8")
            with patch.object(digest, "collect") as collect, patch.object(digest, "send") as send:
                result = digest.main(["--input-json", str(inp), "--output-dir", str(Path(td) / "out")])
                self.assertEqual(result, 0)
                self.assertEqual(len(list(Path(td).rglob("*.eml"))), 1)
                collect.assert_not_called()
                send.assert_not_called()
                with patch("sys.stderr"):
                    self.assertEqual(digest.main(["--input-json", str(inp), "--send"]), 1)

    def test_ai_only_replaces_summary_not_rank_or_url(self):
        data = digest.prepare(snapshot(), PROFILES["weekly-skills"], NOW)
        content = json.dumps({"summaries": [{"repository": "fixture/video-skill", "summary_zh": "制作视频的技能。"}]})
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps({"choices": [{"message": {"content": content}}]}).encode()
        with patch.object(digest, "urlopen", return_value=response):
            digest.summarize(data, {"LLM_API_KEY": "fixture-key", "LLM_MODEL": "fixture-model", "LLM_BASE_URL": ""})
        row = data["projects"][0]
        self.assertEqual(row["summary_zh"], "制作视频的技能。")
        self.assertEqual(row["rank"], 2)
        self.assertEqual(row["url"], "https://github.com/fixture/video-skill")

    def test_ai_invalid_ids_fail_without_partial_summaries(self):
        data = digest.prepare(snapshot(), PROFILES["weekly-skills"], NOW)
        content = '{"summaries":[{"repository":"other/repo","summary_zh":"untrusted"}]}'
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps({"choices": [{"message": {"content": content}}]}).encode()
        with patch.object(digest, "urlopen", return_value=response):
            with self.assertRaises(ValueError):
                digest.summarize(data, {"LLM_API_KEY": "fixture-key", "LLM_MODEL": "fixture-model"})
        self.assertNotIn("summary_zh", data["projects"][0])


if __name__ == "__main__":
    unittest.main()
