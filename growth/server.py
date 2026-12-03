import argparse
import hashlib
import hmac
import json
import math
import re
import secrets
import zipfile
from datetime import date
from decimal import Decimal, InvalidOperation
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit

from jsonschema import ValidationError

from . import admin, portal
from .i18n import TEXT, translations
from .measure import intent_score, now
from .packages import SLUG, check_attributes, read_package
from .store import Store, encode

ROOT = Path(__file__).parent
TENANT = "local-preview"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def web_url(value):
    try:
        url = urlsplit(value)
        return url.scheme in {"https", "http"} and url.hostname and not url.username and not url.password
    except (TypeError, ValueError, AttributeError):
        return False


def admin_record(store, site_id, tab, data, value):
    require(isinstance(value, dict) and len(value) <= 32 and "id" not in value, "记录必须是有效的 JSON 对象")
    if tab == "catalog":
        slug = value.get("slug")
        require(isinstance(slug, str) and SLUG.fullmatch(slug), "请输入有效的目录标识")
        require(not any(x["id"] == slug for x in data["catalog"] if x["id"] == slug), "目录标识已存在")
        kind, names = value.get("kind"), value.get("names")
        require(kind in ("product", "service"), "类别无效")
        require(isinstance(names, dict) and names and set(names) <= set(data["site"]["locales"]) and
                all(isinstance(x, str) and 0 < len(x.strip()) < 241 for x in names.values()), "语言或目录名称无效")
        attributes = value.get("attributes", {})
        check_attributes(data["site"]["fields"], attributes)
        return store.add(TENANT, site_id, tab, dict(names=names, kind=kind, status="draft", attributes=attributes, media=[]), slug)
    if tab in admin.WORKFLOW:
        require(isinstance(value.get("title"), str) and 0 < len(value["title"].strip()) <= 240, "标题无效")
        require("state" not in value and "history" not in value, "状态由系统维护")
        if tab == "content":
            require(value.get("locale") in data["site"]["locales"] and isinstance(value.get("body"),str), "草稿或语言无效")
        value["state"] = next(iter(admin.WORKFLOW[tab]))
    if tab == "intent":
        require(value.get("question_id") in {q["id"] for q in data["questions"]}, "未找到采购问题")
        observations = value.get("observations")
        require(isinstance(observations, dict), "评分依据应为 JSON 对象")
        value = dict(question_id=value["question_id"], observations=observations,
                     **intent_score(data["site"]["intent_weights"], observations))
    if tab == "search_metrics":
        require(value.get("engine") in {"google","bing","yandex"}, "请选择 Google、Bing 或 Yandex")
        require(value.get("locale") in data["site"]["locales"], "未找到语言")
        require(isinstance(value.get("keyword"), str) and 0 < len(value["keyword"].strip()) <= 300, "关键词无效")
        value["date"] = date.fromisoformat(value.get("date","")).isoformat()
        impressions, clicks = value.get("impressions"), value.get("clicks")
        require(type(impressions) is int and type(clicks) is int and 0 <= clicks <= impressions < 1_000_000_000, "点击与曝光数无效")
        value["source_type"] = "manual"
    if tab == "geo":
        require(value.get("mode") == "manual" and value.get("status") in {"success","failed"}, "只接受手工采样记录")
        require(value.get("locale") in data["site"]["locales"] and value.get("question_id") in {q["id"] for q in data["questions"]}, "未找到语言或采购问题")
        require(isinstance(value.get("engine"), str) and bool(value["engine"].strip()), "请指定采样平台")
        markets = {row["country_code"] for row in data["markets"]}
        require(value.get("market") in markets | {"GLOBAL"}, "未找到市场")
        require(value["status"] != "success" or isinstance(value.get("answer"), str) and value["answer"].strip(), "成功样本需要原始回答")
        require(all(type(value.get(flag, False)) is bool for flag in ("brand_mentioned","brand_recommended")), "品牌观察字段必须是布尔值")
        value["recorded_at"] = now()
        value["answer_sha256"] = hashlib.sha256(str(value.get("answer","")).encode()).hexdigest()
        citations = value.get("citations", [])
        require(isinstance(citations, list) and len(citations) <= 100 and all(web_url(x) for x in citations), "引用地址无效")
        value["citations"] = list(dict.fromkeys(citations)) if value["status"] == "success" else []
    if tab == "orders":
        inquiry = next((x for x in store.records(TENANT,site_id,"inquiries") if x["id"]==value.get("inquiry_id")), None)
        require(inquiry is not None, "当前站点中找不到询盘")
        currency = value.get("currency", "")
        require(isinstance(currency, str) and re.fullmatch("[A-Z]{3}", currency), "货币代码应为三个大写字母")
        try:
            amount = Decimal(str(value.get("amount")))
            require(amount.is_finite() and 0 <= amount <= Decimal("1000000000") and amount.as_tuple().exponent >= -2, "金额无效")
        except InvalidOperation:
            raise ValueError("金额无效")
        value = dict(inquiry_id=inquiry["id"], currency=currency, amount=format(amount,"f"), attribution=inquiry["source"], status="simulated")
        return store.add(TENANT, site_id, tab, value, inquiry["id"])
    return store.add(TENANT, site_id, tab, value)


class PreviewServer(ThreadingHTTPServer):
    request_queue_size = 128


class Handler(BaseHTTPRequestHandler):
    server_version = "GrowthOS Preview"
    sys_version = ""

    def log_message(self, format, *args):
        pass

    def reply(self, code, body=b"", mime="text/html; charset=utf-8", *, indexable=False, **headers):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        if not indexable:
            self.send_header("X-Robots-Tag", "noindex, nofollow")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Cache-Control", headers.pop("Cache-Control", "no-store"))
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'")
        for key, value in headers.items():
            self.send_header(key, value)
        try:
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
        except ConnectionError:
            pass

    def json(self, code, data):
        self.reply(code, encode(data), "application/json; charset=utf-8")

    def read_body(self, limit):
        n = int(self.headers.get("Content-Length", "0"))
        require(0 < n <= limit and self.headers.get("Transfer-Encoding") is None, "请求长度无效")
        return self.rfile.read(n)

    def form(self, limit):
        require(self.headers.get_content_type() == "application/x-www-form-urlencoded", "表单编码无效")
        return dict(parse_qsl(self.read_body(limit).decode("utf-8"), keep_blank_values=True, max_num_fields=64))

    def host_allowed(self):
        port = self.server.server_port
        return self.headers.get("Host") in {f"127.0.0.1:{port}",f"localhost:{port}"}

    def route(self):
        parts = urlsplit(self.path)
        return unquote(parts.path).split("/")[1:], dict(parse_qsl(parts.query, max_num_fields=32))

    def do_GET(self):
        if not self.host_allowed():
            return self.json(403,{"error":"Invalid host"})
        try:
            return self.get_page()
        except LookupError:
            return self.json(404,{"error":"页面不存在"})
        except (ValueError, TypeError):
            return self.json(400,{"error":"请求无效"})

    def get_page(self):
        route, args = self.route()
        store = self.server.store
        area = route[0]
        if area == "healthz":
            return self.json(200,{"status":"ok","mode":"preview"})
        if area == "robots.txt":
            return self.reply(200,"User-agent: *\nDisallow: /\n","text/plain")
        if area in {"style.css","import.js"}:
            mime = "text/css" if area.endswith(".css") else "application/javascript"
            return self.reply(200,(ROOT / area).read_bytes(),mime + "; charset=utf-8")
        if area == "admin":
            site_id = route[1] if len(route)>1 else ""
            tab = route[2] if len(route)>2 else "overview"
            if len(route) > 3 or tab not in admin.TABS:
                raise LookupError()
            return self.reply(200,admin.dashboard(store,TENANT,site_id,tab,args.get("notice"),self.server.token))
        if area in {"preview","media"} and len(route)>=3:
            site_id = route[1]
            if area == "media":
                image = store.image(TENANT,site_id,"/".join(route[2:]))
                if not image:
                    raise LookupError()
                return self.reply(200,image,"image/webp")
            data = store.site(TENANT,site_id)
            if not data:
                raise LookupError()
            return self.reply(200,portal.render(site_id,data,route[2],"/".join(route[3:]),args))
        if area:
            raise LookupError()
        sites = []
        for sid, brand in store.sites(TENANT):
            data = store.site(TENANT,sid)
            url = f'/preview/{sid}/{data["site"]["default_locale"]}/home'
            sites.append(f'<article class="panel"><h2>{portal.link(url,brand)}</h2>{portal.link(url,"打开门户","button")}</article>')
        top = '<div class="preview">本地预览 · 草稿资料</div><header><div class="masthead"><strong class="brand">Growth OS</strong><a href="/admin">运营后台</a></div></header>'
        return self.reply(200,portal.shell("Growth OS",f'{top}<main><div class="page-head"><h1>网站预览</h1></div><div class="cards">{"".join(sites)}</div></main>'))

    def do_POST(self):
        if not self.host_allowed():
            return self.json(403,{"error":"Invalid host"})
        if self.headers.get("Origin") != "http://" + self.headers["Host"]:
            return self.json(403,{"error":"Invalid origin"})
        try:
            return self.post_page()
        except LookupError:
            return self.json(404,{"error":"站点或记录不存在"})
        except (ValueError, TypeError, KeyError, AttributeError, ValidationError, OSError, zipfile.BadZipFile) as error:
            if self.path.startswith("/preview/"):
                _, locale, *_ = self.path.split("/")[2:]
                return self.reply(422,portal.shell("RFQ",f'<main><p>{portal.h(translations(locale)["invalid"])}</p></main>', locale))
            message = str(error).splitlines()[0][:240] if str(error) else "记录无效"
            return self.json(422,{"error":message})

    def post_page(self):
        route, _ = self.route()
        store = self.server.store
        if route in (["api","import","inspect"], ["api","import","commit"]):
            require(self.headers.get_content_type() == "application/zip", "需要 ZIP 压缩包")
            raw = self.read_body(24*1024**2)
            if route[-1] == "inspect":
                manifest, data, figures, digest = read_package(raw, normalize_assets=False)
                return self.json(200,{"package":manifest["package_id"],"version":manifest["version"],"digest":digest,
                                      "records":len(data["catalog"]),"languages":len(data["site"]["locales"]),
                                      "assets":len(figures),"status":"draft_only"})
            require(hmac.compare_digest(hashlib.sha256(raw).hexdigest(),self.headers.get("X-Package-Digest","")), "预检文件摘要不匹配")
            return self.json(201,{"site":store.import_package(TENANT,raw)})
        if len(route)<3 or route[0] not in {"admin","preview"}:
            raise LookupError()
        area, site_id, module = route[:3]
        data = store.site(TENANT,site_id)
        if not data:
            raise LookupError()
        if area == "admin" and len(route)==3 and module in {*admin.FORMS,"catalog"}:
            form = self.form(100000)
            if not hmac.compare_digest(form.get("token",""),self.server.token):
                return self.json(403,{"error":"无效的操作令牌"})
            if "record" in form:
                state = form.get("state", "")
                step = admin.WORKFLOW.get(module, {}).get(state)
                require(step is not None, "无效的状态转换")
                store.transition(TENANT, site_id, module, form["record"], state, step[0])
            else:
                admin_record(store,site_id,module,data,json.loads(form.get("data","")))
            return self.reply(303,Location=f"/admin/{site_id}/{module}?"+urlencode({"notice":"已保存测试记录"}))
        if len(route)!=4 or route[-1]!="rfq" or module not in data["site"]["locales"] or module not in TEXT:
            raise LookupError()
        form = self.form(24000)
        key = form.pop("key","")
        require(re.fullmatch("[a-f0-9]{32}",key) is not None,"询盘标识无效")
        allowed = set(data["site"]["rfq_fields"]) | {"utm_source","utm_medium","utm_campaign"}
        require(not (form.keys()-allowed) and all(len(x)<=2000 for x in form.values()),"询盘格式无效")
        require(form.get("consent")=="yes" and form.get("company","").strip(),"请填写公司并同意测试存储")
        require(re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",form.get("email","")) is not None,"电子邮件无效")
        require(form.get("item") in {x["id"] for x in data["catalog"]},"请选择目录条目")
        if form.get("destination_country"):
            require(form["destination_country"] in {x["country_code"] for x in data["markets"]},"目的地无效")
        if form.get("quantity_kg"):
            amount = float(form["quantity_kg"])
            require(math.isfinite(amount) and amount>0,"数量无效")
        if form.get("target_date"):
            date.fromisoformat(form["target_date"])
        form.update(locale=module,status="test",source=form.get("utm_source") or "unknown")
        store.add(TENANT,site_id,"inquiries",form,key)
        return self.reply(303,Location=f"/preview/{site_id}/{module}/rfq?saved=1")


def main():
    parser = argparse.ArgumentParser(description="Growth OS local preview")
    parser.add_argument("--port",type=int,default=3000)
    parser.add_argument("--db",default=".runtime/preview.sqlite3")
    parser.add_argument("--import-package",nargs="*",default=[])
    parser.add_argument("--container", action="store_true", help="Bind inside a container with a host-loopback port mapping")
    args = parser.parse_args()
    store = Store(args.db)
    for filename in args.import_package:
        print("Imported",store.import_package(TENANT,Path(filename).read_bytes()),flush=True)
    server = PreviewServer(("0.0.0.0" if args.container else "127.0.0.1",args.port),Handler)
    server.store = store
    server.token = secrets.token_hex(32)
    print(f"Growth OS preview on http://127.0.0.1:{server.server_port}",flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
