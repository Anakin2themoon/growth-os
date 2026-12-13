"""Approved search content for an optional public release."""
import hashlib
import json
import re
from urllib.parse import urlsplit

GUIDE = re.compile(r"guide/[a-z0-9][a-z0-9-]{1,79}\Z")
ANSWER_ID = re.compile(r"[a-z0-9][a-z0-9-]{1,63}\Z")
YANDEX_FILE = re.compile(r"yandex_([0-9a-f]{16})\.html\Z")
BING_FILE = "BingSiteAuth.xml"
BING_XML = re.compile(rb'<\?xml version="1\.0"\?>\s*<users>\s*<user>[0-9A-Fa-f]{32}</user>\s*</users>')
VERIFICATION_ENV = {
    "google-site-verification": "GROWTH_GOOGLE_SITE_VERIFICATION",
    "msvalidate.01": "GROWTH_BING_SITE_VERIFICATION",
    "yandex-verification": "GROWTH_YANDEX_SITE_VERIFICATION",
}


def search_settings(environ):
    tags = {}
    for name, key in VERIFICATION_ENV.items():
        value = environ.get(key, "").strip()
        if value:
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", value):
                raise ValueError(f"Invalid verification value in {key}")
            tags[name] = value
    indexnow = environ.get("GROWTH_INDEXNOW_KEY", "").strip()
    if indexnow and not re.fullmatch(r"[A-Za-z0-9-]{8,128}", indexnow):
        raise ValueError("Invalid GROWTH_INDEXNOW_KEY")
    return tags, indexnow


def read_verification_file(root, filename):
    directory = root.resolve() / "webmaster-verification"
    path = (directory / filename).resolve()
    if path.parent != directory or path.stat().st_size > 2048:
        raise ValueError("Invalid verification file path or size")
    return path.read_bytes()


def load_webmaster_verification(root, *, yandex=None, bing=None):
    proofs = {}
    if yandex is not None:
        match = YANDEX_FILE.fullmatch(yandex) if isinstance(yandex, str) else None
        if not match:
            raise ValueError("Invalid Yandex verification filename")
        raw = read_verification_file(root, yandex)
        token = match[1].encode("ascii")
        template = (b'<html> <head> <meta http-equiv="Content-Type" content="text/html; charset=UTF-8"> '
                    b'</head> <body>Verification: ' + token + b'</body> </html>')
        if re.sub(rb"\s+", b" ", raw.strip()) != template:
            raise ValueError("Invalid Yandex verification file content")
        proofs[yandex] = raw
    if bing is not None:
        if bing != BING_FILE:
            raise ValueError("Invalid Bing verification filename")
        raw = read_verification_file(root, bing)
        if not BING_XML.fullmatch(raw.strip()):
            raise ValueError("Invalid Bing verification file content")
        proofs[bing] = raw
    return proofs


def valid_source(source):
    if not isinstance(source, dict) or not isinstance(source.get("url"), str):
        return False
    label = source.get("label")
    parsed = urlsplit(source["url"])
    return (parsed.scheme == "https" and bool(parsed.hostname) and not parsed.username and not parsed.password
            and isinstance(label, str) and 0 < len(label.strip()) <= 160)


def normalize_answers(entry, allowed, seen, profiles):
    answers = entry.get("answers", [])
    if not isinstance(answers, list) or len(answers) > 20:
        raise ValueError("Invalid answer list")
    if not answers:
        return
    heading = entry.get("answer_heading")
    if not isinstance(heading, str) or not 0 < len(heading.strip()) <= 100:
        raise ValueError("Invalid answer heading")
    normalized = []
    for answer in answers:
        identifier = answer.get("id") if isinstance(answer, dict) else None
        if not isinstance(identifier, str) or not ANSWER_ID.fullmatch(identifier) or identifier in seen:
            raise ValueError("Invalid or duplicate answer ID")
        seen.add(identifier)
        # Accept existing releases at the load boundary. Rendering only uses the canonical fields.
        for current, legacy in (("description", "answer"), ("related_route", "related"), ("sources", "source")):
            if current in answer and legacy in answer:
                raise ValueError(f"Conflicting answer fields: {current} and {legacy}")
        description = answer.get("description", answer.get("answer"))
        question = answer.get("question")
        for key, value, limit in (("question", question, 180), ("description", description, 1200)):
            if not isinstance(value, str) or not 0 < len(value.strip()) <= limit:
                raise ValueError(f"Invalid answer {key}")
        related = answer.get("related_route", answer.get("related"))
        if related is not None and (not isinstance(related, str) or related not in allowed):
            raise ValueError("Unknown answer link")
        sources = answer.get("sources", [answer["source"]] if "source" in answer else [])
        if not isinstance(sources, list) or len(sources) > 8 or any(not valid_source(source) for source in sources):
            raise ValueError("Invalid answer source")
        row = dict(id=identifier, question=question.strip(), description=description.strip(),
                   related_route=related, sources=sources)
        if "profile_id" in answer or "field_labels" in answer:
            profile_id, labels = answer.get("profile_id"), answer.get("field_labels")
            profile = profiles.get(profile_id) if isinstance(profile_id, str) else None
            if not profile or not isinstance(labels, list) or not 1 <= len(labels) <= 32:
                raise ValueError("Invalid answer profile reference")
            fields = dict(profile["fields"])
            if (any(not isinstance(label, str) or label not in fields for label in labels)
                    or len(set(labels)) != len(labels)):
                raise ValueError("Unknown or duplicate answer field")
            row.update(fields=[[label, fields[label]] for label in labels], fields_lang=profile["lang"])
        normalized.append(row)
    entry["answers"] = normalized


def load_search_content(root, descriptor, locales, pages, search_only=()):
    if descriptor is None:
        return {}
    if descriptor["file"] != "seo-pages.json":
        raise ValueError("Invalid search content file")
    raw = (root / descriptor["file"]).read_bytes()
    if len(raw) > 4_000_000 or hashlib.sha256(raw).hexdigest() != descriptor["sha256"]:
        raise ValueError("Search content digest or size differs")
    data = json.loads(raw)
    if not isinstance(data, dict) or set(data) - set(locales):
        raise ValueError("Search content locale is unavailable")
    for locale, rows in data.items():
        if not isinstance(rows, dict):
            raise ValueError("Invalid search content locale entries")
        possible = pages | {key for key in rows if GUIDE.fullmatch(key)}
        allowed = possible & rows.keys() if locale in search_only else possible
        seen_answers = set()
        for route, entry in rows.items():
            if route not in allowed or not isinstance(entry, dict):
                raise ValueError("Unknown search content route")
            for key, limit in (("title",160),("description",320),("heading",160)):
                value = entry.get(key)
                if not isinstance(value,str) or not 0 < len(value.strip()) <= limit:
                    raise ValueError(f"Invalid search content {key}")
            if "label" in entry and (not isinstance(entry["label"], str) or not 0 < len(entry["label"].strip()) <= 160):
                raise ValueError("Invalid search content label")
            if "intro" in entry and (route not in {"home", "about"} or not isinstance(entry["intro"], str)
                                     or not 0 < len(entry["intro"].strip()) <= 500):
                raise ValueError("Invalid search introduction")
            if type(entry.get("indexable",True)) is not bool:
                raise ValueError("Invalid search index setting")
            if type(entry.get("show_contact_cta", True)) is not bool:
                raise ValueError("Invalid guide contact setting")
            sections = entry.get("sections",[])
            if len(sections)>12 or (GUIDE.fullmatch(route) and len(sections)<2 and not entry.get("answers")):
                raise ValueError("Invalid search content section count")
            if "comparison" in entry:
                comparison = entry["comparison"]
                columns = comparison.get("columns") if isinstance(comparison, dict) else None
                rows = comparison.get("rows") if isinstance(comparison, dict) else None
                if (not isinstance(columns, list) or not 2 <= len(columns) <= 12
                        or type(comparison.get("show_gallery", True)) is not bool
                        or not isinstance(rows, list) or not rows or len(rows) != len(sections)
                        or any(not isinstance(row, list) or len(row) != len(columns) for row in rows)
                        or any(not isinstance(cell, str) or not cell.strip() or len(cell) > 1500
                               for row in [columns, *rows] for cell in row)):
                    raise ValueError("Invalid guide comparison table")
                notes = comparison.get("notes")
                if notes is not None and (
                    not isinstance(notes, dict)
                    or not isinstance(notes.get("heading"), str) or not 0 < len(notes["heading"].strip()) <= 160
                    or not isinstance(notes.get("rows"), list) or not 1 <= len(notes["rows"]) <= 12
                    or any(not isinstance(row, list) or len(row) != 2
                           or any(not isinstance(cell, str) or not 0 < len(cell.strip()) <= 1000 for cell in row)
                           for row in notes["rows"])
                ):
                    raise ValueError("Invalid guide comparison notes")
            for section in sections:
                products = section.get("products", [])
                if (not isinstance(products, list) or len(products) > 12 or
                        any(not isinstance(key, str) or "detail/" + key not in allowed for key in products)):
                    raise ValueError("Unknown section product")
                if not all(isinstance(section.get(key),str) and 0 < len(section[key].strip()) <= limit
                           for key,limit in (("heading",160),("body",1500))):
                    raise ValueError("Invalid search content section")
            links = entry.get("links",[])
            if len(links)>12 or any(target not in allowed for target in links):
                raise ValueError("Unknown search content link")
            for source in entry.get("sources", []):
                if not valid_source(source):
                    raise ValueError("Invalid search content source")
            profiles = {}
            for section in sections:
                profile = section.get("profile")
                if profile is None:
                    continue
                identifier = profile.get("id") if isinstance(profile, dict) else None
                if (not isinstance(identifier, str) or not ANSWER_ID.fullmatch(identifier)
                        or identifier in profiles or profile.get("lang") not in locales):
                    raise ValueError("Invalid specification profile")
                fields = profile.get("fields")
                if (not isinstance(fields, list) or not 1 <= len(fields) <= 32
                        or any(not isinstance(row, list) or len(row) != 2
                               or any(not isinstance(cell, str) or not 0 < len(cell.strip()) <= limit
                                      for cell, limit in zip(row, (160, 1800))) for row in fields)):
                    raise ValueError("Invalid specification profile fields")
                if len(dict(fields)) != len(fields):
                    raise ValueError("Duplicate specification field")
                profiles[identifier] = profile
            normalize_answers(entry, allowed, seen_answers, profiles)
            answer_ids = {answer["id"] for answer in entry.get("answers", [])}
            for section in sections:
                target = section.get("answer_id")
                if target is not None and (not isinstance(target, str) or target not in answer_ids):
                    raise ValueError("Unknown guide section answer")
    return data


def available(data, locale, route):
    entries = data.get("search", {}).get(locale, {})
    if locale in data["site"].get("search_only_locales", ()) or GUIDE.fullmatch(route):
        return route in entries
    return True


def eligible(data, locale, route):
    if route in {"rfq","terms"}:
        return False
    if not available(data, locale, route):
        return False
    entries = data.get("search",{}).get(locale,{})
    entry = entries.get(route)
    return entry.get("indexable",True) if entry is not None else not GUIDE.fullmatch(route)
