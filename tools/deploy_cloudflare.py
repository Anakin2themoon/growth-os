"""Build, deploy and announce a contact-only portal release on Cloudflare Workers.

Steps: export the release -> wrangler deploy (message names both source SHAs)
-> save the page-hash state next to the release -> submit changed URLs to
IndexNow -> audit the live site. Run from the framework root:

    python -m tools.deploy_cloudflare --release ../china-agri-growth/release.json \
        --origin https://example.com --name worker-name --alias www.example.com

Commit the updated state file and audit report in the industry repository
afterwards, as part of the release record.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from growth.public import Release
from tools import ai_traffic, export_cloudflare, indexnow_submit, seo_audit

ROOT = Path(__file__).resolve().parents[1]
WRANGLER = "wrangler@4.169.1"


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout.strip()


def wait_until_live(origin, build, key, timeout=180):
    """Poll until the edge serves this build's robots.txt (and IndexNow key file)."""
    expected = (build / "assets" / "robots.txt").read_bytes()
    deadline = time.time() + timeout
    while time.time() < deadline:
        robots = seo_audit.fetch(origin + "/robots.txt")
        proof = seo_audit.fetch(f"{origin}/{key}.txt") if key else (200, {}, key.encode())
        if robots[0] == 200 and robots[2] == expected and proof[0] == 200 and proof[2].strip() == key.encode():
            return
        time.sleep(10)
    print("warning: the new build was not visible at the edge within the timeout", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--release", type=Path, required=True)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--name", required=True, help="Cloudflare Worker name")
    parser.add_argument("--alias", action="append", default=[])
    parser.add_argument("--traffic-db", nargs=2, metavar=("NAME", "ID"), help="D1 database for AI traffic counts")
    parser.add_argument("--access", nargs=2, metavar=("TEAM_DOMAIN", "AUD"),
                        help="Cloudflare Access team domain and AUD tag protecting /admin")
    parser.add_argument("--note", default="", help="Short description for the deployment message")
    parser.add_argument("--skip-audit", action="store_true")
    parser.add_argument("--dry-run", action="store_true", help="Export only; no deploy, IndexNow or state update")
    args = parser.parse_args()

    industry = args.release.resolve().parent
    for repo in (ROOT, industry):
        if git(repo, "status", "--porcelain", "--untracked-files=no"):
            print(f"warning: {repo.name} has uncommitted changes; the deployment message names HEAD", file=sys.stderr)
    message = f"growth-os {git(ROOT, 'rev-parse', '--short', 'HEAD')} / {industry.name} {git(industry, 'rev-parse', '--short', 'HEAD')}"
    if args.note:
        message += f" ({args.note})"

    state_file = industry / "deploy-state" / "page-state.json"
    build = ROOT / ".artifacts" / datetime.now().strftime("edge-%Y%m%d-%H%M%S")
    release = Release(args.release)
    export_cloudflare.export(release, args.origin, build, args.name, args.alias, state_file, args.traffic_db,
                             args.access)
    if args.dry_run:
        print(f"Dry run: build in {build}")
        return

    npx = shutil.which("npx") or shutil.which("npx.cmd")
    if not npx:
        sys.exit("npx not found; install Node.js")
    if args.traffic_db:
        ai_traffic.d1(args.traffic_db[0], ai_traffic.SCHEMA)  # idempotent: tables for the operations console
    deployed = subprocess.run([npx, "--yes", WRANGLER, "deploy", "--message", message], cwd=build,
                              capture_output=True, text=True, encoding="utf-8")
    for stream, text in ((sys.stdout, deployed.stdout), (sys.stderr, deployed.stderr)):
        stream.flush()
        stream.buffer.write(text.encode("utf-8", "replace"))  # wrangler prints emoji; Windows consoles may be GBK
        stream.flush()
    if deployed.returncode:
        sys.exit(deployed.returncode)
    version = (re.search(r"Current Version ID: (\S+)", deployed.stdout) or [None, ""])[1]

    state_file.parent.mkdir(exist_ok=True)
    shutil.copyfile(build / "page-state.json", state_file)

    indexnow = "skipped"
    key = release.indexnow_key
    wait_until_live(args.origin, build, key)
    changes = json.loads((build / "changed-urls.json").read_text(encoding="utf-8"))
    urls = sorted(set(changes["changed"] + changes["removed"]))
    if key and urls:
        for attempt in range(4):
            results = indexnow_submit.submit(args.origin, key, urls)
            if all(status in (200, 202) for status, _ in results) or attempt == 3:
                break
            time.sleep(30)  # 403 right after deploy: the engines have not fetched the key file yet
        for status, count in results:
            print(f"IndexNow: HTTP {status} for {count} URLs")
        indexnow = ", ".join(f"{status}×{count}" for status, count in results)
    elif not key:
        print("IndexNow: no indexnow_key in the release; skipped")
    else:
        print("IndexNow: no page changed")

    if not args.skip_audit:
        audit = seo_audit.Audit(args.origin)
        pages, _ = audit.site()
        text, errors = audit.report(audit.pages(pages))
        report = industry / "docs" / "SEO_AUDIT.md"
        report.write_text(text, encoding="utf-8", newline="\n")
        print(f"Audit: {errors} errors; report in {report}")
    if args.traffic_db:
        q = ai_traffic.quote
        sql = (f"INSERT INTO deploys (ts, version, source, changed, removed, indexnow, audit_errors) VALUES "
               f"(strftime('%Y-%m-%dT%H:%M:%fZ', 'now'), {q(version)}, {q(message)}, {len(changes['changed'])}, "
               f"{len(changes['removed'])}, {q(indexnow)}, {'NULL' if args.skip_audit else int(errors)});")
        if not args.skip_audit:
            t = audit.totals
            sql += (f"INSERT INTO audits (ts, errors, warnings, notes, pages) VALUES (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'), "
                    f"{t['errors']}, {t['warnings']}, {t['notes']}, {t['pages']});")
        ai_traffic.d1(args.traffic_db[0], sql)
        print("Recorded the deploy and audit in D1 for the operations console")
    print(f"Deployed {message}")


if __name__ == "__main__":
    main()
