"""Private container entry point for the Cloudflare-hosted operations console."""
import argparse
import hmac
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
from zipfile import ZipFile

from .server import Handler, PreviewServer, TENANT
from .store import Store

MAX_DATABASE_BYTES = 32 * 1024 * 1024
ORIGIN_HEADER = "X-Growth-Container-Key"
STATE = "/_growth/db"
BOOT = "/_growth/boot"


class CloudAdminHandler(Handler):
    def host_allowed(self):
        supplied = self.headers.get(ORIGIN_HEADER, "")
        return (super().host_allowed() and supplied.isascii()
                and hmac.compare_digest(supplied, self.server.origin_key))

    def get_page(self):
        if self.path == BOOT:
            return self.reply(200, self.server.boot_id, "text/plain; charset=utf-8")
        if self.path == STATE:
            with TemporaryDirectory() as folder:
                backup = Path(folder) / "checkpoint.sqlite3"
                if self.server.store.backup(backup) != "ok" or backup.stat().st_size > MAX_DATABASE_BYTES:
                    return self.json(507, {"error": "Database checkpoint unavailable"})
                return self.reply(200, backup.read_bytes(), "application/octet-stream")
        return super().get_page()

    def post_page(self):
        if self.path != STATE:
            return super().post_page()
        raw = self.read_body(MAX_DATABASE_BYTES)
        with TemporaryDirectory() as folder:
            backup = Path(folder) / "restore.sqlite3"
            backup.write_bytes(raw)
            try:
                with closing(sqlite3.connect(backup.resolve().as_uri() + "?mode=ro", uri=True)) as source:
                    names = {row[0] for row in source.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                    expected = {"tenants", "sites", "assets", "records"}
                    if not expected <= names or source.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                        return self.json(422, {"error": "Invalid operations database checkpoint"})
                    with self.server.store.connection() as target:
                        source.backup(target)
            except sqlite3.DatabaseError:
                return self.json(422, {"error": "Invalid operations database checkpoint"})
        seed_imported = False
        if self.server.seed:
            with self.server.seed.open("rb") as archive, ZipFile(archive) as zipped:
                manifest = json.loads(zipped.read("manifest.json"))
            with self.server.store.connection() as db:
                exists = db.execute("SELECT 1 FROM sites WHERE tenant=? AND package=? AND version=?",
                                    (TENANT, manifest["package_id"], manifest["version"])).fetchone()
            if not exists:
                self.server.store.import_package(TENANT, self.server.seed.read_bytes())
                seed_imported = True
        return self.reply(204, **{"X-Growth-Seed-Imported": "1" if seed_imported else "0"})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--db", type=Path, default=Path("/tmp/growth/operations.sqlite3"))
    parser.add_argument("--seed", type=Path)
    args = parser.parse_args()
    key = os.environ.get("GROWTH_CLOUD_ORIGIN_KEY", "")
    if len(key) < 32 or not key.isascii():
        parser.error("A private container origin key is required")
    store = Store(args.db)
    if args.seed:
        store.import_package(TENANT, args.seed.read_bytes())
    with PreviewServer(("0.0.0.0", args.port), CloudAdminHandler) as server:
        server.store = store
        server.seed = args.seed
        server.origin_key = key
        server.boot_id = uuid4().hex
        server.token = hmac.digest(key.encode(), b"growth-ops-form", "sha256").hex()
        server.serve_forever()


if __name__ == "__main__":
    main()
