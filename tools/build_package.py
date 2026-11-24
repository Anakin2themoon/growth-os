import argparse
import hashlib
import json
import tempfile
import zipfile
from pathlib import Path
from shutil import copyfileobj

from growth.packages import read_package


def build(source, destination):
    manifest = json.loads((source / "manifest.json").read_bytes())
    required = set(manifest["entrypoints"].values())
    paths = {p for p in required}
    catalog = json.loads((source / manifest["entrypoints"]["catalog"]).read_bytes())
    paths.update(photo["path"] for item in catalog for photo in item["media"])
    files = {}
    root = source.resolve()
    for name in sorted(paths):
        path = (root / name).resolve()
        if root not in path.parents or not path.is_file() or path.stat().st_size > 20 * 1024**2:
            raise ValueError(f"源文件缺失或路径无效：{name}")
        files[name] = path.read_bytes()
    manifest["files"] = {name: hashlib.sha256(body).hexdigest() for name, body in files.items()}
    with tempfile.TemporaryFile() as buffer:
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
            for name, body in files.items():
                archive.writestr(name, body)
        buffer.seek(0)
        read_package(buffer.read())
        buffer.seek(0)
        with destination.open("xb") as out:
            copyfileobj(buffer, out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    build(args.source, args.destination)
