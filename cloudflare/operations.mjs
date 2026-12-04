import { passwordIdentity } from "./admin.mjs";
import { DurableObject } from "cloudflare:workers";
import { createRemoteJWKSet, jwtVerify } from "jose";

const origin = "http://127.0.0.1:8080";
const bootPath = "/_growth/boot";
const statePath = "/_growth/db";
const secretHeader = "X-Growth-Container-Key";
const maximumSnapshot = 32 * 1024 * 1024;
const chunkSize = 512 * 1024;
const uploadChunk = 480 * 1024;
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
    }
    const target = new URL(origin);
    target.pathname = typeof path === "string" ? path : path.pathname;
    if (typeof path !== "string") target.search = path.search;
    const timeout = path === bootPath ? 1500 : path === "/_growth/apply" ? 110000
      : init.method === "POST" ? 25000 : 10000;
    const request = new Request(target, {
      ...init, body: init.body == null ? undefined : new Uint8Array(init.body),
      headers, redirect: "manual", signal: AbortSignal.timeout(timeout),
    });
    return this.ctx.container.getTcpPort(8080).fetch(request);
  }

  async applicationRequest(path, init = {}) {
    if (!this.stagedBody || (init.body?.byteLength ?? 0) <= uploadChunk) {
      return this.containerFetch(path, init);
    }
    const upload = crypto.randomUUID().replaceAll("-", "");
    for (let offset = 0; offset < init.body.byteLength; offset += uploadChunk) {
      this.failureStage = "upload";
      const response = await this.retryTransport(`/_growth/upload/${upload}/${offset}`, {
        method: "POST", body: init.body.slice(offset, offset + uploadChunk),
      });
      if (!response.ok) {
        await response.body?.cancel();
        throw new Error(`Container upload failed at offset ${offset} (HTTP ${response.status})`);
      }
    }
    const headers = new Headers(init.headers);
    headers.set("X-Growth-Upload", upload);
    this.failureStage = "process-upload";
    if (this.stagedBody >= 3) {
      headers.set("X-Growth-Target", typeof path === "string" ? path : path.pathname);
      return this.containerFetch("/_growth/apply", { headers });
    }
    return this.containerFetch(path, { ...init, headers, body: new Uint8Array([0]).buffer });
  }

  async retryTransport(path, init) {
    for (let attempt = 0; ; attempt++) {
      try {
        const response = await this.containerFetch(path, init);
        if (![502, 503, 504].includes(response.status) || attempt >= 2) return response;
        await response.body?.cancel();
      } catch (error) {
        if (attempt >= 2) throw error;
      }
      await scheduler.wait(250 * (attempt + 1));
    }
  }

  async ready() {
    const container = this.ctx.container;
    if (!container.running) {
      container.start({ image: container.images.backend, instance: "lite",
        enableInternet: false, env: { GROWTH_CLOUD_ORIGIN_KEY: this.env.ORIGIN_KEY } });
      void container.monitor().catch(() => {});
      await container.setInactivityTimeout(120000);
      this.loadedBoot = null;
    }
    for (let attempt = 0; attempt < 65; attempt++) {
      try {
        const boot = await this.containerFetch(bootPath);
        if (boot.ok) {
          this.stagedBody = Number(boot.headers.get("X-Growth-Staged-Body")) || 0;
          return boot.text();
        }
        await boot.body?.cancel();
      } catch {
        // The TCP listener can start after the container is marked running.
      }
      await new Promise((resolve) => setTimeout(resolve, 500));
    }
    throw new Error("Container unavailable");
  }

  async checkpointProcess(mode, stdin) {
    const process = await this.ctx.container.exec(
      ["/usr/local/bin/python", "-m", "growth.cloud_checkpoint", mode],
      { cwd: "/app", ...(stdin ? { stdin } : {}), stdout: "pipe", stderr: "pipe" },
    );
    const result = await process.output();
    if (result.exitCode !== 0) throw new Error(`Checkpoint process failed: ${mode}`);
    return result.stdout;
  }

  async loadCheckpoint() {
    if (!this.sql.exec("SELECT 1 FROM checkpoint LIMIT 1").toArray().length) {
      await this.saveCheckpoint();
      return;
    }
    const chunks = Array.from(this.sql.exec("SELECT bytes FROM checkpoint ORDER BY seq"), (row) => row.bytes);
    if (this.env.OPS_CHECKPOINT_EXEC === "1") {
      await this.checkpointProcess("restore", new Blob(chunks).stream());
      await this.saveCheckpoint();
      return;
    }
    const response = await this.applicationRequest(statePath, {
      method: "POST", body: await new Blob(chunks).arrayBuffer(),
    });
    if (!response.ok) throw new Error("Database restore failed");
    if (response.headers.get("X-Growth-Seed-Imported") === "1") await this.saveCheckpoint();
  }

  async saveCheckpoint() {
    let bytes;
    if (this.env.OPS_CHECKPOINT_EXEC === "1") {
      bytes = await this.checkpointProcess("save");
    } else {
      const response = await this.containerFetch(statePath);
      if (!response.ok || Number(response.headers.get("Content-Length")) > maximumSnapshot) {
        throw new Error("Database checkpoint unavailable");
      }
      bytes = await response.arrayBuffer();
    }
    if (!bytes.byteLength || bytes.byteLength > maximumSnapshot) throw new Error("Invalid checkpoint size");
    this.ctx.storage.transactionSync(() => {
      this.sql.exec("DELETE FROM checkpoint");
      for (let offset = 0; offset < bytes.byteLength; offset += chunkSize) {
        this.sql.exec("INSERT INTO checkpoint VALUES (?, ?)", offset / chunkSize, bytes.slice(offset, offset + chunkSize));
      }
    });
  }

  async serve(request) {
    let stage = "startup";
    this.failureStage = null;
    try {
      let boot = await this.ready();
      if (Number(this.env.OPS_REQUIRE_STAGED) > this.stagedBody) {
        if (!this.sql.exec("SELECT 1 FROM checkpoint LIMIT 1").toArray().length) {
          await this.saveCheckpoint();
        }
        await this.ctx.container.destroy();
        this.loadedBoot = null;
        boot = await this.ready();
        if (Number(this.env.OPS_REQUIRE_STAGED) > this.stagedBody) throw new Error("Updated container image unavailable");
      }
      if (boot !== this.loadedBoot) {
        stage = "restore";
        await this.loadCheckpoint();
        this.loadedBoot = boot;
      }
      const url = new URL(request.url);
      const headers = new Headers();
      for (const name of ["Content-Type", "X-Package-Digest"]) {
        const value = request.headers.get(name);
        if (value) headers.set(name, value);
      }
      stage = "application";
      const response = request.method === "GET"
        ? await this.retryTransport(url, { headers })
        : await this.applicationRequest(url, { method: "POST", headers, body: await request.arrayBuffer() });
      const mutating = request.method === "POST" && url.pathname !== "/api/import/inspect";
      const body = mutating ? await response.arrayBuffer() : response.body;
      if (mutating) {
        if (response.ok || response.status === 303) {
          stage = "checkpoint";
          this.failureStage = null;
          await this.saveCheckpoint();
        }
        else if (response.status >= 500) this.loadedBoot = null;
      }
      const outward = new Headers(response.headers);
      for (const [name, value] of Object.entries(privateHeaders)) outward.set(name, value);
      outward.set("X-Growth-Transport", this.stagedBody ? "staged" : "direct");
      return new Response(response.status === 204 ? null : body, { status: response.status, headers: outward });
    } catch (error) {
      console.error("Operations request failed", stage, error);
      this.loadedBoot = null;
      return new Response("Operations service unavailable. Retry later.", { status: 503, headers: { ...privateHeaders, "X-Growth-Stage": this.failureStage ?? stage } });
    }
  }
}
