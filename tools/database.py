import argparse
import sqlite3
from pathlib import Path

from growth.store import Store


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=["backup", "restore"])
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    args = parser.parse_args()
    if not args.source.is_file() or args.target.exists():
        parser.error("源文件必须存在，目标必须是新文件")
    args.target.parent.mkdir(parents=True, exist_ok=True)
    if args.operation == "backup":
        status = Store(args.source).backup(args.target)
    else:
        source = sqlite3.connect(args.source.resolve().as_uri() + "?mode=ro", uri=True)
        target = sqlite3.connect(args.target)
        try:
            source.backup(target)
            status = target.execute("PRAGMA integrity_check").fetchone()[0]
        finally:
            target.close()
            source.close()
    if status != "ok":
        raise SystemExit(status)
    print("SQLite integrity_check: ok")


if __name__ == "__main__":
    main()
