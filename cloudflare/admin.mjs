// Operations console for the edge portal: health checks (Cron), crawler / AI referral / contact-click
// statistics, audit and deploy history, all read from the D1 binding TRAFFIC.
// /admin requires either a Cloudflare Access JWT (ACCESS_TEAM_DOMAIN / ACCESS_AUD, verified here) or
// HTTP Basic login "admin" + the Worker secret ADMIN_PASSWORD. With neither configured it stays closed.

const ENGINES = ["Googlebot", "bingbot", "YandexBot", "Applebot"];
// What the site owner can do when an engine has not crawled yet. Applebot has no webmaster console:
// it finds sites through links, so its absence is a note rather than an alert.
const ENGINE_HELP = {
  Googlebot: ["alert", "Google 不接受匿名提交：确认 Search Console 已验证并提交 sitemap.xml，可对首页使用“请求编入索引”；新站首次抓取通常需要数天到数周"],
  bingbot: ["alert", "已通过 IndexNow 推送：确认 Bing Webmaster 已验证并提交 sitemap.xml"],
  YandexBot: ["alert", "已通过 IndexNow 推送：确认 Yandex Webmaster 已验证并提交 sitemap.xml"],
  Applebot: ["note", "Apple 没有站长平台，Applebot 通过外部链接发现网站；站外内容发布后会逐步抓取"],
}
const adminPolicy = "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'";
const esc = (value) => String(value ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

function page(status, body) {
  return new Response(body, {
    status,
    headers: {
      "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store", "X-Robots-Tag": "noindex, nofollow",
      "Content-Security-Policy": adminPolicy, "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
    },
  });
}

// ---- Cloudflare Access JWT -------------------------------------------------------------------
let accessKeys = null;
let accessKeysAt = 0;
const b64 = (part) => Uint8Array.from(atob(part.replace(/-/g, "+").replace(/_/g, "/").padEnd(Math.ceil(part.length / 4) * 4, "=")), (c) => c.charCodeAt(0));

export async function accessIdentity(request, env, now = Date.now()) {
  const team = env.ACCESS_TEAM_DOMAIN || "";
  const audience = env.ACCESS_AUD || "";
  if (!/^[a-z0-9-]+\.cloudflareaccess\.com$/.test(team) || !audience) return null;
  const token = request.headers.get("Cf-Access-Jwt-Assertion") || "";
  const [head, body, signature] = token.split(".");
  if (!head || !body || !signature) return null;
  try {
    const header = JSON.parse(new TextDecoder().decode(b64(head)));
    const claims = JSON.parse(new TextDecoder().decode(b64(body)));
    if (header.alg !== "RS256") return null;
    if (!accessKeys || now - accessKeysAt > 3600_000 || !accessKeys.some((k) => k.kid === header.kid)) {
      const response = await fetch(`https://${team}/cdn-cgi/access/certs`);
      accessKeys = (await response.json()).keys || [];
      accessKeysAt = now;
    }
    const jwk = accessKeys.find((k) => k.kid === header.kid);
    if (!jwk) return null;
    const key = await crypto.subtle.importKey("jwk", jwk, { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, false, ["verify"]);
    const valid = await crypto.subtle.verify("RSASSA-PKCS1-v1_5", key, b64(signature), new TextEncoder().encode(head + "." + body));
    const audiences = Array.isArray(claims.aud) ? claims.aud : [claims.aud];
    if (!valid || !audiences.includes(audience) || claims.iss !== `https://${team}` || !(claims.exp * 1000 > now)) return null;
    return claims.email || claims.sub || "access";
  } catch {
    return null;
  }
}

// ---- Password login (Worker secret ADMIN_PASSWORD) ---------------------------------------------
async function digest(text) {
  return new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text)));
}

export async function passwordIdentity(request, env) {
  const secret = env.ADMIN_PASSWORD || "";
  if (secret.length < 16) return null; // refuse weak or missing secrets
  const header = request.headers.get("Authorization") || "";
  if (!header.startsWith("Basic ")) return null;
  let decoded = "";
  try { decoded = atob(header.slice(6).trim()); } catch { return null; }
  const split = decoded.indexOf(":");
  if (split < 0) return null;
  // Compare fixed-length digests so the comparison time does not depend on the password.
  const [given, expected] = await Promise.all([digest(decoded), digest("admin:" + secret)]);
  let difference = 0;
  for (let i = 0; i < given.length; i++) difference |= given[i] ^ expected[i];
  return difference === 0 ? "admin" : null;
}

// ---- Health checks --------------------------------------------------------------------------
// A Worker cannot fetch its own custom domain (same-zone subrequests go to the empty origin: 522),
// so checks run each URL through the Worker's own router. External DNS/TLS reachability is covered
// by tools/seo_audit.py, which runs from outside Cloudflare on every deploy and weekly.
export async function runChecks(env, config, handle) {
  if (!env.TRAFFIC) return 0;
  const ts = new Date().toISOString();
  const targets = [
    ...(config.health || []).map((path) => [config.origin + path, 200]),
    ...(config.aliases || []).map((host) => [`https://${host}/`, 301]),
  ];
  const rows = await Promise.all(targets.map(async ([url, expected]) => {
    const start = Date.now();
    let status = 0;
    try {
      const response = await handle(new Request(url, { headers: { "User-Agent": "GrowthOS-Audit health-check" } }));
      status = response.status;
    } catch {}
    return [url, status, Date.now() - start, status === expected ? 1 : 0];
  }));
  await env.TRAFFIC.batch([
    ...rows.map((row) => env.TRAFFIC.prepare("INSERT INTO checks (ts, target, status, ms, ok) VALUES (?, ?, ?, ?, ?)").bind(ts, ...row)),
    env.TRAFFIC.prepare("DELETE FROM checks WHERE ts < datetime('now', '-90 days')"),
    env.TRAFFIC.prepare("DELETE FROM hits WHERE ts < datetime('now', '-400 days')"),
  ]);
  return rows.length;
}

// ---- Dashboard ------------------------------------------------------------------------------
const since = (days) => `datetime('now', '-${days} days')`;

async function all(env, sql) {
  try {
    return (await env.TRAFFIC.prepare(sql).all()).results || [];
  } catch {
    return [];
  }
}

function table(rows, columns, empty = "暂无数据") {
  if (!rows.length) return `<p class="muted">${esc(empty)}</p>`;
  const head = columns.map(([, label]) => `<th>${esc(label)}</th>`).join("");
  const body = rows.map((row) => "<tr>" + columns.map(([key]) => {
    const value = typeof key === "function" ? key(row) : esc(row[key]);
    return `<td>${value}</td>`;
  }).join("") + "</tr>").join("");
  return `<div class="scroll"><table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
}

const bar = (value, max) => `<span class="bar"><i style="width:${max ? Math.round((value / max) * 100) : 0}%"></i></span>${esc(value)}`;
const day = (ts) => esc(String(ts || "").replace("T", " ").slice(0, 16));

export async function dashboard(env, config, email, notice = "") {
  if (!env.TRAFFIC) return page(503, "<p>D1 binding TRAFFIC is not configured.</p>");
  const classified = "(SELECT CASE WHEN kind='referral' AND label IN ('Google','Bing','Yandex') THEN 'search' ELSE kind END AS kind,label,ts,path FROM hits)";
  const [engines, daily, referrals, clickChannels, clickPages, clickLocales, checks, lastCheck, audits, deploys, totals, tracking, failures] = await Promise.all([
    all(env, `SELECT label, MAX(ts) AS last, SUM(ts >= ${since(7)}) AS d7, SUM(ts >= ${since(30)}) AS d30, SUM(status >= 400) AS errors FROM hits WHERE kind = 'bot' GROUP BY label ORDER BY d30 DESC`),
    all(env, `SELECT substr(ts, 1, 10) AS day, label, COUNT(*) AS n FROM hits WHERE kind = 'bot' AND ts >= ${since(14)} GROUP BY day, label`),
    all(env, `SELECT kind, label, COUNT(*) AS n, COUNT(DISTINCT path) AS pages, MAX(ts) AS last FROM ${classified} WHERE kind IN ('referral', 'search', 'campaign') AND ts >= ${since(30)} GROUP BY kind, label ORDER BY n DESC`),
    all(env, `SELECT label, COUNT(*) AS n FROM hits WHERE kind = 'click' AND ts >= ${since(30)} GROUP BY label ORDER BY n DESC`),
    all(env, `SELECT path, label, COUNT(*) AS n FROM hits WHERE kind = 'click' AND ts >= ${since(30)} GROUP BY path, label ORDER BY n DESC LIMIT 15`),
    all(env, `SELECT substr(path, 2, instr(substr(path, 2), '/') - 1) AS locale, COUNT(*) AS n FROM hits WHERE kind = 'click' AND ts >= ${since(30)} GROUP BY locale ORDER BY n DESC`),
    all(env, `SELECT target, status, ms, ok, ts FROM checks WHERE ts = (SELECT MAX(ts) FROM checks) ORDER BY ok, target`),
    all(env, `SELECT MAX(ts) AS ts, SUM(ok = 0 AND ts >= ${since(7)}) AS failures FROM checks`),
    all(env, `SELECT ts, errors, warnings, notes, pages FROM audits ORDER BY ts DESC LIMIT 12`),
    all(env, `SELECT ts, version, source, changed, removed, indexnow, audit_errors FROM deploys ORDER BY ts DESC LIMIT 10`),
    all(env, `SELECT kind, COUNT(*) AS n FROM ${classified} WHERE ts >= ${since(7)} GROUP BY kind`),
    all(env, `SELECT MIN(ts) AS start FROM hits`),
    all(env, `SELECT ts,label,path,status FROM hits WHERE kind='bot' AND status>=400 ORDER BY ts DESC LIMIT 100`),
  ]);

  // Alerts: failing checks, engines not seen for 7 days, audit errors, stalled Cron.
  const alerts = [];
  const notes = [];
  const start = tracking[0] && tracking[0].start;
  const trackedDays = start ? (Date.now() - Date.parse(start)) / 86400_000 : 0;
  for (const row of checks.filter((r) => !r.ok)) alerts.push(`巡检失败：${row.target} 返回 ${row.status || "无响应"}`);
  const seen = Object.fromEntries(engines.map((r) => [r.label, r]));
  for (const engine of ENGINES) {
    if (!seen[engine]) {
      const [level, help] = ENGINE_HELP[engine];
      // A new site needs time: during the first 7 days of tracking a missing engine is only a note.
      const target = level === "note" || trackedDays < 7 ? notes : alerts;
      target.push(`${engine} 自 ${day(start) || "开始统计"} 起尚未抓取。${help}`);
    }
    else if (!seen[engine].d7) alerts.push(`${engine} 已 7 天未抓取（最近 ${day(seen[engine].last)}）`);
  }
  if (audits[0] && audits[0].errors > 0) alerts.push(`最近一次 SEO 审计有 ${audits[0].errors} 个错误`);
  const lastRun = lastCheck[0] && lastCheck[0].ts;
  if (!lastRun || Date.now() - Date.parse(lastRun) > 36 * 3600_000) alerts.push("超过 36 小时没有健康巡检记录（Cron 未运行？）");

  const count = Object.fromEntries(totals.map((r) => [r.kind, r.n]));
  const cards = [["爬虫抓取（7 天）", count.bot || 0], ["AI 引荐（7 天）", count.referral || 0],
    ["搜索引荐（7 天）", count.search || 0], ["站外渠道（7 天）", count.campaign || 0], ["联系点击（7 天）", count.click || 0],
    ["巡检失败（7 天）", (lastCheck[0] && lastCheck[0].failures) || 0], ["最近审计错误", audits[0] ? audits[0].errors : "—"]];

  const days = [...new Set(daily.map((r) => r.day))].sort().reverse();
  const labels = [...new Set([...ENGINES, ...daily.map((r) => r.label)])];
  const grid = Object.fromEntries(daily.map((r) => [r.day + "|" + r.label, r.n]));
  const dailyTable = days.length ? `<div class="scroll"><table><thead><tr><th>日期</th>${labels.map((l) => `<th>${esc(l)}</th>`).join("")}</tr></thead><tbody>`
    + days.map((d) => `<tr><td>${esc(d)}</td>${labels.map((l) => `<td>${esc(grid[d + "|" + l] || "")}</td>`).join("")}</tr>`).join("")
    + "</tbody></table></div>" : `<p class="muted">暂无数据</p>`;
  const maxClick = Math.max(0, ...clickPages.map((r) => r.n));

  const html = `<!doctype html><html lang="zh"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow"><title>运营后台 · ${esc(new URL(config.origin).host)}</title><style>
:root{--ink:#18231f;--muted:#66736d;--line:#dde3df;--key:#153d30;--bad:#a8321f;--ok:#2d7a4b;--paper:#f6f5f0}
*{box-sizing:border-box}body{margin:0;font:14px/1.5 system-ui,-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;color:var(--ink);background:var(--paper)}
header{display:flex;flex-wrap:wrap;gap:8px 16px;align-items:center;justify-content:space-between;padding:12px 16px;background:var(--key);color:#fff}
header a{color:#fff}main{max-width:1180px;margin:0 auto;padding:16px}h1{font-size:18px;margin:0}h2{font-size:16px;margin:24px 0 8px;color:var(--key)}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}.card{background:#fff;border:1px solid var(--line);padding:12px}
.card b{display:block;font-size:24px;color:var(--key)}.card span{color:var(--muted);font-size:12px}
.alerts{list-style:none;padding:0;margin:0;display:grid;gap:6px}.alerts li{background:#fff;border:1px solid var(--line);border-left:4px solid var(--bad);padding:8px 12px}
.notes li{border-left-color:#d9b96e}.ok-box{background:#fff;border:1px solid var(--line);border-left:4px solid var(--ok);padding:8px 12px}
.scroll{overflow-x:auto;background:#fff;border:1px solid var(--line)}table{border-collapse:collapse;width:100%;font-size:13px}
th,td{padding:6px 10px;border-bottom:1px solid var(--line);text-align:left;white-space:nowrap}th{background:#fafaf7;color:var(--muted);font-weight:600}
.grid2{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:16px}.muted{color:var(--muted)}
.bad{color:var(--bad);font-weight:600}.good{color:var(--ok)}.bar{display:inline-block;width:80px;height:8px;background:#eef1ef;margin-right:6px;vertical-align:middle}
.bar i{display:block;height:100%;background:var(--key)}form{display:inline}button{font:inherit;padding:6px 12px;border:1px solid #fff;background:transparent;color:#fff;cursor:pointer}
.notice{background:#fff;border:1px solid var(--line);padding:8px 12px;margin-bottom:12px}
</style></head><body><header><h1>运营后台 · ${esc(new URL(config.origin).host)}</h1>
<div>${esc(email)} · <a href="${esc(config.origin)}/${esc(config.default)}/home">打开网站</a>
<form method="post" action="/admin/check"><button>立即巡检</button></form></div></header><main>
${notice ? `<p class="notice">${esc(notice)}</p>` : ""}
<div class="cards">${cards.map(([label, value]) => `<div class="card"><b>${esc(value)}</b><span>${esc(label)}</span></div>`).join("")}</div>
<h2>告警</h2>${alerts.length ? `<ul class="alerts">${alerts.map((a) => `<li>${esc(a)}</li>`).join("")}</ul>` : `<p class="ok-box">一切正常</p>`}
${notes.length ? `<h2>待办提示</h2><ul class="alerts notes">${notes.map((a) => `<li>${esc(a)}</li>`).join("")}</ul>` : ""}
<h2>搜索引擎与 AI 爬虫</h2>${table(engines, [["label", "爬虫"], [(r) => day(r.last), "最近抓取"], ["d7", "7 天"], ["d30", "30 天"], [(r) => r.errors ? `<span class="bad">${esc(r.errors)}</span>` : "0", "错误响应"]], "尚无爬虫记录")}
<h2>近 14 天每日抓取</h2>${dailyTable}
<h2>最近爬虫错误（最多 100 条）</h2>${table(failures, [[(r) => day(r.ts), "UTC"], ["label", "爬虫"], ["path", "路径"], ["status", "状态"]])}
<div class="grid2"><section><h2>AI 引荐、搜索引荐与站外渠道（30 天）</h2>${table(referrals, [[(r) => ({referral:"AI 引荐",search:"搜索引荐",campaign:"站外渠道"})[r.kind], "类型"], ["label", "来源"], ["n", "访问"], ["pages", "落地页数"], [(r) => day(r.last), "最近"]])}</section>
<section><h2>联系点击（30 天）</h2>${table(clickChannels, [["label", "渠道"], ["n", "点击"]])}${table(clickLocales, [["locale", "语言"], ["n", "点击"]], "")}</section></div>
<h2>点击最多的页面（30 天）</h2>${table(clickPages, [["path", "页面"], ["label", "渠道"], [(r) => bar(r.n, maxClick), "点击"]])}
<h2>健康巡检（最近一次 ${day(lastRun) || "—"}）</h2>${table(checks, [["target", "地址"], [(r) => r.ok ? `<span class="good">${esc(r.status)}</span>` : `<span class="bad">${esc(r.status || "无响应")}</span>`, "状态"], ["ms", "耗时 ms"]], "尚未巡检")}
<div class="grid2"><section><h2>SEO 审计</h2>${table(audits, [[(r) => day(r.ts), "时间"], ["pages", "页数"], [(r) => r.errors ? `<span class="bad">${esc(r.errors)}</span>` : "0", "错误"], ["warnings", "警告"], ["notes", "提示"]])}</section>
<section><h2>发布记录</h2>${table(deploys, [[(r) => day(r.ts), "时间"], ["source", "源码"], ["changed", "变更页"], ["removed", "删除页"], ["indexnow", "IndexNow"], ["audit_errors", "审计错误"]])}</section></div>
<p class="muted">数据只含爬虫/来源标签、页面路径、状态码和国家，不含 IP 或个人信息。联系点击依赖浏览器 ping（Firefox 默认不发送）。</p>
</main></body></html>`;
  return page(200, html);
}

export async function admin(request, env, config, handle) {
  const url = new URL(request.url);
  const email = (await accessIdentity(request, env)) ?? (await passwordIdentity(request, env));
  if (email === null) {
    if ((env.ADMIN_PASSWORD || "").length >= 16) {
      const response = page(401, "<!doctype html><meta charset=utf-8><title>401</title><p>需要登录运营后台。</p>");
      response.headers.set("WWW-Authenticate", 'Basic realm="Operations console", charset="UTF-8"');
      return response;
    }
    return page(403, "<!doctype html><meta charset=utf-8><title>403</title><p>运营后台尚未配置登录方式。</p>");
  }
  if (url.pathname === "/admin/check") {
    if (request.method !== "POST" || request.headers.get("Origin") !== config.origin) {
      return new Response("Method not allowed", { status: 405 });
    }
    const count = await runChecks(env, config, handle);
    return dashboard(env, config, email, `已完成 ${count} 项巡检`);
  }
  if (url.pathname !== "/admin" && url.pathname !== "/admin/") return new Response("Not found", { status: 404 });
  if (request.method !== "GET" && request.method !== "HEAD") return new Response("Method not allowed", { status: 405 });
  return dashboard(env, config, email);
}
