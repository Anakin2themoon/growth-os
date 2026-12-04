"""Transfer the private operations SQLite checkpoint on container standard I/O."""
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from .cloud_admin import MAX_DATABASE_BYTES
from .server import TENANT
from .store import Store

DATABASE = Path("/tmp/growth/operations.sqlite3")
SEED = Path("/app/seed.zip")


def main():
    store = Store(DATABASE)
    with TemporaryDirectory() as folder:
        checkpoint = Path(folder) / "checkpoint.sqlite3"
        if sys.argv[1:] == ["save"]:
            if store.backup(checkpoint) != "ok" or checkpoint.stat().st_size > MAX_DATABASE_BYTES:
                raise ValueError("Invalid checkpoint")
            sys.stdout.buffer.write(checkpoint.read_bytes())
        elif sys.argv[1:] == ["restore"]:
            data = sys.stdin.buffer.read(MAX_DATABASE_BYTES + 1)
            if not 0 < len(data) <= MAX_DATABASE_BYTES:
                raise ValueError("Invalid checkpoint length")
            checkpoint.write_bytes(data)
            with closing(sqlite3.connect(checkpoint.resolve().as_uri() + "?mode=ro", uri=True)) as source:
                tables = {row[0] for row in source.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if not {"tenants", "sites", "assets", "records"} <= tables or source.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise ValueError("Invalid operations checkpoint")
                with store.connection() as target:
                    source.backup(target)
            if SEED.is_file():
                store.import_package(TENANT, SEED.read_bytes())
        else:
            raise ValueError("Invalid checkpoint operation")


if __name__ == "__main__":
    main()
