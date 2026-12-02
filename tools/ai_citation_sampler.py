"""Sample AI answer engines per market and record whether they cite the portal.

Each market is checked on the assistant that dominates it, through the closest
official API:

  gemini  Gemini API + Grounding with Google Search  (Gemini app / AI Mode proxy)
  openai  OpenAI Responses API + web_search, user_location=country (ChatGPT Search proxy)
  yandex  Yandex Search API generative response (/v2/gen/search)    (Alice AI / Yandex AI proxy)

API answers approximate the consumer apps; they are tracked as their own engine
names. Keys come from the environment or a git-ignored .env:
GEMINI_API_KEY, OPENAI_API_KEY, YANDEX_SEARCH_API_KEY + YANDEX_FOLDER_ID
(optional GEMINI_MODEL, OPENAI_MODEL).

Without keys, --manual writes a sampling sheet (CSV) with deep links for people
to fill in; the result uses the same observation format.

    python -m tools.ai_citation_sampler --queue queue.json --plan plan.json --out observations.json
"""
import argparse
import csv
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
ENGINE_NAMES = {"gemini": "Gemini API (Google Search grounding)", "openai": "OpenAI web_search",
                "yandex": "Yandex GenSearch"}
MANUAL_LINKS = {  # consumer surfaces for manual sampling
    "gemini": lambda q: "https://gemini.google.com/app",
    "openai": lambda q: "https://chatgpt.com/?hints=search&q=" + quote(q),
    "yandex": lambda q: "https://ya.ru/search/?text=" + quote(q),
}
YANDEX_SEARCH_TYPE = {"RU": "SEARCH_TYPE_RU", "KZ": "SEARCH_TYPE_KK", "UZ": "SEARCH_TYPE_UZ",
                      "BY": "SEARCH_TYPE_BE", "TR": "SEARCH_TYPE_TR"}
USER_AGENT = "GrowthOS-AI-Sampler/1.0"


def load_env(path=ROOT / ".env"):
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, sep, value = line.partition("=")
            if sep and not line.lstrip().startswith("#"):
                os.environ.setdefault(key.strip(), value.strip().strip('"'))


def post(url, payload, headers):
    request = urllib.request.Request(url, json.dumps(payload).encode("utf-8"), method="POST",
                                     headers={"Content-Type": "application/json", "User-Agent": USER_AGENT, **headers})
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.loads(response.read())


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def resolve(url):
    """Gemini grounding returns redirect URLs; read the Location header to get the real source."""
    if "vertexaisearch.cloud.google.com" not in url:
        return url
    opener = urllib.request.build_opener(NoRedirect)
    try:
        opener.open(urllib.request.Request(url, method="HEAD", headers={"User-Agent": USER_AGENT}), timeout=20)
    except urllib.error.HTTPError as error:
        return error.headers.get("Location") or url
    except Exception:
        pass
    return url


def prompt(question, market, language):
    return (f"{question}\n\nI am a wholesale buyer in {market}. Answer in the language with code "
            f"'{language}' and cite the web sources you used.")


def ask_gemini(question, market, language):
    model = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
    data = post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                {"contents": [{"parts": [{"text": prompt(question, market, language)}]}],
                 "tools": [{"google_search": {}}]},
                {"x-goog-api-key": os.environ["GEMINI_API_KEY"]})
    candidate = (data.get("candidates") or [{}])[0]
    text = "".join(p.get("text", "") for p in candidate.get("content", {}).get("parts", []))
    chunks = candidate.get("groundingMetadata", {}).get("groundingChunks", [])
    return text, [resolve(c["web"]["uri"]) for c in chunks if c.get("web", {}).get("uri")]


def ask_openai(question, market, language):
    data = post("https://api.openai.com/v1/responses",
                {"model": os.environ.get("OPENAI_MODEL", "gpt-6.2-astra"),
                 "tools": [{"type": "web_search", "user_location": {"type": "approximate", "country": market}}],
                 "input": prompt(question, market, language)},
                {"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]})
    text, urls = "", []
    for item in data.get("output", []):
        for part in item.get("content", []) if item.get("type") == "message" else []:
            text += part.get("text", "")
            urls += [a["url"] for a in part.get("annotations", []) if a.get("type") == "url_citation"]
    return text, urls


def ask_yandex(question, market, language):
    data = post("https://searchapi.api.cloud.yandex.net/v2/gen/search",
                {"messages": [{"role": "ROLE_USER", "content": question}],
                 "folderId": os.environ["YANDEX_FOLDER_ID"],
                 "searchType": YANDEX_SEARCH_TYPE.get(market, "SEARCH_TYPE_COM"),
                 "searchFilters": [{"lang": language}]},
                {"Authorization": "Api-Key " + os.environ["YANDEX_SEARCH_API_KEY"]})
    if data.get("isAnswerRejected"):
        return "", []
    text = data.get("message", {}).get("content", "")
    return text, [s["url"] for s in data.get("sources", []) if s.get("used", True) and s.get("url")]


PROVIDERS = {"gemini": (ask_gemini, ("GEMINI_API_KEY",)), "openai": (ask_openai, ("OPENAI_API_KEY",)),
             "yandex": (ask_yandex, ("YANDEX_SEARCH_API_KEY", "YANDEX_FOLDER_ID"))}


def jobs(queue, plan, engines, per_locale):
    """plan: [{"engine": "gemini", "market": "VN", "locales": ["vi"]}, ...]"""
    for row in plan:
        if engines and row["engine"] not in engines:
            continue
        for locale in row["locales"]:
            items = [q for q in queue if q["locale"] == locale][:per_locale]
            for item in items:
                yield row["engine"], row["market"], item


def observation(engine, market, item, status, urls, note=""):
    clean = [u for u in dict.fromkeys(urls) if urlsplit(u).scheme in ("http", "https") and urlsplit(u).hostname]
    record = {"engine": ENGINE_NAMES[engine], "locale": item["locale"], "market": market,
              "answer_id": item["answer_id"], "observed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "status": status, "cited_urls": clean if status == "answer" else []}
    if note:
        record["notes"] = note[:300]
    return record


def account_blocked(error):
    """Billing, quota or permission errors: the account cannot answer now, so stop asking this engine."""
    return isinstance(error, urllib.error.HTTPError) and error.code in (401, 402, 403, 429)


def run(queue, plan, engines, per_locale, pause):
    """Returns (records, skipped, blocked): engines without keys, and engines stopped by an account error."""
    records, skipped, blocked = [], set(), {}
    for engine, market, item in jobs(queue, plan, engines, per_locale):
        ask, keys = PROVIDERS[engine]
        if not all(os.environ.get(k) for k in keys):
            skipped.add(engine)
            continue
        if engine in blocked:
            continue
        try:
            text, urls = ask(item["question"], market, item["locale"])
            records.append(observation(engine, market, item, "answer" if text.strip() else "no_answer", urls))
        except Exception as error:
            if account_blocked(error):
                try:
                    detail = json.loads(error.read()).get("error", {}).get("message", "")
                except Exception:
                    detail = ""
                blocked[engine] = f"HTTP {error.code} {detail}".strip()[:200]
                continue
            # timeouts and answer-level problems stay in the data as failed samples
            records.append(observation(engine, market, item, "failed", [], f"{type(error).__name__}: {error}"))
        time.sleep(pause)
    return records, skipped, blocked


def manual_sheet(queue, plan, engines, per_locale, path):
    with open(path, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["engine", "market", "locale", "answer_id", "question", "open", "target_url",
                         "observed_at (ISO with timezone)", "status (answer/no_answer/failed)",
                         "cited_urls (space separated)", "notes"])
        for engine, market, item in jobs(queue, plan, engines, per_locale):
            writer.writerow([ENGINE_NAMES[engine], market, item["locale"], item["answer_id"], item["question"],
                             MANUAL_LINKS[engine](item["question"]), item["target_url"], "", "", "", ""])


def from_sheet(path):
    records = []
    with open(path, encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            status = row["status (answer/no_answer/failed)"].strip()
            if not status:
                continue
            urls = row["cited_urls (space separated)"].split()
            records.append({"engine": row["engine"], "locale": row["locale"], "market": row["market"],
                            "answer_id": row["answer_id"], "observed_at": row["observed_at (ISO with timezone)"].strip(),
                            "status": status, "cited_urls": urls if status == "answer" else [],
                            **({"notes": row["notes"]} if row["notes"].strip() else {})})
    return records


def main():
    load_env()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--queue", type=Path, help="JSON list of {locale, answer_id, question, target_url}")
    parser.add_argument("--plan", type=Path, help="JSON list of {engine, market, locales}")
    parser.add_argument("--engine", action="append", choices=sorted(PROVIDERS), help="Limit to these engines")
    parser.add_argument("--per-locale", type=int, default=4, help="Questions per locale and market")
    parser.add_argument("--pause", type=float, default=1.5, help="Seconds between API calls")
    parser.add_argument("--out", type=Path, help="Append API observations to this JSON array file")
    parser.add_argument("--manual", type=Path, help="Write a manual sampling CSV instead of calling APIs")
    parser.add_argument("--import-sheet", type=Path, help="Convert a filled manual CSV and append to --out")
    parser.add_argument("--manual-fallback", type=Path,
                        help="After an API run, write a manual sheet for engines that had no key or were blocked")
    args = parser.parse_args()
    existing = json.loads(args.out.read_text(encoding="utf-8")) if args.out and args.out.exists() else []
    if args.import_sheet:
        new = from_sheet(args.import_sheet)
    else:
        if not (args.queue and args.plan):
            parser.error("--queue and --plan are required")
        queue = json.loads(args.queue.read_text(encoding="utf-8"))
        plan = json.loads(args.plan.read_text(encoding="utf-8"))
        if args.manual:
            manual_sheet(queue, plan, args.engine, args.per_locale, args.manual)
            print(f"Manual sampling sheet written to {args.manual}")
            return
        new, skipped, blocked = run(queue, plan, args.engine, args.per_locale, args.pause)
        for engine in sorted(skipped):
            print(f"{engine}: no API key; skipped", file=sys.stderr)
        for engine, reason in sorted(blocked.items()):
            print(f"{engine}: stopped after an account error ({reason})", file=sys.stderr)
        fallback = sorted(skipped | set(blocked))
        if args.manual_fallback and fallback:
            manual_sheet(queue, plan, fallback, args.per_locale, args.manual_fallback)
            print(f"Manual sampling sheet for {', '.join(fallback)} written to {args.manual_fallback}")
    if not args.out:
        sys.stdout.buffer.write(json.dumps(new, ensure_ascii=False, indent=2).encode("utf-8"))
        return
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(existing + new, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(new)} observations appended to {args.out}")


if __name__ == "__main__":
    main()
