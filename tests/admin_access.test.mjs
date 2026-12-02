// node --test tests/admin_access.test.mjs
// /admin login: Cloudflare Access JWT verification and the ADMIN_PASSWORD Basic login.
// Access JWT: valid token accepted; wrong audience, issuer,
// expiry, signature or missing configuration rejected.
import { test } from "node:test";
import assert from "node:assert/strict";
import { accessIdentity, passwordIdentity } from "../cloudflare/admin.mjs";

const team = "example-team.cloudflareaccess.com";
const aud = "a".repeat(64);
const { privateKey, publicKey } = await crypto.subtle.generateKey(
  { name: "RSASSA-PKCS1-v1_5", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: "SHA-256" },
  true, ["sign", "verify"]);
const jwk = { ...(await crypto.subtle.exportKey("jwk", publicKey)), kid: "k1", alg: "RS256", use: "sig" };
const enc = (value) => Buffer.from(typeof value === "string" ? value : JSON.stringify(value)).toString("base64url");

async function token(claims, kid = "k1", key = privateKey) {
  const body = enc({ alg: "RS256", kid }) + "." + enc(claims);
  const signature = await crypto.subtle.sign("RSASSA-PKCS1-v1_5", key, new TextEncoder().encode(body));
  return body + "." + Buffer.from(signature).toString("base64url");
}

globalThis.fetch = async (url) => {
  assert.equal(url, `https://${team}/cdn-cgi/access/certs`);
  return new Response(JSON.stringify({ keys: [jwk] }));
};
const env = { ACCESS_TEAM_DOMAIN: team, ACCESS_AUD: aud };
const request = (jwt) => new Request("https://example.com/admin", { headers: jwt ? { "Cf-Access-Jwt-Assertion": jwt } : {} });
const good = { aud: [aud], iss: `https://${team}`, exp: Math.floor(Date.now() / 1000) + 600, email: "owner@example.com" };

test("accepts a valid Access token", async () => {
  assert.equal(await accessIdentity(request(await token(good)), env), "owner@example.com");
});

test("rejects bad tokens and missing configuration", async () => {
  assert.equal(await accessIdentity(request(""), env), null);
  assert.equal(await accessIdentity(request(await token({ ...good, aud: ["other"] })), env), null);
  assert.equal(await accessIdentity(request(await token({ ...good, iss: "https://evil.cloudflareaccess.com" })), env), null);
  assert.equal(await accessIdentity(request(await token({ ...good, exp: 1 })), env), null);
  const other = await crypto.subtle.generateKey(
    { name: "RSASSA-PKCS1-v1_5", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: "SHA-256" },
    true, ["sign", "verify"]);
  assert.equal(await accessIdentity(request(await token(good, "k1", other.privateKey)), env), null);
  assert.equal(await accessIdentity(request(await token(good)), {}), null);
  assert.equal(await accessIdentity(request(await token(good)), { ...env, ACCESS_TEAM_DOMAIN: "evil.example.com" }), null);
  assert.equal(await accessIdentity(request("a.b.c"), env), null);
});

const basic = (user, pass) => new Request("https://example.com/admin",
  { headers: { Authorization: "Basic " + Buffer.from(user + ":" + pass).toString("base64") } });

test("password login accepts only admin + the configured secret", async () => {
  const secretEnv = { ADMIN_PASSWORD: "x".repeat(32) };
  assert.equal(await passwordIdentity(basic("admin", "x".repeat(32)), secretEnv), "admin");
  assert.equal(await passwordIdentity(basic("admin", "x".repeat(31)), secretEnv), null);
  assert.equal(await passwordIdentity(basic("root", "x".repeat(32)), secretEnv), null);
  assert.equal(await passwordIdentity(new Request("https://example.com/admin"), secretEnv), null);
  assert.equal(await passwordIdentity(basic("admin", "short"), { ADMIN_PASSWORD: "short" }), null);
  assert.equal(await passwordIdentity(basic("admin", ""), {}), null);
});
