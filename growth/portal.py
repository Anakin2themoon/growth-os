from html import escape
from urllib.parse import quote, urlencode, urlsplit
from uuid import uuid4

from .i18n import LABELS, TEXT, translations


def h(value):
    return escape(str(value), quote=True)


def link(url, text, cls=""):
    return f'<a class="{h(cls)}" href="{h(url)}">{h(text)}</a>'


def shell(title, content, locale="zh", head="", theme=None):
    style = ""
    if theme:
        style = f'<style>:root{{--key:{theme["primary"]};--paper:{theme["background"]};--accent:{theme["accent"]}}}</style>'
    direction = "rtl" if locale.split("-")[0] in {"ar", "fa", "he", "ur"} else "ltr"
    return f'''<!doctype html><html lang="{h(locale)}" dir="{direction}"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow">
    <title>{h(title)}</title><link rel="stylesheet" href="/style.css">{style}{head}</head><body>{content}</body></html>'''


def local_name(names, locale):
    if not isinstance(names, dict):
        return str(names or "")
    return names.get(locale) or names.get("en") or names.get("zh") or next(iter(names.values()), "")


def safe_contact(kind, data):
    if not isinstance(data, dict) or not data.get("enabled"):
        return ""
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


def render(site_id, data, locale, route, args):
    site = data["site"]
    enabled = [key for key in site["locales"] if key in TEXT]
    if locale not in enabled:
        raise LookupError()
    t = translations(locale)
    base = f"/preview/{site_id}/{locale}"
    page, _, entity = route.partition("/")
    page = page or "home"
    blueprint = next((p for p in data["pages"] if p["id"] == page or (page == "detail" and p["type"] == "detail")), None)
    brand = site["brand"]["name"]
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

    def country_name(row):
        return row.get("name_zh", row["country_code"]) if locale == "zh" else row["country_code"]

    def picture(item):
        if item and item["media"]:
            path = quote(item["media"][0]["path"], safe="/")
            return f'<figure><img src="/media/{site_id}/{path}" alt="{h(local_name(item["names"], locale))}" width="720" height="480"><figcaption>{h(t["reference"])}</figcaption></figure>'
        return f'<div class="placeholder"><span>{h(t["image"])}</span></div>'

    def cards(items):
        result = []
        for item in items:
            name = local_name(item["names"], locale)
            candidate = item["attributes"].get(region_field["key"]) if region_field else None
            result.append(f'<article class="card">{picture(item)}<div class="card-body"><h3>{link(url("detail/" + item["id"]), name)}</h3>'
                          f'<p>{h(candidate or t["no_stock"])}</p>{link(url("rfq", {"item": item["id"]}), t["request"], "small-link")}</div></article>')
        return '<div class="cards">' + ("".join(result) or f'<p>{h(t["empty"])}</p>') + '</div>'

    def catalog():
        items = data["catalog"]
        if page == "detail":
            specs = "".join(f'<dt>{h(local_name(f["labels"], locale))}</dt><dd>{h(current["attributes"][f["key"]])} {h(f.get("unit",""))}</dd>'
                            for f in fields if f["visibility"] == "public" and current["attributes"].get(f["key"]) is not None)
            return f'<div class="detail">{picture(current)}<div><p>{h(t["no_stock"])}</p><dl>{specs}</dl>{link(url("rfq", {"item":entity}), t["request"], "button")}</div></div>'
        if page == "home":
            with_image = [x for x in items if x["media"]]
            prioritized = [x for x in items if any(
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
        return form + cards(shown)

    def rfq():
        if args.get("saved"):
            return f'<p role="status" class="notice">{h(t["saved"])}</p>'
        controls = []
        for field in site["rfq_fields"]:
            if field not in t:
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
        return f'<p>{h(t["privacy_body"])}</p><form class="rfq panel" method="post" action="{url("rfq")}"><input type="hidden" name="key" value="{uuid4().hex}">{tracking}{"".join(controls)}<button>{h(t["submit"])}</button></form>'

    def hero():
        photos = [x for x in data["catalog"] if x["media"]]
        image = picture(photos[0]) if photos else '<div class="hero-pattern" aria-hidden="true"></div>'
        return f'<section class="hero"><div><h1>{h(brand)}</h1><p>{h(t["intro"])}</p><div class="buttons">{link(url("catalog"),t["browse"],"button")}{link(url("rfq"),t["request"],"button secondary")}</div></div>{image}</section>'

    def market_grid():
        if market:
            return f'<p>{h(t["market_body"])}</p>{link(url("rfq",{"destination_country":entity}),t["request"],"button")}'
        if not data["markets"]:
            return ""
        if page == "home":
            return f'<div class="section-head"><h2>{h(t["markets"])}</h2>{link(url("markets"),t["markets"],"small-link")}</div>' + '<div class="markets">' + "".join(link(url("market/"+x["country_code"]),country_name(x),"chip") for x in data["markets"][:8]) + '</div>'
        return f'<p>{h(t["market_body"])}</p><div class="markets">' + "".join(link(url("market/"+x["country_code"]),country_name(x),"chip") for x in data["markets"]) + '</div>'

    def contact():
        names = {"whatsapp":"WhatsApp","telegram":"Telegram","email":t["email"]}
        links = []
        for channel, config in site["contact"].items():
            target = safe_contact(channel, config)
            if target:
                label = config.get("address", names.get(channel,channel)) if channel == "email" else names.get(channel,channel)
                links.append(link(target,label,"chip"))
        return '<div class="markets">' + "".join(links) + '</div>'

    def content_list():
        if page in {"privacy", "terms"}:
            return f'<p>{h(t["privacy_body"])}</p>'
        return f'<article><h2>{h(t["guide"])}</h2><p>{h(t["guide_body"])}</p></article>'

    def faq():
        items = [x for x in data["questions"] if x["locale"] == locale and (not current or x["item_id"] == entity)]
        return "".join(f'<details><summary>{h(x["text"])}</summary><p>{h(t["guide_body"])}</p></details>' for x in items[:8])

    components = {"hero":hero,"catalog_grid":catalog,"market_grid":market_grid,"contact":contact,
                  "rfq":rfq,"faq":faq,"content_list":content_list,"facts":lambda: f'<p>{h(t["about_body"])}</p>' if page=="about" else "",
                  "cta":lambda: f'<aside class="callout"><h2>{h(t["inquiry_prompt"])}</h2>{link(url("rfq"),t["request"],"button")}</aside>'}
    title = local_name(current["names"],locale) if current else country_name(market) if market else t.get(page,page)
    body = ""
    if page != "home":
        body = f'<div class="page-head"><h1>{h(title)}</h1></div>'
    if page == "detail" and "catalog_grid" not in blueprint["components"]:
        body += catalog()
    body += "".join(components[name]() for name in blueprint["components"] if page != "detail" or name != "rfq")
    if page in {"privacy", "terms"} and "content_list" not in blueprint["components"]:
        body += content_list()
    if market and "market_grid" not in blueprint["components"]:
        body += market_grid()
    if page == "resources" and region_field:
        body += f'<h2>{h(t["regions"])}</h2>' + catalog()
    nav = "".join(link(url(p),t.get(p,p),"active" if p==page else "") for p in site["navigation"])
    local_links = "".join(link(f"/preview/{site_id}/{key}/{route or 'home'}",LABELS[key],"active" if key==locale else "") for key in enabled)
    footer = f'<footer><strong>{h(brand)}</strong><div>{link(url("privacy"),t["privacy"])} {link(url("contact"),t["contact"])}</div></footer>'
    top = f'<div class="preview">{h(t["preview"])}</div><header><div class="masthead">{link(url("home"),brand,"brand")}<nav class="languages">{local_links}</nav></div><nav class="main-nav">{nav}</nav></header>'
    head = f'<meta name="description" content="{h(t["intro"])}"><link rel="canonical" href="{h(url(route or "home"))}">'
    return shell(f"{brand} · {title}",f"{top}<main>{body}</main>{footer}",locale,head,site["theme"])
