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
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from growth.public import Release
from tools import export_cloudflare, indexnow_submit, seo_audit

ROOT = Path(__file__).resolve().parents[1]
WRANGLER = "wrangler@4.169.1"


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout.strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--release", type=Path, required=True)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--name", required=True, help="Cloudflare Worker name")
    parser.add_argument("--alias", action="append", default=[])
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
    export_cloudflare.export(release, args.origin, build, args.name, args.alias, state_file)
    if args.dry_run:
        print(f"Dry run: build in {build}")
        return

    npx = shutil.which("npx") or shutil.which("npx.cmd")
    if not npx:
        sys.exit("npx not found; install Node.js")
    subprocess.run([npx, "--yes", WRANGLER, "deploy", "--message", message], cwd=build, check=True)

    state_file.parent.mkdir(exist_ok=True)
    shutil.copyfile(build / "page-state.json", state_file)

    changes = json.loads((build / "changed-urls.json").read_text(encoding="utf-8"))
    urls = sorted(set(changes["changed"] + changes["removed"]))
    key = release.indexnow_key
    if key and urls:
        for status, count in indexnow_submit.submit(args.origin, key, urls):
            print(f"IndexNow: HTTP {status} for {count} URLs")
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
    print(f"Deployed {message}")


if __name__ == "__main__":
    main()
