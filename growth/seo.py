"""Search-engine, social-preview and answer-engine metadata for published portals.

Everything is derived from release data (brand, theme, locales, catalog), so the
module stays industry-neutral.
"""
import hashlib
import io
import json
from html import escape

from PIL import Image, ImageDraw, ImageFont

from .search_content import eligible

# Reference tables shown with the buying process: key -> row anchor prefix.
PROCESS_TABLES = {"responsibilities": "duty", "costs": "cost"}

# Open Graph wants language_TERRITORY. Unknown locales fall back to the bare code.
OG_LOCALE = {
    "en": "en_US", "zh": "zh_CN", "ru": "ru_RU", "ar": "ar_AR", "hy": "hy_AM",
    "kk": "kk_KZ", "uz": "uz_UZ", "vi": "vi_VN", "th": "th_TH", "id": "id_ID",
    "ms": "ms_MY", "tr": "tr_TR", "fa": "fa_IR", "es": "es_ES", "fr": "fr_FR",
    "de": "de_DE", "pt": "pt_BR", "ja": "ja_JP", "ko": "ko_KR", "ky": "ky_KG",
    "tg": "tg_TJ", "tk": "tk_TM", "mn": "mn_MN", "az": "az_AZ", "ka": "ka_GE",
}

# Static files every portal publishes at fixed paths.
ICON_FILES = ("favicon.ico", "apple-touch-icon.png", "icons/icon-192.png", "icons/icon-512.png", "site.webmanifest")

# Crawlers named explicitly in robots.txt. Search engines behind Edge (Bing),
# Chrome (Google), Yandex Browser (Yandex) and Safari (Applebot), plus the
# answer engines that cite public pages.
CRAWLERS = (
    "Googlebot", "Bingbot", "YandexBot", "Applebot", "DuckDuckBot",
    # Gemini answers ground on Google Search; Google-Extended governs Gemini use.
    "Google-Extended", "Applebot-Extended",
    # Yandex Search with Alice AI: Yandex may ignore `*` rules for these robots,
    # so they are named explicitly (https://yandex.ru/support/webmaster/en/alice).
    "YandexAdditional", "YandexAdditionalBot",
    # ChatGPT search (OAI-SearchBot), user-triggered fetches and training crawler.
    "OAI-SearchBot", "ChatGPT-User", "GPTBot",
    "PerplexityBot", "ClaudeBot", "Claude-SearchBot", "CCBot",
)

# User-agent and referrer markers for AI traffic tracking (substring, case-insensitive).
AI_BOTS = (
    "Googlebot", "Google-Extended", "GoogleOther", "bingbot", "YandexBot", "YandexAdditional",
    "Applebot", "OAI-SearchBot", "ChatGPT-User", "GPTBot", "PerplexityBot", "ClaudeBot", "Claude-SearchBot",
)
AI_REFERRERS = {
    "chatgpt.com": "ChatGPT", "chat.openai.com": "ChatGPT", "gemini.google.com": "Gemini",
    "alice.yandex.ru": "Alice", "perplexity.ai": "Perplexity", "copilot.microsoft.com": "Copilot",
    "claude.ai": "Claude",
}

SEARCH_REFERRERS = {
    "ya.ru": "Yandex", "yandex.ru": "Yandex", "yandex.kz": "Yandex", "yandex.com": "Yandex",
    "bing.com": "Bing", "google.com": "Google",
}


def h(value):
    return escape(str(value), quote=True)


def og_locale(locale):
    return OG_LOCALE.get(locale, locale.replace("-", "_"))


def initial(site):
    name = str(site.get("brand", {}).get("name", ""))
    letters = [c for c in name if c.isalnum()]
    return (letters[0] if letters else "•").upper()


def _rgb(value, fallback):
    value = str(value or "").lstrip("#")
    if len(value) == 3:
        value = "".join(c * 2 for c in value)
    try:
        return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return fallback


def _icon(size, site):
    theme = site.get("theme", {})
    background = _rgb(theme.get("primary"), (21, 61, 48))
    foreground = _rgb(theme.get("accent"), (255, 255, 255))
    scale = 4
    canvas = Image.new("RGBA", (size * scale, size * scale), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((0, 0, size * scale - 1, size * scale - 1), radius=size * scale // 5, fill=background)
    try:
        font = ImageFont.load_default(size=int(size * scale * 0.62))
    except TypeError:  # Pillow without FreeType
        font = ImageFont.load_default()
    letter = initial(site)
    box = draw.textbbox((0, 0), letter, font=font)
    x = (size * scale - (box[2] - box[0])) / 2 - box[0]
    y = (size * scale - (box[3] - box[1])) / 2 - box[1]
    draw.text((x, y), letter, font=font, fill=foreground)
    return canvas.resize((size, size), Image.LANCZOS)


def _png(image):
    buffer = io.BytesIO()
    image.save(buffer, "PNG", optimize=True)
    return buffer.getvalue()


def icon_files(site, brand=None):
    """Return {published path: bytes} for favicon, touch icon, PWA icons and manifest."""
    large = _icon(512, site)
    ico = io.BytesIO()
    large.save(ico, "ICO", sizes=[(16, 16), (32, 32), (48, 48)])
    theme = site.get("theme", {})
    name = brand or site.get("brand", {}).get("name", "")
    manifest = {
        "name": name, "short_name": name[:12],
        "start_url": f'/{site["default_locale"]}/home', "scope": "/", "display": "browser",
        "theme_color": theme.get("primary", "#153D30"), "background_color": theme.get("background", "#FFFFFF"),
        "icons": [
            {"src": "/icons/icon-192.png", "sizes": "192x192", "type": "image/png"},
            {"src": "/icons/icon-512.png", "sizes": "512x512", "type": "image/png"},
        ],
    }
    return {
        "favicon.ico": ico.getvalue(),
        "apple-touch-icon.png": _png(_icon(180, site)),
        "icons/icon-192.png": _png(_icon(192, site)),
        "icons/icon-512.png": _png(large),
        "site.webmanifest": json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"),
    }


ICON_TYPES = {".ico": "image/x-icon", ".png": "image/png", ".webmanifest": "application/manifest+json"}


def icon_links(site):
    color = site.get("theme", {}).get("primary", "#153D30")
    return ('<link rel="icon" href="/favicon.ico" sizes="48x48">'
            '<link rel="icon" href="/icons/icon-192.png" type="image/png" sizes="192x192">'
            '<link rel="apple-touch-icon" href="/apple-touch-icon.png">'
            f'<link rel="manifest" href="/site.webmanifest"><meta name="theme-color" content="{h(color)}">')


def social_tags(*, title, description, url, locale, locales, brand, image=None, image_alt="", kind="website"):
    tags = [
        ("og:type", kind), ("og:site_name", brand), ("og:title", title), ("og:description", description),
        ("og:url", url), ("og:locale", og_locale(locale)),
    ]
    tags += [("og:locale:alternate", og_locale(other)) for other in locales if other != locale]
    if image:
        tags += [("og:image", image), ("og:image:alt", image_alt or title)]
    html = "".join(f'<meta property="{h(key)}" content="{h(value)}">' for key, value in tags)
    card = "summary_large_image" if image else "summary"
    html += f'<meta name="twitter:card" content="{card}"><meta name="twitter:title" content="{h(title)}">'
    html += f'<meta name="twitter:description" content="{h(description)}">'
    if image:
        html += f'<meta name="twitter:image" content="{h(image)}">'
    return html


def json_ld(payload):
    body = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")
    return f'<script type="application/ld+json">{body}</script>'


def organization(*, origin, brand, locale_home, locales, email=None, same_as=()):
    org = {
        "@context": "https://schema.org", "@type": "Organization", "@id": origin + "/#organization",
        "name": brand, "url": locale_home, "logo": origin + "/icons/icon-512.png",
    }
    if email:
        org["contactPoint"] = [{"@type": "ContactPoint", "contactType": "sales", "email": email,
                                "availableLanguage": list(locales)}]
    if same_as:
        org["sameAs"] = list(same_as)
    return org


def website(*, origin, brand, url, locale):
    return {"@context": "https://schema.org", "@type": "WebSite", "@id": origin + "/#website",
            "name": brand, "url": url, "inLanguage": locale,
            "publisher": {"@id": origin + "/#organization"}}


def item_list(name, entries):
    return {"@context": "https://schema.org", "@type": "ItemList", "name": name,
            "numberOfItems": len(entries),
            "itemListElement": [{"@type": "ListItem", "position": i, "name": label, "url": href}
                                for i, (label, href) in enumerate(entries, 1)]}


def robots_txt(origin, disallow=("/auth/",), clean_params=()):
    """robots.txt with explicit groups for the engines and answer bots we target."""
    rules = "".join(f"Disallow: {path}\n" for path in disallow)
    # Yandex reads only the most specific group, so Clean-param lives in the YandexBot group.
    yandex_clean = "".join(f"Clean-param: {param}\n" for param in clean_params)
    lines = [f"User-agent: {bot}\n{rules}{yandex_clean if bot == 'YandexBot' else ''}Allow: /\n" for bot in CRAWLERS]
    lines.append(f"User-agent: *\n{rules}")
    return "\n".join(lines) + f"\nSitemap: {origin}/sitemap.xml\n"


def page_title(data, locale, route, fallback):
    entry = data.get("search", {}).get(locale, {}).get(route, {})
    return entry.get("heading") or entry.get("title") or fallback


def llms_txt(release, origin):
    """A plain-text map of the portal for answer engines (llmstxt.org format)."""
    data, site = release.data, release.data["site"]
    default = site["default_locale"]
    brand = site.get("brand_names", {}).get(default) or site["brand"]["name"]
    home = data.get("search", {}).get(default, {}).get("home", {})
    summary = home.get("intro") or home.get("description") or ""
    lines = [f"# {brand}", ""]
    if summary:
        lines += [f"> {summary}", ""]
    if home.get("description") and home.get("description") != summary:
        lines += [home["description"], ""]
    lines += [f"Languages: {', '.join(release.locales)}. Every page has hreflang alternates; "
              f"the full URL list is in {origin}/sitemap.xml.", ""]
    process = data.get("process")
    if process:
        # The buying process as plain facts (answer engines quote steps and documents directly).
        lang = "en" if "en" in release.locales else default
        lines += [f"## {process['heading'][lang]}", f"Full table: {origin}/{lang}/about#process", ""]
        lines += [f"{n}. {s['name'][lang]}: {s['task'][lang]}. Deliverables: {s['output'][lang]}."
                  for n, s in enumerate(process["steps"], 1)]
        for flow in process.get("flows", []):
            lines += ["", f"{flow['label'][lang]}: " + " → ".join(node[lang] for node in flow["nodes"])]
        for key in PROCESS_TABLES:
            table = process.get(key)
            if not table:
                continue
            columns = [c[lang] for c in table["columns"]]
            page = "about" if table["about"] else (table["guides"] or ["about"])[0]
            lines += ["", f"### {table['heading'][lang]}", f"Table: {origin}/{lang}/{page}#{key}", ""]
            lines += [f"- {r['cells'][0][lang]}: " + "; ".join(f"{columns[i]}: {c[lang]}"
                                                              for i, c in enumerate(r["cells"][1:], 1))
                      for r in table["rows"]]
            if table.get("note"):
                lines += ["", table["note"][lang]]
        lines.append("")
    for locale in release.locales:
        paths = [p for p in release.page_paths(locale) if eligible(data, locale, p)]
        if not paths:
            continue
        core = [p for p in paths if "/" not in p and p != "privacy"]
        guides = [p for p in paths if p.startswith("guide/")]
        details = [p for p in paths if p.startswith("detail/")]
        markets = [p for p in paths if p.startswith("market/")]
        lines.append(f"## {locale}")
        def listing(path):
            entry = data.get("search", {}).get(locale, {}).get(path, {})
            text = f"- [{page_title(data, locale, path, path)}]({origin}/{locale}/{path})"
            if path.startswith("detail/") and entry.get("description"):
                summary = entry["description"].removeprefix(entry.get("heading", "") + " · ")
                text += " — " + " ".join(summary.split())
            return text

        lines.extend(listing(p) for p in core)
        for path in guides:
            lines.append(listing(path))
            entry = data.get("search", {}).get(locale, {}).get(path, {})
            for answer in entry.get("answers", []):
                lines.append(f"  - [{answer['question']}]({origin}/{locale}/{path}#answer-{answer['id']})")
        categories = data.get("categories", [])
        if categories:
            # Products grouped by catalog category, so answer engines see the fruit/vegetable/... split.
            for category in categories:
                members = [p for p in details if p.split("/", 1)[1] in category["items"]]
                if members:
                    lines.append(f"### {category['labels'][locale]}")
                    lines += [listing(p) for p in members]
        else:
            lines += [listing(p) for p in details]
        lines += [listing(p) for p in markets]
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def page_state(pages, previous, today):
    """Track per-page content hashes so lastmod and IndexNow reflect real changes.

    pages: {url: html}. previous: {url: {"sha256", "lastmod"}}. Returns (state, changed_urls).
    """
    state, changed = {}, []
    for url, html in sorted(pages.items()):
        digest = hashlib.sha256(html.encode("utf-8") if isinstance(html, str) else html).hexdigest()
        old = previous.get(url)
        if old and old.get("sha256") == digest:
            state[url] = old
        else:
            state[url] = {"sha256": digest, "lastmod": today}
            changed.append(url)
    removed = sorted(set(previous) - set(pages))
    return state, changed, removed
