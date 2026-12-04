"""Private container entry point for the Cloudflare-hosted operations console."""
import argparse
import hmac
import json
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
from zipfile import BadZipFile, ZipFile

from jsonschema import ValidationError

from .server import Handler, PreviewServer, TENANT
from .store import Store

MAX_DATABASE_BYTES = 32 * 1024 * 1024
ORIGIN_HEADER = "X-Growth-Container-Key"
STATE = "/_growth/db"
BOOT = "/_growth/boot"
UPLOAD = "/_growth/upload"
UPLOAD_HEADER = "X-Growth-Upload"
APPLY = "/_growth/apply"
STAGED_TARGETS = {STATE, "/api/import/inspect", "/api/import/commit"}
UPLOAD_CHUNK = 480 * 1024


class CloudAdminHandler(Handler):
    def host_allowed(self):
        supplied = self.headers.get(ORIGIN_HEADER, "")
        return (super().host_allowed() and supplied.isascii()
                and hmac.compare_digest(supplied, self.server.origin_key))

    def get_page(self):
        if self.path == BOOT:
            return self.reply(200, self.server.boot_id, "text/plain; charset=utf-8",
                              **{"X-Growth-Staged-Body": "6"})
        if self.path == APPLY:
            target = self.headers.get("X-Growth-Target")
            if target not in STAGED_TARGETS or not self.headers.get(UPLOAD_HEADER):
                return self.json(400, {"error": "无效的上传请求"})
            self.path = target
            try:
                return self.post_page()
            except (ValueError, TypeError, KeyError, AttributeError, OSError, ValidationError, BadZipFile) as error:
                return self.json(422, {"error": str(error)})
        if self.path == STATE:
            with TemporaryDirectory() as folder:
                backup = Path(folder) / "checkpoint.sqlite3"
                if self.server.store.backup(backup) != "ok" or backup.stat().st_size > MAX_DATABASE_BYTES:
                    return self.json(507, {"error": "Database checkpoint unavailable"})
                return self.reply(200, backup.read_bytes(), "application/octet-stream")
        return super().get_page()

    def read_body(self, limit):
        upload = self.headers.get(UPLOAD_HEADER)
        if upload is None:
            return super().read_body(limit)
        if not re.fullmatch(r"[a-f0-9]{32}", upload):
            raise ValueError("无效的上传标识")
        if self.command != "GET":
            raise ValueError("无效的上传请求")
        path = self.server.upload_directory / upload
        try:
            with path.open("rb") as body:
                data = body.read(limit + 1)
            if not 0 < len(data) <= limit:
                raise ValueError("请求长度无效")
            return data
        finally:
            path.unlink(missing_ok=True)

    def receive_chunk(self):
        _, _, _, upload, offset = self.path.split("/")
        if not re.fullmatch(r"[a-f0-9]{32}", upload) or not offset.isascii() or not offset.isdecimal():
            raise ValueError("无效的上传分段")
        offset = int(offset)
        chunk = super().read_body(UPLOAD_CHUNK)
        if len(chunk) != int(self.headers["Content-Length"]) or offset + len(chunk) > MAX_DATABASE_BYTES:
            raise ValueError("请求长度无效")
        path = self.server.upload_directory / upload
        if offset == 0:
            # A single Durable Object serializes this container's requests.
            for stale in self.server.upload_directory.iterdir():
                if stale != path:
                    stale.unlink()
            path.write_bytes(chunk)
        else:
            with path.open("r+b") as body:
                size = body.seek(0, os.SEEK_END)
                if not offset <= size <= offset + len(chunk):
                    raise ValueError("上传分段顺序无效")
                body.seek(offset)
                body.write(chunk)
        return self.reply(204)

    def post_page(self):
        if self.path.startswith(UPLOAD + "/"):
            return self.receive_chunk()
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
    with (TemporaryDirectory() as uploads,
          PreviewServer(("0.0.0.0", args.port), CloudAdminHandler) as server):
        server.upload_directory = Path(uploads)
        server.store = store
        server.seed = args.seed
        server.origin_key = key
        server.boot_id = uuid4().hex
        server.token = hmac.digest(key.encode(), b"growth-ops-form", "sha256").hex()
        server.serve_forever()


if __name__ == "__main__":
    main()
