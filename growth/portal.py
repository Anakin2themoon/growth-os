import json
import re
from html import escape
from itertools import zip_longest
from urllib.parse import quote, urlencode, urlsplit
from uuid import uuid4

from . import seo
from .contact_text import contact_copy
from .layout_text import layout_text
from .regional_i18n import MEDIA
from .i18n import LABELS, LANGUAGE_NAV, TEXT, translations
from .public_text import public_copy
from .search_content import GUIDE, available, eligible

HOME_COMPONENTS = {"hero", "catalog_grid", "home_products", "home_guides",
                   "market_grid", "facts", "cta", "process_overview", "buyer_navigation"}


def h(value):
    return escape(str(value), quote=True)


def link(url, text, cls=""):
    return f'<a class="{h(cls)}" href="{h(url)}">{h(text)}</a>'


def shell(title, content, locale="zh", head="", theme=None, *, surface="portal", indexable=False, inline_css=None):
    stylesheet = f"<style>{inline_css}</style>" if inline_css else '<link rel="stylesheet" href="/style.css">'
    style = ""
    if theme:
        style = f'<style>:root{{--key:{theme["primary"]};--paper:{theme["background"]};--accent:{theme["accent"]}}}</style>'
    direction = "rtl" if locale.split("-")[0] in {"ar", "fa", "he", "ur"} else "ltr"
    robots = "" if indexable else '<meta name="robots" content="noindex,nofollow">'
    return f'''<!doctype html><html lang="{h(locale)}" dir="{direction}"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">{robots}
    <title>{h(title)}</title>{stylesheet}{style}{head}</head><body class="{h(surface)}">{content}</body></html>'''


def local_name(names, locale):
    if not isinstance(names, dict):
        return str(names or "")
    return names.get(locale) or names.get("en") or names.get("zh") or next(iter(names.values()), "")


COMPANY_DOCUMENTS = {
    "zh": "企业证照", "en": "Company documents", "ru": "Документы компании",
    "ar": "وثائق الشركة", "hy": "Ընկերության փաստաթղթերը",
}


REFERENCE_ALT = {
    "en": "Reference photo", "zh": "参考图片", "ru": "Справочное фото",
    "ar": "صورة مرجعية", "hy": "Տեղեկատու լուսանկար",
}
CREDIT_LABEL = {
    "zh": "图片来源", "en": "Photo credits", "ru": "Авторы фото", "ar": "مصادر الصور",
    "hy": "Լուսանկարների աղբյուրներ", "kk": "Фото дереккөзі", "uz": "Surat manbalari",
    "vi": "Nguồn ảnh", "th": "ที่มาของภาพ", "id": "Sumber foto", "ms": "Sumber foto",
}
IMAGE_EDIT = {
    "en": "WebP, display crop", "zh": "WebP 转码，展示裁切", "ru": "WebP, кадрирование",
    "ar": "WebP، اقتصاص للعرض", "hy": "WebP, ցուցադրման կտրում",
}
for language, (document_title, reference_alt, image_edit) in MEDIA.items():
    COMPANY_DOCUMENTS[language] = document_title
    REFERENCE_ALT[language] = reference_alt
    IMAGE_EDIT[language] = image_edit


def media_link(value):
    if not isinstance(value, str) or any(ord(char) < 32 for char in value):
        return ""
    try:
        parsed = urlsplit(value)
        if parsed.scheme == "https" and parsed.hostname and not parsed.username and not parsed.password:
            return value
    except ValueError:
        pass
    return ""


def safe_contact(kind, data):
    if not isinstance(data, dict) or not data.get("enabled"):
        return ""
    if kind == "phone":
        number = data.get("number")
        return "tel:" + number if isinstance(number, str) and re.fullmatch(r"\+[1-9][0-9]{1,14}", number) else ""
    if kind == "email":
        name = data.get("address", "")
        if isinstance(name, str) and "@" in name and all(c not in name for c in "\r\n?"):
            return "mailto:" + quote(name, safe="@.+")
    url = data.get("url", "")
    if isinstance(url, str):
        parsed = urlsplit(url)
        if parsed.scheme == "https" and parsed.netloc == {"whatsapp": "wa.me", "telegram": "t.me"}.get(kind):
            return url
    return ""


def render(site_id, data, locale, route, args, *, public=None):
    site = data["site"]
    enabled = [key for key in site["locales"] if key in TEXT]
    if locale not in enabled:
        raise LookupError()
    t = translations(locale)
    prefix = "" if public is not None else f"/preview/{site_id}"
    base = f"{prefix}/{locale}"
    if public is not None:
        t.update(public_copy(locale, localized_only=site.get("contact_reply_days") is not None))
    reply_days = site.get("contact_reply_days") if public is not None else None
    contact_only = reply_days is not None
    contact_details = contact_copy(locale,reply_days) if contact_only else {}
    if contact_only:
        t.update({key:contact_details[key] for key in ("intro","inquiry_prompt","privacy_body")})
        t["request"] = t["contact"]
    central_credits = public is not None and site.get("central_photo_credits", False)
    route = route or "home"
    localized = data.get("search",{}).get(locale,{})
    search_entry = localized.get(route,{})
    public_catalog = [item for item in data["catalog"]
                      if public is None or available(data, locale, "detail/" + item["id"])]
    public_markets = [row for row in data["markets"]
                      if public is None or available(data, locale, "market/" + row["country_code"])]
    directory_languages = tuple(dict.fromkeys((locale, site["default_locale"], *enabled)))
    market_directory = []
    for row in data["markets"]:
        target = "market/" + row["country_code"]
        language = next((key for key in directory_languages if public is None or available(data, key, target)), None)
        if language:
            market_directory.append((row, target, language))
    lt = layout_text(locale)
    categories = data.get("categories", [])
    category_of = {item: category for category in categories for item in category["items"]}
    # flat_catalog: keep category data (llms.txt, layout) but show every product in one list.
    show_categories = bool(categories) and not data.get("flat_catalog")

    def grouped(items):
        """[(category or None, items)] in category order; uncategorized items last."""
        groups = [(c, [x for x in items if category_of.get(x["id"]) is c]) for c in categories]
        rest = [x for x in items if x["id"] not in category_of]
        return [(c, members) for c, members in groups if members] + ([(None, rest)] if rest else [])

    def category_anchor(category):
        return url("catalog") + "#cat-" + category["id"]
    page, _, entity = route.partition("/")
    page = page or "home"
    resources_directory_only = page == "resources" and not site.get("show_resources_intro", True)
    compact_page = route in site.get("compact_pages", ())
    compact_guide = compact_page and GUIDE.fullmatch(route) is not None
    blueprint = next((p for p in data["pages"] if p["id"] == page or (page == "detail" and p["type"] == "detail")), None)
    standalone_answers = GUIDE.fullmatch(route) and bool(search_entry.get("answers")) and not search_entry.get("sections")
    bottom_contact = False
    if GUIDE.fullmatch(route) and search_entry:
        show_contact_cta = search_entry.get("show_contact_cta", not standalone_answers)
        bottom_contact = compact_guide and standalone_answers and show_contact_cta and "contact" in site["navigation"]
        blueprint = {"components": ["cta"] if show_contact_cta and not bottom_contact else []}
    if page == "credentials" and page in site["navigation"] and data.get("company_documents"):
        blueprint = {"components": []}
    brand = site.get("brand_names", {}).get(locale) or site["brand"]["name"]
    if not blueprint:
        raise LookupError()
    current = next((x for x in data["catalog"] if x["id"] == entity), None)
    market = next((x for x in data["markets"] if x["country_code"] == entity), None)
    if (page == "detail" and not current) or (page == "market" and not market):
        raise LookupError()
    fields = site["fields"]
    filters = [f for f in fields if f["type"] in ("string", "enum")
               and any(isinstance(x["attributes"].get(f["key"]), str) for x in data["catalog"])
               and f["visibility"] == "public"]
    region_field = next((f for f in fields if f["type"] == "string" and f["visibility"] == "private"
                         and any("/" in str(x["attributes"].get(f["key"], "")) for x in data["catalog"])), None)
    filters = filters + ([region_field] if region_field else [])
    def url(name, values=None):
        return f"{base}/{name}" + ("?" + urlencode(values) if values else "")

    def request_link(values=None, cls=""):
        return link(url("contact" if contact_only else "rfq",values),t["request"],cls)

    def channel_link(kind, target, label, cls=""):
        """A contact link; on the edge export the browser pings /go/<kind> so clicks can be counted."""
        ping = ""
        if public is not None and public.get("click_tracking"):
            ping = f' ping="/go/{h(kind)}?{h(urlencode({"from": f"{base}/{route}"}))}"'
        return f'<a class="{h(cls)}" href="{h(target)}"{ping}>{h(label)}</a>'

    def country_name(row, language=locale):
        market_entry = data.get("search", {}).get(language, {}).get("market/" + row["country_code"], {})
        return market_entry.get("label") or (row.get("name_zh",row["country_code"]) if language == "zh" else row["country_code"])

    def product_name(item):
        entry = localized.get("detail/" + item["id"], {})
        return entry.get("label") or local_name(item["names"], locale)

    def picture(item, detail_link=False, target=None, after_image="", lazy=False, show_credit=True):
        if item and item["media"]:
            photos = item["media"]
            photo = photos[0]
            alt_text = photo.get("alt")
            alt = alt_text.get(locale, "") if locale in MEDIA and isinstance(alt_text, dict) else local_name(alt_text, locale)
            if not alt:
                alt = product_name(item)
                if photo.get("reference_scope") == "category":
                    category = category_of.get(item["id"])
                    alt = REFERENCE_ALT.get(locale, REFERENCE_ALT["en"])
                    if category:
                        alt = f'{category["labels"][locale]} · {alt}'
            caption = h(t["reference"])
            if photo.get("provenance") == "licensed_reference":
                credits = []
                for p in photos:
                    source, license_url = media_link(p.get("source_url")), media_link(p.get("license_url"))
                    if p.get("author") and p.get("license") and source and license_url:
                        credits.append(f'{link(source, p["author"])} ({link(license_url, p["license"])})')
                caption = (f'<details class="photo-credit"><summary>{h(CREDIT_LABEL.get(locale, CREDIT_LABEL["en"]))}</summary>'
                           f'{" · ".join(credits)} · {h(IMAGE_EDIT.get(locale, IMAGE_EDIT["en"]))}</details>') if credits else ""
            description = f'<figcaption>{caption}</figcaption>' if not central_credits and show_credit and caption else ""
            def image_link(image):
                destination = target or (url("detail/" + item["id"]) if detail_link else None)
                if destination:
                    return f'<a href="{h(destination)}" aria-label="{h(product_name(item))}">{image}</a>'
                return image
            if len(photos) == 1:
                path = quote(photo["path"], safe="/")
                loading = ' loading="lazy"' if lazy else (' fetchpriority="high"' if page == "home" else "")
                image = f'<img src="/media/{site_id}/{path}" alt="{h(alt)}" width="720" height="480"{loading}>'
                return f'<figure>{image_link(image)}{after_image}{description}</figure>'
            # Auto-rotating crossfade (pure CSS, so crawlers and no-JS visitors still get every image).
            slides = "".join(
                f'<img src="/media/{site_id}/{quote(p["path"], safe="/")}" alt="{h(alt) if i == 0 else ""}" '
                f'width="720" height="480"{" loading=\"lazy\"" if i or lazy else ""} style="--i:{i}">'
                for i, p in enumerate(photos))
            return (f'<figure class="carousel carousel-{len(photos)}"><div class="slides">{image_link(slides)}</div>'
                    f'{after_image}{description}</figure>')
        return f'<div class="placeholder"><span>{h(t["image"])}</span></div>{after_image}'

    def cards(items):
        result = []
        for item in items:
            name = product_name(item)
            candidate = item["attributes"].get(region_field["key"]) if region_field else None
            photo = picture(item, detail_link=True, lazy=page == "home", show_credit=public is None or page != "home")
            result.append(f'<article class="card">{photo}<div class="card-body"><h3>{link(url("detail/" + item["id"]), name)}</h3>'
                          f'<p>{h(candidate or t["no_stock"])}</p>{request_link({"item":item["id"]},"small-link")}</div></article>')
        return '<div class="cards">' + ("".join(result) or f'<p>{h(t["empty"])}</p>') + '</div>'

    def nav_label(destination):
        label = site.get("navigation_labels", {}).get(destination, {}).get(locale)
        if GUIDE.fullmatch(destination):
            return label or localized[destination]["heading"]
        if destination == "credentials":
            return label or localized.get(destination, {}).get("heading") or COMPANY_DOCUMENTS.get(locale, COMPANY_DOCUMENTS["en"])
        return label or t.get(destination, destination)

    def catalog(show_all=False):
        if page == "market" and search_entry:
            return link(url("catalog"),t["browse"],"small-link")
        items = public_catalog
        if page == "detail":
            specs = "".join(f'<dt>{h(local_name(f["labels"], locale))}</dt><dd>{h(current["attributes"][f["key"]])} {h(f.get("unit",""))}</dd>'
                            for f in fields if f["visibility"] == "public" and current["attributes"].get(f["key"]) is not None)
            code = data.get("hs_codes", {}).get(entity)
            if code:  # first 6 digits are the international HS heading; the rest is the national extension
                specs += f'<dt>{h(lt["hs_code"])}</dt><dd>{h(code[:4] + "." + code[4:6])}</dd>'
                if len(code) > 6:
                    specs += f'<dt>{h(lt["cn_code"])}</dt><dd>{h(code)}</dd>'
            category = category_of.get(entity) if show_categories else None
            chip = (f'<p>{link(category_anchor(category), category["labels"][locale], "chip category-chip")}</p>'
                    if category else "")
            return f'<div class="detail">{picture(current)}<div>{chip}<p>{h(t["no_stock"])}</p><dl>{specs}</dl>{request_link({"item":entity},"button")}</div></div>'
        if page == "home":
            if show_all or (not show_categories and public is not None):
                return f'<div class="section-head" id="products"><h2>{h(nav_label("catalog"))}</h2></div>' + cards(items)
            with_image = [x for x in items if x["media"]]
            prioritized = [x for x in items if x.get("featured") or any(
                f["visibility"] == "private" and f["type"] == "number" and x["attributes"].get(f["key"]) == 0 for f in fields)]
            return f'<div class="section-head"><h2>{h(t["featured"])}</h2>{link(url("catalog"),t["browse"],"small-link")}</div>' + cards((prioritized or with_image or items)[:8])
        options = []
        for f in filters:
            values = sorted({x["attributes"].get(f["key"]) for x in items if isinstance(x["attributes"].get(f["key"]), str)})
            if f is region_field:
                values = sorted({"/".join(value.split("/")[:i]) for value in values for i in range(1, len(value.split("/")) + 1)})
            key = f["key"]
            selected = args.get(key, "")
            opts = "".join(f'<option value="{h(v)}" {"selected" if v == selected else ""}>{h(v)}</option>' for v in values)
            options.append(f'<label>{h(local_name(f["labels"],locale))}<select name="{h(key)}"><option value="">{h(t["all"])}</option>{opts}</select></label>')
        active = {f["key"]: args[f["key"]] for f in filters if args.get(f["key"])}
        shown = [x for x in items if all(str(x["attributes"].get(k, "")) == v or
                                        (region_field and k == region_field["key"] and str(x["attributes"].get(k,"")).startswith(v + "/")) for k,v in active.items())]
        form = f'<form class="filter">{"".join(options)}<button>{h(t["select"])}</button></form>' if options else ""
        if not show_categories:
            return form + cards(shown)
        groups = grouped(shown)
        tabs = '<nav class="category-tabs" aria-label="' + h(lt["categories"]) + '">' + "".join(
            f'<a href="#cat-{h(c["id"] if c else "other")}">{h(c["labels"][locale] if c else t["catalog"])}'
            f'<span>{len(members)}</span></a>' for c, members in groups) + '</nav>'
        sections = "".join(
            f'<section class="category-section" id="cat-{h(c["id"] if c else "other")}"><div class="section-title">'
            f'<h2>{h(c["labels"][locale] if c else t["catalog"])}</h2>'
            f'<p>{h(lt["items_n"].format(n=len(members)))}</p></div>{cards(members)}</section>'
            for c, members in groups)
        return form + tabs + sections

    def rfq():
        if (public and public.get("receipt")) or (public is None and args.get("saved")):
            return f'<p role="status" class="notice">{h(t["saved"])}</p>'
        account = ""
        if public is not None:
            if not public.get("login_ready"):
                return f'<p>{h(t["rfq_unavailable"])}</p>'
            if not public.get("email"):
                allowed = ("item","destination_country","utm_source","utm_medium","utm_campaign")
                params = {"locale":locale, **{k:args[k] for k in allowed if k in args}}
                start = "/auth/google/start?" + urlencode(params)
                return f'<p>{h(t["rfq_help"])}</p>{link(start,t["sign_in"],"button")}'
            account = (f'<div class="account"><p>{h(t["signed_in"])} <bdi>{h(public["email"])}</bdi></p>'
                       f'<form method="post" action="/auth/logout/{locale}"><button>{h(t["sign_out"])}</button></form></div>')
        controls = []
        for field in site["rfq_fields"]:
            if field not in t or (public is not None and field == "email"):
                continue
            if field == "consent":
                controls.append(f'<label class="check"><input type="checkbox" name="consent" value="yes" required>{h(t[field])}</label>')
                continue
            if field == "item":
                options = [(item["id"], local_name(item["names"], locale)) for item in data["catalog"]]
            elif field == "destination_country":
                options = [(row["country_code"], country_name(row)) for row in data["markets"]]
            else:
                options = []
            if options:
                parts = "".join(f'<option value="{h(v)}" {"selected" if args.get(field) == v else ""}>{h(n)}</option>' for v,n in options)
                control = f'<select name="{h(field)}" {"required" if field=="item" else ""}><option value="">{h(t["select"])}</option>{parts}</select>'
            elif field == "message":
                control = '<textarea name="message" maxlength="2000"></textarea>'
            else:
                kind = {"email":"email", "target_date":"date", "quantity_kg":"number", "phone":"tel"}.get(field,"text")
                checks = 'min="0.001" step="any"' if kind=="number" else 'maxlength="240"'
                required = "required" if field in {"company", "email", "item"} else ""
                control = f'<input type="{kind}" name="{h(field)}" {checks} {required}>'
            controls.append(f'<label>{h(t[field])}{control}</label>')
        tracking = "".join(f'<input type="hidden" name="{key}" value="{h(args.get(key,"")[:150])}">' for key in ("utm_source","utm_medium","utm_campaign"))
        return f'{account}<p>{h(t["privacy_body"])}</p><form class="rfq panel" method="post" action="{url("rfq")}"><input type="hidden" name="key" value="{uuid4().hex}">{tracking}{"".join(controls)}<button>{h(t["submit"])}</button></form>'

    def hero_slideshow(items):
        slides = []
        for photos in zip_longest(*(item["media"] for item in items)):
            for item, media in zip(items, photos, strict=True):
                if media is None:
                    continue
                caption = f'<div class="home-slide-name">{link(url("detail/" + item["id"]), product_name(item))}</div>'
                photo = picture(dict(item, media=[media]), detail_link=True, after_image=caption,
                                lazy=bool(slides), show_credit=False)
                hidden = " hidden" if slides else ""
                slides.append(f'<div class="home-slide"{hidden}>{photo}</div>')
        return (
            f'<div class="home-slideshow" aria-label="{h(nav_label("catalog"))}">{"".join(slides)}'
            '</div><script src="/home-slideshow.js" async></script>'
        )

    def hero():
        photos = [x for x in public_catalog if x["media"]]
        if public is not None and sum(len(item["media"]) for item in photos) > 1:
            image = hero_slideshow(photos)
        else:
            image = picture(photos[0]) if photos else ""
        layout = "hero" if photos else "hero hero-text"
        intro = search_entry.get("intro", t["intro"])
        # With a flat catalog every product is already on the home page, so no separate browse entry.
        browse = "" if public is not None and categories and not show_categories else link(url("catalog"),t["browse"],"button")
        hero_html = f'<section class="{layout}"><div><h1>{h(brand)}</h1><p>{h(intro)}</p><div class="buttons">{browse}{request_link(cls="button secondary")}</div></div>{image}</section>'
        if public is None or not categories:
            return hero_html
        groups = grouped(public_catalog)
        stats = [(len(public_catalog), lt["stat_products"]), (len(groups) if show_categories else 0, lt["stat_categories"]),
                 (len(market_directory), lt["stat_markets"]), (len(enabled), lt["stat_languages"])]
        strip = ""
        if site.get("home_statistics", True):
            strip = '<dl class="stats-strip">' + "".join(
                f'<div><dt>{h(label)}</dt><dd>{value}</dd></div>' for value, label in stats if value) + '</dl>'
        tiles = []
        for category, members in groups:
            if not category:
                continue
            ordered = sorted(members, key=lambda x: not x.get("featured"))  # featured first, stable otherwise
            photos = [x for x in ordered if x["media"]]
            hero_item = next((x for x in public_catalog if x["media"]), None)
            photo = next((x for x in photos if x is not hero_item), photos[0] if photos else None)
            img = (f'<img src="/media/{site_id}/{quote(photo["media"][0]["path"], safe="/")}" alt="{h(product_name(photo))}" '
                   f'width="480" height="320" loading="lazy">' if photo else '<div class="placeholder"></div>')
            names = " · ".join(product_name(x) for x in ordered[:3])
            tiles.append(f'<a class="category-tile" href="{h(category_anchor(category))}">{img}<span>'
                         f'<strong>{h(category["labels"][locale])}</strong>'
                         f'<em>{h(lt["items_n"].format(n=len(members)))}</em><small>{h(names)}</small></span></a>')
        if not show_categories:
            return hero_html + strip
        heading = f'<div class="section-title"><h2>{h(lt["categories"])}</h2></div>'
        return hero_html + strip + heading + '<div class="category-tiles">' + "".join(tiles) + '</div>'

    def market_grid():
        if market:
            return f'<p>{h(t["market_body"])}</p>{request_link({"destination_country":entity},"button")}'
        if not market_directory:
            return ""
        entries = []
        for row, target, language in market_directory:
            name = country_name(row, language)
            if language == locale:
                entries.append(link(url(target), name, "chip"))
            else:
                entries.append(f'<a class="chip market-language-link" href="{h(f"{prefix}/{language}/{target}")}" '
                               f'hreflang="{h(language)}"><span lang="{h(language)}">{h(name)}</span>'
                               f'<small lang="{h(language)}">{h(LABELS[language])}</small></a>')
        listing = '<div class="markets market-directory">' + "".join(entries) + '</div>'
        if page == "home":
            return f'<section class="home-markets"><div class="section-head"><h2>{link(url("markets"), t["markets"])}</h2></div>{listing}</section>'
        if compact_page:
            return listing
        return f'<p>{h(t["market_body"])}</p>{listing}'

    def contact_channels(cls=""):
        names = {"whatsapp": "WhatsApp", "telegram": "Telegram", "email": t["email"]}
        entries = []
        for channel, config in site["contact"].items():
            target = safe_contact(channel, config)
            label = names.get(channel, channel)
            if target:
                if channel == "email":
                    label = config["address"]
                elif channel == "phone":
                    label = config.get("display") or config["number"]
                elif config.get("username"):
                    label = f"{label} {config['username']}"
                entries.append(channel_link(channel, target, label, cls))
            elif channel == "whatsapp" and config.get("enabled") and config.get("username"):
                username = h(config["username"])
                entries.append(f'<span class="{h(cls)}">WhatsApp <bdi>{username}</bdi></span>')
        return entries

    def contact():
        if page == "about" and not site.get("show_about_intro", True):
            return ""
        channels = '<div class="markets">' + "".join(contact_channels("chip")) + '</div>'
        if not contact_only or page != "contact":
            return channels
        selected = []
        item = next((x for x in public_catalog if x["id"] == args.get("item")),None)
        destination = next((x for x in public_markets if x["country_code"] == args.get("destination_country")),None)
        if item:
            selected.append(f'<p><strong>{h(t["item"])}</strong> {h(product_name(item))}</p>')
        if destination:
            selected.append(f'<p><strong>{h(t["destination_country"])}</strong> {h(country_name(destination))}</p>')
        fields = "".join(f'<li>{h(field)}</li>' for field in contact_details["fields"])
        return (f'{channels}<p class="notice reply-window">{h(contact_details["reply"])}</p>'
                f'<section class="panel purchase-checklist"><h2>{h(contact_details["heading"])}</h2>'
                f'{"".join(selected)}<ul>{fields}</ul></section>')

    def content_list():
        if resources_directory_only:
            return ""
        if page in {"privacy", "terms"}:
            return f'<p>{h(t["privacy_body"])}</p>'
        return f'<article><h2>{h(t["guide"])}</h2><p>{h(t["guide_body"])}</p></article>'

    def documents():
        target = "credentials" if "credentials" in site["navigation"] else "about"
        if page != target or not data.get("company_documents"):
            return ""
        cards = []
        for document in data["company_documents"]:
            title = local_name(document["labels"],locale)
            url = f'/media/{site_id}/{quote(document["path"],safe="/")}'
            cards.append(f'<figure class="credential-card"><a href="{url}">'
                         f'<img src="{url}" alt="{h(title)}" width="{document["width"]}" height="{document["height"]}">'
                         f'</a><figcaption>{h(title)}</figcaption></figure>')
        heading = f'<h2>{h(COMPANY_DOCUMENTS.get(locale, COMPANY_DOCUMENTS["en"]))}</h2>' if page == "about" else ""
        return f'<section class="company-credentials">{heading}<div class="credential-grid">{"".join(cards)}</div></section>'

    def preview_questions():
        if public is not None:
            return ""
        items = [x for x in data["questions"] if x["locale"] == locale and (not current or x["item_id"] == entity)]
        if not items:
            return ""
        rows = "".join(f'<li>{h(item["text"])}</li>' for item in items[:8])
        return f'<section><h2>{h(lt["questions"])}</h2><ul>{rows}</ul></section>'

    components = {"hero":hero,"catalog_grid":catalog,"market_grid":market_grid,"contact":contact,
                  "rfq":rfq,"faq":preview_questions,"content_list":content_list,
                  "facts":lambda: f'<p>{h(search_entry.get("intro", t["about_body"]))}</p>'
                  if page == "about" and site.get("show_about_intro", True) else "",
                  "cta":lambda: f'<aside class="callout"><h2>{h(t["inquiry_prompt"])}</h2>{request_link(cls="button")}</aside>'}
    title = search_entry.get("heading") or (
        product_name(current) if current else country_name(market) if market else t.get(page,page))
    process_is_primary = (page == "about" and public is not None
                          and not site.get("show_about_intro", True)
                          and bool((data.get("process") or {}).get("steps")))
    body = ""
    if resources_directory_only or compact_page:
        body = f'<h1 class="visually-hidden">{h(nav_label(route))}</h1>'
    elif page != "home" and not process_is_primary:
        body = f'<div class="page-head"><h1>{h(title)}</h1></div>'
    answers = search_entry.get("answers", [])
    comparison = search_entry.get("comparison")
    direct_answers = standalone_answers or (compact_guide and not comparison)
    answer_section = ""

    def field_list(fields, language):
        rows = "".join(f'<div><dt>{h(label)}</dt><dd>{h(value)}</dd></div>' for label, value in fields)
        return f'<dl class="spec-fields" lang="{h(language)}">{rows}</dl>'

    if answers:
        articles = []
        level = "h2" if direct_answers else "h3"
        for answer in answers:
            references = []
            if comparison:
                references.append(link("#specifications", search_entry["heading"]))
            related = answer["related_route"]
            if related and not compact_guide:
                context = {"item": entity} if related == "contact" and page == "detail" else None
                references.append(link(url(related, context), localized.get(related, {}).get("heading") or t.get(related, related)))
            for source in answer["sources"]:
                references.append(link(source["url"], source["label"]))
            links_html = f'<p class="answer-links">{" · ".join(references)}</p>' if references else ""
            content = (field_list(answer["fields"], answer["fields_lang"]) if answer.get("fields") else
                       "".join(f'<p>{h(line)}</p>' for line in answer["description"].splitlines() if line.strip()))
            identifier = f'answer-{h(answer["id"])}'
            question = h(answer["question"])
            if comparison:
                articles.append(f'<details><summary><h3>{question}</h3></summary>'
                                f'<article id="{identifier}">{content}{links_html}</article></details>')
            else:
                articles.append(f'<article id="{identifier}"><{level}>{question}</{level}>{content}{links_html}</article>')
        attributes = ('id="purchase-answers" class="purchase-answers comparison-answers"'
                      if comparison else 'class="purchase-answers"')
        heading = "" if direct_answers else f'<h2>{h(search_entry["answer_heading"])}</h2>'
        answer_section = f'<section {attributes}>{heading}{"".join(articles)}</section>'
        if not comparison and page != "detail":
            body += answer_section
    if page == "detail" and "catalog_grid" not in blueprint["components"]:
        body += catalog()
    sections = search_entry.get("sections",[])
    if sections:
        items_by_id = {item["id"]: item for item in public_catalog}
        def section_target(section):
            if section.get("profile"):
                return "#profile-" + section["profile"]["id"]
            return "#answer-" + section["answer_id"] if section.get("answer_id") else None

        def profile_panel(section, collapsed=False):
            profile = section["profile"]
            heading = h(section["heading"])
            fields = field_list(profile["fields"], profile["lang"])
            answer = section.get("answer_id")
            question = link("#answer-" + answer, lt["read_answer"], "small-link") if answer else ""
            content = (f'<div id="profile-{h(profile["id"])}" class="profile-content">'
                       f'{fields}{question}</div>')
            if collapsed:
                return f'<details class="spec-profile"><summary><h3>{heading}</h3></summary>{content}</details>'
            summary = (f'<p>{h(section["body"])}</p>'
                       if page == "detail" and profile["lang"] != locale and section.get("body") else "")
            return f'<section class="spec-profile"><h2>{heading}</h2>{summary}{content}</section>'

        def comparison_card(section):
            target = section_target(section)
            heading = link(target, section["heading"]) if target else h(section["heading"])
            return f'<section>{section_cards(section, heading)}</section>'

        def section_cards(section, heading=""):
            target = section_target(section)
            photo = data.get("guide_photos", {}).get(section.get("photo"))
            if photo:
                label = photo["labels"][locale]
                image = (f'<img loading="lazy" src="/media/{site_id}/{h(photo["path"])}" alt="{h(label)}" '
                         f'width="{photo["width"]}" height="{photo["height"]}">')
                if target:
                    image = f'<a href="{h(target)}">{image}</a>'
                credit = "" if central_credits else (
                    f'<details class="photo-credit"><summary>{h(CREDIT_LABEL.get(locale, CREDIT_LABEL["en"]))}</summary>'
                    f'{link(photo["source_url"], photo["author"])} · {link(photo["license_url"], photo["license"])} · '
                    f'{h(IMAGE_EDIT.get(locale, IMAGE_EDIT["en"]))}</details>')
                return (f'<figure>{image}</figure><div class="spec-card-body"><h2>{heading}</h2>'
                        f'<p class="spec-photo-label">{h(label)}</p>{credit}</div>')
            if section.get("photo_product"):
                item = next((i for i in data["catalog"] if i["id"] == section["photo_product"]), None)
                if item:
                    return picture(item, target=target, after_image=f'<div class="spec-card-body"><h2>{heading}</h2></div>')
            items = [items_by_id[key] for key in section.get("products", []) if key in items_by_id]
            if comparison and items:
                details = " · ".join(link(url("detail/" + item["id"]), product_name(item)) for item in items)
                info = f'<div class="spec-card-body"><h2>{heading}</h2><p>{details}</p></div>'
                return picture(items[0], detail_link=True, target=target, after_image=info)
            return cards(items) if items else (f'<div class="spec-card-body"><h2>{heading}</h2></div>' if heading else "")
        if comparison:
            notes = comparison.get("notes")
            jump_links = [link("#specifications", search_entry["heading"], "button")]
            if notes:
                jump_links.append(link("#specification-notes", notes["heading"], "button"))
            if answers:
                jump_links.append(link("#purchase-answers", search_entry["answer_heading"]))
            body += f'<nav class="spec-contents" aria-label="{h(lt["quick_links"])}">{"".join(jump_links)}</nav>'
            if comparison.get("show_gallery", True):
                body += '<div class="spec-gallery">' + "".join(
                    comparison_card(s) for s in sections) + '</div>'
            headers = "".join(f'<th scope="col">{h(v)}</th>' for v in comparison["columns"])
            rows = "".join(f'<tr><th scope="row">{h(row[0])}</th>' +
                           "".join(f'<td>{h(v)}</td>' for v in row[1:]) + '</tr>' for row in comparison["rows"])
            body += (f'<section id="specifications" class="process-table"><div class="table-scroll" tabindex="0">'
                     f'<table><caption>{h(search_entry["heading"])}</caption><thead><tr>{headers}</tr></thead>'
                     f'<tbody>{rows}</tbody></table></div></section>')
            profiles = [profile_panel(s, collapsed=True) for s in sections if s.get("profile")]
            if profiles:
                body += f'<div class="spec-profiles">{"".join(profiles)}</div>'
            if notes:
                rows = "".join(f'<tr><th scope="row">{h(label)}</th><td>{h(detail)}</td></tr>'
                               for label, detail in notes["rows"])
                body += (f'<section id="specification-notes" class="process-table">'
                         f'<table><caption>{h(notes["heading"])}</caption><tbody>{rows}</tbody></table></section>')
            body += answer_section
        else:
            body += '<div class="search-content">' + "".join(
                profile_panel(section) if section.get("profile") else
                f'<section><h2>{h(section["heading"])}</h2><p>{h(section["body"])}</p>{section_cards(section)}</section>'
                for section in sections
            ) + '</div>'
    if page == "detail":
        body += answer_section
    def home_extras(include_answers=True):
        """Procurement guide cards and a teaser of published answers (AEO hub) on the home page."""
        if public is None or page != "home" or not categories:
            return ""
        html = ""
        guides = sorted(r for r in localized if GUIDE.fullmatch(r) and available(data, locale, r))
        if guides:
            html += (f'<div class="section-title"><h2>{h(lt["guides"])}</h2></div><div class="guide-cards">' + "".join(
                f'<a class="guide-card" href="{h(url(r))}"><strong>{h(localized[r]["heading"])}</strong>'
                f'<span>{h(localized[r]["description"])}</span></a>' for r in guides) + '</div>')
        if not include_answers:
            return html
        answered = [(r, a) for r, entry in localized.items() if available(data, locale, r)
                    for a in entry.get("answers", [])]
        answered.sort(key=lambda pair: (not pair[0].startswith("guide/"), pair[0]))
        if answered:
            html += (f'<div class="section-title"><h2>{h(lt["questions"])}</h2></div><div class="question-list">' + "".join(
                f'<article><h3>{h(a["question"])}</h3><p>{h(a["description"][:180] + ("…" if len(a["description"]) > 180 else ""))}</p>'
                f'{link(url(r) + "#answer-" + a["id"], lt["read_answer"], "small-link")}</article>'
                for r, a in answered[:4]) + '</div>')
        return html

    def process_backlink():
        """On a guide page, link back to the first process step that cites it."""
        steps = (data.get("process") or {}).get("steps") or []
        step = next((s for s in steps if s.get("related") == route), None)
        if public is None or not step:
            return ""
        text = data["process"]["heading"][locale]
        return f'<p class="step-guide">{link(url("about") + "#step-" + step["id"], text, "small-link")}</p>'

    def process(full):
        """Ordered buying process from release data: a numbered strip on home, the full table on about."""
        steps = (data.get("process") or {}).get("steps")
        if public is None or not steps:
            return ""
        level = "h1" if full and process_is_primary else "h2"
        heading = f'<div class="section-title"><{level}>{h(data["process"]["heading"][locale])}</{level}></div>'
        if not full:
            strip = "".join(f'<li><span>{n}</span>{h(s["name"][locale])}</li>' for n, s in enumerate(steps, 1))
            more = link(url("about") + "#process", lt["process_more"], "small-link")
            return f'<section class="process">{heading}<ol class="process-strip">{strip}</ol>{more}</section>'
        rows = "".join(
            f'<li id="step-{h(s["id"])}"><span class="step-no">{n}</span><div><h3>{h(s["name"][locale])}</h3><dl>'
            f'<dt>{h(lt["process_task"])}</dt><dd>{h(s["task"][locale])}</dd>'
            f'<dt>{h(lt["process_output"])}</dt><dd>{h(s["output"][locale])}</dd></dl></div></li>'
            for n, s in enumerate(steps, 1))
        flows = "".join(
            f'<div class="flow" id="flow-{h(f["id"])}"><h3>{h(f["label"][locale])}</h3><ol class="flow-chain">'
            + "".join(f'<li><span>{h(node[locale])}</span></li>' for node in f["nodes"]) + '</ol></div>'
            for f in data["process"].get("flows", []))
        flows = f'<div class="process-flows">{flows}</div>' if flows else ""
        return f'<section class="process" id="process">{heading}<ol class="process-steps">{rows}</ol>{flows}</section>'

    def process_tables():
        """Reference tables (responsibilities, costs) as real tables: answer engines lift rows verbatim."""
        html = ""
        for key, prefix in seo.PROCESS_TABLES.items():
            table = (data.get("process") or {}).get(key)
            if public is None or not table or not ((page == "about" and table["about"]) or route in table["guides"]):
                continue
            head = "".join(f'<th scope="col">{h(c[locale])}</th>' for c in table["columns"])
            rows = "".join(
                f'<tr id="{prefix}-{h(r["id"])}"><th scope="row">{h(r["cells"][0][locale])}</th>'
                + "".join(f'<td>{h(c[locale])}</td>' for c in r["cells"][1:]) + '</tr>'
                for r in table["rows"])
            note = f'<p class="table-note">{h(table["note"][locale])}</p>' if table.get("note") else ""
            html += (f'<section class="process-table {key}" id="{key}"><div class="section-title">'
                     f'<h2>{h(table["heading"][locale])}</h2></div><div class="table-scroll"><table>'
                     f'<thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table></div>{note}</section>')
        return html

    def buyer_navigation():
        destinations = [("resources", lt["guides"])]
        workflow = data.get("process") or {}
        if workflow.get("steps"):
            destinations.append(("about", workflow["heading"][locale]))
        panels = []
        for target, label in destinations:
            if not available(data, locale, target):
                continue
            destination = url(target) + ("#process" if target == "about" else "")
            panels.append(f'<a href="{h(destination)}"><h2>{h(label)}</h2><span aria-hidden="true">→</span></a>')
        return '<div class="buyer-navigation">' + "".join(panels) + '</div>' if panels else ""

    if page == "home" and "home_components" in site:
        components.update(buyer_navigation=buyer_navigation, home_products=lambda: catalog(show_all=True),
                          home_guides=lambda: home_extras(include_answers=False),
                          process_overview=lambda: process(False))
        body += "".join(components[name]() for name in site["home_components"])
    else:
        body += "".join((home_extras() + process(False) if name == "market_grid" and page == "home" else "")
                        + components[name]()
                        for name in blueprint["components"] if name != "rfq" or (page != "detail" and not contact_only))
    def media_attributions():
        photos = {
            photo["path"]: (product_name(item), photo)
            for item in public_catalog
            for photo in item["media"]
            if photo.get("provenance") == "licensed_reference"
        }
        photos.update((photo["path"], (photo["labels"][locale], photo))
                      for photo in data.get("guide_photos", {}).values())
        rows = []
        for path, (label, photo) in photos.items():
            source = media_link(photo.get("source_url"))
            license_url = media_link(photo.get("license_url"))
            if source and license_url and photo.get("author") and photo.get("license"):
                image_url = f'/media/{site_id}/{quote(path, safe="/")}'
                rows.append(
                    f'<li>{link(image_url, label)} · {link(source, photo["author"])} · '
                    f'{link(license_url, photo["license"])} · {h(IMAGE_EDIT.get(locale, IMAGE_EDIT["en"]))}</li>'
                )
        if not rows:
            return ""
        heading = CREDIT_LABEL.get(locale, CREDIT_LABEL["en"])
        return (f'<section class="search-related" id="photo-credits"><h2>{h(heading)}</h2>'
                f'<ul>{"".join(rows)}</ul></section>')

    if page == "about":
        body += process(True)
    if page in {"about", "guide"}:
        body += process_tables()
    if page == "guide" and not compact_guide:
        body += process_backlink()
    body += documents()
    if page in {"privacy", "terms"} and "content_list" not in blueprint["components"]:
        body += content_list()
    if page == "privacy" and central_credits:
        body += media_attributions()
    if market and "market_grid" not in blueprint["components"]:
        body += market_grid()
    if page == "resources" and region_field:
        body += f'<h2>{h(t["regions"])}</h2>' + catalog()
    related = [] if compact_guide else search_entry.get("links", [])
    if page == "resources" and public is not None:
        excluded = set(site.get("guide_directory_exclusions", ()))
        related = [r for r in related if r not in excluded]
        guides = list(dict.fromkeys([r for r in related if GUIDE.fullmatch(r)] +
                                    sorted(r for r in localized if GUIDE.fullmatch(r))))
        guides = [r for r in guides if r not in excluded and available(data, locale, r)]
        if guides:
            body += '<div class="guide-cards resource-directory">' + "".join(
                f'<a class="guide-card" href="{h(url(r))}"><strong>{h(localized[r]["heading"])}</strong>'
                f'<span>{h(localized[r]["description"])}</span></a>' for r in guides) + '</div>'
            related = [r for r in related if r not in guides]
    if related:
        body += f'<section class="search-related"><h2>{h(t["resources"])}</h2><ul>' + "".join(
            f'<li>{link(url(target),localized.get(target,{}).get("heading") or t.get(target,target))}</li>'
            for target in related
        ) + '</ul></section>'
    sources = search_entry.get("sources",[])
    if sources:
        body += '<ul class="search-sources">' + "".join(
            f'<li>{link(source["url"],source["label"])}</li>' for source in sources) + '</ul>'
    if bottom_contact:
        body += f'<aside class="callout">{link(url("contact"), nav_label("contact"), "button")}</aside>'
    nav = "".join(link(url(p), nav_label(p), "active" if p == route or p == page else "")
                  for p in site["navigation"])
    localized_groups = [key for key in enabled if available(data, key, route)]
    local_links = []
    for key in enabled:
        localized_route = route if key in localized_groups else "home"
        current = ' aria-current="page"' if key == locale else ""
        path = f"{prefix}/{key}/{localized_route}"
        local_links.append(f'<a lang="{h(key)}"{current} href="{h(path)}">{h(LABELS[key])}</a>')
    footer_privacy = site.get("footer_privacy_link", True)
    privacy_link = link(url("privacy"), t["privacy"]) if footer_privacy else ""
    footer = f'<footer><strong>{h(brand)}</strong><div>{privacy_link} {link(url("contact"),t["contact"])}</div></footer>'
    channels = contact_channels()
    topbar = (
        '<div class="topbar"><div>' + "".join(channels) + '</div></div>'
        if public is not None and channels else ""
    )
    if public is not None and categories:
        home_intro = localized.get("home", {}).get("intro") or t["intro"]
        footer_routes = [*site["navigation"], "privacy"] if footer_privacy else site["navigation"]
        columns = [
            f'<div><strong class="footer-brand">{h(brand)}</strong><p>{h(home_intro)}</p></div>',
            (f'<div><h2>{h(lt["categories"])}</h2><ul class="footer-category-links">' + "".join(
                f'<li>{link(category_anchor(c), c["labels"][locale])}</li>' for c, _ in grouped(public_catalog) if c)
             + '</ul></div>') if show_categories else "",
            f'<div><h2>{h(lt["quick_links"])}</h2><ul class="footer-quick-links">' + "".join(
                f'<li>{link(url(p), nav_label(p))}</li>' for p in footer_routes) + '</ul></div>',
            f'<div><h2>{h(t["contact"])}</h2><ul>' + "".join(
                f'<li>{entry}</li>' for entry in channels) + '</ul></div>',
        ]
        footer = f'<footer class="site-footer"><div class="footer-columns">{"".join(columns)}</div></footer>'
    banner = f'<div class="preview">{h(t["preview"])}</div>' if public is None else ""
    language_label = h(LANGUAGE_NAV[locale])
    current_language = h(LABELS[locale])
    language_nav = (
        f'<details class="languages"><summary aria-label="{language_label} · {current_language}">'
        f'{current_language}</summary><nav class="language-options" aria-label="{language_label}">'
        f'{"".join(local_links)}</nav></details>'
    )
    top = f'{banner}{topbar}<header><div class="masthead">{link(url("home"),brand,"brand")}{language_nav}</div><nav class="main-nav">{nav}</nav></header>'
    canonical = url(route or "home")
    indexable = public is not None and public.get("indexable", False) and eligible(data,locale,route)
    alternates = ""
    if public is not None:
        canonical = public["origin"] + canonical
    if indexable:
        indexed_locales = [key for key in localized_groups if eligible(data,key,route)]
        default = site["default_locale"]
        alternate_routes = [(key,key) for key in indexed_locales]
        if default in indexed_locales:
            alternate_routes.append(("x-default",default))
        for lang,key in alternate_routes:
            href = public["origin"] + f"/{key}/{route}"
            alternates += f'<link rel="alternate" hreflang="{h(lang)}" href="{h(href)}">'
        if page in {"detail","market","guide"}:
            parent = {"detail":"catalog","market":"markets","guide":"resources"}[page]
            crumbs = {"@context":"https://schema.org","@type":"BreadcrumbList","itemListElement":[
                {"@type":"ListItem","position":1,"name":t["home"],"item":public["origin"]+url("home")},
                {"@type":"ListItem","position":2,"name":t[parent],"item":public["origin"]+url(parent)},
                {"@type":"ListItem","position":3,"name":title,"item":canonical},
            ]}
            payload = json.dumps(crumbs,ensure_ascii=False).replace("<","\\u003c")
            alternates += f'<script type="application/ld+json">{payload}</script>'
            alternates += seo.json_ld({
                "@context":"https://schema.org","@type":"WebPage","@id":canonical+"#webpage","url":canonical,
                "name":title,"description":search_entry.get("description",t["intro"]),"inLanguage":locale,
                "isPartOf":{"@id":public["origin"]+"/#website"},"publisher":{"@id":public["origin"]+"/#organization"}})
    description = search_entry.get("description",t["intro"])
    page_title = f'{search_entry.get("title", title)} | {brand}' if search_entry else f"{brand} · {title}"
    verification = "".join(f'<meta name="{h(name)}" content="{h(value)}">'
                           for name, value in public.get("verification", {}).items()) if indexable else ""
    head = f'<meta name="description" content="{h(description)}"><link rel="canonical" href="{h(canonical)}">{alternates}{verification}'
    if public is not None:
        head += seo.icon_links(site)
    if indexable:
        origin = public["origin"]
        item = next((x for x in data["catalog"] if x["id"] == entity), None) if page == "detail" else None
        featured = item if item and item["media"] else next((x for x in public_catalog if x["media"]), None)
        image = image_alt = None
        if featured:
            image = f'{origin}/media/{site_id}/{quote(featured["media"][0]["path"], safe="/")}'
            image_alt = product_name(featured)
        head += seo.social_tags(title=page_title, description=description, url=canonical, locale=locale,
                                locales=[key for key in localized_groups if eligible(data, key, route)],
                                brand=brand, image=image, image_alt=image_alt,
                                kind="article" if page in {"detail", "market", "guide"} else "website")
        if page in {"home", "about"}:
            email = site["contact"].get("email", {})
            phone = site["contact"].get("whatsapp", {})
            org = seo.organization(origin=origin, brand=brand, locale_home=origin + url("home"), locales=enabled,
                                   email=email.get("address") if email.get("enabled") else None)
            dial = safe_contact("phone", site["contact"].get("phone"))
            if dial:
                org["telephone"] = dial.removeprefix("tel:")
            elif phone.get("enabled") and isinstance(phone.get("phone"), str) and org.get("contactPoint"):
                org["contactPoint"][0]["telephone"] = phone["phone"]
            head += seo.json_ld(org)
        if page == "home":
            head += seo.json_ld(seo.website(origin=origin, brand=brand, url=canonical, locale=locale))
        if page == "catalog" and public_catalog:
            for category, members in grouped(public_catalog) if show_categories else [(None, public_catalog)]:
                name = category["labels"][locale] if category else title
                head += seo.json_ld(seo.item_list(name, [(product_name(x), origin + url("detail/" + x["id"]))
                                                         for x in members]))
    return shell(page_title, f"{top}<main>{body}</main>{footer}", locale, head, site["theme"],
                 indexable=indexable, inline_css=public.get("inline_css") if public else None)
