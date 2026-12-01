import argparse
import json
import re
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

parser = argparse.ArgumentParser()
parser.add_argument("--base", default="http://127.0.0.1:3001")
parser.add_argument("--browser", required=True)
parser.add_argument("--output", type=Path, required=True)
parser.add_argument("--industry", type=Path)
parser.add_argument("--expectations", type=Path)
args = parser.parse_args()
if args.industry and not args.expectations:
    parser.error("--industry requires --expectations")
fixture = json.loads(args.expectations.read_bytes()) if args.expectations else {}
args.output.mkdir(parents=True, exist_ok=True)

with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=args.browser, headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 1000})
    page.goto(args.base + "/preview/generic-demo/en/home")
    assert page.locator("h1").inner_text()=="Example Product"
    page.screenshot(path=args.output / "generic-product.png")
    page.goto(args.base + "/preview/service-demo/ar/home")
    assert page.locator("html").get_attribute("dir")=="rtl"
    assert page.locator("h1").inner_text()=="Example Service"
    page.screenshot(path=args.output / "generic-service-ar.png")
    if args.industry:
        page.goto(args.base+"/admin/generic-demo/import")
        page.locator("#archive").set_input_files(args.industry)
        page.get_by_role("button", name="校验方案").click()
        expect(page.locator("#commit")).to_be_enabled(timeout=30000)
        page.locator("#commit").click()
        page.wait_for_url(re.compile(r"/admin/[^/]+/overview$"))
        site = page.url.split("/")[-2]
        assert [int(x) for x in page.locator(".stats strong").all_text_contents()]==fixture["counts"]
        expect(page.locator('.admin-sidebar a[aria-current="page"]')).to_have_text("总览")
        page.screenshot(path=args.output / "operations-zh.png")
        page.set_viewport_size({"width":390,"height":844})
        page.locator(".mobile-nav summary").click()
        page.locator(".mobile-nav").get_by_role("link",name="目录与产区").click()
        page.wait_for_url("**/catalog")
        expect(page.locator("h1")).to_have_text("目录与产区")
        assert page.evaluate("document.documentElement.scrollWidth") <= 390
        page.screenshot(path=args.output / "operations-catalog-390.png")
        page.locator(".site-menu summary").click()
        page.locator(".site-menu").get_by_role("link",name="Example Service").click()
        page.wait_for_url("**/service-demo/catalog")
        expect(page.locator(".site-menu summary")).to_contain_text("Example Service")
        page.set_viewport_size({"width":1440,"height":1000})
        page.goto(f"{args.base}/admin/{site}/catalog")
        page.screenshot(path=args.output / "operations-catalog.png")
        for locale in fixture["locales"]:
            for width in (1440,390):
                page.set_viewport_size({"width":width,"height":1000 if width==1440 else 844})
                base = f"{args.base}/preview/{site}/{locale}"
                for route in ("home", "catalog", "markets", "about", "resources", "contact", "rfq", "privacy"):
                    response = page.goto(base+"/"+route)
                    assert response.status==200 and response.headers.get("x-robots-tag")=="noindex, nofollow"
                    assert page.locator("html").get_attribute("lang")==locale
                    assert page.locator("html").get_attribute("dir")==("rtl" if locale=="ar" else "ltr")
                    assert page.evaluate("document.documentElement.scrollWidth")<=width, (locale, width, route)
                    if route=="home":
                        assert page.locator("img").first.evaluate("(img) => img.complete && img.naturalWidth > 0")
                        page.screenshot(path=args.output / f"portal-{locale}-{width}.png")
        page.goto(f"{args.base}/preview/{site}/zh/catalog")
        page.locator(f'select[name="{fixture["filter_field"]}"]').select_option(fixture["filter_value"])
        page.locator(".filter button").click()
        assert 0 < page.locator(".card").count() < fixture["counts"][0]
        page.locator(".card h3 a").first.click()
        assert page.locator(".detail").count()==1
        page.goto(f"{args.base}/preview/{site}/en/rfq?item={fixture['rfq_item']}&utm_source=browser-test")
        page.locator('[name="company"]').fill("Browser fixture")
        page.locator('[name="email"]').fill("fixture@example.invalid")
        page.locator('[name="consent"]').check()
        page.locator('button[type="submit"], .rfq button').click()
        page.wait_for_url(re.compile(r"/rfq\?saved=1$"))
        page.goto(f"{args.base}/admin/{site}/inquiries")
        row = page.get_by_role("row").filter(has_text="Browser fixture").first
        expect(row).to_contain_text("browser-test")
        inquiry = row.get_by_role("cell").first.inner_text()
        page.goto(f"{args.base}/admin/{site}/orders")
        page.locator("textarea").fill(json.dumps({"inquiry_id":inquiry,"currency":"USD","amount":"0.00"}))
        page.get_by_role("button",name="登记模拟成交").click()
        expect(page.get_by_role("row").filter(has_text=inquiry)).to_contain_text("browser-test")
        page.goto(f"{args.base}/admin/{site}/content")
        page.locator("textarea").fill(json.dumps({"title":"Browser test draft","locale":"en","body":"Test draft"}))
        page.get_by_role("button",name="保存草稿").click()
        page.get_by_role("button",name="提交审核").first.click()
        page.get_by_role("button",name="通过预览审核").first.click()
        expect(page.get_by_role("button",name="撤回审核").first).to_be_visible()
    browser.close()
print("Playwright browser checks passed")
