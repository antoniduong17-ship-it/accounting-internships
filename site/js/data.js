// Everything the page knows: postings, employers, towns and trains, and what this browser remembers about you.
import { store, isLink, HOUR, DAY, daysFrom, isoDay, localDay, cityOf, shortId, weekday, shortDate, list } from "./util.js?v=dev";
import { makeTrains } from "./trains.js?v=dev";

// The three places the page covers. The scraper splits Massachusetts in two; here it is one.
export const AREAS = {
  ma: { letter: "M", name: "Massachusetts", from: ["boston", "mass"] },
  nyc: { letter: "N", name: "New York City", brief: "New York", also: "NYC", from: ["nyc"] },
  chicago: { letter: "C", name: "Chicago", also: "Illinois", from: ["chicago"] },
};
export const FIELDS = ["Tax", "Audit", "Accounting", "Finance", "Advisory"];
export const KINDS = { firm: "Accounting firms", company: "Other employers" };

export const db = { jobs: [], status: {}, towns: {}, trains: null, employers: {}, logos: {}, events: [], prep: {}, guide: {}, gone: {}, readings: null, ready: false };

// ---------- you ----------
const BLANK = { name: "", school: "", major: "", grad: "", year: "", yearIn: 0, gpa: "", visa: false, cpa: false, from: "", resume: "" };
const stored = () => { const kept = store.get("me", {}); return Object.fromEntries(Object.keys(BLANK).filter(k => typeof (kept || {})[k] === typeof BLANK[k]).map(k => [k, kept[k]])); };
export const me = { ...BLANK, ...stored() };
if (!store.get("me", null)) {                       // carry over what the page used to remember
  const old = store.get("pick", {});
  if (old.from && old.from !== "Boston") me.from = old.from;
  if (/^20\d\d-\d\d$/.test(old.grad || "")) me.grad = old.grad;
  if (old.visa === true) me.visa = true;
}
// What the form filler takes along has changed.
let firm = /firefox/i.test(navigator.userAgent);           // asks the browser once to keep what is yours, also when space runs short. Firefox would put a question on the screen for that
export const tell = () => { dispatchEvent(new Event("ai:changed")); if (!firm) { firm = true; navigator.storage?.persist?.().catch(() => {}); } };
export const saveMe = () => { store.set("me", me); tell(); };
// What application forms ask for beyond that. The form filler (extension/) reads it under the same names.
// work, sponsor, adult, before and move are "yes", "no" or "" for not said, and office is "yes" or "". self is "decline" or "" for the voluntary questions about gender, race and the like.
const FORMS = { first: "", last: "", email: "", phone: "", street: "", city: "", state: "", zip: "", linkedin: "", site: "", degree: "", minor: "", began: "", until: "", pay: "", heard: "",
  work: "", sponsor: "", adult: "", before: "", move: "", office: "", self: "", experience: "", why: "", answers: [] };
const storedKit = () => { const kept = store.get("kit", {}) || {}; return Object.fromEntries(Object.keys(FORMS).filter(k => Array.isArray(FORMS[k]) ? Array.isArray(kept[k]) : typeof kept[k] === "string").map(k => [k, k === "answers" ? kept[k].filter(x => x && typeof x.q === "string" && typeof x.a === "string") : kept[k]])); };
export const kit = { ...FORMS, answers: [], ...storedKit() };
export const saveKit = () => { store.set("kit", kit); tell(); };
export const forgetKit = () => { const old = { ...kit }; Object.assign(kit, FORMS, { answers: [] }); saveKit(); return old; };
export const letters = store.get("letters", {});   // cover letters, by the short id of the posting: { text, at, title, company }
export const keepLetters = () => { store.set("letters", letters); tell(); };
// Forms want the name in two parts. What comes last is the last name, unless you say otherwise.
export function nameParts() {
  const all = me.name.trim().split(/\s+/).filter(Boolean);
  return { first: kit.first || all.slice(0, -1).join(" ") || all[0] || "", last: kit.last || (all.length > 1 ? all[all.length - 1] : "") };
}
// What another tab has changed since: called when it says so, and before this one writes.
export function reread() {
  for (const k in marks) marks[k] = readMarks(k);
  for (const [kept, key] of [[written, "written"], [known, "people"], [letters, "letters"]]) { for (const k in kept) delete kept[k]; Object.assign(kept, store.get(key, {})); }
  Object.assign(me, BLANK, stored());
  Object.assign(kit, FORMS, { answers: [] }, storedKit());
}
export const forgetMe = () => { const old = { ...me }; Object.assign(me, BLANK); saveMe(); return old; };
export const home = () => db.towns[me.from] ? me.from : "";

// ---------- your marks ----------
// Each keeps when it was made and a copy of the posting, so your list outlives the posting.
// They were once kept under "saved", "applied" and "hidden". A tab that still shows that older page would overwrite them there, so they have moved.
export const marks = { saved: {}, applied: {}, hidden: {} };
function readMarks(name) {
  const kept = store.get("my." + name, null) || store.get(name, {}), out = {};
  for (const [id, m] of Object.entries(kept)) { if (typeof m === "number") out[id] = { at: m }; else if (m && typeof m.at === "number") out[id] = m; }
  return out;
}
export const keepMarks = name => { store.set("my." + name, marks[name]); tell(); };
for (const k in marks) marks[k] = readMarks(k);
export const written = store.get("written", {});     // employer: when you last wrote to it
// People whom you wrote down yourself, each with what happened between you: { id, name, firm, role, email, phone, met, link, note, added, wrote, again, day, thanked, touched }.
export const known = store.get("people", {});
export const keepKnown = () => store.set("people", known);
export const knownAt = name => Object.values(known).filter(p => p.firm && [name, name.split(", ")[0]].includes(p.firm)).sort((a, b) => Boolean(b.email) - Boolean(a.email) || a.name.localeCompare(b.name));

const COPIED = ("id title company url places spots fields kind seasons pay graduation graduates gpa standing visa hours setting short deadline posted firstSeen " +
  "does send length dates datesFrom starts tools topics majors cpa perks write zip note unsure noOffice by seen opens only needs own where").split(" ");
export const copyOf = job => Object.fromEntries(COPIED.filter(k => job[k] && job[k].length !== 0).map(k => [k, job[k]]));

// A posting can come back under another id, for example once we read the employer's own site instead of a note that someone wrote.
// What you marked moves along when only one on the list can be meant: same employer, title, season and town, and you marked it not long ago.
export function moveMarks() {
  const here = new Set(db.jobs.map(j => j.id)), key = j => JSON.stringify([j.company, j.title, j.seasons || []]), towns = j => Object.values(j.spots || {}).flat();
  const same = (j, m) => key(j) === key(m.job) && towns(j).some(t => towns(m.job).includes(t)) && Date.now() - (m.changed || m.at) < 120 * DAY;
  for (const name in marks) {
    let moved = false;
    for (const [id, m] of Object.entries(marks[name])) {
      const next = here.has(id) || !m.job || m.job.own ? [] : db.jobs.filter(j => !marks[name][j.id] && same(j, m));
      if (next.length !== 1) continue;
      marks[name][next[0].id] = m; delete marks[name][id]; moved = true;
    }
    if (moved) keepMarks(name);
  }
}

// The postings that you have opened, each with the day, for half a year. Another tab may have added some, so they are read again before one is added.
const looked = {}, dayNow = () => Math.floor(Date.now() / DAY);
const readLooked = () => { for (const [k, day] of Object.entries(store.get("looked", {}))) if (dayNow() - day < 183) looked[k] = day; };
readLooked();
export const look = j => { readLooked(); looked[shortId(j.id)] = dayNow(); store.set("looked", looked); };
export const isLooked = j => shortId(j.id) in looked || Boolean(marks.saved[j.id] || marks.applied[j.id]);

// "New" means it arrived after your last visit. Reloads within half an hour are the same visit.
const visit = { ...store.get("visit", {}) };
if (!visit.now || Date.now() - visit.now > HOUR / 2) visit.before = visit.now || null;
visit.now = Date.now();
store.set("visit", visit);
export const beenHere = () => visit.before;
export const isNew = j => Boolean(visit.before && new Date(j.firstSeen) > visit.before);

// ---------- places ----------
const townOf = place => db.towns[/, MA$/.test(place) ? cityOf(place) : ""];
export function miles(place, from = home() || "Boston") {
  const a = townOf(place), b = db.towns[from], r = Math.PI / 180;
  if (!a || !b) return null;
  const h = Math.sin((b[0] - a[0]) * r / 2) ** 2 + Math.cos(a[0] * r) * Math.cos(b[0] * r) * Math.sin((b[1] - a[1]) * r / 2) ** 2;
  return 7917.5 * Math.asin(Math.sqrt(h));
}
export const hasTrain = place => db.trains ? /, MA$/.test(place) && db.trains.towns.has(cityOf(place)) : Boolean((townOf(place) || [])[2]);
export const trip = place => home() && db.trains && /, MA$/.test(place) ? db.trains.between(home(), cityOf(place)) : null;
export const byMiles = (a, b) => (miles(a) ?? 999) - (miles(b) ?? 999) || a.localeCompare(b);
export const near = j => Math.min(...(j.near.ma || []).map(p => miles(p) ?? 999), 9999);
export const areaOf = place => /, NY$/.test(place) ? "nyc" : /, IL$/.test(place) ? "chicago" : "ma";

// ---------- postings ----------
export const stillOpen = j => !j.deadline || daysFrom(j.deadline) >= 0;
export const closesSoon = j => Boolean(j.deadline) && daysFrom(j.deadline) >= 0 && daysFrom(j.deadline) <= 7;
export const postedOn = j => j.posted || j.firstSeen.slice(0, 10);
export const isRemote = j => j.setting === "Remote";
// Up for half a year, and it names neither a closing date nor a season: nothing in it says it is still meant (stale in parse.py).
export const stale = j => Boolean(j.posted) && !j.deadline && !j.seasons.length && -daysFrom(j.posted) > 180;
// When it can start (starts in details.py): a day, or the first and the last one that the posting leaves open, which are months apart when it names only a season.
// With a day of your own, the groups that start before it don't count.
export const startsFrom = (j, day = "") => j.starts.map(s => [s.slice(0, 10), s.slice(-10)]).filter(([, last]) => last >= day).sort((a, b) => a[1].localeCompare(b[1]));
export const dayKnown = ([first, last]) => first.slice(0, 7) === last.slice(0, 7);
export const rightAway = j => j.dates === "Right away";
// "from Jun 7 or 21", "from early June", or nothing when only the season is known.
export function startText(j, day = "") {
  const all = startsFrom(j, day), month = (s, how) => localDay(s).toLocaleDateString("en-US", { month: how }), about = { 1: "early ", 10: "mid ", 21: "late " };
  if (!all.length || !all.every(dayKnown)) return "";
  return "from " + list(all.map(([first, last], i) => {
    const d = +first.slice(8), before = all[i - 1];
    if (first !== last) return (d === 1 && +last.slice(8) > 9 ? "" : about[d]) + month(first, "long");
    return before && before[0] === before[1] && before[0].slice(0, 7) === first.slice(0, 7) ? String(d) : `${month(first, "short")} ${d}`;
  }), "or");
}
// The same by itself, for a posting that names no season: "From January or July 2027".
export function startAlone(j, day = "") {
  const text = startText(j, day), all = startsFrom(j, day), last = all[all.length - 1], year = text && last[0].slice(0, 4);
  if (!text) return "";
  return "F" + text.slice(1) + (all.some(([first]) => first.slice(0, 4) !== year) ? "" : (last[0] === last[1] ? ", " : " ") + year);
}
// When the employer's interns work, as its other pages say (runs in employers.json): in this season, or else in the latest one before it.
export function runOf(j) {
  const season = j.seasons.length === 1 ? j.seasons[0] : "", part = season.split(" ")[0] + " ";
  return (employer(j.company).runs || []).filter(r => /^[A-Z]/.test(season) && r.season.startsWith(part) && r.season <= season).sort((a, b) => b.season.localeCompare(a.season))[0];
}
// [low, high] in dollars an hour, whatever the posting gives it in.
export function hourly(j) {
  const n = (String(j.pay || "").replace(/,/g, "").match(/[\d.]+/g) || []).map(Number);
  if (!n.length || /stipend|total|day/i.test(j.pay)) return null;
  const per = { yr: v => (v < 1000 ? v * 1000 : v) / 2080, mo: v => v * 12 / 2080, wk: v => v / 40 }[j.pay.slice(-2)] || (v => v);
  return [per(Math.min(...n)), per(Math.max(...n))];
}
// "about $22–46/hr", for pay that is given by the year, the month or the week.
export function anHour(j) {
  const r = /\/(yr|mo|wk)$/.test(j.pay) && hourly(j);
  return r ? `about $${[...new Set(r.map(Math.round))].join("–")}/hr` : "";
}
// A posting may lack anything but its id, title, employer, link and place.
const LISTS = ["places", "fields", "seasons", "starts", "graduates", "does", "send", "tools", "topics", "majors", "perks", "needs"], TEXTS = ["pay", "deadline", "posted", "graduation", "gpa", "standing", "visa", "hours", "setting", "length", "dates", "datesFrom", "write", "note", "opens", "only"];
export function tidy(j) {
  for (const k of LISTS) if (!Array.isArray(j[k])) j[k] = [];
  if (!j.fields.length) j.fields = ["Accounting"];
  for (const k of TEXTS) if (typeof j[k] !== "string") j[k] = "";
  if (!j.firstSeen) j.firstSeen = db.status.checked || new Date().toISOString();
  if (j.posted && daysFrom(j.posted) > 0) j.posted = isoDay(new Date());             // some boards are a day ahead of us
  j.near = {};
  for (const [a, { from }] of Object.entries(AREAS)) {
    const places = from.flatMap(k => j.spots[k] || []);
    if (places.length) j.near[a] = places;
  }
  return j;
}
// Postings on the list, plus saved and applied ones that have left it.
export function everything() {
  const all = [...db.jobs], here = new Set(all.map(j => j.id));
  for (const name of ["saved", "applied"]) {
    for (const [id, mark] of Object.entries(marks[name])) if (!here.has(id) && mark.job && mark.job.spots) { here.add(id); all.push(tidy({ ...mark.job, gone: db.ready && !mark.job.own })); }
  }
  return all;
}
export const jobBy = short => everything().find(j => shortId(j.id) === short);

// ---------- employers ----------
// "City of New York, Department of Finance" shares what is known about the City of New York.
export const employer = name => db.employers[name] || db.employers[name.split(", ")[0]] || {};
// What else people call it: "Big 4", "Ernst & Young", or a firm that has become part of it.
export const namesOf = name => { const e = employer(name); return [name, ...(e.also || []), ...(e.was || [])]; };
// "Usually takes applications from August to October", or "Last took" when only one round is known, or the day it announced. For a while after that day it says when it was.
export const JUST = 45;
export function opensText(o) {
  const u = o.usual || "", low = u.charAt(0).toLowerCase() + u.slice(1);
  const left = o.next ? daysFrom(o.next) : -999;
  if (left > -JUST) return left > 0 ? `Opens ${weekday(o.next)}` : left === 0 ? "Opens today" : `Opened ${shortDate(o.next)}`;
  if (/^all year$/i.test(u)) return "Takes applications all year";
  return `${o.once ? "Last took" : "Usually takes"} applications ${/ to /.test(u) ? `from ${/^(early|mid|late)/.test(low) ? low : u}` : /^(fall|winter|spring|summer)$/.test(low) ? `in the ${low}` : /^(early|mid|late)/.test(low) ? `in ${low}` : `in ${u}`}`;
}
// Addresses for a posting: the one it names itself, then the employer's own, unless that is for another department ("only").
export const inbox = j => [...(j.write ? [{ to: j.write, for: "Named in this posting", from: j.url }] : []), ...boxesOf(j.company).filter(e => e.to !== j.write)];
// A department's own address comes first in its postings and last anywhere else.
export function boxesOf(name) {
  const all = employer(name).email || [], own = e => e.only && name.includes(e.only);
  return name.includes(", ") ? [...all.filter(own), ...all.filter(e => !e.only)] : [...all.filter(e => !e.only), ...all.filter(e => e.only)];
}
// Some employers hide their address from robots. Then we link to the page that shows it instead of copying it.
export const shownAt = name => (employer(name).ask || []).filter(a => isLink(a.url));
// What an employer says about the way from applying to an answer, step by step (guide.json).
export const stepsAt = name => { const all = db.guide.firms || {}; return all[name] || all[name.split(", ")[0]] || null; };
export const pageFor = url => /student|intern(?!a)|campus|early|universit|college|graduat/i.test(url) ? "page for students" : "careers page";

// ---------- loading ----------
// early.js has asked for the first files already, while the scripts were still on their way.
const early = globalThis.early || {};
// With sw.js, the first answer is what it has kept, so that the page is there at once. Whoever asks again wants the newest, and has to say so.
const again = { cache: "no-cache", headers: { "x-newest": "1" } };
const get = async path => {
  const asked = early[path];
  delete early[path];
  const r = asked && await asked || await fetch(path, db.ready && path.startsWith("data/") ? again : { cache: "no-cache" });
  if (!r.ok) throw new Error(r.status);
  if (path === "data/jobs.json") db.from = r.headers.get("x-from") || "";      // "kept" or "offline" when sw.js had to help out, see there
  return r.json();
};
const quiet = (path, fallback) => get(path).catch(() => fallback);
let last = "";
// The first call brings everything; later ones only what changes. Says whether the postings changed.
export async function load() {
  const first = !db.ready;
  const [list, status, towns, trains] = await Promise.all([get("data/jobs.json"), quiet("data/status.json", db.status), first ? quiet("towns.json", {}) : db.towns, first ? quiet("trains.json", null) : null]);
  db.status = status; db.towns = towns; leaveOut();
  if (first && trains) db.trains = makeTrains(trains), db.rawTrains = trains;
  const text = JSON.stringify(list.jobs), changed = text !== last;
  last = text; db.ready = true;
  if (changed) db.jobs = list.jobs.filter(j => j && j.id && typeof j.title === "string" && typeof j.company === "string" && isLink(j.url) && j.spots).map(tidy);
  return changed;
}
// When each employer's job list was last read, by its name. It is a large file, so it comes when something asks for it.
let lists = null;
export const readings = () => lists = lists || fetch("data/sources.json", again).then(r => r.json()).then(all => {
  const out = new Map();
  for (const b of Object.values(all)) { const r = out.get(b.name); out.set(b.name, r ? { ...r, open: r.open + b.open, ok: r.ok > b.ok ? r.ok : b.ok, error: r.error && b.error } : { ...b }); }
  return db.readings = out;
}).catch(() => db.readings = db.readings || new Map());
export const needReadings = then => { if (!lists) readings().then(then); };          // after a failure it waits for the page's next look at the list
export const forgetReadings = () => { lists = null; };
// What can come a moment later, after the list is on the screen.
export async function loadMore() {
  let links;
  [db.employers, db.logos, db.events, db.prep, db.guide, links] = await Promise.all([quiet("employers.json", {}), quiet("logos/logos.json", {}), quiet("events.json", []), quiet("prep.json", {}), quiet("guide.json", {}), quiet("data/links.json", {})]);
  db.gone = links.gone || {}; leaveOut(); moveOn();
}
// A first day that a firm had announced and that is long past was its latest round. What we say about that round is over then.
function moveOn() {
  for (const { opens: o } of Object.values(db.employers)) if (o && o.next && daysFrom(o.next) <= -JUST) { o.last = { month: o.next.slice(0, 7) }; delete o.next; delete o.note; }
}
// Links that the weekly check found gone stay out until someone corrects them (scraper/selfcheck.py).
function leaveOut() {
  const gone = url => url in db.gone;
  for (const a of db.status.ask || []) if (gone(a.url)) a.url = "";
  for (const e of Object.values(db.employers)) {
    for (const k of ["site", "students", "page"]) if (gone(e[k])) delete e[k];
    if (e.people && gone(e.people.url)) delete e.people;
    if (e.opens && gone(e.opens.from)) delete e.opens.from;
    if (e.email) e.email = e.email.filter(m => !gone(m.from));
    if (e.ask) e.ask = e.ask.filter(a => !gone(a.url));
  }
  db.events = db.events.filter(x => !gone(x.url));
  for (const g of Object.values(db.guide.firms || {})) for (const s of [...g.steps, ...(g.tips || [])]) if (gone(s.from)) delete s.from;
  for (const b of (db.guide.parts || []).flatMap(p => p.blocks)) { for (const p of b.points || []) if (gone(p.from)) delete p.from; if (b.links) b.links = b.links.filter(l => !gone(l.url)); }
}
