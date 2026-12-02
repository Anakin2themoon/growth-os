import json
import unittest

from growth import seo
from tools import indexnow_submit, seo_audit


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


if __name__ == "__main__":
    unittest.main()
