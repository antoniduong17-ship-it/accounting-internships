// Runs on the page of openings. It takes along what you entered there, and brings back what you have sent from an application page.
(() => {
  const say = async (what, more) => { try { return await chrome.runtime.sendMessage({ what, ...more }); } catch { return null; } };      // null too when the form filler was updated since and this page not loaded again
  const about = chrome.runtime.getManifest();
  document.documentElement.dataset.filler = about.version;
  document.documentElement.dataset.fillerOn = about.content_scripts[1].matches.join(" ");      // where it is at home, so that the page can say which postings fill themselves in

  // Your files are in the browser's own database, see js/apply.js.
  const file = kind => new Promise(done => {
    const ask = indexedDB.open("ai", 1);
    ask.onupgradeneeded = () => ask.result.createObjectStore("files");
    ask.onerror = () => done(null);
    ask.onsuccess = () => { const want = ask.result.transaction("files").objectStore("files").get(kind); want.onsuccess = () => { ask.result.close(); done(want.result || null); }; want.onerror = () => { ask.result.close(); done(null); }; };
  });
  function packed(buffer) { const b = new Uint8Array(buffer), out = []; for (let i = 0; i < b.length; i += 32768) out.push(String.fromCharCode(...b.subarray(i, i + 32768))); return btoa(out.join("")); }
  const back = x => { if (x && (x.sent.length || x.learned.length)) dispatchEvent(new CustomEvent("ai:back", { detail: JSON.stringify({ sent: x.sent, learned: x.learned }) })); };

  let line = Promise.resolve();                             // one after the other, so that an older one never comes last
  addEventListener("ai:bundle", e => { line = line.then(async () => {
    const data = JSON.parse(e.detail), had = await say("bundle", { data });
    if (!had) return;
    const wants = { ...data.files, ...Object.fromEntries(Object.entries(data.letters).map(([id, l]) => ["letter " + id, l.at])) };
    for (const kind of new Set([...Object.keys(wants), ...Object.keys(had.files)])) {
      if ((wants[kind] || 0) === (had.files[kind] || 0)) continue;
      const f = wants[kind] ? await file(kind) : null;
      await say("file", { kind, file: f && { name: f.name, type: f.type, at: f.at, b64: packed(f.bytes) } });
    }
    back(had);
  }).catch(() => {}); });
  addEventListener("ai:taken", e => say("taken", JSON.parse(e.detail)));
  // "Clear all of it": at once, in case the page is closed in a moment, and again after whatever was still on its way.
  addEventListener("ai:forget", () => { const now = say("forget"); line = line.then(async () => { await now; const gone = await say("forget"); dispatchEvent(new CustomEvent("ai:forgotten", { detail: gone ? "yes" : "no" })); }); });
  for (const kind of ["click", "auxclick"]) addEventListener(kind, e => { const a = e.isTrusted && e.target.closest?.("a[data-posting]"); if (a) say("opened", { id: a.dataset.posting, fill: a.hasAttribute("data-fill") }); }, true);
  chrome.runtime.onMessage.addListener(m => { if (m.what === "back") back(m); else if (m.what === "begin") dispatchEvent(new CustomEvent("ai:answers")); });
})();
