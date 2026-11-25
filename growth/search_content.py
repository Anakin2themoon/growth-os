"""Approved search content for an optional public release."""
import hashlib
import json
import re
from urllib.parse import urlsplit

GUIDE = re.compile(r"guide/[a-z0-9][a-z0-9-]{1,79}\Z")


def load_search_content(root, descriptor, locales, pages):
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
    for rows in data.values():
        if not isinstance(rows, dict):
            raise ValueError("Invalid search content locale entries")
        allowed = pages | {key for key in rows if GUIDE.fullmatch(key)}
        for route, entry in rows.items():
            if route not in allowed or not isinstance(entry, dict):
                raise ValueError("Unknown search content route")
            for key, limit in (("title",160),("description",320),("heading",160)):
                value = entry.get(key)
                if not isinstance(value,str) or not 0 < len(value.strip()) <= limit:
                    raise ValueError(f"Invalid search content {key}")
            if "label" in entry and (not isinstance(entry["label"], str) or not 0 < len(entry["label"].strip()) <= 160):
                raise ValueError("Invalid search content label")
            if type(entry.get("indexable",True)) is not bool:
                raise ValueError("Invalid search index setting")
            sections = entry.get("sections",[])
            if len(sections)>12 or (GUIDE.fullmatch(route) and len(sections)<2):
                raise ValueError("Invalid search content section count")
            for section in sections:
                if not all(isinstance(section.get(key),str) and 0 < len(section[key].strip()) <= limit
                           for key,limit in (("heading",160),("body",1500))):
                    raise ValueError("Invalid search content section")
            links = entry.get("links",[])
            if len(links)>12 or any(target not in allowed for target in links):
                raise ValueError("Unknown search content link")
            for source in entry.get("sources",[]):
                parsed = urlsplit(source.get("url",""))
                if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or not source.get("label"):
                    raise ValueError("Invalid search content source")
    return data


def eligible(data, locale, route):
    if route in {"rfq","terms"}:
        return False
    entries = data.get("search",{}).get(locale,{})
    entry = entries.get(route)
    return entry.get("indexable",True) if entry is not None else not GUIDE.fullmatch(route)
