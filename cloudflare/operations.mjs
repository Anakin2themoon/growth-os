import { passwordIdentity } from "./admin.mjs";
import { DurableObject } from "cloudflare:workers";
import { createRemoteJWKSet, jwtVerify } from "jose";

const origin = "http://127.0.0.1:8080";
const bootPath = "/_growth/boot";
const statePath = "/_growth/db";
const secretHeader = "X-Growth-Container-Key";
const maximumSnapshot = 32 * 1024 * 1024;
const chunkSize = 512 * 1024;
const privateHeaders = {
  "Cache-Control": "no-store",
  "X-Robots-Tag": "noindex, nofollow",
};
const keySets = new Map();

async function authenticated(request, env) {
  const token = request.headers.get("Cf-Access-Jwt-Assertion");
  if (!token || !env.ACCESS_AUD || !env.OPS_EMAILS || !env.ORIGIN_KEY
      || !/^https:\/\/[a-z0-9-]+\.cloudflareaccess\.com$/.test(env.ACCESS_TEAM || "")) return false;
  try {
    if (!keySets.has(env.ACCESS_TEAM)) {
      keySets.set(env.ACCESS_TEAM, createRemoteJWKSet(new URL("/cdn-cgi/access/certs", env.ACCESS_TEAM)));
    }
    const { payload } = await jwtVerify(token, keySets.get(env.ACCESS_TEAM), {
      issuer: env.ACCESS_TEAM, audience: env.ACCESS_AUD, algorithms: ["RS256"],
      requiredClaims: ["exp", "email"],
    });
    const emails = env.OPS_EMAILS.split(",").map((email) => email.trim().toLowerCase()).filter(Boolean);
    return typeof payload.email === "string" && emails.includes(payload.email.toLowerCase());
  } catch {
    return false;
  }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.origin !== env.OPS_ORIGIN || !env.ORIGIN_KEY) {
      return new Response("Forbidden", { status: 403, headers: privateHeaders });
    }
    if (env.OPS_AUTH === "password") {
      if (!(await passwordIdentity(request, env))) {
        return new Response("Authentication required", { status: 401,
          headers: { ...privateHeaders, "WWW-Authenticate": 'Basic realm="Growth OS Operations", charset="UTF-8"' } });
      }
    } else if (!(await authenticated(request, env))) {
      return new Response("Forbidden", { status: 403, headers: privateHeaders });
    }
    if (!["", "admin", "preview", "media", "api", "style.css", "import.js"].includes(url.pathname.split("/")[1])) {
      return new Response("Not found", { status: 404, headers: privateHeaders });
    }
    if (url.pathname === "/" && request.method === "GET") {
      return new Response(null, { status: 302, headers: { ...privateHeaders, Location: "/admin" } });
    }
    if (request.method === "POST" && request.headers.get("Origin") !== url.origin) {
      return new Response("Invalid origin", { status: 403, headers: privateHeaders });
    }
    if (request.method === "POST" && !(Number(request.headers.get("Content-Length")) > 0
        && Number(request.headers.get("Content-Length")) <= 24 * 1024 * 1024)) {
      return new Response("Invalid body length", { status: 413, headers: privateHeaders });
    }
    if (request.method !== "GET" && request.method !== "POST") {
      return new Response("Method not allowed", { status: 405, headers: privateHeaders });
    }
    const backend = env.OPERATIONS.getByName(env.OPS_STORAGE_NAME || "operations");
    if (request.method === "GET") return backend.fetch(request);
    return backend.fetch(new Request(request.url, {
      method: "POST", headers: request.headers, body: await request.arrayBuffer(),
    }));
  },
};

export class Operations extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    this.sql = ctx.storage.sql;
    this.sql.exec("CREATE TABLE IF NOT EXISTS checkpoint (seq INTEGER PRIMARY KEY, bytes BLOB NOT NULL)");
    this.tail = Promise.resolve();
    this.loadedBoot = null;
  }

  fetch(request) {
    const turn = this.tail.then(() => this.serve(request));
    this.tail = turn.then(() => {}, () => {});
    return turn;
  }

  containerFetch(path, init = {}) {
    const headers = new Headers(init.headers);
    headers.set(secretHeader, this.env.ORIGIN_KEY);
    if (init.method === "POST") {
      headers.set("Origin", origin);
      headers.set("Content-Length", String(init.body.byteLength));
    }
    const target = new URL(origin);
    target.pathname = typeof path === "string" ? path : path.pathname;
    if (typeof path !== "string") target.search = path.search;
    const request = new Request(target, {
      ...init, headers, redirect: "manual", signal: AbortSignal.timeout(path === bootPath ? 1500 : 60000),
    });
    return this.ctx.container.getTcpPort(8080).fetch(request);
  }

  async ready() {
    const container = this.ctx.container;
    if (!container.running) {
      container.start({ image: container.images.backend, instance: "lite",
        enableInternet: false, env: { GROWTH_CLOUD_ORIGIN_KEY: this.env.ORIGIN_KEY } });
      this.ctx.waitUntil(container.monitor().catch(() => {}));
      await container.setInactivityTimeout(120000);
      this.loadedBoot = null;
    }
    for (let attempt = 0; attempt < 65; attempt++) {
      try {
        const boot = await this.containerFetch(bootPath);
        if (boot.ok) return boot.text();
        await boot.body?.cancel();
      } catch {
        // The TCP listener can start after the container is marked running.
      }
      await new Promise((resolve) => setTimeout(resolve, 500));
    }
    throw new Error("Container unavailable");
  }

  async loadCheckpoint() {
    if (!this.sql.exec("SELECT 1 FROM checkpoint LIMIT 1").toArray().length) {
      await this.saveCheckpoint();
      return;
    }
    const chunks = Array.from(this.sql.exec("SELECT bytes FROM checkpoint ORDER BY seq"), (row) => row.bytes);
    const response = await this.containerFetch(statePath, {
      method: "POST", body: await new Blob(chunks).arrayBuffer(),
    });
    if (!response.ok) throw new Error("Database restore failed");
    if (response.headers.get("X-Growth-Seed-Imported") === "1") await this.saveCheckpoint();
  }

  async saveCheckpoint() {
    const response = await this.containerFetch(statePath);
    if (!response.ok || Number(response.headers.get("Content-Length")) > maximumSnapshot) {
      throw new Error("Database checkpoint unavailable");
    }
    const bytes = await response.arrayBuffer();
    if (!bytes.byteLength || bytes.byteLength > maximumSnapshot) throw new Error("Invalid checkpoint size");
    this.ctx.storage.transactionSync(() => {
      this.sql.exec("DELETE FROM checkpoint");
      for (let offset = 0; offset < bytes.byteLength; offset += chunkSize) {
        this.sql.exec("INSERT INTO checkpoint VALUES (?, ?)", offset / chunkSize, bytes.slice(offset, offset + chunkSize));
      }
    });
  }

  async serve(request) {
    try {
      const boot = await this.ready();
      if (boot !== this.loadedBoot) {
        await this.loadCheckpoint();
        this.loadedBoot = boot;
      }
      const url = new URL(request.url);
      const headers = new Headers();
      for (const name of ["Content-Type", "X-Package-Digest"]) {
        const value = request.headers.get(name);
        if (value) headers.set(name, value);
      }
      const response = await this.containerFetch(url, {
        method: request.method, headers,
        body: request.method === "POST" ? await request.arrayBuffer() : undefined,
      });
      const mutating = request.method === "POST" && url.pathname !== "/api/import/inspect";
      const body = mutating ? await response.arrayBuffer() : response.body;
      if (mutating) {
        if (response.ok || response.status === 303) await this.saveCheckpoint();
        else this.loadedBoot = null;
      }
      const outward = new Headers(response.headers);
      for (const [name, value] of Object.entries(privateHeaders)) outward.set(name, value);
      return new Response(response.status === 204 ? null : body, { status: response.status, headers: outward });
    } catch (error) {
      console.error("Operations request failed", error);
      this.loadedBoot = null;
      return new Response("Operations service unavailable. Retry later.", { status: 503, headers: privateHeaders });
    }
  }
}
