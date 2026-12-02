"""Notify IndexNow engines (Bing, Yandex, Seznam, Naver...) about changed URLs.

Reads changed-urls.json written by tools.export_cloudflare, so only pages whose
HTML actually changed are submitted. One POST to api.indexnow.org is shared
with every participating engine.
"""
import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

ENDPOINT = "https://api.indexnow.org/indexnow"
BATCH = 10_000


def submit(origin, key, urls, endpoint=ENDPOINT, opener=urllib.request.urlopen):
    host = urlsplit(origin).hostname
    results = []
    for start in range(0, len(urls), BATCH):
        batch = urls[start:start + BATCH]
        body = json.dumps({"host": host, "key": key, "keyLocation": f"{origin}/{key}.txt",
                           "urlList": batch}).encode("utf-8")
        request = urllib.request.Request(endpoint, body, method="POST",
                                         headers={"Content-Type": "application/json; charset=utf-8",
                                                  # The default Python-urllib agent is refused with 403.
                                                  "User-Agent": "GrowthOS-IndexNow/1.0"})
        try:
            with opener(request, timeout=30) as response:
                results.append((response.status, len(batch)))
        except urllib.error.HTTPError as error:
            results.append((error.code, len(batch)))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--key", required=True)
    parser.add_argument("--changes", type=Path, required=True, help="changed-urls.json from the export")
    parser.add_argument("--also", action="append", default=[], help="Extra URL to submit, e.g. the sitemap")
    args = parser.parse_args()
    changes = json.loads(args.changes.read_text(encoding="utf-8"))
    urls = [u for u in changes.get("changed", []) + changes.get("removed", []) + args.also
            if urlsplit(u).hostname == urlsplit(args.origin).hostname]
    if not urls:
        print("IndexNow: nothing changed")
        return
    results = submit(args.origin, args.key, sorted(set(urls)))
    for status, count in results:
        print(f"IndexNow: HTTP {status} for {count} URLs")
    if any(status not in (200, 202) for status, _ in results):
        sys.exit(1)


if __name__ == "__main__":
    main()
