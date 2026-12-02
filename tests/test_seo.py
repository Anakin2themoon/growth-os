import json
import unittest

from growth import seo
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

from tools import ai_citation_sampler as sampler, indexnow_submit, seo_audit


class SeoToolTests(unittest.TestCase):
    def test_page_state_tracks_real_changes(self):
        state, changed, removed = seo.page_state({"https://a/x": "1", "https://a/y": "2"}, {}, "2026-01-01")
        self.assertEqual((sorted(changed), removed), (["https://a/x", "https://a/y"], []))
        later, changed, removed = seo.page_state({"https://a/x": "1", "https://a/z": "3"}, state, "2026-02-01")
        self.assertEqual(later["https://a/x"]["lastmod"], "2026-01-01")
        self.assertEqual(later["https://a/z"]["lastmod"], "2026-02-01")
        self.assertEqual((changed, removed), (["https://a/z"], ["https://a/y"]))

    def test_robots_groups_and_engine_rules(self):
        text = seo.robots_txt("https://a.example", ["/auth/"], ["item&utm_source"])
        groups = seo_audit.robots_groups(text)
        for bot in ("googlebot", "bingbot", "yandexbot", "applebot", "oai-searchbot", "*"):
            self.assertIn(bot, groups)
            self.assertFalse(seo_audit.blocks_root(groups[bot]))
        self.assertIn(("clean-param", "item&utm_source"), groups["yandexbot"])
        self.assertNotIn(("clean-param", "item&utm_source"), groups["googlebot"])
        self.assertTrue(seo_audit.blocks_root(seo_audit.robots_groups("User-agent: *\nDisallow: /\n")["*"]))

    def test_indexnow_payload(self):
        sent = []

        class Response:
            status = 202
            def __enter__(self): return self
            def __exit__(self, *args): return False

        def opener(request, timeout):
            sent.append(json.loads(request.data))
            return Response()

        result = indexnow_submit.submit("https://a.example", "key12345", ["https://a.example/en/home"], opener=opener)
        self.assertEqual(result, [(202, 1)])
        self.assertEqual(sent[0]["keyLocation"], "https://a.example/key12345.txt")
        self.assertEqual(sent[0]["host"], "a.example")

    def test_icons_and_social_tags(self):
        site = {"brand": {"name": "Example"}, "default_locale": "en",
                "theme": {"primary": "#123456", "background": "#ffffff", "accent": "#abcdef"}}
        files = seo.icon_files(site)
        self.assertEqual(set(files), set(seo.ICON_FILES))
        self.assertTrue(files["icons/icon-512.png"].startswith(b"\x89PNG"))
        self.assertEqual(json.loads(files["site.webmanifest"])["start_url"], "/en/home")
        tags = seo.social_tags(title="T", description="D", url="https://a/en/x", locale="ar",
                               locales=["ar", "en"], brand="B", image="https://a/i.webp")
        self.assertIn('content="ar_AR"', tags)
        self.assertIn('og:locale:alternate" content="en_US"', tags)
        self.assertIn('twitter:card" content="summary_large_image"', tags)

    def test_citation_sampler_plan_api_and_manual_sheet(self):
        queue = [{"locale": "kk", "answer_id": "a1", "question": "Q1", "target_url": "https://a.example/kk/x#answer-a1"},
                 {"locale": "vi", "answer_id": "a2", "question": "Q2", "target_url": "https://a.example/vi/y#answer-a2"}]
        plan = [{"engine": "openai", "market": "KZ", "locales": ["kk"]},
                {"engine": "gemini", "market": "VN", "locales": ["vi"]}]
        fake = {"openai": (lambda q, m, l: ("answer", ["https://a.example/kk/x", "ftp://bad"]), ("OPENAI_API_KEY",)),
                "gemini": (lambda q, m, l: (_ for _ in ()).throw(TimeoutError("slow")), ("GEMINI_API_KEY",))}
        with patch.dict(sampler.PROVIDERS, fake), patch.dict(os.environ, {"OPENAI_API_KEY": "k", "GEMINI_API_KEY": "k"}):
            records, skipped, _ = sampler.run(queue, plan, None, 4, 0)
        self.assertEqual(skipped, set())
        self.assertEqual([r["status"] for r in records], ["answer", "failed"])
        self.assertEqual(records[0]["cited_urls"], ["https://a.example/kk/x"])
        self.assertEqual(records[0]["market"], "KZ")
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(sampler.run(queue, plan, ["openai"], 4, 0), ([], {"openai"}, {}))
        with tempfile.TemporaryDirectory() as temp:
            sheet = Path(temp) / "sheet.csv"
            sampler.manual_sheet(queue, plan, None, 4, sheet)
            text = sheet.read_text(encoding="utf-8-sig")
            self.assertIn("chatgpt.com/?hints=search&q=Q1", text)
            lines = text.splitlines()
            self.assertTrue(lines[1].endswith(",,,,"))
            lines[1] = lines[1][:-4] + ",2026-12-02T09:00:00+08:00,answer,https://a.example/kk/x,"
            sheet.write_text("\n".join(lines), encoding="utf-8-sig")
            imported = sampler.from_sheet(sheet)
        self.assertEqual(len(imported), 1)
        self.assertEqual(imported[0]["cited_urls"], ["https://a.example/kk/x"])


if __name__ == "__main__":
    unittest.main()
