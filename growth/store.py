import hashlib
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from .packages import read_package

SCHEMA = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False)


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(SCHEMA)

    @contextmanager
    def connection(self):
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def import_package(self, tenant, raw):
        digest = hashlib.sha256(raw).hexdigest()
        with self.connection() as conn:
            known = conn.execute("SELECT id FROM sites WHERE tenant=? AND digest=?", (tenant, digest)).fetchone()
        if known:
            return known["id"]
        manifest, data, figures, digest = read_package(raw)
        package, version = manifest["package_id"], manifest["version"]
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            old = conn.execute("SELECT id,digest FROM sites WHERE tenant=? AND package=? AND version=?",
                               (tenant, package, version)).fetchone()
            if old:
                if old["digest"] != digest:
                    raise ValueError("方案同版本存在不同内容")
                return old["id"]
            conn.execute("INSERT OR IGNORE INTO tenants VALUES (?)", (tenant,))
            site = package if not conn.execute("SELECT 1 FROM sites WHERE id=?", (package,)).fetchone() else uuid4().hex
            conn.execute("INSERT INTO sites VALUES (?,?,?,?,?,?)", (site, tenant, package, version, digest, encode(data)))
            conn.executemany("INSERT INTO assets VALUES (?,?,?)", [(site, path, body) for path, body in figures.items()])
            return site

    def ensure_public_inbox(self, tenant, site):
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT tenant,payload FROM sites WHERE id=?", (site,)).fetchone()
            if conn.execute("SELECT 1 FROM sites WHERE tenant<>? LIMIT 1", (tenant,)).fetchone():
                raise ValueError("Use a separate database for production inquiries")
            if row and (row["tenant"] != tenant or row["payload"] != "{}"):
                raise ValueError("Use a separate database for production inquiries")
            conn.execute("INSERT OR IGNORE INTO tenants VALUES (?)", (tenant,))
            conn.execute("INSERT OR IGNORE INTO sites VALUES (?,?,?,?,?,?)",
                         (site,tenant,site,"inbox","inbox","{}"))

    def inquiry(self, tenant, site, record):
        with self.connection() as conn:
            row = conn.execute(
                "SELECT r.payload FROM records r JOIN sites s ON r.site=s.id "
                "WHERE s.tenant=? AND r.site=? AND r.kind='inquiries' AND r.id=?", (tenant,site,record)
            ).fetchone()
        return json.loads(row["payload"]) if row else None

    def sites(self, tenant):
        with self.connection() as conn:
            return [(r["id"], json.loads(r["payload"])["site"]["brand"]["name"])
                    for r in conn.execute("SELECT id,payload FROM sites WHERE tenant=? ORDER BY rowid", (tenant,))]

    def site(self, tenant, site):
        with self.connection() as conn:
            row = conn.execute("SELECT payload FROM sites WHERE tenant=? AND id=?", (tenant, site)).fetchone()
        if row:
            data = json.loads(row["payload"])
            data["catalog"].extend(self.records(tenant, site, "catalog"))
            return data

    def image(self, tenant, site, path):
        with self.connection() as conn:
            row = conn.execute("SELECT a.body FROM assets a JOIN sites s ON a.site=s.id WHERE s.tenant=? AND a.site=? AND a.path=?",
                               (tenant, site, path)).fetchone()
            return row["body"] if row else None

    def records(self, tenant, site, kind, *, include_timestamp=False):
        with self.connection() as conn:
            return [dict(json.loads(r["payload"]),received_at=r["created_at"]) if include_timestamp
                    else json.loads(r["payload"]) for r in conn.execute(
                "SELECT r.payload,r.created_at FROM records r JOIN sites s ON r.site=s.id WHERE s.tenant=? AND r.site=? AND r.kind=? ORDER BY r.rowid DESC",
                (tenant, site, kind))]

    def add(self, tenant, site, kind, payload, record_id=None):
        record_id = record_id or uuid4().hex
        fingerprint = encode(payload)
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if not conn.execute("SELECT 1 FROM sites WHERE id=? AND tenant=?", (site, tenant)).fetchone():
                raise LookupError("站点不存在")
            old = conn.execute("SELECT fingerprint FROM records WHERE site=? AND kind=? AND id=?",
                               (site, kind, record_id)).fetchone()
            if old:
                if old["fingerprint"] != fingerprint:
                    raise ValueError("同一标识对应不同内容")
                return record_id
            conn.execute("INSERT INTO records (site,kind,id,payload,fingerprint) VALUES (?,?,?,?,?)",
                         (site, kind, record_id, encode(dict(payload, id=record_id)), fingerprint))
            return record_id

    def transition(self, tenant, site, kind, record, expected, target):
        with self.connection() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT r.payload FROM records r JOIN sites s ON s.id=r.site WHERE s.tenant=? AND r.site=? AND r.kind=? AND r.id=?",
                (tenant, site, kind, record),
            ).fetchone()
            if not row:
                raise LookupError("未找到记录")
            payload = json.loads(row["payload"])
            if payload.get("state") != expected:
                raise ValueError("记录状态已变更，请刷新")
            history = payload.setdefault("history", [])
            history.append({"from": expected, "to": target})
            payload["state"] = target
            conn.execute("UPDATE records SET payload=? WHERE site=? AND kind=? AND id=?",
                         (encode(payload), site, kind, record))

    def backup(self, destination):
        with self.connection() as source:
            target = sqlite3.connect(destination)
            try:
                source.backup(target)
                return target.execute("PRAGMA integrity_check").fetchone()[0]
            finally:
                target.close()
