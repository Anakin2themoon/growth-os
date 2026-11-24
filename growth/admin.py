from collections import Counter

from .measure import aggregate_geo, citation_domain
from .portal import h, link, local_name, shell

TABS = {
    "overview":"总览", "import":"方案导入", "catalog":"目录与产区", "markets":"市场", "media_sources":"素材版权",
    "keywords":"SEO 关键词", "search_metrics":"搜索观测", "intent":"商业意图", "questions":"AEO 采购问题", "geo":"GEO 监测", "sources":"信源分析",
    "content":"内容工作台", "actions":"行动中心", "experiments":"实验", "authority":"行业外链",
    "inquiries":"询盘 CRM", "companies":"客户开发", "orders":"收入归因", "system":"系统与预算",
}
NAV_GROUPS = (
    ("工作台", ("overview", "actions", "experiments")),
    ("站点管理", ("import", "catalog", "markets", "media_sources", "content")),
    ("搜索与获客", ("keywords", "search_metrics", "questions", "intent", "geo", "sources", "authority")),
    ("销售运营", ("inquiries", "companies", "orders")),
    ("设置", ("system",)),
)
WORKFLOW = {
    "content":{"draft":("review","提交审核"),"review":("approved_preview","通过预览审核"),"approved_preview":("draft","撤回审核")},
    "actions":{"open":("approved","批准"),"approved":("done","标记完成"),"done":("verified","标记复核完成")},
}
FORMS = {
    "intent": ('{"question_id":"q-01","observations":{"purchase_intent":90}}', "保存评分"),
    "search_metrics": ('{"engine":"google","date":"2026-01-01","locale":"en","market":"GLOBAL","keyword":"查询词","impressions":0,"clicks":0}', "录入站长观测"),
    "content": ('{"title":"工作标题","locale":"zh","body":"草稿正文","question_id":"q-01"}', "保存草稿"),
    "actions": ('{"title":"待办标题","evidence":"来源记录","owner":"负责人"}', "创建行动"),
    "experiments": ('{"title":"实验名称","baseline":"基线","variant":"对照组"}', "登记实验"),
    "authority": ('{"url":"https://example.org/reference","rel":"unknown","evidence":"来源证据"}', "登记外链"),
    "companies": ('{"name":"测试企业","country":"GB","source":"https://example.org/","status":"unverified"}', "登记测试企业"),
    "orders": ('{"inquiry_id":"复制询盘标识","currency":"USD","amount":"0.00"}', "登记模拟成交"),
    "geo": ('{"engine":"搜索面","mode":"manual","locale":"en","market":"GLOBAL","question_id":"q-01","status":"success","answer":"观察到的回答","citations":["https://example.org/"],"mentions":[]}', "录入观察"),
}


def table(rows, columns, css=""):
    if not rows:
        return '<p class="panel">暂无记录</p>'
    headings = "".join(f"<th>{h(label)}</th>" for _, label in columns)
    values = "".join("<tr>" + "".join(f"<td>{h(row.get(key, '') if row.get(key) is not None else '待核验')}</td>"
                                     for key, _ in columns) + "</tr>" for row in rows)
    return f'<div class="panel table-wrap {h(css)}"><table><thead><tr>{headings}</tr></thead><tbody>{values}</tbody></table></div>'


def dashboard(store, tenant, site_id, tab, notice, token):
    hidden = f'<input type="hidden" name="token" value="{h(token)}">'
    sites = store.sites(tenant)
    picked = sites[0][0] if sites and not site_id else site_id
    data = store.site(tenant, picked)
    if not data and site_id:
        raise LookupError()
    brand = data["site"]["brand"]["name"] if data else "Growth OS"
    base = f"/admin/{picked}"
    page_title = TABS.get(tab, "方案导入") if data else TABS["import"]
    heading = f'<h1>{h(page_title)}</h1>'
    if data and tab == "overview":
        preview_url = f'/preview/{picked}/{data["site"]["default_locale"]}/home'
        heading += link(preview_url, "打开门户预览", "button")
    body = f'<div class="page-head">{heading}</div>'
    if notice:
        body += f'<p class="notice" role="status">{h(notice)}</p>'
    if not data or tab == "import":
        body += f'<form class="panel stack" id="import"><label>选择内层行业方案 ZIP<input type="file" id="archive" accept=".zip" required></label><button>校验方案</button><button type="button" id="commit" disabled>导入为草稿站点</button><pre id="result" aria-live="polite"></pre></form><script src="/import.js" defer></script>'
    elif tab == "overview":
        counts = [(len(data["catalog"]),"目录条目"),(len(data["markets"]),"目标市场"),
                  (len(data["questions"]),"采购问题种子"),(len(data["site"]["locales"]),"语言配置")]
        body += '<dl class="stats">' + "".join(f'<div><dt>{label}</dt><dd><strong>{n}</strong></dd></div>' for n,label in counts) + '</dl>'
        recent = store.records(tenant, picked, "inquiries")[:5]
        body += f'<section class="admin-section"><div class="section-head"><h2>最近询盘</h2>{link(base + "/inquiries", "查看全部")}</div>'
        body += table(recent, [("company","公司"),("item","条目"),("destination_country","市场"),("source","来源"),("status","状态")]) + '</section>'
    elif tab == "catalog":
        definitions = data["site"]["fields"]
        rows = []
        for item in data["catalog"]:
            attributes = item["attributes"]
            details = []
            for field in definitions:
                value = attributes.get(field["key"])
                if value is not None and value != "":
                    label = local_name(field["labels"], "zh") or field["key"]
                    unit = field.get("unit", "")
                    details.append(f"{label}：{value} {unit}".rstrip())
            rows.append({
                "id":item["id"], "name":local_name(item["names"], "zh"),
                "kind":{"product":"产品", "service":"服务"}.get(item["kind"], item["kind"]),
                "attributes":"\n".join(details) or "待补充",
            })
        body += table(rows,[("name","名称"),("id","标识"),("kind","类别"),("attributes","动态字段")], "catalog-table")
        fields = ", ".join(f["key"] for f in definitions)
        body += f'<form class="panel stack" method="post">{hidden}<h2>新增目录候选</h2><p>可填字段：{h(fields)}</p><label>候选 JSON<textarea name="data" required placeholder="{{&quot;slug&quot;:&quot;candidate&quot;,&quot;kind&quot;:&quot;product&quot;,&quot;names&quot;:{{&quot;zh&quot;:&quot;名称&quot;}},&quot;attributes&quot;:{{}}}}"></textarea></label><button>保存草稿</button></form>'
    elif tab in {"markets","questions","keywords","media_sources"}:
        layouts = {
            "markets":[("country_code","国家代码"),("name_zh","市场"),("priority","优先级"),("access","准入状态")],
            "questions":[("id","标识"),("locale","语言"),("market","市场"),("text","采购问题"),("source_type","来源")],
            "keywords":[("locale","语言"),("country","国家"),("keyword","关键词"),("intent","意图"),("volume","搜索量")],
            "media_sources":[("category","分类"),("source_url","检索来源"),("license_status","版权状态"),("publish_allowed","允许发布")],
        }
        body += table(data[tab],layouts[tab])
    elif tab == "system":
        body += '<div class="panel"><h2>运行状态</h2><p>本地预览数据库</p><p>搜索平台、AI 平台和营销渠道均未接入。</p><p>外部调用预算为 0。禁止自动发布与外发。</p></div>'
    elif tab == "sources":
        counts = Counter(url for row in store.records(tenant,picked,"geo") for url in row.get("citations",[]))
        body += table([{"url":url,"domain":citation_domain(url),"count":count} for url,count in counts.most_common()],
                      [("domain","引用域名"),("url","引用原始地址"),("count","观察次数")])
    elif tab == "inquiries":
        rows = store.records(tenant,picked,"inquiries")
        body += table(rows,[("id","询盘标识"),("company","公司"),("item","条目"),("destination_country","市场"),("locale","语言"),("source","来源"),("status","状态")])
    elif tab in FORMS:
        rows = store.records(tenant,picked,tab)
        if tab == "geo":
            total = len(rows)
            successes = sum(row.get("status") == "success" for row in rows)
            body += f'<p>人工样本 {total} · 成功 {successes} · 失败 {total-successes}</p>'
            body += table(aggregate_geo(rows), [("engine","搜索面"),("market","市场"),("locale","语言"),("mode","方式"),
                ("valid","有效"),("failed","失败"),("mention_rate","提及率"),("recommendation_rate","推荐率"),("citation_rate","有引用样本占比")])
        body += table([{"id":x["id"],"value":{k:v for k,v in x.items() if k!="id"}} for x in rows],[("id","标识"),("value","记录")])
        if tab in WORKFLOW:
            for row in rows:
                current = row.get("state")
                step = WORKFLOW[tab].get(current)
                if step:
                    body += f'<form class="panel stack" method="post">{hidden}<strong>{h(row["title"])}</strong><input type="hidden" name="record" value="{h(row["id"])}"><input type="hidden" name="state" value="{h(current)}"><button>{h(step[1])}</button></form>'
        sample, label = FORMS[tab]
        body += f'<form class="panel stack" method="post">{hidden}<label>记录 JSON<textarea name="data" placeholder="{h(sample)}" required></textarea></label><button>{label}</button></form>'
    site_menu = ""
    if sites:
        site_links = "".join(
            f'<a href="/admin/{h(sid)}/{h(tab)}"{" aria-current=true" if sid == picked else ""}>{h(name)}</a>'
            for sid, name in sites
        )
        site_menu = f'<details class="site-menu"><summary>{h(brand)} <span class="visually-hidden">切换站点</span></summary><nav aria-label="切换站点">{site_links}</nav></details>'
    groups = []
    for section, keys in NAV_GROUPS:
        entries = []
        for key in keys if data else ("import",) if section == "站点管理" else ():
            current = ' aria-current="page"' if key == tab or not data else ""
            href = f"{base}/{key}" if data else "/admin"
            entries.append(f'<a href="{h(href)}"{current}>{TABS[key]}</a>')
        if entries:
            groups.append(f'<div class="nav-group"><span>{section}</span>{"".join(entries)}</div>')
    nav = f'<nav class="admin-nav" aria-label="运营模块">{"".join(groups)}</nav>'
    sidebar = f'<aside class="admin-sidebar">{link("/admin","Growth OS","admin-brand")}{nav}</aside>'
    mobile = f'<details class="mobile-nav"><summary>模块菜单</summary>{nav}</details>'
    toolbar = f'<header class="admin-toolbar">{mobile}{site_menu}<div class="admin-tools"><span>本地预览</span>{link("/", "预览主页")}</div></header>'
    layout = f'<div class="admin-layout">{sidebar}<div class="admin-workspace">{toolbar}<main id="admin-main">{body}</main></div></div>'
    return shell(f"{brand} · {page_title}", layout, surface="admin")
