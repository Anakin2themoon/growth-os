"""Build the deployment inputs for a protected Cloudflare operations host."""
import argparse
import json
import re
import shutil
from pathlib import Path

from growth.packages import read_package

ROOT = Path(__file__).resolve().parent.parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=Path, required=True, help="Approved industry import ZIP")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--host", required=True)
    parser.add_argument("--password-auth", action="store_true", help="Use the independent ADMIN_PASSWORD Worker secret")
    parser.add_argument("--access-team", help="HTTPS Cloudflare Access team origin")
    parser.add_argument("--access-aud", help="Access app audience")
    args = parser.parse_args()
    if args.password_auth and (args.access_team or args.access_aud):
        parser.error("Select exactly one authentication method")
    if not args.password_auth and not re.fullmatch(r"https://[a-z0-9-]+\.cloudflareaccess\.com", args.access_team or ""):
        parser.error("Use the Cloudflare Access team HTTPS origin")
    if not args.password_auth and not re.fullmatch(r"[a-f0-9]{64}", args.access_aud or ""):
        parser.error("Invalid Access app audience")
    if not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+){2,}", args.host):
        parser.error("Use a dedicated operations subdomain")
    read_package(args.seed.read_bytes())
    args.output.mkdir(parents=True, exist_ok=False)
    container = args.output / "container"
    container.mkdir()
    shutil.copytree(ROOT / "growth", container / "growth", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(ROOT / "schemas", container / "schemas")
    (container / "tools").mkdir()
    shutil.copyfile(ROOT / "tools" / "validate_package.py", container / "tools" / "validate_package.py")
    shutil.copyfile(ROOT / "requirements.txt", container / "requirements.txt")
    shutil.copyfile(ROOT / "cloudflare" / "Dockerfile.operations", container / "Dockerfile")
    shutil.copyfile(args.seed, container / "seed.zip")
    shutil.copyfile(ROOT / "cloudflare" / "operations.mjs", args.output / "operations.mjs")
    shutil.copyfile(ROOT / "cloudflare" / "admin.mjs", args.output / "admin.mjs")
    auth = {"OPS_AUTH": "password"} if args.password_auth else {"ACCESS_TEAM": args.access_team, "ACCESS_AUD": args.access_aud}
    (args.output / "package.json").write_text(json.dumps({
        "private": True, "dependencies": {"jose": "6.1.3"}, "devDependencies": {"wrangler": "4.169.1"},
    }, indent=2), encoding="utf-8")
    (args.output / "wrangler.json").write_text(json.dumps({
        "name": args.name, "main": "operations.mjs", "compatibility_date": "2026-12-01",
        "workers_dev": False, "preview_urls": False,
        "routes": [{"pattern": args.host, "custom_domain": True}],
        "vars": {**auth, "OPS_ORIGIN": f"https://{args.host}"},
        "containers": [{"class_name": "Operations", "scheduling_policy": "durable_object",
                        "images": {"backend": {"dockerfile": "./container/Dockerfile"}}}],
        "durable_objects": {"bindings": [{"name": "OPERATIONS", "class_name": "Operations"}]},
        "exports": {"Operations": {"type": "durable-object", "storage": "sqlite"}},
    }, indent=2), encoding="utf-8")
    print(f"Protected operations deployment inputs created in {args.output}")


if __name__ == "__main__":
    main()
