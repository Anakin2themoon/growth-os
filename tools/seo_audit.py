"""Audit a live portal for SEO/GEO readiness across Google, Bing, Yandex and Apple.

Edge sends searches to Bing, Chrome to Google, Yandex Browser to Yandex and
Safari to Applebot plus the user's chosen engine. The audit requests the site
with each crawler's user agent, then checks every sitemap URL once for the page
signals all engines share. Standard library only.

    python -m tools.seo_audit https://example.com --report docs/SEO_AUDIT.md
"""
import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

ENGINES = {
    "Google (Chrome)": ("Googlebot", "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"),
    "Bing (Edge)": ("Bingbot", "Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)"),
    "Yandex": ("YandexBot", "Mozilla/5.0 (compatible; YandexBot/3.0; +http://yandex.com/bots)"),
    "Apple (Safari)": ("Applebot", "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
                                    "(KHTML, like Gecko) Version/17.0 Safari/605.1.15 (Applebot/0.1)"),
}
# Scripts where one character carries roughly a word: shorter descriptions are normal.
DENSE_SCRIPTS = {"zh", "ja", "ko", "th"}
ANSWER_BOTS = ("OAI-SearchBot", "GPTBot", "PerplexityBot", "ClaudeBot", "Google-Extended")
BROWSER = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


AUDIT_TAG = " GrowthOS-Audit"  # lets the Worker leave audit requests out of AI traffic counts


def fetch(url, agent=BROWSER, method="GET"):
    request = urllib.request.Request(url, method=method, headers={"User-Agent": agent + AUDIT_TAG})
    opener = urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(request, timeout=30) as response:
            return response.status, dict(response.headers), response.read() if method == "GET" else b""
    except urllib.error.HTTPError as error:
        return error.code, dict(error.headers or {}), b""
    except Exception as error:  # network failure counts as an audit error
        return 0, {"error": str(error)}, b""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.title, self.meta, self.links, self.ld, self.h1 = "", {}, [], [], 0
        self.lang, self.images_without_alt = "", 0
        self._in_title = self._in_ld = False
        self._buffer = ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.lang = a.get("lang", "")
        elif tag == "title":
            self._in_title = True
        elif tag == "meta":
            key = a.get("name") or a.get("property")
            if key:
                self.meta.setdefault(key, []).append(a.get("content", ""))
        elif tag == "link":
            self.links.append(a)
        elif tag == "script" and a.get("type") == "application/ld+json":
            self._in_ld, self._buffer = True, ""
        elif tag == "h1":
            self.h1 += 1
        elif tag == "img" and not a.get("alt"):
            self.images_without_alt += 1

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag == "script" and self._in_ld:
            self._in_ld = False
            self.ld.append(self._buffer)

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif self._in_ld:
            self._buffer += data


def parse(html):
    page = Page()
    page.feed(html)
    return page


def robots_groups(text):
    """Map lowercase user-agent -> list of (directive, value)."""
    groups, current, last_was_agent = defaultdict(list), [], False
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if ":" not in line:
            continue
        key, value = (part.strip() for part in line.split(":", 1))
        if key.lower() == "user-agent":
            current = current + [value.lower()] if last_was_agent else [value.lower()]
            last_was_agent = True
            groups.setdefault(value.lower(), [])
        else:
            last_was_agent = False
            for agent in current:
                groups[agent].append((key.lower(), value))
    return groups


def blocks_root(rules):
    return any(k == "disallow" and v == "/" for k, v in rules) and not any(k == "allow" and v == "/" for k, v in rules)


class Audit:
    def __init__(self, origin, limit=None):
        self.origin = origin.rstrip("/")
        self.limit = limit
        self.findings = defaultdict(list)  # scope -> [(level, message)]

    def add(self, scope, level, message):
        self.findings[scope].append((level, message))

    def site(self):
        status, _, body = fetch(self.origin + "/robots.txt")
        robots = body.decode("utf-8", "replace") if status == 200 else ""
        if status != 200:
            self.add("Site", "error", f"/robots.txt returned {status}")
        groups = robots_groups(robots)
        if "sitemap:" not in robots.lower():
            self.add("Site", "error", "robots.txt does not declare the sitemap")
        status, _, body = fetch(self.origin + "/sitemap.xml")
        urls = re.findall(r"<loc>([^<]+)</loc>", body.decode("utf-8", "replace")) if status == 200 else []
        page_urls = [u for u in urls if "/media/" not in u]
        if not page_urls:
            self.add("Site", "error", f"/sitemap.xml returned {status} with no URLs")
        elif "<lastmod>" not in body.decode("utf-8", "replace"):
            self.add("Site", "warn", "Sitemap has no lastmod dates")
        for path in ("/favicon.ico", "/apple-touch-icon.png", "/site.webmanifest", "/llms.txt"):
            code = fetch(self.origin + path, method="HEAD")[0]
            if code != 200:
                self.add("Site", "error" if path != "/llms.txt" else "warn", f"{path} returned {code}")
        http_status, headers, _ = fetch("http://" + urlsplit(self.origin).netloc + "/", method="HEAD")
        if http_status not in (301, 308) or not headers.get("Location", "").startswith("https://"):
            self.add("Site", "warn", f"HTTP is not permanently redirected to HTTPS ({http_status})")
        host = urlsplit(self.origin).hostname
        alias = host[4:] if host.startswith("www.") else "www." + host
        alias_status, alias_headers, _ = fetch(f"https://{alias}/", method="HEAD")
        if alias_status and (alias_status not in (301, 308) or urlsplit(alias_headers.get("Location", "")).hostname != host):
            self.add("Site", "warn", f"{alias} does not 301 to {host} ({alias_status})")

        sample = page_urls[:: max(1, len(page_urls) // 12)][:12] if page_urls else []
        for engine, (token, agent) in ENGINES.items():
            rules = groups.get(token.lower(), groups.get("*", []))
            if blocks_root(rules):
                self.add(engine, "error", f"robots.txt blocks {token}")
            if token.lower() not in groups:
                self.add(engine, "info", f"robots.txt has no dedicated {token} group (falls back to *)")
            for url in sample:
                code = fetch(url, agent, "HEAD")[0]
                if code != 200:
                    self.add(engine, "error", f"{url} returned {code} to {token}")
            if fetch(self.origin + "/sitemap.xml", agent, "HEAD")[0] != 200:
                self.add(engine, "error", f"Sitemap not reachable for {token}")
        if not any(k == "clean-param" for k, _ in groups.get("yandexbot", groups.get("yandex", []))):
            self.add("Yandex", "warn", "No Clean-param for query parameters that do not change content")
        home = fetch(self.origin + "/", BROWSER, "HEAD")
        for agent in ANSWER_BOTS:
            if blocks_root(groups.get(agent.lower(), groups.get("*", []))):
                self.add("Answer engines", "warn", f"robots.txt blocks {agent}")
        return page_urls if self.limit is None else page_urls[: self.limit], home

    def pages(self, urls):
        with ThreadPoolExecutor(8) as pool:
            results = list(pool.map(lambda u: (u, fetch(u)), urls))
        titles, hreflang = defaultdict(list), {}
        og_images = set()
        for url, (status, headers, body) in results:
            if status != 200:
                self.add("Pages", "error", f"{url} returned {status}")
                continue
            page = parse(body.decode("utf-8", "replace"))
            locale = urlsplit(url).path.split("/")[1]
            title = page.title.strip()
            titles[(locale, title)].append(url)
            robots = " ".join(page.meta.get("robots", [])) + " " + headers.get("X-Robots-Tag", "")
            if "noindex" in robots:
                self.add("Pages", "error", f"{url} is in the sitemap but noindex")
            if not title:
                self.add("Pages", "error", f"{url} has no <title>")
            elif len(title) > 70:
                self.add("Pages", "info", f"{url} title is {len(title)} chars (may be truncated)")
            description = (page.meta.get("description") or [""])[0]
            if not description:
                self.add("Pages", "error", f"{url} has no meta description")
            elif not (15 if locale in DENSE_SCRIPTS else 50) <= len(description) <= 200:
                self.add("Pages", "info", f"{url} description is {len(description)} chars")
            canonical = next((l.get("href") for l in page.links if l.get("rel") == "canonical"), None)
            if canonical != url:
                self.add("Pages", "error", f"{url} canonical is {canonical}")
            alternates = {l.get("hreflang"): l.get("href") for l in page.links
                          if l.get("rel") == "alternate" and l.get("hreflang")}
            hreflang[url] = alternates
            if alternates and url not in alternates.values():
                self.add("Pages", "error", f"{url} hreflang set does not include itself")
            if not page.lang:
                self.add("Pages", "error", f"{url} has no <html lang>")
            if page.h1 != 1:
                self.add("Pages", "warn", f"{url} has {page.h1} <h1> elements")
            if page.images_without_alt:
                self.add("Pages", "warn", f"{url} has {page.images_without_alt} images without alt text")
            for block in page.ld:
                try:
                    json.loads(block)
                except ValueError:
                    self.add("Pages", "error", f"{url} has invalid JSON-LD")
            for key in ("og:title", "og:description", "og:url"):
                if key not in page.meta:
                    self.add("Social", "warn", f"{url} lacks {key}")
            og_images.update(page.meta.get("og:image", []))
            if not any("icon" in (l.get("rel") or "") for l in page.links):
                self.add("Pages", "warn", f"{url} declares no icon")
        for (locale, title), group in titles.items():
            if title and len(group) > 1:
                self.add("Pages", "warn", f"{len(group)} {locale} pages share the title {title!r}")
        for url, alternates in hreflang.items():
            for lang, target in alternates.items():
                back = hreflang.get(target)
                if back is not None and url not in back.values():
                    self.add("Pages", "error", f"hreflang {lang} on {url} is not returned by {target}")
        for image in sorted(og_images):
            if fetch(urljoin(self.origin, image), method="HEAD")[0] != 200:
                self.add("Social", "error", f"og:image {image} does not load")
        return len(results)

    def report(self, checked):
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        levels = Counter(level for items in self.findings.values() for level, _ in items)
        lines = [f"# SEO / GEO audit: {self.origin}", "",
                 f"Run {stamp}. {checked} sitemap pages fetched; each engine checked with its crawler user agent.", "",
                 "| Scope | Errors | Warnings | Notes | Status |", "|---|---:|---:|---:|---|"]
        scopes = ["Site", *ENGINES, "Answer engines", "Pages", "Social"]
        for scope in scopes:
            items = self.findings.get(scope, [])
            count = Counter(level for level, _ in items)
            status = "fail" if count["error"] else "check" if count["warn"] else "pass"
            lines.append(f"| {scope} | {count['error']} | {count['warn']} | {count['info']} | {status} |")
        for scope in scopes:
            items = self.findings.get(scope, [])
            if items:
                lines += ["", f"## {scope}", ""]
                shown = sorted(items, key=lambda x: ("error", "warn", "info").index(x[0]))
                lines += [f"- **{level}** {message}" for level, message in shown[:60]]
                if len(items) > 60:
                    lines.append(f"- … {len(items) - 60} more")
        lines += ["", f"Totals: {levels['error']} errors, {levels['warn']} warnings, {levels['info']} notes."]
        self.totals = dict(errors=levels["error"], warnings=levels["warn"], notes=levels["info"], pages=checked)
        return "\n".join(lines) + "\n", levels["error"]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("origin")
    parser.add_argument("--report", help="Write the Markdown report to this file")
    parser.add_argument("--limit", type=int, help="Check only the first N sitemap pages")
    args = parser.parse_args()
    audit = Audit(args.origin, args.limit)
    urls, _ = audit.site()
    checked = audit.pages(urls)
    text, errors = audit.report(checked)
    if args.report:
        with open(args.report, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    sys.stdout.buffer.write(text.encode("utf-8"))
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
