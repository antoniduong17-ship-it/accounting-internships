// Keeps the page, so that it opens at once and without a connection. The page itself is kept as one complete version, so that old and new parts never mix.
// The lists are kept apart from it: what is there shows right away, and the newest comes in behind it.
const V = "?v=dev", PAGE = "page" + V, KEPT = "kept", BASE = new URL("./", location.href).pathname, WEEK = 7 * 864e5;
const LISTS = ["data/jobs.json", "data/status.json", "data/links.json", "towns.json", "trains.json", "employers.json", "events.json", "prep.json", "guide.json", "logos/logos.json"];

addEventListener("install", e => e.waitUntil((async () => {
  const page = await fetch("./", { cache: "no-cache" }), text = await page.clone().text();
  if (!page.ok || !text.includes(V)) throw new Error("The rest of this version isn't there yet.");      // the browser tries again at the next visit
  const parts = [...text.matchAll(/ (?:href|src)="([^":#?]+(?:\?v=\w+)?)"/g)].map(m => m[1]).filter(p => p !== "./" && !p.startsWith("data/")), [all, kept] = await Promise.all([caches.open(PAGE), caches.open(KEPT)]);
  const take = async (cache, path) => { const r = await fetch(path, { cache: "no-cache" }); if (!r.ok) throw new Error(path); await cache.put(path, r); };
  await Promise.all([all.put("./", page), ...[...new Set([...parts, "js/map.js" + V, "js/resume.js" + V, "geo.json" + V])].map(p => take(all, p))]);
  await Promise.allSettled(LISTS.map(p => take(kept, p)));
})()));
// The version before this one stays too, for a page that is still open and has yet to load a part of it.
addEventListener("activate", e => e.waitUntil((async () => {
  const older = (await caches.keys()).filter(name => name.startsWith("page") && name !== PAGE);
  await Promise.all(older.slice(0, -1).map(name => caches.delete(name)));
  await clients.claim();
})()));
addEventListener("message", e => { if (e.data === "take over") skipWaiting(); });

// A newer version takes over when this is the only page that is open. For that moment the browser gets this small page, which asks again once the new one is in charge.
const AGAIN = `<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><meta name="color-scheme" content="light dark"><title>Accounting internships</title>
<script>const late = setTimeout(() => location.reload(), 1500); navigator.serviceWorker.addEventListener("controllerchange", () => { clearTimeout(late); location.reload(); });</script>`;
let handed = 0;
async function page() {
  if (registration.waiting && Date.now() - handed > 3e4 && (await clients.matchAll()).length < 2) {
    handed = Date.now(); registration.waiting.postMessage("take over");
    return new Response(AGAIN, { headers: { "content-type": "text/html; charset=utf-8" } });
  }
  return await caches.match("./", { cacheName: PAGE }) || fetch("./");
}

// The first time, a page gets what is kept, and hears whether there is something newer. When it asks again, it says so (data.js), and gets the newest.
const marked = async (r, from) => new Response(await r.blob(), { headers: { "content-type": "application/json", "x-from": from } });
async function list(e, path) {
  const cache = await caches.open(KEPT), kept = await cache.match(path), tag = r => r.headers.get("etag") || r.headers.get("last-modified");
  const newest = fetch(path, { cache: "no-cache" }).then(async r => { if (r.ok) await cache.put(path, r.clone()); return r; });
  if (!kept) return newest;
  if (e.request.headers.has("x-newest")) return newest.then(r => r.ok ? r : marked(kept, "offline"), () => marked(kept, "offline"));
  const tell = async news => { const page = await clients.get(e.clientId); if (page) page.postMessage({ path, news }); };
  e.waitUntil(newest.then(r => tell(!r.ok ? "offline" : tag(r) && tag(r) === tag(kept) ? "same" : "new"), () => tell("offline")));
  return marked(kept, "kept");
}
// Pictures and the like. They hardly ever change, so once a week is often enough to look.
async function still(e, path) {
  const cache = await caches.open(KEPT), kept = await caches.match(path, { cacheName: PAGE }) || await cache.match(path), load = () => fetch(path).then(async r => { if (r.ok) await cache.put(path, r.clone()); return r; });
  if (!kept) return load();
  if (Date.now() - Date.parse(kept.headers.get("date")) > WEEK) e.waitUntil(load().catch(() => {}));
  return kept;
}
addEventListener("fetch", e => {
  const url = new URL(e.request.url), path = url.pathname.slice(BASE.length);
  if (e.request.method !== "GET" || url.origin !== location.origin || !url.pathname.startsWith(BASE) || /\.(xml|ics|zip)$/.test(path)) return;
  if (e.request.mode === "navigate") { if (!path || path === "index.html") e.respondWith(page()); }
  else if (url.search) e.respondWith(caches.match(path + url.search).then(r => r || fetch(e.request)));      // a part of this version, or of the one before
  else if (path.endsWith(".json")) e.respondWith(list(e, path));
  else e.respondWith(still(e, path));
});
