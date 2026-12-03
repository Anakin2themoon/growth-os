const form = document.querySelector("#import");
const archive = document.querySelector("#archive");
const commit = document.querySelector("#commit");
const result = document.querySelector("#result");
let packageBytes;
let digest;
archive.addEventListener("change", () => { commit.disabled = true; packageBytes = undefined; digest = undefined; });
async function send(mode, bytes, expected) {
  const response = await fetch("/api/import/" + mode, {
    method: "POST",
    headers: {"Content-Type": "application/zip", "X-Package-Digest": expected || ""},
    body: bytes
  });
  if (!response.headers.get("Content-Type")?.includes("application/json")) {
    throw new Error(`后台暂未完成请求（HTTP ${response.status}），请稍后重试。`);
  }
  const body = await response.json();
  if (!response.ok) throw new Error(body.error || `请求失败（HTTP ${response.status}）`);
  return body;
}
form.addEventListener("submit", async event => {
  event.preventDefault();
  commit.disabled = true;
  const chosen = archive.files[0];
  if (!chosen) return;
  try {
    const bytes = await chosen.arrayBuffer();
    const body = await send("inspect", bytes);
    if (archive.files[0] !== chosen) return;
    packageBytes = bytes;
    digest = body.digest;
    result.textContent = JSON.stringify(body, null, 2);
    commit.disabled = false;
  } catch (e) { result.textContent = e.message; }
});
commit.addEventListener("click", async () => {
  commit.disabled = true;
  try {
    const body = await send("commit", packageBytes, digest);
    window.location.href = "/admin/" + body.site + "/overview";
  } catch (e) { result.textContent = e.message; commit.disabled = false; }
});
