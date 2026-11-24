CREATE TABLE IF NOT EXISTS tenants (
  id TEXT PRIMARY KEY
);
CREATE TABLE IF NOT EXISTS sites (
  id TEXT PRIMARY KEY,
  tenant TEXT NOT NULL REFERENCES tenants(id),
  package TEXT NOT NULL,
  version TEXT NOT NULL,
  digest TEXT NOT NULL,
  payload TEXT NOT NULL,
  UNIQUE(tenant,package,version)
);
CREATE TABLE IF NOT EXISTS assets (
  site TEXT NOT NULL REFERENCES sites(id),
  path TEXT NOT NULL,
  body BLOB NOT NULL,
  PRIMARY KEY(site,path)
);
CREATE TABLE IF NOT EXISTS records (
  site TEXT NOT NULL REFERENCES sites(id),
  kind TEXT NOT NULL,
  id TEXT NOT NULL,
  payload TEXT NOT NULL,
  fingerprint TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY(site,kind,id)
);
