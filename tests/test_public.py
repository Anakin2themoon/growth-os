import base64
import hashlib
import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit

from growth.google_login import GoogleLogin
from growth.packages import read_package
from growth.public import PublicHandler, StaffHandler, TENANT, catalog_categories, procurement_process
from growth.search_content import load_search_content, load_webmaster_verification, search_settings
from growth.server import PreviewServer
from growth.store import Store


class PublicTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = Store(Path(temp.name) / "inbox.sqlite")
        self.store.ensure_public_inbox(TENANT, "generic-demo")
        _, data, _, _ = read_package(Path("examples/generic-demo.zip").read_bytes())
        data["questions"] = []
        self.release = SimpleNamespace(site="generic-demo",locales=("en","zh"),data=data,
                                       pages={"home","privacy","catalog","contact","resources"},items={"sample-item"},
                                       markets=set(),figures={},contact_only=False)
        self.server = self.listen(PublicHandler)
        self.server.origin = "https://example.invalid"
        self.server.host = "example.invalid"
        self.server.indexable = True
        self.server.login = GoogleLogin(self.store,self.server.origin,"fixture","fixture")

    def listen(self, handler):
        server = PreviewServer(("127.0.0.1",0),handler)
        server.store, server.release, server.inbox_tenant = self.store,self.release,TENANT
        worker = threading.Thread(target=server.serve_forever,daemon=True)
        worker.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server

    def call(self, method, path, *, server=None, body=None, **headers):
        server = server or self.server
        request = http.client.HTTPConnection("127.0.0.1",server.server_port,timeout=5)
        headers.setdefault("Host",getattr(server,"host",f"127.0.0.1:{server.server_port}"))
        try:
            request.request(method,path,body,headers)
            response = request.getresponse()
            return response.status,dict(response.getheaders()),response.read().decode()
        finally:
            request.close()

    def test_public_pages_exclude_preview_routes(self):
        for path in ("/admin","/preview/generic-demo/en/home","/en/item","/en/terms"):
            self.assertEqual(self.call("GET",path)[0],404)
        status, headers, html = self.call("GET","/en/home")
        self.assertEqual(status,200)
        self.assertNotIn("X-Robots-Tag",headers)
        self.assertNotIn("Draft content",html)
        self.assertIn('hreflang="zh"',html)
        self.assertIn('href="https://example.invalid/en/home"',html)
        self.assertEqual(self.call("GET","/en/rfq")[1]["X-Robots-Tag"],"noindex, nofollow")
        self.assertIn("Sign in with Google",self.call("GET","/en/rfq")[2])

    def test_restricted_locale_excludes_untranslated_routes(self):
        self.release.contact_only = True
        self.release.data["site"]["search_only_locales"] = ["zh"]
        self.release.data["search"] = {"zh": {"home": {"title": "已翻译"}}}
        self.assertEqual(self.call("GET", "/zh/detail/sample-item")[0], 404)
        self.assertEqual(self.call("GET", "/zh/catalog")[0], 404)
        self.assertEqual(self.call("GET", "/zh/home")[0], 200)
        status, _, html = self.call("GET", "/en/catalog")
        self.assertEqual(status, 200)
        self.assertNotIn('hreflang="zh"', html)
        self.assertIn('<details class="languages"><summary aria-label="Choose language · English">English</summary>', html)
        self.assertIn('<nav class="language-options" aria-label="Choose language">', html)
        self.assertIn('<a lang="en" aria-current="page" href="/en/catalog">English</a>', html)
        self.assertEqual(html.count('aria-current="page"'), 1)
        self.assertIn('href="/zh/home">中文', html)
        _, _, home = self.call("GET", "/en/home")
        self.assertIn('hreflang="zh" href="https://example.invalid/zh/home"', home)
        self.assertNotIn('/zh/detail/sample-item', self.call("GET", "/zh/home")[2])

    def test_google_state_verified_email_and_inbox(self):
        _, headers, _ = self.call("GET","/auth/google/start?locale=en&item=sample-item")
        oauth = parse_qs(urlsplit(headers["Location"]).query)
        state = oauth["state"][0]
        flow_cookie = headers["Set-Cookie"].split(";")[0]
        self.assertEqual(oauth["code_challenge_method"],["S256"])
        self.assertIn("Secure",headers["Set-Cookie"])
        callback = "/auth/google/callback?" + urlencode(dict(code="fixture",state=state))
        self.assertEqual(self.call("GET",callback)[0],400)
        with patch.object(GoogleLogin,"verified_identity",return_value=("buyer@example.invalid","buyer-subject")):
            status, headers, _ = self.call("GET",callback,Cookie=flow_cookie)
            self.assertEqual(status,303)
            self.assertEqual(headers["Location"],"/en/rfq?item=sample-item")
        self.assertEqual(self.call("GET",callback,Cookie=flow_cookie)[0],400)
        cookie = headers["Set-Cookie"].split(";")[0]
        with self.store.connection() as db:
            account = db.execute("SELECT email FROM google_buyers WHERE subject=?",("buyer-subject",)).fetchone()
        self.assertEqual(account["email"],"buyer@example.invalid")
        form = urlencode(dict(key="a"*32,company="Fixture",item="sample-item",message="Requested details",consent="yes"))
        inputs = {"Origin":self.server.origin,"Content-Type":"application/x-www-form-urlencoded"}
        self.assertEqual(self.call("POST","/en/rfq",body=form,**inputs)[0],401)
        self.assertEqual(self.call("POST","/en/rfq",body=form,Cookie=cookie)[0],403)
        status, headers, _ = self.call("POST","/en/rfq",body=form,Cookie=cookie,**inputs)
        self.assertEqual(status,303)
        self.assertEqual(self.call("POST","/en/rfq",body=form,Cookie=cookie,**inputs)[0],303)
        self.assertIn("Your inquiry has been received.",self.call("GET",headers["Location"],Cookie=cookie)[2])
        self.assertNotIn("Your inquiry has been received.",self.call("GET",headers["Location"])[2])
        rows = self.store.records(TENANT,self.release.site,"inquiries")
        self.assertEqual([(x["email"],x["message"],x["status"]) for x in rows],
                         [("buyer@example.invalid","Requested details","received")])
        staff = self.listen(StaffHandler)
        staff.staff_auth = "Basic " + base64.b64encode(b"operator:fixture").decode()
        self.assertEqual(self.call("GET","/",server=staff)[0],401)
        self.assertIn("Requested details",self.call("GET","/",server=staff,Authorization=staff.staff_auth)[2])

    def test_search_engine_verification_and_head(self):
        tags, key = search_settings({
            "GROWTH_GOOGLE_SITE_VERIFICATION": "google-test",
            "GROWTH_BING_SITE_VERIFICATION": "bing-test",
            "GROWTH_YANDEX_SITE_VERIFICATION": "yandex-test",
            "GROWTH_INDEXNOW_KEY": "indexnow-test",
        })
        with self.assertRaises(ValueError):
            search_settings({"GROWTH_BING_SITE_VERIFICATION": "<invalid>"})
        with self.assertRaises(ValueError):
            search_settings({"GROWTH_INDEXNOW_KEY": "../file"})
        self.server.search_verification, self.server.indexnow_key = tags, key
        self.release.contact_only = True
        self.release.sitemap = lambda origin: "<urlset/>"
        status, headers, document = self.call("GET", "/en/home")
        self.assertEqual(status, 200)
        for name, value in tags.items():
            self.assertIn(f'<meta name="{name}" content="{value}">', document)
            self.assertNotIn(name, self.call("GET", "/zh/home")[2])
        status, head, body = self.call("HEAD", "/en/home")
        self.assertEqual((status, head["Content-Length"], body), (200, headers["Content-Length"], ""))
        self.assertEqual(self.call("GET", f"/{key}.txt")[2], key)
        self.assertNotIn("/en/rfq", self.call("GET", "/robots.txt")[2])
        self.assertEqual(self.call("HEAD", "/en/rfq")[0], 308)
        for crawler in ("Googlebot", "bingbot", "YandexBot", "Applebot"):
            self.assertEqual(self.call("HEAD", "/sitemap.xml", **{"User-Agent":crawler})[0], 200)
        self.server.indexable = False
        self.assertEqual(self.call("GET", f"/{key}.txt")[0], 404)
        self.assertEqual(self.call("GET", "/robots.txt")[2], "User-agent: *\nDisallow: /\n")
        self.assertNotIn("google-site-verification", self.call("GET", "/en/home")[2])

    def test_social_structured_data_and_icons(self):
        status, _, home = self.call("GET", "/en/home")
        self.assertEqual(status, 200)
        for snippet in ('<meta property="og:url" content="https://example.invalid/en/home">',
                        '<meta property="og:locale" content="en_US">',
                        '<meta property="og:locale:alternate" content="zh_CN">',
                        '<link rel="apple-touch-icon" href="/apple-touch-icon.png">',
                        '"@type": "Organization"', '"@type": "WebSite"'):
            self.assertIn(snippet, home)
        self.assertIn('"@type": "ItemList"', self.call("GET", "/en/catalog")[2])
        self.assertNotIn("FAQPage", home)
        for path, mime in (("/favicon.ico", "image/x-icon"), ("/apple-touch-icon.png", "image/png"),
                           ("/icons/icon-512.png", "image/png"), ("/site.webmanifest", "application/manifest+json")):
            status, headers, _ = self.call("HEAD", path)
            self.assertEqual((status, headers["Content-Type"]), (200, mime))
            self.assertGreater(int(headers["Content-Length"]), 0)
        robots = self.call("GET", "/robots.txt")[2]
        for crawler in ("Googlebot", "Bingbot", "YandexBot", "Applebot", "OAI-SearchBot", "PerplexityBot"):
            self.assertIn(f"User-agent: {crawler}\n", robots)
        self.assertIn("Clean-param: item&destination_country", robots)
        self.assertIn("Disallow: /en/rfq", robots)
        self.assertTrue(robots.endswith("Sitemap: https://example.invalid/sitemap.xml\n"))
        self.server.indexable = False
        self.assertNotIn("og:title", self.call("GET", "/en/home")[2])

    def test_catalog_categories_group_catalog_and_home(self):
        labels = {"en": "Vegetables", "zh": "蔬菜"}
        with self.assertRaises(ValueError):
            catalog_categories([{"id": "veg", "labels": labels, "items": ["missing"]}], ("en", "zh"), ["sample-item"])
        with self.assertRaises(ValueError):
            catalog_categories([{"id": "veg", "labels": {"en": "Veg"}, "items": ["sample-item"]}], ("en", "zh"), ["sample-item"])
        with self.assertRaises(ValueError):
            catalog_categories([{"id": "a", "labels": labels, "items": ["sample-item"]},
                                {"id": "b", "labels": labels, "items": ["sample-item"]}], ("en", "zh"), ["sample-item"])
        self.release.data["categories"] = catalog_categories(
            [{"id": "vegetables", "labels": labels, "items": ["sample-item"]}], ("en", "zh"), ["sample-item"])
        catalog = self.call("GET", "/en/catalog")[2]
        self.assertIn('<a href="#cat-vegetables">Vegetables<span>1</span></a>', catalog)
        self.assertIn('<section class="category-section" id="cat-vegetables">', catalog)
        self.assertIn('"@type": "ItemList", "name": "Vegetables"', catalog)
        detail = self.call("GET", "/zh/detail/sample-item")[2]
        self.assertIn('href="/zh/catalog#cat-vegetables">蔬菜</a>', detail)
        self.release.data["hs_codes"] = {"sample-item": "0808100000"}
        detail = self.call("GET", "/en/detail/sample-item")[2]
        self.assertIn("<dt>HS code</dt><dd>0808.10</dd><dt>China customs code</dt><dd>0808100000</dd>", detail)
        home = self.call("GET", "/en/home")[2]
        self.assertIn('class="category-tile" href="/en/catalog#cat-vegetables"', home)
        self.assertIn('class="stats-strip"', home)
        self.assertIn('class="site-footer"', home)

    def test_flat_catalog_and_photo_carousel(self):
        labels = {"en": "Vegetables", "zh": "蔬菜"}
        self.release.data["categories"] = catalog_categories(
            [{"id": "vegetables", "labels": labels, "items": ["sample-item"]}], ("en", "zh"), ["sample-item"])
        self.release.data["flat_catalog"] = True
        item = self.release.data["catalog"][0]
        photo = lambda n: {"path": f"assets/p{n}.webp", "provenance": "licensed_reference", "actual_batch": False,
                           "author": f"Author {n}", "license": "CC BY-SA 4.0",
                           "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
                           "source_url": f"https://commons.wikimedia.org/wiki/File:P{n}.jpg"}
        item["media"] = [photo(1), photo(2), photo(3)]
        catalog = self.call("GET", "/en/catalog")[2]
        self.assertNotIn("category-tabs", catalog)
        self.assertNotIn('id="cat-vegetables"', catalog)
        home = self.call("GET", "/en/home")[2]
        self.assertNotIn("category-tile", home)
        self.assertNotIn('class="small-link" href="/en/catalog"', home)
        self.assertNotIn('href="/en/catalog">Browse', home)
        self.assertNotIn('class="button" href="/en/catalog"', home)
        self.assertIn('<div class="section-head" id="products">', home)
        self.assertNotIn('#cat-vegetables', self.call("GET", "/zh/detail/sample-item")[2])
        self.assertIn('<figure class="carousel carousel-3"><div class="slides">', catalog)
        self.assertEqual(catalog.count('loading="lazy" style="--i:'), 2 * catalog.count("carousel-3"))
        self.assertIn('Author 3</a> (<a', catalog)

    def test_procurement_process_on_home_and_about(self):
        loc = ("en", "zh")
        both = lambda en, zh: {"en": en, "zh": zh}
        step = lambda i: {"id": i, "name": both("Inquiry " + i, "询价"), "task": both("Collect needs", "收集需求"),
                          "output": both("Inquiry record", "询价记录")}
        with self.assertRaises(ValueError):
            procurement_process({"heading": both("Process", "流程"), "steps": [step("a")]}, loc)
        with self.assertRaises(ValueError):
            procurement_process({"heading": both("Process", "流程"), "steps": [step("a"), step("a")]}, loc)
        with self.assertRaises(ValueError):
            procurement_process({"heading": {"en": "Process"}, "steps": [step("a"), step("b")]}, loc)
        self.assertIsNone(procurement_process(None, loc))
        self.release.data["process"] = procurement_process(
            {"heading": both("Export process", "出口流程"), "steps": [step("a"), step("b")],
             "flows": [{"id": "goods", "label": both("Goods", "货物流"),
                        "nodes": [both("Orchard", "果园"), both("Border", "口岸")]}]}, loc)
        home = self.call("GET", "/en/home")[2]
        self.assertIn('<ol class="process-strip"><li><span>1</span>Inquiry a</li>', home)
        self.assertIn('href="/en/about#process"', home)
        self.release.pages = self.release.pages | {"about"}
        about = self.call("GET", "/zh/about")[2]
        self.assertIn('<section class="process" id="process"><div class="section-title"><h2>出口流程</h2>', about)
        self.assertIn('<div class="flow" id="flow-goods"><h3>货物流</h3><ol class="flow-chain">'
                      '<li><span>果园</span></li><li><span>口岸</span></li></ol></div>', about)
        with self.assertRaises(ValueError):
            procurement_process({"heading": both("P", "流程"), "steps": [step("a"), step("b")],
                                 "flows": [{"id": "g", "label": both("G", "货"), "nodes": [both("x", "x")]}]}, loc)
        self.assertIn("<dt>核心任务</dt><dd>收集需求</dd><dt>主要产出</dt><dd>询价记录</dd>", about)
        with self.assertRaises(ValueError):
            procurement_process({"heading": both("P", "流程"), "steps": [dict(step("a"), related="about"), step("b")]}, loc)
        self.assertEqual(procurement_process({"heading": both("P", "流程"), "steps": [
            dict(step("a"), related="guide/cold-chain"), step("b")]}, loc)["steps"][0]["related"], "guide/cold-chain")

    def test_responsibility_matrix_renders_as_table(self):
        loc = ("en", "zh")
        both = lambda en, zh: {"en": en, "zh": zh}
        step = lambda i: {"id": i, "name": both("S" + i, "步"), "task": both("t", "任务"), "output": both("o", "产出")}
        cols = [both("Item", "事项"), both("Seller", "卖方"), both("Buyer", "买方")]
        row = lambda i: {"id": i, "cells": [both("Export clearance " + i, "出口清关"), both("Handles", "负责"),
                                            both("Not involved", "不负责")]}
        base = {"heading": both("P", "流程"), "steps": [step("a"), step("b")]}
        with self.assertRaises(ValueError):  # cell count must match the columns
            procurement_process(base | {"responsibilities": {"heading": both("Who", "责任"), "columns": cols,
                                "rows": [row("a"), {"id": "b", "cells": cols[:2]}]}}, loc)
        with self.assertRaises(ValueError):
            procurement_process(base | {"responsibilities": {"heading": both("Who", "责任"), "columns": cols,
                                "rows": [row("a"), row("b")], "guide": "about"}}, loc)
        self.release.data["process"] = procurement_process(base | {"responsibilities": {
            "heading": both("Who does what", "责任边界"), "columns": cols, "rows": [row("a"), row("b")],
            "guide": "guide/export-process"}}, loc)
        self.release.pages = self.release.pages | {"about"}
        about = self.call("GET", "/zh/about")[2]
        self.assertIn('<section class="process-table responsibilities" id="responsibilities">', about)
        self.assertIn('<thead><tr><th scope="col">事项</th><th scope="col">卖方</th><th scope="col">买方</th></tr></thead>', about)
        self.assertIn('<tr id="duty-a"><th scope="row">出口清关</th><td>负责</td><td>不负责</td></tr>', about)
        self.assertNotIn("responsibilities", self.call("GET", "/en/contact")[2])
        from growth import seo
        self.release.page_paths = lambda locale: []
        text = seo.llms_txt(self.release, "https://example.invalid")
        self.assertIn("- Export clearance a: Seller: Handles; Buyer: Not involved", text)
        # A guide-only table (about=False) with a note: shown on its guides, not on about.
        self.release.data["process"] = procurement_process(base | {"costs": {
            "heading": both("Quote costs", "报价成本"), "columns": cols, "rows": [row("a"), row("b")],
            "guides": ["guide/export-process", "guide/quoting"], "about": False,
            "note": both("State the currency.", "写明币种。")}}, loc)
        self.assertNotIn('id="costs"', self.call("GET", "/zh/about")[2])
        from growth import portal
        self.release.data.setdefault("search", {}).setdefault("en", {})["guide/quoting"] = {
            "title": "Quoting", "heading": "Quoting", "description": "How quotes work.", "sections": [], "links": []}
        guide = portal.render("generic-demo", self.release.data, "en", "guide/quoting", {},
                              public=dict(origin="https://example.invalid", indexable=False, login_ready=False))
        self.assertIn('<tr id="cost-a"><th scope="row">Export clearance a</th>', guide)
        self.assertIn('<p class="table-note">State the currency.</p>', guide)
        text = seo.llms_txt(self.release, "https://example.invalid")
        self.assertIn("Table: https://example.invalid/en/guide/export-process#costs", text)
        self.assertIn("State the currency.", text)

    def test_contact_links_ping_only_when_click_tracking(self):
        from growth import portal
        data = self.release.data
        data["site"]["contact"] = {"whatsapp": {"enabled": True, "url": "https://wa.me/10000000000"}}
        context = dict(origin="https://example.invalid", indexable=True, login_ready=False)
        plain = portal.render("generic-demo", data, "en", "contact", {}, public=context)
        self.assertIn('class="chip" href="https://wa.me/10000000000">WhatsApp</a>', plain)
        self.assertNotIn("ping=", plain)
        tracked = portal.render("generic-demo", data, "en", "contact", {}, public=dict(context, click_tracking=True))
        self.assertIn('href="https://wa.me/10000000000" ping="/go/whatsapp?from=%2Fen%2Fcontact">WhatsApp</a>', tracked)

    def test_published_answer_requires_approved_routes_and_safe_sources(self):
        answer = {
            "id": "sample-criteria", "question": "Which criteria matter?",
            "answer": "Apply tolerance <5%.", "related": "contact",
            "source": {"label": "Reference", "url": "https://source.example.invalid/check"},
        }
        entry = dict(title="Sample", description="Sample summary", heading="Sample",
                     answer_heading="Buying questions", answers=[answer])
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            filename = "seo-pages.json"

            def load():
                raw = json.dumps({"en": {"catalog": entry}}).encode()
                (root / filename).write_bytes(raw)
                descriptor = {"file": filename, "sha256": hashlib.sha256(raw).hexdigest()}
                return load_search_content(root, descriptor, self.release.locales, self.release.pages)

            legacy = load()
            canonical = dict(id=answer["id"], question=answer["question"], description=answer["answer"],
                             related_route=answer["related"], sources=[answer["source"]])
            entry["answers"] = [canonical]
            self.assertEqual(load(), legacy)
            extra = {"label": "Second reference", "url": "https://source.example.invalid/second"}
            entry["answers"] = [dict(canonical, sources=[*canonical["sources"], extra])]
            self.release.data["search"] = load()
            for invalid in ([answer, answer], [dict(answer, related="private")],
                            [dict(canonical, answer="Ambiguous")], [dict(canonical, sources="invalid")],
                            [dict(answer, source={"label": "Reference", "url": "javascript:alert(0)"})]):
                entry["answers"] = invalid
                with self.assertRaises(ValueError):
                    load()

        status, _, html = self.call("GET", "/en/catalog")
        self.assertEqual(status, 200)
        self.assertIn('<h2>Buying questions</h2>', html)
        self.assertIn('<article id="answer-sample-criteria"><h3>Which criteria matter?</h3>', html)
        self.assertIn("Apply tolerance &lt;5%.", html)
        self.assertIn('href="/en/contact"', html)
        self.assertIn('href="https://source.example.invalid/check"', html)
        self.assertIn('href="https://source.example.invalid/second"', html)
        self.assertNotIn("FAQPage", html)
        self.assertNotIn("answer-sample-criteria", self.call("GET", "/zh/catalog")[2])

    def test_yandex_root_verification_file(self):
        filename = "yandex_0123456789abcdef.html"
        html = ('<html>\r\n  <head>\r\n'
                '    <meta http-equiv="Content-Type" content="text/html; charset=UTF-8">\r\n'
                '  </head>\r\n  <body>Verification: 0123456789abcdef</body>\r\n</html>\r\n')
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            directory = root / "webmaster-verification"
            directory.mkdir()
            path = directory / filename
            path.write_bytes(html.encode())
            self.release.verification_files = load_webmaster_verification(root, yandex=filename)
            with self.assertRaises(ValueError):
                load_webmaster_verification(root, yandex="../" + filename)
            path.write_bytes(html.replace("Verification:", "Different:").encode())
            with self.assertRaises(ValueError):
                load_webmaster_verification(root, yandex=filename)
        status, headers, body = self.call("GET", "/" + filename)
        self.assertEqual((status, body), (200, html))
        self.assertEqual(headers["Cache-Control"], "public, no-transform")
        self.assertEqual(self.call("GET", "/yandex_ffffffffffffffff.html")[0], 404)
        self.server.indexable = False
        self.assertEqual(self.call("GET", "/" + filename)[0], 404)

    def test_bing_root_verification_file(self):
        filename = "BingSiteAuth.xml"
        xml = '<?xml version="1.0"?>\n<users>\n\t<user>' + "0" * 32 + '</user>\n</users>'
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            directory = root / "webmaster-verification"
            directory.mkdir()
            path = directory / filename
            path.write_bytes(xml.encode())
            self.release.verification_files = load_webmaster_verification(root, bing=filename)
            with self.assertRaises(ValueError):
                load_webmaster_verification(root, bing=filename.lower())
            path.write_bytes(b"<users><user>invalid</user></users>")
            with self.assertRaises(ValueError):
                load_webmaster_verification(root, bing=filename)
        status, headers, body = self.call("GET", "/" + filename)
        self.assertEqual((status, headers["Content-Type"], body), (200, "application/xml; charset=utf-8", xml))
        self.assertEqual(headers["Cache-Control"], "public, no-transform")
        self.server.indexable = False
        self.assertEqual(self.call("GET", "/" + filename)[0], 404)

    def test_contact_only_uses_one_entry_point(self):
        self.release.contact_only = True
        self.server.login = None
        site = self.release.data["site"]
        site["contact_reply_days"] = [1,2]
        site["navigation"] = [page for page in site["navigation"] if page != "rfq"]
        status, headers, _ = self.call("GET","/en/rfq?item=sample-item")
        self.assertEqual((status,headers["Location"]),(308,"/en/contact?item=sample-item"))
        html = self.call("GET",headers["Location"])[2]
        self.assertIn("What to include in your message",html)
        self.assertIn("1–2 business days",html)
        self.assertNotIn('class="rfq panel"',html)
        self.assertNotIn("Sign in with Google",html)
        catalog = self.call("GET","/en/catalog")[2]
        self.assertIn('/en/contact?item=sample-item',catalog)
        self.assertNotIn('/en/rfq',catalog)
        self.assertEqual(self.call("POST","/en/rfq",Origin=self.server.origin)[0],404)

    def test_no_preview_records_in_production(self):
        db = Store(self.store.path.with_name("preview.sqlite"))
        db.import_package("local-preview",Path("examples/generic-demo.zip").read_bytes())
        with self.assertRaises(ValueError):
            db.ensure_public_inbox(TENANT,"generic-demo")
