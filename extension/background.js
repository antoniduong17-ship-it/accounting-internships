// Keeps what the page of openings hands over, and knows which posting a page belongs to. Nothing here goes over the network.
const HOME = chrome.runtime.getManifest().homepage_url, local = chrome.storage.local, session = chrome.storage.session, SCRIPTS = ["know.js", "fields.js", "form.js"];
local.setAccessLevel({ accessLevel: "TRUSTED_CONTEXTS" });                // only this script reads what is kept. The parts that run inside of pages have to ask.
const read = async (store, key, or) => (await store.get(key))[key] ?? or;
const isLink = u => /^https?:\/\//.test(u || "");
// What changes something that is kept does so one after the other, since two tabs can speak at the same time.
let line = Promise.resolve();
const inTurn = work => (line = line.then(work, work));

// ---------- which posting is this? ----------
importScripts("where.js");
const { covers, goesOn } = globalThis.aiWhere;
// What is known about a tab: the posting that it was opened for (id), whether with "Open and fill in" (fill), and where filling has begun (on).
const tabKey = id => "tab " + id, againKey = id => "again " + id, tabOf = async id => await read(session, tabKey(id), null) || {};
const AGAIN = 30000;                                        // how long after the resume went in a page may load again and still be the same form
const posting = async id => [...await read(local, "queue", []), ...await read(local, "open", [])].find(p => p.id === id) || null;
async function whose(from, said) {
  // Many pages change their address without loading again, so the part inside of the page says it. It has to be on the server that Chrome itself sees.
  const url = said && new URL(said).origin === new URL(from.url).origin ? said : from.url, t = await tabOf(from.tab.id);
  const all = [...await read(local, "open", []), ...await read(local, "queue", [])].filter(p => covers(p.url, url)), ids = new Set(all.map(p => p.id)), hit = all.find(p => p.id === t.id) || (ids.size === 1 ? all[0] : null);      // two postings on one page: then only the tab can tell
  const job = hit || t.id && await posting(t.id) || null;
  return { url, t, job, sure: Boolean(hit), on: Boolean(t.on) && t.on.id === (job ? job.id : null) && goesOn(t.on.url, url) };
}
// A tab that was opened from a posting belongs to it, and so does every tab that is opened from there. That says whose letter may be meant, and never that a page may have it.
const fresh = new Map();
chrome.tabs.onCreated.addListener(tab => {
  const from = tab.openerTabId, at = Date.now();
  if (from) inTurn(async () => {
    const parent = await tabOf(from), clicked = await read(session, "clicked", null);
    if (parent.id) await session.set({ [tabKey(tab.id)]: parent });
    else if (clicked && clicked.from === from && at - clicked.at < 5000) { await session.remove("clicked"); await session.set({ [tabKey(tab.id)]: { id: clicked.id, fill: clicked.fill } }); }
    else fresh.set(tab.id, { from, at });
  });
});
chrome.tabs.onRemoved.addListener(id => { fresh.delete(id); session.remove([tabKey(id), againKey(id)]); });

// ---------- what the other parts ask ----------
const fromHome = from => (from.url || "").startsWith(HOME) && from.frameId === 0;
const ANSWERS = {
  // From the page of openings: everything you entered there, and what is still to do.
  async bundle({ data }, from) {
    if (!fromHome(from)) return null;
    const list = x => (Array.isArray(x) ? x : []).filter(p => p && p.id && isLink(p.url));
    await local.set({ me: data.me, letters: data.letters || {}, queue: list(data.queue), open: list(data.open) });
    await session.remove(tabKey(from.tab.id)); await session.set({ home: from.tab.id });
    const kept = await local.get(null), files = {};
    for (const k in kept) if (k.startsWith("file ")) files[k.slice(5)] = kept[k].at;
    for (const k in files) if (k.startsWith("letter ") && !(data.letters || {})[k.slice(7)]) { await local.remove("file " + k); delete files[k]; }
    return { files, sent: kept.sent || [], learned: kept.learned || [] };
  },
  async file({ kind, file }, from) { if (fromHome(from)) await (file ? local.set({ ["file " + kind]: file }) : local.remove("file " + kind)); return true; },
  taken: ({ sent, learned }, from) => inTurn(async () => {
    if (!fromHome(from)) return;
    await local.set({ sent: (await read(local, "sent", [])).filter(x => !sent.includes(x.id)), learned: (await read(local, "learned", [])).filter(x => !learned.includes(x.q)) });
  }),
  // You opened a posting from the list. The newest tab that came from there is its.
  opened: ({ id, fill }, from) => inTurn(async () => {
    if (!fromHome(from)) return;
    const mine = [...fresh].filter(([, f]) => f.from === from.tab.id && Date.now() - f.at < 3000).sort(([, a], [, b]) => b.at - a.at)[0];
    if (mine) { fresh.delete(mine[0]); await session.set({ [tabKey(mine[0])]: { id, fill } }); } else await session.set({ clicked: { from: from.tab.id, id, fill, at: Date.now() } });
  }),
  async forget(_, from) { if (!fromHome(from)) return false; await local.clear(); await session.clear(); return true; },

  // From an application page. go: fill it in right away. That happens only where you have asked for it, with "Open and fill in" or on an earlier page of the same application.
  hello: ({ url }, from) => inTurn(async () => {
    const w = await whose(from, url), me = await read(local, "me", null), ready = Boolean(me && me.email && (me.first || me.last));
    let { t } = w;
    if (w.sure && from.frameId === 0 && t.id !== w.job.id) await session.set({ [tabKey(from.tab.id)]: t = { id: w.job.id } });      // from here on this tab is about another one
    const chosen = w.sure && Boolean(t.fill) && t.id === w.job.id;
    if (chosen && !t.on) await session.set({ [tabKey(from.tab.id)]: t = { ...t, on: { id: t.id, url: w.url } } });
    return { job: w.job, sure: w.sure, ready, go: ready && (w.on || chosen), begun: w.on && Boolean(t.on.filled) };
  }),
  data: ({ url }, from) => inTurn(async () => {
    const w = await whose(from, url), { t, job } = w, id = job ? job.id : null, me = await read(local, "me", null), files = {}, again = await read(session, againKey(from.tab.id), null);
    for (const kind of ["resume", "transcript"]) files[kind] = await read(local, "file " + kind, null);
    if (job) files.letter = await read(local, "file letter " + id, null);
    await session.remove(againKey(from.tab.id));
    await session.set({ [tabKey(from.tab.id)]: { ...t, id: t.id || id, on: { id, url: w.url, filled: true } } });
    return { me, job, sure: w.sure, files, letter: job ? ((await read(local, "letters", {}))[id] || {}).text || "" : "", was: again && again.frame === from.frameId && Date.now() - again.at < AGAIN && goesOn(again.url, w.url) ? again.empty : [] };
  }),
  // The resume is about to go in. Some pages then load again, with what they read from it in the form.
  attached: ({ empty }, from) => session.set({ [againKey(from.tab.id)]: { frame: from.frameId, url: from.url, empty: empty.slice(0, 400), at: Date.now() } }),
  // A frame has the form. clear: in plain sight, so that it goes ahead.
  async found({ clear }, from) { chrome.tabs.sendMessage(from.tab.id, { what: "elsewhere", clear }, { frameId: 0 }).catch(() => {}); },
  // The form of a frame, in a tab where nothing lies over it.
  async alone({ url }, from) { const to = url || from.url; if (isLink(to)) await chrome.tabs.create({ url: to, openerTabId: from.tab.id, index: from.tab.index + 1 }); },
  sent: ({ id }, from) => inTurn(async () => {
    if (!id) return null;
    const queue = (await read(local, "queue", [])).filter(p => p.id !== id), sent = (await read(local, "sent", [])).filter(x => x.id !== id);
    await local.set({ queue, sent: [...sent, { id, at: Date.now() }] });
    await session.set({ [tabKey(from.tab.id)]: { id } });
    tellHome();
    return { next: queue[0] || null, more: queue.length };
  }),
  next: ({ id }, from) => inTurn(async () => {
    const p = (await read(local, "queue", [])).find(x => x.id === id);
    if (p) { await session.set({ [tabKey(from.tab.id)]: { id, fill: true } }); await chrome.tabs.update(from.tab.id, { url: p.url }); }
  }),
  learned: ({ answers }) => inTurn(async () => {
    const me = await read(local, "me", {}), good = answers.filter(x => x && x.q && x.a), rest = list => (list || []).filter(x => !good.some(y => y.q === x.q));
    await local.set({ me: { ...me, answers: [...rest(me.answers), ...good] }, learned: [...rest(await read(local, "learned", [])), ...good] });
    tellHome();
  }),
  async home({ goal }) { await chrome.tabs.create({ url: HOME + (goal ? "#" + goal : "") }); },
};
// The page of openings may still be open in another tab. It then takes this over right away, and otherwise the next time it is opened.
async function tellHome() {
  const home = await read(session, "home", null);
  if (home) chrome.tabs.sendMessage(home, { what: "back", sent: await read(local, "sent", []), learned: await read(local, "learned", []) }).catch(() => {});
}
chrome.runtime.onMessage.addListener((m, from, answer) => {
  const f = m && Object.hasOwn(ANSWERS, m.what) && ANSWERS[m.what];
  if (!f || from.id !== chrome.runtime.id || !from.tab) return false;
  Promise.resolve(f(m, from)).then(x => answer(x ?? null), () => answer(null));
  return true;
});

// ---------- the button in the toolbar ----------
// It works on every page. Chrome lets it into a page that it doesn't know only after this click, and only for as long as that page is open.
chrome.action.onClicked.addListener(async tab => {
  const there = await chrome.tabs.sendMessage(tab.id, { what: "there" }, { frameId: 0 }).then(() => true, () => false);      // perhaps only a frame of the page is one that it knows
  try { if (!there) await chrome.scripting.executeScript({ target: { tabId: tab.id, allFrames: true }, files: SCRIPTS }); await chrome.tabs.sendMessage(tab.id, { what: "begin" }); }
  catch { await ANSWERS.home({ goal: "answers" }); }                       // a page of the browser itself, where nothing may run
});
