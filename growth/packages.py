import csv
import hashlib
import io
import json
import re
import warnings
import zipfile
from datetime import date

from PIL import Image, ImageOps

from tools.validate_package import validate

SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,79}\Z")
RASTER = {".webp", ".jpg", ".jpeg", ".png"}
MAX_IMAGE_PIXELS = 16_000_000


def check_attributes(fields, values):
    definitions = {field["key"]: field for field in fields}
    if not isinstance(values, dict) or values.keys() - definitions.keys():
        raise ValueError("字段名不在方案定义中")
    for key, value in values.items():
        if value is None:
            continue
        field = definitions[key]
        kind = field["type"]
        valid = {
            "string": lambda: isinstance(value, str),
            "number": lambda: type(value) in (int, float) and abs(value) < 1e16,
            "boolean": lambda: type(value) is bool,
            "enum": lambda: value in field.get("options", []),
            "date": lambda: isinstance(value, str) and date.fromisoformat(value).isoformat() == value,
        }
        if not valid[kind]():
            raise ValueError(f"字段类型不符：{key}")


def read_package(raw, *, normalize_assets=True):
    if len(raw) > 24 * 1024**2:
        raise ValueError("压缩包超过 24 MiB")
    validate(io.BytesIO(raw))
    figures = {}
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        data = {}
        for key, path in manifest["entrypoints"].items():
            source = archive.read(path).decode("utf-8-sig")
            data[key] = json.loads(source) if path.endswith(".json") else list(csv.DictReader(io.StringIO(source)))
        for group in ("catalog", "markets", "questions", "facts", "pages", "keywords", "media_sources"):
            entries = data[group]
            if not isinstance(entries, list) or len(entries) > 10000 or any(not isinstance(x, dict) for x in entries):
                raise ValueError(f"记录格式或数量不符：{group}")
            if group in {"catalog", "questions", "facts", "pages", "markets"}:
                key = "country_code" if group == "markets" else "id"
                ids = [row.get(key) for row in entries]
                if any(not isinstance(x, str) or not SLUG.fullmatch(x.lower()) for x in ids) or len(ids) != len(set(ids)):
                    raise ValueError(f"记录标识无效或重复：{group}")
        if not set(data["site"]["navigation"]) <= {page["id"] for page in data["pages"]}:
            raise ValueError("导航指向不存在的页面")
        for item in data["catalog"]:
            check_attributes(data["site"]["fields"], item["attributes"])
            if not isinstance(item["names"], dict) or not item["names"] or any(
                not isinstance(v, str) or not v.strip() for v in item["names"].values()
            ):
                raise ValueError("目录名称格式无效")
            for photo in item["media"]:
                path = photo["path"]
                if path in figures:
                    continue
                if not path.startswith("assets/") or not any(path.lower().endswith(suffix) for suffix in RASTER):
                    raise ValueError("素材必须是 assets 下的位图")
                with warnings.catch_warnings():
                    warnings.simplefilter("error", Image.DecompressionBombWarning)
                    with Image.open(io.BytesIO(archive.read(path)), formats=["WEBP", "JPEG", "PNG"]) as image:
                        if image.width * image.height > MAX_IMAGE_PIXELS or getattr(image, "n_frames", 1) != 1:
                            raise ValueError("图片像素超限或含多帧")
                        if not normalize_assets:
                            image.load()
                            figures[path] = b""
                            continue
                        image = ImageOps.exif_transpose(image).convert("RGB")
                        image.thumbnail((1440, 1440))
                        buffer = io.BytesIO()
                        image.save(buffer, "WEBP", quality=86, method=4)
                        figures[path] = buffer.getvalue()
    return manifest, data, figures, hashlib.sha256(raw).hexdigest()
