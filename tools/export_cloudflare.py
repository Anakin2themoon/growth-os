"""Export an approved contact-only portal to a Cloudflare Workers bundle."""
import argparse
import json
import os
import re
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from growth import portal, seo
from growth.i18n import translations
from growth.public import CLEAN_PARAMS, Release
from growth.search_content import available, eligible, search_settings

WORKER = Path(__file__).resolve().parents[1] / "cloudflare" / "portal.mjs"


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content.encode("utf-8") if isinstance(content, str) else content)


def export(release, origin, output, name, aliases=(), state_file=None, traffic_db=None, access=None):
    if not release.contact_only:
        raise ValueError("The edge exporter requires a contact-only release")
    if output.exists():
        raise ValueError("Choose a new export directory")
    verification, indexnow = search_settings(os.environ)
    indexnow = indexnow or getattr(release, "indexnow_key", "")
    assets = output / "assets"
    default = release.data["site"]["default_locale"]
    routes, contact, pages = {}, {}, {}
    stylesheet = Path(portal.__file__).with_name("style.css").read_text(encoding="utf-8")
    home_css = re.sub(r"/\* omit-home:start \*/.*?/\* omit-home:end \*/", "", stylesheet, flags=re.S)
    for locale in release.locales:
        localized = release.data.get("search", {}).get(locale, {})
        t = translations(locale)
        contact[locale] = {
            "itemLabel": t["item"],
            "destinationLabel": t["destination_country"],
            "items": {row["id"]: localized.get("detail/" + row["id"], {}).get("label")
                      or portal.local_name(row["names"], locale) for row in release.data["catalog"]
                      if available(release.data, locale, "detail/" + row["id"])},
            "destinations": {
                row["country_code"]: localized.get("market/" + row["country_code"], {}).get("label")
                or (row.get("name_zh", row["country_code"]) if locale == "zh" else row["country_code"])
                for row in release.data["markets"]
                if available(release.data, locale, "market/" + row["country_code"])
            },
        }
        for route in release.page_paths(locale):
            path = f"/{locale}/{route}"
            indexable = eligible(release.data, locale, route)
            routes[path] = indexable
            context = dict(origin=origin, indexable=True, login_ready=False, click_tracking=bool(traffic_db))
            if route == "home":
                context["inline_css"] = home_css
            if path == f"/{default}/home":
                context["verification"] = verification
            html = portal.render(release.site, release.data, locale, route, {}, public=context)
            write(assets / (path.lstrip("/") + ".html"), html)
            if indexable:
                pages[origin + path] = html

    for path, content in release.figures.items():
        write(assets / "media" / release.site / path, content)
    write(assets / "style.css", stylesheet)
    write(assets / "home-slideshow.js", Path(portal.__file__).with_name("home-slideshow.js").read_bytes())
    for path, content in seo.icon_files(release.data["site"]).items():
        write(assets / path, content)
    previous = json.loads(state_file.read_text(encoding="utf-8")) if state_file and state_file.exists() else {}
    state, changed, removed = seo.page_state(pages, previous, date.today().isoformat())
    write(output / "page-state.json", json.dumps(state, indent=1, sort_keys=True))
    write(output / "changed-urls.json", json.dumps(dict(changed=changed, removed=removed), indent=1))
    write(assets / "robots.txt", seo.robots_txt(origin, ["/auth/", "/admin", "/go/"], CLEAN_PARAMS))
    write(assets / "sitemap.xml", release.sitemap(origin, {url: row["lastmod"] for url, row in state.items()}))
    write(assets / "llms.txt", seo.llms_txt(release, origin))
    for filename, content in release.verification_files.items():
        write(assets / filename, content)
    if indexnow:
        write(assets / f"{indexnow}.txt", indexnow)
    write(output / "routing.json", json.dumps(dict(
        origin=origin, default=default, routes=routes, contact=contact, indexnow=indexnow,
        verification_files=["/" + filename for filename in release.verification_files],
        aliases=list(aliases), ai_bots=list(seo.AI_BOTS), ai_referrers=seo.AI_REFERRERS, search_referrers=seo.SEARCH_REFERRERS,
        channels=[kind for kind, value in release.data["site"]["contact"].items() if portal.safe_contact(kind, value)],
        health=[f"/{locale}/home" for locale in release.locales]
               + [f"/{default}/catalog", f"/{default}/about", "/sitemap.xml", "/robots.txt", "/llms.txt"]
               + ["/" + filename for filename in release.verification_files],  # webmaster ownership proofs
    ), ensure_ascii=False))
    write(output / "portal.mjs", WORKER.read_bytes())
    write(output / "admin.mjs", WORKER.with_name("admin.mjs").read_bytes())
    traffic = {"d1_databases": [{"binding": "TRAFFIC", "database_name": traffic_db[0], "database_id": traffic_db[1]}]} \
        if traffic_db else {}
    if traffic_db:
        traffic["triggers"] = {"crons": ["17 1 * * *"]}  # daily health check, 09:17 Beijing time
    if access:
        traffic["vars"] = {"ACCESS_TEAM_DOMAIN": access[0], "ACCESS_AUD": access[1]}
    write(output / "wrangler.json", json.dumps({
        **traffic,
        "name": name, "main": "portal.mjs", "compatibility_date": "2026-12-01",
        "workers_dev": False, "preview_urls": False,
        "routes": [{"pattern": host, "custom_domain": True} for host in [urlsplit(origin).netloc, *aliases]],
        "assets": {"directory": "./assets", "binding": "ASSETS", "html_handling": "none",
                   "run_worker_first": ["/*", "!/media/*", "!/style.css", "!/home-slideshow.js", "!/icons/*", "!/favicon.ico",
                                        "!/apple-touch-icon.png", "!/site.webmanifest"]},
    }, indent=2))
    print(f"Exported {len(routes)} pages, {sum(routes.values())} sitemap URLs and {len(release.figures)} images; "
          f"{len(changed)} changed and {len(removed)} removed since the tracked state")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--release", type=Path, required=True)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--name", required=True, help="Cloudflare Worker name")
    parser.add_argument("--traffic-db", nargs=2, metavar=("NAME", "ID"),
                        help="D1 database for AI crawler/referral counts (binding TRAFFIC)")
    parser.add_argument("--access", nargs=2, metavar=("TEAM_DOMAIN", "AUD"),
                        help="Cloudflare Access team domain and application AUD tag protecting /admin")
    parser.add_argument("--state", type=Path, help="Page-hash state of the previous release (lastmod and IndexNow)")
    parser.add_argument("--alias", action="append", default=[],
                        help="Extra hostname (e.g. www.example.com) that 301-redirects to the origin")
    args = parser.parse_args()
    host = urlsplit(args.origin)
    if (host.scheme != "https" or not host.hostname or host.username or host.password
            or host.netloc != host.hostname or host.path or host.query or host.fragment):
        parser.error("Use the final HTTPS domain with no port or path")
    for alias in args.alias:
        if not alias or "/" in alias or ":" in alias or alias == host.hostname:
            parser.error("--alias takes a bare hostname different from the origin")
    export(Release(args.release), args.origin, args.output, args.name, args.alias, args.state, args.traffic_db,
           args.access)


if __name__ == "__main__":
    main()
