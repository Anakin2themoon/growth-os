import config from "./routing.json";
import { admin, runChecks } from "./admin.mjs";

const contentPolicy = "default-src 'self'; style-src 'self' 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'";
const publicHost = new URL(config.origin).host;
const escape = (value) => String(value).replace(/[&<>]/g, (character) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;",
})[character]);

function redirect(path, status) {
  return new Response(null, { status, headers: { Location: path } });
}

function asset(env, url, name, method) {
  return env.ASSETS.fetch(new Request(new URL(name, url), { method }));
}

// AI crawler and AI-referral tracking (optional D1 binding TRAFFIC). Only the matched
// label, path, status and country are stored: no IP address, no full user agent.
function classify(request, url) {
  const agent = (request.headers.get("User-Agent") || "").toLowerCase();
  if (agent.includes("growthos-audit")) return null; // our own seo_audit runs borrow crawler agents
  const bot = (config.ai_bots || []).find((name) => agent.includes(name.toLowerCase()));
  if (bot) return ["bot", bot];
  const source = url.searchParams.get("utm_source") || "";
  let host = "";
  try { host = new URL(request.headers.get("Referer") || "").hostname.replace(/^www\./, ""); } catch {}
  for (const [kind, sources] of [["referral", config.ai_referrers], ["search", config.search_referrers]]) {
    const match = Object.keys(sources || {}).find(name => host === name || host.endsWith("." + name) || source.toLowerCase() === name);
    if (match) return [kind, sources[match]];
  }
  // Off-site channel links carry utm_source (e.g. dzen, vk, linkedin): count them as campaigns.
  const campaign = source.toLowerCase().replace(/[^a-z0-9._-]/g, "").slice(0, 40);
  return campaign ? ["campaign", campaign] : null;
}

// Contact-link pings (<a ping="/go/<channel>?from=<page>">): count the click, store no visitor data.
async function contactPing(request, env, url) {
  const channel = url.pathname.slice(4);
  const from = url.searchParams.get("from") || "";
  if (request.method === "POST" && env.TRAFFIC && (config.channels || []).includes(channel)
      && Object.hasOwn(config.routes, from) && new URL(request.url).host === publicHost) {
    await env.TRAFFIC.prepare(
      "INSERT INTO hits (ts, kind, label, path, status, country) VALUES (?, 'click', ?, ?, 204, ?)",
    ).bind(new Date().toISOString(), channel, from, (request.cf && request.cf.country) || "").run().catch(() => {});
  }
  return new Response(null, { status: 204, headers: { "Cache-Control": "no-store", "X-Robots-Tag": "noindex" } });
}

export default {
  async scheduled(event, env, ctx) {
    ctx.waitUntil(runChecks(env, config, (request) => route(request, env)));
  },

  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    if (url.host === publicHost && (url.pathname === "/admin" || url.pathname.startsWith("/admin/"))) {
      return admin(request, env, config, (inner) => route(inner, env));
    }
    if (url.host === publicHost && url.pathname.startsWith("/go/")) return contactPing(request, env, url);
    const response = await route(request, env);
    if (env.TRAFFIC && ctx) {
      const kind = classify(request, url);
      if (kind) {
        ctx.waitUntil(env.TRAFFIC.prepare(
          "INSERT INTO hits (ts, kind, label, path, status, country) VALUES (?, ?, ?, ?, ?, ?)",
        ).bind(new Date().toISOString(), kind[0], kind[1], url.pathname.slice(0, 200), response.status,
          (request.cf && request.cf.country) || "").run().catch(() => {}));
      }
    }
    return response;
  },
};

async function route(request, env) {
    const url = new URL(request.url);
    if ((config.aliases || []).includes(url.host)) {
      url.protocol = "https:";
      url.host = publicHost;
      return redirect(url.href, 301);
    }
    if (url.protocol === "http:" && url.host === publicHost) {
      url.protocol = "https:";
      return redirect(url.href, 308);
    }
    // Serve the canonical homepage in the first response on slow connections.
    const path = url.pathname === "/" ? "/" + config.default + "/home" : url.pathname;
    const { method } = request;
    if (method !== "GET" && method !== "HEAD") {
      return new Response("Method not allowed", { status: 405, headers: { Allow: "GET, HEAD" } });
    }
    if (path === "/healthz") {
      return new Response(method === "HEAD" ? null : '{"status":"ok"}', {
        headers: { "Content-Type": "application/json", "Cache-Control": "no-store", "X-Robots-Tag": "noindex" },
      });
    }
    if (config.verification_files.includes(path)) {
      const proof = await asset(env, url, path, method);
      const headers = new Headers(proof.headers);
      // Keep Cloudflare's automatic analytics injection out of ownership proof files.
      headers.set("Cache-Control", "public, no-transform");
      headers.set("X-Robots-Tag", "noindex");
      return new Response(proof.body, { status: proof.status, headers });
    }
    if (path === "/robots.txt" || path === "/sitemap.xml" || path === "/llms.txt"
        || (config.indexnow && path === "/" + config.indexnow + ".txt")) {
      return asset(env, url, path, method);
    }
    const [, locale] = path.split("/");
    if (Object.hasOwn(config.contact, locale)) {
      const root = "/" + locale;
      if (path === root || path === root + "/") return redirect(root + "/home", 302);
      if (path === root + "/rfq") {
        const params = new URLSearchParams();
        for (const key of ["item", "destination_country"]) {
          const value = url.searchParams.get(key);
          if (value) params.set(key, value.slice(0, 150));
        }
        return redirect(root + "/contact" + (params.size ? "?" + params : ""), 308);
      }
    }
    if (!Object.hasOwn(config.routes, path)) {
      return new Response(method === "HEAD" ? null : "Not found", { status: 404 });
    }
    const result = await asset(env, url, path + ".html", method);
    const headers = new Headers(result.headers);
    headers.set("Content-Security-Policy", contentPolicy);
    headers.set("X-Content-Type-Options", "nosniff");
    headers.set("Referrer-Policy", "same-origin");
    if (!config.routes[path]) headers.set("X-Robots-Tag", "noindex, nofollow");
    const context = config.contact[locale];
    if (method === "GET" && path === "/" + locale + "/contact" && url.search) {
      const item = url.searchParams.get("item");
      const destination = url.searchParams.get("destination_country");
      const selected = [
        [context.itemLabel, Object.hasOwn(context.items, item) && context.items[item]],
        [context.destinationLabel, Object.hasOwn(context.destinations, destination) && context.destinations[destination]],
      ].filter(([, value]) => value);
      if (selected.length) {
        headers.delete("Content-Length");
        headers.delete("ETag");
        headers.set("Cache-Control", "private, no-store");
        return new HTMLRewriter().on(".purchase-checklist ul", {
          element(element) {
            for (const [label, value] of selected) {
              element.before("<p><strong>" + escape(label) + "</strong> " + escape(value) + "</p>", { html: true });
            }
          },
        }).transform(new Response(result.body, { status: result.status, headers }));
      }
    }
    return new Response(result.body, { status: result.status, headers });
}
