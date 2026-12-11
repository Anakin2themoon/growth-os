"""Published-site listener, with a separate production inbox."""
import argparse
import hashlib
import hmac
import io
import json
import math
import os
import re
from datetime import date
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit
from xml.sax.saxutils import escape

from PIL import Image

from . import admin, portal, seo
from .google_login import GoogleLogin
from .i18n import TEXT
from .packages import read_package
from .search_content import BING_FILE, GUIDE, available, eligible, load_search_content, load_webmaster_verification, search_settings
from .server import Handler, PreviewServer, require
from .store import Store

TENANT = "public-inquiries"
LOCAL_TENANT = "local-google-inquiries"
TRACKING = ("utm_source","utm_medium","utm_campaign")
CONTINUATION = ("item","destination_country",*TRACKING)
# Query parameters that never change page content; Yandex folds them into one URL.
CLEAN_PARAMS = ("item&destination_country&utm_source&utm_medium&utm_campaign",)


def release_images(root, entries, locales, folder, prefix):
    documents, images = [], {}
    root = (root / folder).resolve()
    if not isinstance(entries, list) or len(entries) > 20:
        raise ValueError("Invalid company document list")
    for entry in entries:
        name = entry["file"]
        labels = entry["labels"]
        if (not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,79}\.webp",name)
                or not isinstance(labels,dict) or not all(
                    isinstance(labels.get(locale),str) and 0 < len(labels[locale].strip()) <= 160 for locale in locales
                )):
            raise ValueError("Invalid company document entry")
        path = (root / name).resolve()
        if path.parent != root or path.stat().st_size > 3_000_000:
            raise ValueError("Invalid company document path or size")
        body = path.read_bytes()
        if hashlib.sha256(body).hexdigest() != entry["sha256"]:
            raise ValueError("Company document digest differs")
        with Image.open(io.BytesIO(body),formats=["WEBP"]) as image:
            if image.width * image.height > 4_000_000 or getattr(image,"n_frames",1) != 1:
                raise ValueError("Invalid company document image")
            image.load()
            width,height = image.size
        url = prefix + "/" + name
        if url in images:
            raise ValueError("Duplicate company document")
        images[url] = body
        documents.append(dict(path=url,labels=labels,width=width,height=height))
    return documents, images


def catalog_categories(entries, locales, items):
    """Validate release catalog categories: [{id, labels{locale}, items[]}], each item in at most one."""
    if not isinstance(entries, list) or len(entries) > 12:
        raise ValueError("Invalid catalog category list")
    seen_ids, seen_items, result = set(), set(), []
    for entry in entries:
        category_id, labels, members = entry.get("id"), entry.get("labels"), entry.get("items")
        if (not isinstance(category_id, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,39}", category_id)
                or category_id in seen_ids or not isinstance(labels, dict) or not isinstance(members, list)
                or not all(isinstance(labels.get(locale), str) and 0 < len(labels[locale].strip()) <= 60
                           for locale in locales)):
            raise ValueError(f"Invalid catalog category: {category_id}")
        if not members or set(members) - set(items) or seen_items & set(members) or len(set(members)) != len(members):
            raise ValueError(f"Catalog category items are unknown or repeated: {category_id}")
        seen_ids.add(category_id)
        seen_items.update(members)
        result.append(dict(id=category_id, labels={locale: labels[locale] for locale in locales}, items=list(members)))
    return result


def procurement_process(entry, locales):
    """Validate an optional ordered buying process: {heading{locale}, steps[{id, name, task, output}]}."""
    if not entry:
        return None
    def text(labels, limit):
        return (isinstance(labels, dict) and all(isinstance(labels.get(locale), str)
                and 0 < len(labels[locale].strip()) <= limit for locale in locales))
    steps = entry.get("steps") if isinstance(entry, dict) else None
    if not text(entry.get("heading") if isinstance(entry, dict) else None, 100) or not isinstance(steps, list) \
            or not 1 < len(steps) <= 16:
        raise ValueError("Invalid procurement process")
    ids = [step.get("id") if isinstance(step, dict) else None for step in steps]
    if len(set(ids)) != len(ids) or not all(isinstance(i, str) and re.fullmatch(r"[a-z][a-z0-9-]{0,39}", i) for i in ids) \
            or not all(text(step.get("name"), 80) and text(step.get("task"), 240) and text(step.get("output"), 240)
                       and (step.get("related") is None or (isinstance(step["related"], str) and GUIDE.fullmatch(step["related"])))
                       for step in steps):
        raise ValueError("Invalid procurement process step")
    flows = entry.get("flows", [])
    if not isinstance(flows, list) or len(flows) > 6 or not all(
            isinstance(f, dict) and isinstance(f.get("id"), str) and re.fullmatch(r"[a-z][a-z0-9-]{0,39}", f["id"])
            and text(f.get("label"), 60) and isinstance(f.get("nodes"), list) and 1 < len(f["nodes"]) <= 12
            and all(text(node, 80) for node in f["nodes"]) for f in flows) \
            or len({f["id"] for f in flows}) != len(flows):
        raise ValueError("Invalid procurement process flow")
    pick = lambda labels: {locale: labels[locale] for locale in locales}
    tables = {key: process_table(entry[key], text, pick) for key in seo.PROCESS_TABLES if entry.get(key) is not None}
    return dict(heading=pick(entry["heading"]), **tables, steps=[
        dict(id=s["id"], name=pick(s["name"]), task=pick(s["task"]), output=pick(s["output"]),
             **({"related": s["related"]} if s.get("related") else {})) for s in steps],
        flows=[dict(id=f["id"], label=pick(f["label"]), nodes=[pick(n) for n in f["nodes"]]) for f in flows])


def process_table(table, text, pick):
    """{heading, columns[3-5], rows[{id, cells}], guides[], about=True, note?} with every label localized."""
    if not isinstance(table, dict):
        raise ValueError("Invalid process table")
    columns, rows = table.get("columns"), table.get("rows")
    guides = table.get("guides", [table["guide"]] if table.get("guide") else [])
    row_ok = lambda r: (isinstance(r, dict) and isinstance(r.get("id"), str)
                        and re.fullmatch(r"[a-z][a-z0-9-]{0,39}", r["id"]) and isinstance(r.get("cells"), list)
                        and len(r["cells"]) == len(columns) and all(text(c, 240) for c in r["cells"]))
    if not text(table.get("heading"), 100) or not isinstance(columns, list) or not 2 < len(columns) <= 5 \
            or not all(text(c, 40) for c in columns) or not isinstance(rows, list) or not 1 < len(rows) <= 20 \
            or not all(row_ok(r) for r in rows) or len({r["id"] for r in rows}) != len(rows) \
            or not isinstance(guides, list) or not all(isinstance(g, str) and GUIDE.fullmatch(g) for g in guides) \
            or not isinstance(table.get("about", True), bool) \
            or (table.get("note") is not None and not text(table["note"], 600)):
        raise ValueError("Invalid process table")
    return dict(heading=pick(table["heading"]), columns=[pick(c) for c in columns],
                rows=[dict(id=r["id"], cells=[pick(c) for c in r["cells"]]) for r in rows],
                guides=list(guides), about=table.get("about", True),
                **({"note": pick(table["note"])} if table.get("note") else {}))


class Release:
    def __init__(self, path):
        config = json.loads(path.read_bytes())
        archive = (path.parent / config["package"]).read_bytes()
        if hashlib.sha256(archive).hexdigest() != config["sha256"]:
            raise ValueError("Release package digest differs")
        manifest, data, figures, _ = read_package(archive)
        approved = config["catalog_media"]
        featured = set(config.get("featured", []))
        if not featured <= approved.keys():
            raise ValueError("Featured items are missing from the catalog")
        catalog = []
        for row in data["catalog"]:
            if row["id"] not in approved:
                continue
            # One approved path, or an ordered list of up to 4 (shown as a rotating carousel).
            wanted = approved[row["id"]] if isinstance(approved[row["id"]], list) else [approved[row["id"]]]
            photos = [next((p for p in row["media"] if p["path"] == path), None) for path in wanted]
            if not 0 < len(photos) <= 4 or any(
                    not photo or photo.get("provenance") != "licensed_reference"
                    or photo.get("actual_batch") is not False or not photo.get("author")
                    or not portal.media_link(photo.get("source_url")) or not portal.media_link(photo.get("license_url"))
                    for photo in photos):
                raise ValueError(f"Item lacks a licensed image: {row['id']}")
            catalog.append(dict(id=row["id"],names=row["names"],kind=row["kind"],attributes={},media=photos,featured=row["id"] in featured))
        if len(catalog) != len(approved) or not catalog:
            raise ValueError("Catalog allowlist is invalid")
        site = data["site"]
        self.locales = tuple(locale for locale in site["locales"] if locale in TEXT)
        if site["default_locale"] not in self.locales:
            raise ValueError("Default locale unavailable")
        self.site = manifest["package_id"]
        photos = [photo for row in catalog for photo in row["media"]]
        paths = {photo["path"] for photo in photos}
        if config.get("unique_catalog_media"):
            source_urls = {photo["source_url"] for photo in photos}
            content_hashes = {hashlib.sha256(figures[name]).digest() for name in paths}
            if len(paths) != len(photos) or len(source_urls) != len(photos) or len(content_hashes) != len(photos):
                raise ValueError("Catalog products must have distinct photos")
        documents, document_images = release_images(path.parent,config.get("company_documents",[]),self.locales,"public-credentials","credentials")
        guide_entries = config.get("guide_photos", [])
        guide_photos, guide_images = release_images(path.parent,guide_entries,self.locales,"guide-photos","guides")
        for photo, entry in zip(guide_photos, guide_entries):
            if not (portal.media_link(entry.get("source_url")) and portal.media_link(entry.get("license_url"))
                    and entry.get("author") and entry.get("license")):
                raise ValueError("Guide image lacks attribution")
            photo.update({key: entry[key] for key in ("author","license","source_url","license_url")})
        self.figures = {name:figures[name] for name in paths}
        self.figures.update(document_images)
        self.figures.update(guide_images)
        # Build a public projection, without production inbox data or internal solution data.
        reply_days = config.get("contact_reply_days")
        if reply_days is not None and (
            not isinstance(reply_days,list) or len(reply_days) != 2
            or any(type(days) is not int for days in reply_days)
            or not 1 <= reply_days[0] <= reply_days[1] <= 30
        ):
            raise ValueError("Invalid business contact reply window")
        self.contact_only = reply_days is not None
        search_only = config.get("search_only_locales", [])
        if (not isinstance(search_only, list) or any(locale not in self.locales for locale in search_only)
                or (search_only and not self.contact_only)):
            raise ValueError("Invalid restricted public locales")
        brand_names = config.get("brand_names", {})
        if (not isinstance(brand_names, dict) or set(brand_names) - set(self.locales)
                or any(not isinstance(name, str) or not 0 < len(name.strip()) <= 80
                       for name in brand_names.values())):
            raise ValueError("Invalid localized public brand names")
        settings = {key:site[key] for key in ("theme","rfq_fields","default_locale")}
        if "home_components" in config:
            home = config["home_components"]
            if (not isinstance(home, list) or not home
                    or any(not isinstance(name, str) or name not in portal.HOME_COMPONENTS for name in home)
                    or len(home) != len(set(home))):
                raise ValueError("Invalid public home components")
            settings["home_components"] = home
        home_statistics = config.get("home_statistics", True)
        if type(home_statistics) is not bool:
            raise ValueError("Invalid public home statistics setting")
        settings["home_statistics"] = home_statistics
        central_credits = config.get("central_photo_credits", False)
        if type(central_credits) is not bool:
            raise ValueError("Invalid public photo credit setting")
        settings["central_photo_credits"] = central_credits
        footer_privacy_link = config.get("footer_privacy_link", True)
        if type(footer_privacy_link) is not bool:
            raise ValueError("Invalid public footer privacy link setting")
        settings["footer_privacy_link"] = footer_privacy_link
        show_about_intro = config.get("show_about_intro", True)
        if type(show_about_intro) is not bool:
            raise ValueError("Invalid public about introduction setting")
        settings["show_about_intro"] = show_about_intro
        show_resources_intro = config.get("show_resources_intro", True)
        if type(show_resources_intro) is not bool:
            raise ValueError("Invalid public resources introduction setting")
        settings["show_resources_intro"] = show_resources_intro
        directory_exclusions = config.get("guide_directory_exclusions", [])
        if (not isinstance(directory_exclusions, list)
                or any(not isinstance(route, str) or not GUIDE.fullmatch(route) for route in directory_exclusions)):
            raise ValueError("Invalid guide directory exclusions")
        settings["guide_directory_exclusions"] = directory_exclusions
        navigation = config.get("navigation", site["navigation"])
        standard_navigation = set(site["navigation"])
        if documents:
            standard_navigation.add("credentials")
        if (not isinstance(navigation, list) or not navigation
                or any(not isinstance(route, str) or (route not in standard_navigation and not GUIDE.fullmatch(route))
                       for route in navigation)
                or len(navigation) != len(set(navigation))):
            raise ValueError("Invalid public navigation")
        compact_pages = config.get("compact_pages", [])
        if (not isinstance(compact_pages, list)
                or any(not isinstance(route, str) or (route not in navigation and not GUIDE.fullmatch(route))
                       for route in compact_pages)):
            raise ValueError("Invalid compact public pages")
        settings["compact_pages"] = compact_pages
        navigation_labels = config.get("navigation_labels", {})
        if (not isinstance(navigation_labels, dict) or set(navigation_labels) - set(navigation)
                or any(not isinstance(labels, dict) or set(labels) - set(self.locales)
                       or any(not isinstance(label, str) or not 0 < len(label.strip()) <= 80 for label in labels.values())
                       for labels in navigation_labels.values())):
            raise ValueError("Invalid localized navigation labels")
        settings.update(brand={"name":site["brand"]["name"]},locales=list(self.locales),fields=[],
                        brand_names=brand_names, search_only_locales=search_only,
                        navigation_labels=navigation_labels,
                        navigation=[page for page in navigation if page != "rfq" or not self.contact_only],
                        contact_reply_days=reply_days,
                        contact={k:v for k,v in site["contact"].items() if k in config["contact_channels"]})
        self.data = dict(site=settings,catalog=catalog,markets=data["markets"],pages=data["pages"],questions=[],company_documents=documents)
        self.data["flat_catalog"] = bool(config.get("flat_catalog"))
        self.data["guide_photos"] = {p["path"]: p for p in guide_photos}
        self.data["categories"] = catalog_categories(config.get("catalog_categories", []), self.locales,
                                                     [row["id"] for row in catalog])
        hs_codes = config.get("hs_codes", {})
        if (not isinstance(hs_codes, dict) or set(hs_codes) - {row["id"] for row in catalog}
                or not all(isinstance(code, str) and re.fullmatch(r"\d{6}(\d{2}){0,2}", code) for code in hs_codes.values())):
            raise ValueError("Invalid hs_codes: catalog item IDs mapped to 6, 8 or 10 digit codes")
        self.data["hs_codes"] = dict(hs_codes)
        self.data["process"] = procurement_process(config.get("procurement_process"), self.locales)
        self.items = {row["id"] for row in catalog}
        self.markets = {row["country_code"] for row in data["markets"]}
        self.pages = {row["id"] for row in data["pages"]} - {"item","market","rfq","terms"}
        if "credentials" in settings["navigation"]:
            self.pages.add("credentials")
        self.data["search"] = load_search_content(path.parent, config.get("search_content"), self.locales,
                                                  self.standard_paths, search_only)
        if any(not available(self.data, locale, route) for locale in self.locales
               for route in set(navigation + compact_pages) if GUIDE.fullmatch(route)):
            raise ValueError("Configured guides must be published in every enabled language")
        required = set(settings["navigation"]) | {"home", "contact", "privacy"}
        if any(not required <= self.data["search"].get(locale, {}).keys() for locale in search_only):
            raise ValueError("A restricted locale must include its navigation and core pages")
        self.verification_files = load_webmaster_verification(
            path.parent, yandex=config.get("yandex_verification_file"), bing=config.get("bing_verification_file"),
        )
        # The IndexNow key is public by protocol (served at /<key>.txt), so the release may carry it.
        self.indexnow_key = config.get("indexnow_key", "")
        if self.indexnow_key and not re.fullmatch(r"[A-Za-z0-9-]{8,128}", str(self.indexnow_key)):
            raise ValueError("Invalid indexnow_key in release")

    @property
    def standard_paths(self):
        return self.pages | {"detail/" + item for item in self.items} | {"market/" + code for code in self.markets}

    def page_paths(self, locale):
        guides = {route for route in self.data.get("search", {}).get(locale, {}) if GUIDE.fullmatch(route)}
        return sorted(route for route in self.standard_paths | guides if available(self.data, locale, route))

    def sitemap(self, origin, lastmod=None):
        """XML sitemap with image entries; lastmod comes from tracked page hashes when available."""
        images = {row["id"]: row["media"][0]["path"] for row in self.data["catalog"] if row["media"]}
        urls = []
        for locale in self.locales:
            for path in self.page_paths(locale):
                if not eligible(self.data, locale, path):
                    continue
                loc = origin + "/" + locale + "/" + path
                entry = f"<loc>{escape(loc)}</loc>"
                if lastmod and lastmod.get(loc):
                    entry += f"<lastmod>{escape(lastmod[loc])}</lastmod>"
                name, _, entity = path.partition("/")
                if name == "detail" and entity in images:
                    image = f"{origin}/media/{self.site}/{quote(images[entity], safe='/')}"
                    entry += f"<image:image><image:loc>{escape(image)}</image:loc></image:image>"
                urls.append(f"<url>{entry}</url>")
        return ('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
                'xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">' + "".join(urls) + "</urlset>")



class PublicHandler(Handler):
    server_version = "GrowthOS"

    def do_HEAD(self):
        return self.do_GET()

    def host_allowed(self):
        return self.headers.get("Host") == self.server.host

    def get_page(self):
        route, args = self.route()
        server, release = self.server, self.server.release
        if route == [""]:
            return self.reply(302,Location=f'/{release.data["site"]["default_locale"]}/home')
        if route == ["healthz"]:
            return self.json(200,{"status":"ok"})
        if route == ["style.css"]:
            return self.reply(200,Path(portal.__file__).with_name("style.css").read_bytes(),"text/css; charset=utf-8")
        if route == ["home-slideshow.js"]:
            return self.reply(200,Path(portal.__file__).with_name("home-slideshow.js").read_bytes(),"text/javascript; charset=utf-8")
        static = "/".join(route)
        if static in seo.ICON_FILES:
            files = getattr(release, "_icon_files", None)
            if files is None:
                files = release._icon_files = seo.icon_files(release.data["site"])
            return self.reply(200, files[static], seo.ICON_TYPES[Path(static).suffix])
        if route == ["robots.txt"]:
            robots = "User-agent: *\nDisallow: /\n"
            if server.indexable:
                disallow = ["/auth/"] + ([] if release.contact_only else [f"/{lang}/rfq" for lang in release.locales])
                robots = seo.robots_txt(server.origin, disallow, CLEAN_PARAMS)
            return self.reply(200,robots,"text/plain; charset=utf-8")
        if route == ["llms.txt"] and server.indexable and hasattr(release, "page_paths"):
            return self.reply(200, seo.llms_txt(release, server.origin), "text/plain; charset=utf-8", indexable=True)
        if route == ["sitemap.xml"] and server.indexable:
            return self.reply(200,release.sitemap(server.origin),"application/xml; charset=utf-8")
        if server.indexable and len(route) == 1:
            proof = getattr(release, "verification_files", {}).get(route[0])
            if proof is not None:
                mime = "application/xml; charset=utf-8" if route[0] == BING_FILE else "text/html; charset=utf-8"
                return self.reply(200, proof, mime, **{"Cache-Control": "public, no-transform"})
        indexnow_key = getattr(server, "indexnow_key", "")
        if server.indexable and indexnow_key and route == [f"{indexnow_key}.txt"]:
            return self.reply(200,indexnow_key,"text/plain; charset=utf-8")
        if route[:2] == ["media",release.site]:
            image = release.figures.get("/".join(route[2:]))
            if image:
                return self.reply(200,image,"image/webp",indexable=server.indexable)
        if route[-1] == "rfq" and len(route) == 2 and route[0] in release.locales and release.contact_only:
            preserved = {k:args[k][:150] for k in ("item","destination_country") if k in args}
            query = "?" + urlencode(preserved) if preserved else ""
            return self.reply(308,Location=f"/{route[0]}/contact{query}")
        if route[:2] == ["auth","google"] and len(route)==3 and server.login:
            if route[2] == "start" and args.get("locale") in release.locales:
                query = {k:args[k][:150] for k in CONTINUATION if k in args}
                destination = f'/{args["locale"]}/rfq' + ("?" + urlencode(query) if query else "")
                target, cookie = server.login.start(destination)
                return self.reply(303,Location=target,**{"Set-Cookie":cookie})
            if route[2] == "callback":
                try:
                    target, cookie = server.login.complete(self.headers.get("Cookie",""),args)
                except Exception:
                    return self.reply(400,"Unable to sign in. Start again from the inquiry page.","text/plain; charset=utf-8")
                return self.reply(303,Location=target,**{"Set-Cookie":cookie})
        locale = route[0]
        if locale not in release.locales:
            raise LookupError()
        page = "/".join(route[1:]) or "home"
        name, _, entity = page.partition("/")
        if not available(release.data, locale, page) or not (page in release.pages | {"rfq"}
                or (name == "detail" and entity in release.items)
                or (name == "market" and entity in release.markets)
                or (GUIDE.fullmatch(page) and page in release.data.get("search",{}).get(locale,{}))):
            raise LookupError()
        if len(route) == 1:
            return self.reply(302,Location=f"/{locale}/home")
        context = dict(origin=server.origin,indexable=server.indexable,login_ready=bool(server.login))
        if server.indexable and page == "home" and locale == release.data["site"]["default_locale"]:
            context["verification"] = getattr(server, "search_verification", {})
        if page in {"rfq","contact"} and server.login:
            identity = server.login.session(self.headers.get("Cookie",""))
            if identity:
                context["email"] = identity["email"]
                ticket = args.get("ticket","")
                if re.fullmatch("[a-f0-9]{64}",ticket):
                    row = server.store.inquiry(server.inbox_tenant,release.site,ticket)
                    context["receipt"] = bool(row and row.get("google_subject") == identity["subject"])
        html = portal.render(release.site,release.data,locale,page,args,public=context)
        return self.reply(200,html,indexable=server.indexable and eligible(release.data,locale,page))

    def do_POST(self):
        server, release = self.server, self.server.release
        if not self.host_allowed() or self.headers.get("Origin") != server.origin:
            return self.json(403,{"error":"Invalid origin"})
        try:
            route, _ = self.route()
            if route[:2] == ["auth","logout"] and len(route)==3 and route[-1] in release.locales and server.login:
                return self.reply(303,Location=f"/{route[-1]}/rfq",
                                  **{"Set-Cookie":server.login.logout(self.headers.get("Cookie",""))})
            if release.contact_only or len(route)!=2 or route[0] not in release.locales or route[1]!="rfq":
                return self.json(404,{"error":"Not found"})
            identity = server.login.session(self.headers.get("Cookie","")) if server.login else None
            if not identity:
                return self.json(401,{"error":"Sign in with Google"})
            form = self.form(24000)
            key = form.pop("key","")
            require(re.fullmatch("[a-f0-9]{32}",key) is not None,"Invalid submission key")
            fields = set(release.data["site"]["rfq_fields"]) - {"email"}
            require(not form.keys() - (fields | set(TRACKING)) and all(
                len(v) <= (2000 if k=="message" else 240) for k,v in form.items()),"Invalid fields")
            require(form.get("company","").strip() and form.get("consent")=="yes"
                    and form.get("item") in release.items,"Missing required fields")
            country = form.get("destination_country")
            require(not country or country in release.markets,"Invalid destination")
            if form.get("quantity_kg"):
                amount = float(form["quantity_kg"])
                require(math.isfinite(amount) and amount>0,"Invalid quantity")
            if form.get("target_date"):
                date.fromisoformat(form["target_date"])
            key = hashlib.sha256((identity["subject"] + ":" + key).encode()).hexdigest()
            form.update(email=identity["email"],google_subject=identity["subject"],locale=route[0],
                        status="received",source=form.get("utm_source") or "unknown")
            server.store.add(server.inbox_tenant,release.site,"inquiries",form,key)
            return self.reply(303,Location=f"/{route[0]}/rfq?ticket={key}")
        except (ValueError,TypeError):
            return self.json(422,{"error":"Please check the inquiry fields and try again."})


class StaffHandler(Handler):
    def get_page(self):
        if self.path == "/style.css":
            return super().get_page()
        if self.path != "/":
            raise LookupError()
        auth = self.headers.get("Authorization","")
        if not auth.isascii() or not hmac.compare_digest(auth,self.server.staff_auth):
            return self.reply(401,"Authentication required","text/plain; charset=utf-8",
                              **{"WWW-Authenticate":'Basic realm="Growth OS Inbox"'})
        columns = [("received_at","提交时间"),("company","公司"),("name","联系人"),("email","邮箱"),("phone","电话"),("item","条目"),
                   ("destination_country","目的国"),("destination_city","城市"),("quantity_kg","数量（kg）"),
                   ("packaging","包装"),("incoterm","贸易条款"),("target_date","采购日期"),("message","备注"),("status","状态"),("source","来源")]
        rows = self.server.store.records(self.server.inbox_tenant,self.server.release.site,"inquiries",include_timestamp=True)
        title = "本机联调收件箱" if self.server.inbox_tenant == LOCAL_TENANT else "正式询盘"
        rows = [dict(row,status="已收到" if row["status"]=="received" else row["status"]) for row in rows]
        heading = f'<div class="page-head"><h1>{title}</h1><a class="button" href="/">刷新询盘（{len(rows)}）</a></div>'
        html = portal.shell(title,f'<main>{heading}{admin.table(rows,columns)}</main>',surface="admin")
        return self.reply(200,html)

    def do_POST(self):
        return self.json(405,{"error":"Read only"})


def run():
    import base64
    import threading

    parser = argparse.ArgumentParser(description="Growth OS public-site listener")
    parser.add_argument("--release",required=True,type=Path)
    parser.add_argument("--db",required=True,type=Path)
    parser.add_argument("--port",type=int,default=3080)
    parser.add_argument("--staff-port",type=int)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--review",action="store_true")
    modes.add_argument("--local-google",action="store_true",help="Enable real Google OAuth on loopback for local testing")
    parser.add_argument("--google-client-json",type=Path,help="Read a Google Web client JSON from private local storage")
    args = parser.parse_args()
    loopback = args.review or args.local_google
    origin = f"http://127.0.0.1:{args.port}" if loopback else os.getenv("GROWTH_PUBLIC_ORIGIN","")
    parsed = urlsplit(origin)
    if (not parsed.hostname or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment
            or (not loopback and parsed.scheme != "https")):
        parser.error("Public launch requires GROWTH_PUBLIC_ORIGIN with the final HTTPS hostname.")
    release = Release(args.release)
    try:
        verification, indexnow_key = search_settings(os.environ) if not loopback else ({}, "")
    except ValueError as error:
        parser.error(str(error))
    if args.local_google and release.contact_only:
        parser.error("Online inquiries are disabled for this release.")
    enable_login = not args.review and not release.contact_only
    client_id, secret = os.getenv("GOOGLE_CLIENT_ID",""), os.getenv("GOOGLE_CLIENT_SECRET","")
    if args.google_client_json and enable_login:
        try:
            google = json.loads(args.google_client_json.read_bytes())["web"]
            client_id, secret = google["client_id"], google["client_secret"]
            callbacks = google.get("redirect_uris", [])
            if callbacks and origin + "/auth/google/callback" not in callbacks:
                parser.error("The Google Web client JSON must include this listener's callback URI. Download it again after editing the client.")
        except (OSError,ValueError,KeyError,TypeError):
            parser.error("Unable to read Google Web OAuth client JSON.")
    if enable_login and (not isinstance(client_id,str) or not client_id.endswith(".apps.googleusercontent.com")
                            or not isinstance(secret,str) or not secret.strip()):
        parser.error("Configure a Google Web OAuth client before enabling sign-in.")
    staff_password = os.getenv("GROWTH_STAFF_PASSWORD","")
    if args.staff_port and len(staff_password)<24:
        parser.error("Set GROWTH_STAFF_PASSWORD with at least 24 characters.")
    store = Store(args.db)
    inbox_tenant = LOCAL_TENANT if loopback else TENANT
    store.ensure_public_inbox(inbox_tenant,release.site)
    server = PreviewServer(("127.0.0.1",args.port),PublicHandler)
    server.store, server.release, server.inbox_tenant = store, release, inbox_tenant
    server.origin, server.host, server.indexable = origin, parsed.netloc, not loopback
    server.search_verification = verification
    server.indexnow_key = indexnow_key or ("" if loopback else release.indexnow_key)
    server.login = GoogleLogin(store,origin,client_id,secret) if enable_login else None
    if args.staff_port:
        staff = PreviewServer(("127.0.0.1",args.staff_port),StaffHandler)
        staff.store, staff.release, staff.inbox_tenant = store, release, inbox_tenant
        staff.staff_auth = "Basic " + base64.b64encode(("operator:"+staff_password).encode()).decode()
        threading.Thread(target=staff.serve_forever,daemon=True).start()
    print(f"Portal listener on 127.0.0.1:{args.port}",flush=True)
    server.serve_forever()


if __name__ == "__main__":
    run()
