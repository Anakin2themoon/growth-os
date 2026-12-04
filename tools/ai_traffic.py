"""Initialise and report AI crawler visits and AI-referred visits stored in Cloudflare D1.

The Worker writes one row per matched request (see cloudflare/portal.mjs). Labels
come from the user agent (crawlers) or the referrer / utm_source (AI assistants).
Crawler labels are claimed user agents; Cloudflare's verified-bot data is not
available on every plan.

    python -m tools.ai_traffic init --db yuanchengfruit-ai-traffic
    python -m tools.ai_traffic report --db yuanchengfruit-ai-traffic --days 7 --markdown out.md
"""
import argparse
import json
import shutil
import subprocess
import sys

SCHEMA = ("CREATE TABLE IF NOT EXISTS hits (ts TEXT NOT NULL, kind TEXT NOT NULL, label TEXT NOT NULL, "
          "path TEXT NOT NULL, status INTEGER NOT NULL, country TEXT NOT NULL DEFAULT '');"
          "CREATE INDEX IF NOT EXISTS hits_ts ON hits (ts);"
          # Operations console (cloudflare/admin.mjs): daily health checks, audit and deploy history.
          "CREATE TABLE IF NOT EXISTS checks (ts TEXT NOT NULL, target TEXT NOT NULL, status INTEGER NOT NULL, "
          "ms INTEGER NOT NULL, ok INTEGER NOT NULL);"
          "CREATE INDEX IF NOT EXISTS checks_ts ON checks (ts);"
          "CREATE TABLE IF NOT EXISTS audits (ts TEXT NOT NULL, errors INTEGER NOT NULL, warnings INTEGER NOT NULL, "
          "notes INTEGER NOT NULL, pages INTEGER NOT NULL);"
          "CREATE TABLE IF NOT EXISTS deploys (ts TEXT NOT NULL, version TEXT NOT NULL, source TEXT NOT NULL, "
          "changed INTEGER NOT NULL, removed INTEGER NOT NULL, indexnow TEXT NOT NULL, audit_errors INTEGER);")


def quote(value):
    """SQL string literal for values we generate ourselves (versions, SHAs, status text)."""
    return "'" + str(value).replace("'", "''") + "'"
WRANGLER = "wrangler@4.169.1"


def d1(db, sql):
    npx = shutil.which("npx") or shutil.which("npx.cmd")
    if not npx:
        sys.exit("npx not found; install Node.js")
    result = subprocess.run([npx, "--yes", WRANGLER, "d1", "execute", db, "--remote", "--json", "--command", sql],
                            capture_output=True, text=True, encoding="utf-8")
    if result.returncode:
        sys.exit(result.stderr or result.stdout)
    start = result.stdout.find("[")
    payload = json.loads(result.stdout[start:])
    return [row for block in payload for row in block.get("results", [])]


def report(db, days):
    since = f"datetime('now', '-{int(days)} days')"
    traffic = "(SELECT ts, CASE WHEN kind='referral' AND label IN ('Google','Yandex','Bing') THEN 'search' ELSE kind END AS kind, label,path,status,country FROM hits)"
    by_label = d1(db, f"SELECT kind, label, COUNT(*) AS hits, COUNT(DISTINCT path) AS pages, "
                      f"SUM(status >= 400) AS errors FROM {traffic} WHERE ts >= {since} "
                      f"GROUP BY kind, label ORDER BY kind, hits DESC")
    by_locale = d1(db, f"SELECT label, substr(path, 2, instr(substr(path, 2), '/') - 1) AS locale, COUNT(*) AS hits "
                       f"FROM hits WHERE ts >= {since} AND path LIKE '/%/%' "
                       f"GROUP BY label, locale ORDER BY hits DESC LIMIT 60")
    by_country = d1(db, f"SELECT kind, label, country, COUNT(*) AS hits FROM {traffic} WHERE ts >= {since} AND kind IN ('referral', 'search', 'campaign') "
                        f"GROUP BY kind, label, country ORDER BY hits DESC LIMIT 40")
    top_pages = d1(db, f"SELECT kind, label, path, COUNT(*) AS hits FROM {traffic} WHERE ts >= {since} AND kind IN ('referral', 'search', 'campaign') "
                       f"GROUP BY kind, label, path ORDER BY hits DESC LIMIT 20")
    return by_label, by_locale, by_country, top_pages


def table(rows, columns):
    if not rows:
        return "_No rows yet._\n"
    lines = ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    lines += ["| " + " | ".join(str(row.get(c, "")) for c in columns) + " |" for row in rows]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("init", "report"))
    parser.add_argument("--db", required=True)
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--markdown", help="Write the report to this Markdown file")
    args = parser.parse_args()
    if args.action == "init":
        d1(args.db, SCHEMA)
        print(f"Tables hits, checks, audits and deploys ready in {args.db}")
        return
    by_label, by_locale, by_country, top_pages = report(args.db, args.days)
    text = (f"# AI crawler and AI referral traffic (last {args.days} days)\n\n## By source\n\n"
            + table(by_label, ["kind", "label", "hits", "pages", "errors"])
            + "\n## Crawler and referral hits by language path\n\n" + table(by_locale, ["label", "locale", "hits"])
            + "\n## AI referrals, search referrals and off-site campaigns by visitor country\n\n"
            + table(by_country, ["kind", "label", "country", "hits"])
            + "\n## Top landing pages from AI referrals, search referrals and campaigns\n\n" + table(top_pages, ["kind", "label", "path", "hits"]))
    if args.markdown:
        with open(args.markdown, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    sys.stdout.buffer.write(text.encode("utf-8"))


if __name__ == "__main__":
    main()
