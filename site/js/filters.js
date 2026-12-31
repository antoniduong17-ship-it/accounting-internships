// What you're looking for: the choices, which postings they leave, and in what order.
import { store, cityOf, daysFrom, monthYear } from "./util.js?v=dev";
import { db, me, marks, home, AREAS, isNew, stillOpen, stale, isRemote, closesSoon, postedOn, hourly, startsFrom, dayKnown, rightAway, trip, miles, hasTrain, everything, inbox, shownAt, areaOf, namesOf } from "./data.js?v=dev";
import { verdict, hasDetails } from "./match.js?v=dev";

export const VIEWS = ["open", "mine", "people", "guide"];
export const SORTS = { best: "Best for you", near: "Nearest first", train: "Shortest train trip", place: "By place", new: "Newest first", closing: "Closing soonest", start: "Earliest start first", pay: "Highest pay", employer: "By employer" };
export const LISTS = ["area", "stop", "field", "season", "kind"];
const NOTHING = () => ({ q: "", area: [], stop: [], field: [], season: [], start: "", kind: [], only: "", pay: 0, within: 0, train: false, remote: false, fit: false, inbox: false, offer: false, housing: false });
export const pick = { ...NOTHING(), sort: "", view: "open", about: "", part: "" };      // about, part: the employer and the part that the guide shows
export const NO_SEASON = "none";

// Without a choice of your own, the order follows what the page knows about you.
export const usualSort = () => pick.start ? "start" : hasDetails() ? "best" : home() ? "near" : "place";
export const sortNow = () => pick.sort && !(pick.sort === "best" && !hasDetails()) && !(pick.sort === "train" && !home()) ? pick.sort : usualSort();

export const isDay = s => /^20\d\d-\d\d-\d\d$/.test(s || "") && !isNaN(new Date(s));
const OLD_AREA = { boston: "ma", mass: "ma" }, OLD_VIEW = { all: "open", saved: "mine", applied: "mine", hidden: "open" };
export function readAddress() {
  const p = new URLSearchParams(location.hash.slice(1)), kept = store.get("filters", null) || store.get("pick", {}), strings = v => Array.isArray(v) ? v.filter(x => typeof x === "string") : [];
  // A link that filters replaces the filters remembered from last time.
  const old = [...LISTS, "q", "only", "start", "sort", "view"].some(k => p.has(k)) ? {} : kept;
  for (const k of LISTS) pick[k] = p.has(k) ? p.get(k).split("~").filter(Boolean) : strings(old[k]);
  pick.area = [...new Set(pick.area.map(a => OLD_AREA[a] || a))].filter(a => a in AREAS);
  pick.stop = pick.stop.map(s => s.replace(/^[a-z]+\//, ""));
  pick.q = p.get("q") || "";
  pick.only = ["new", "soon"].includes(p.get("only")) ? p.get("only") : "";
  pick.start = [p.get("start"), old.start].find(isDay) || "";
  const view = p.get("view") || "";
  pick.view = OLD_VIEW[view] || (VIEWS.includes(view) ? view : "open");
  pick.about = p.get("about") || ""; pick.part = p.get("part") || "";
  pick.sort = [p.get("sort"), old.sort].find(s => s in SORTS) || "";
  // These say something about you, so they are remembered but stay out of the address.
  for (const k of ["train", "remote", "fit", "inbox", "offer", "housing"]) pick[k] = kept[k] === true;
  for (const k of ["pay", "within"]) pick[k] = Number(kept[k]) || 0;
  const from = p.get("from");
  if (from) me.from = from === "Boston" ? "" : from;
  return { job: p.get("job") || "", keep: p.get("keep") || "" };
}
export function writeAddress(job) {
  const p = new URLSearchParams();
  if (job) p.set("job", job);
  else for (const k of [...LISTS, "start", "q", "only", "sort", "view"]) {
    const text = Array.isArray(pick[k]) ? pick[k].join("~") : pick[k];
    if (text && !(k === "view" && text === "open")) p.set(k, text);
  }
  if (!job && pick.view === "guide" && pick.about) p.set("about", pick.about);
  const { area, stop, field, season, start, kind, sort, pay, within, train, remote, fit, inbox, offer, housing } = pick;
  store.set("filters", { area, stop, field, season, start, kind, sort, pay, within, train, remote, fit, inbox, offer, housing });
  return String(p) ? "#" + p : location.pathname + location.search;
}

// ---------- which postings ----------
let words = new WeakMap();
export const forgetWords = () => { words = new WeakMap(); };              // when what is known about employers comes in
function textOf(j) {
  if (!words.has(j)) words.set(j, [j.title, ...namesOf(j.company), ...j.places, ...Object.keys(j.near).flatMap(a => [AREAS[a].name, AREAS[a].also]), ...j.fields, ...j.seasons, j.setting, j.hours, j.standing, j.visa, j.cpa && "CPA",
    ...(j.does || []), ...(j.tools || []), ...(j.topics || []), ...(j.majors || []), ...(j.perks || [])].filter(Boolean).join(" ").toLowerCase().replace(/\bco-op\b/g, "co-op coop"));
  return words.get(j);
}
// Without a town there is no train time to filter by, so that choice then counts for nothing.
const within = () => home() && db.trains ? pick.within : 0;
const reachable = p => areaOf(p) !== "ma" || ((!pick.train || hasTrain(p)) && (!within() || (trip(p)?.minutes ?? 999) <= within()));
export const placesIn = (j, a) => (j.near[a] || []).filter(reachable);
export const shownIn = j => Object.keys(j.near).filter(a => {
  const mine = placesIn(j, a);
  if (!mine.length) return false;
  if (!pick.area.length && !pick.stop.length) return true;
  const stops = pick.stop.filter(s => areaOf(s) === a);
  return stops.length ? stops.some(s => mine.includes(s)) : pick.area.includes(a);       // choosing a town narrows its area to that town
});
// The places around Boston that the choices leave. A Chicago opening isn't "In Braintree" because the firm has an office there too.
const mine = j => { if (isRemote(j)) return []; const stops = pick.stop.filter(s => areaOf(s) === "ma"); return shownIn(j).includes("ma") ? placesIn(j, "ma").filter(p => !stops.length || stops.includes(p)) : []; };
const near = j => Math.min(...mine(j).map(p => miles(p) ?? 999), 9999), quickest = j => Math.min(...mine(j).map(p => trip(p)?.minutes ?? 9999), 9999);
// A short word has to start one: "ey" is the firm, not a part of "survey". And "MA" isn't the start of "manage".
let last = { q: null, tests: [] };
function wanted() {
  if (last.q !== pick.q) last = { q: pick.q, tests: pick.q.toLowerCase().split(/\s+/).map(w => {
    const start = w.length < 4 && new RegExp("(^|[^a-z0-9])" + w.replace(/[^a-z0-9]/g, "\\$&") + (/^(ma|ny|il)$/.test(w) ? "(?![a-z0-9])" : ""));
    return text => start ? start.test(text) : text.includes(w);
  }) };
  return last.tests;
}
const tests = {
  q: j => wanted().every(test => test(textOf(j))),
  // Work from home can be done from any of the areas, but it isn't "in Braintree".
  place: j => isRemote(j) ? !pick.stop.length || pick.area.length > 0 : shownIn(j).length > 0,
  remote: j => !pick.remote || isRemote(j),
  field: j => !pick.field.length || pick.field.some(f => j.fields.includes(f)),
  season: j => !pick.season.length || pick.season.some(s => s === NO_SEASON ? !j.seasons.length : j.seasons.includes(s)),
  start: j => !pick.start || !j.starts.length || startsFrom(j, pick.start).length > 0,      // one that doesn't say when stays
  kind: j => !pick.kind.length || pick.kind.includes(j.kind),
  pay: j => !pick.pay || (hourly(j) || [0, 0])[1] >= pick.pay,
  fit: j => !pick.fit || !hasDetails() || verdict(j).state !== "no",
  inbox: j => !pick.inbox || inbox(j).length > 0 || shownAt(j.company).length > 0,
  offer: j => !pick.offer || (j.perks || []).includes("Can lead to a full-time offer"),
  housing: j => !pick.housing || (j.perks || []).some(x => /Housing|Relocation/.test(x)),
  only: j => !pick.only || (pick.only === "new" ? isNew(j) : closesSoon(j)),
};
const listed = j => !marks.hidden[j.id] && stillOpen(j), passes = (j, skip) => Object.keys(tests).every(k => k === skip || tests[k](j));
export const openNow = () => db.jobs.filter(j => listed(j) && !stale(j));
// Skip one test to count what choosing another of its options would show.
export const matching = skip => openNow().filter(j => passes(j, skip));
export const staleOnes = () => db.jobs.filter(j => listed(j) && stale(j) && passes(j));
export const hiddenJobs = () => db.jobs.filter(j => marks.hidden[j.id]);
export const filterCount = () => pick.area.length + pick.stop.length + pick.field.length + moreCount() + (pick.only ? 1 : 0);
export const moreCount = () => pick.season.length + pick.kind.length + ["start", "pay", "train", "remote", "inbox", "offer", "housing"].filter(k => pick[k]).length + (within() ? 1 : 0) + (pick.fit && hasDetails() ? 1 : 0);
export const clearFilters = () => Object.assign(pick, NOTHING());
export function toggle(name, value) { const i = pick[name].indexOf(value); if (i < 0) pick[name].push(value); else pick[name].splice(i, 1); }

const ORDER = { Winter: 0, Spring: 1, Summer: 2, Fall: 3 };
const rank = s => { const p = s.split(" "); return Number(p[p.length - 1]) * 10 + (p.length === 2 ? ORDER[p[0]] ?? 8 : 9); };
export const seasonsInUse = () => [...new Set([...db.jobs.flatMap(j => j.seasons), ...pick.season.filter(s => s !== NO_SEASON)])].sort((a, b) => rank(a) - rank(b));

// ---------- in what order ----------
const byNew = (a, b) => postedOn(b).localeCompare(postedOn(a)) || Boolean(b.posted) - Boolean(a.posted) || a.company.localeCompare(b.company) || a.title.localeCompare(b.title);
const top = j => (hourly(j) || [0, 0])[1];
// The order of the areas, with the Boston area before the rest of Massachusetts.
const firstArea = j => { if (isRemote(j)) return 9; const a = shownIn(j)[0] || Object.keys(j.near)[0]; return Object.keys(AREAS).indexOf(a) * 2 + (a === "ma" && !(j.spots.boston || []).length ? 1 : 0); };
const LEVELS = ["Fits you", "Nothing rules you out", "Check what they ask for", "Asks for something else"];
const level = j => { const v = verdict(j); return v.state === "no" ? 3 : v.check.length ? 2 : v.state === "yes" ? 0 : 1; };
// By the first day that counts. "Early June" comes after the days in June, and "Summer 2027" without a day after its last month.
const startOrder = j => { const s = startsFrom(j, pick.start)[0]; return !s ? "9999" : rightAway(j) ? "0" : dayKnown(s) ? (s[0] === s[1] ? s[1] : s[1].slice(0, 7) + "-32") : s[1].slice(0, 7) + "-99"; };
const cached = f => { const m = new Map(); return j => { if (!m.has(j)) m.set(j, f(j)); return m.get(j); }; };
export function sorted(jobs) {
  const sort = sortNow(), far = cached(near), lvl = cached(level), min = cached(quickest), area = cached(firstArea), when = cached(startOrder);
  const sure = (a, b) => Boolean(a.unsure) - Boolean(b.unsure);             // what nobody has seen on the employer's own page comes last
  const by = {
    new: byNew,
    place: (a, b) => area(a) - area(b) || sure(a, b) || (a.fields[0] === "Finance") - (b.fields[0] === "Finance") || byNew(a, b),
    near: (a, b) => far(a) - far(b) || area(a) - area(b) || byNew(a, b),
    train: (a, b) => min(a) - min(b) || far(a) - far(b) || area(a) - area(b) || byNew(a, b),
    best: (a, b) => lvl(a) - lvl(b) || sure(a, b) || (home() ? far(a) - far(b) : 0) || area(a) - area(b) || byNew(a, b),
    closing: (a, b) => (a.deadline || "9999").localeCompare(b.deadline || "9999") || byNew(a, b),
    start: (a, b) => when(a).localeCompare(when(b)) || sure(a, b) || byNew(a, b),
    pay: (a, b) => top(b) - top(a) || byNew(a, b),
    employer: (a, b) => a.company.localeCompare(b.company) || a.title.localeCompare(b.title),
  }[sort];
  return [...jobs].sort(by);
}
export function groupOf(j) {
  const sort = sortNow(), byArea = () => { if (isRemote(j)) return "Remote"; const a = shownIn(j)[0] || Object.keys(j.near)[0]; return a === "ma" && !(j.spots.boston || []).length ? "Farther out in Massachusetts" : a === "ma" ? "Boston area" : AREAS[a].name; };
  if (sort === "place") return byArea();
  if (sort === "employer") return j.company;
  if (sort === "start") {
    const s = startsFrom(j, pick.start)[0];
    return !s ? "No date given" : rightAway(j) ? "Right away" : dayKnown(s) ? monthYear(s[0].slice(0, 7)) : `${j.seasons.find(x => s[0].startsWith(x.slice(-4))) || s[0].slice(0, 4)}, ${/^\d+$/.test(j.seasons[0]) ? "season" : "day"} not given`;
  }
  if (sort === "pay") return j.pay ? "Pay listed" : "Pay not listed";
  if (sort === "best") return LEVELS[level(j)] + (me.visa && level(j) < 2 ? ", visa aside" : "");
  if (sort === "near") {
    const m = near(j);
    if (m > 999) return byArea();
    return m < .5 ? `In ${home() || "Boston"}` : m === 999 ? "Town not named" : m < 10 ? `Within 10 miles${home() ? " of " + home() : ""}` : m < 20 ? "10 to 20 miles" : m < 30 ? "20 to 30 miles" : "Farther out";
  }
  if (sort === "train") {
    const m = quickest(j);
    return m === 9999 ? (mine(j).length ? "No train there" : byArea()) : m <= 30 ? "Within 30 minutes" : m <= 60 ? "30 minutes to an hour" : "More than an hour";
  }
  if (sort === "closing") {
    if (!j.deadline) return "No closing date given";
    const d = daysFrom(j.deadline);
    return d <= 0 ? "Closing today" : d <= 7 ? "Closing within a week" : d <= 31 ? "Closing within a month" : "Closing later";
  }
  const d = -daysFrom(postedOn(j));
  return d <= 0 ? "Posted today" : d <= 7 ? "Past week" : d <= 31 ? "Past month" : d <= 92 ? "Past three months" : "Older";
}
// How many openings each place on the map has, with the other choices as they are.
export function counts() {
  const found = matching("place").filter(j => !isRemote(j)), out = new Map(), zips = new Map();
  for (const j of found) for (const a of Object.keys(j.near)) for (const p of placesIn(j, a)) out.set(p, (out.get(p) || 0) + 1);
  for (const s of pick.stop) if (!out.has(s)) out.set(s, 0);
  return { places: out, zips, areas: Object.fromEntries(Object.keys(AREAS).map(a => [a, found.filter(j => placesIn(j, a).length).length])) };
}
export const placeName = p => p === "New York City, NY" ? "New York City" : cityOf(p);
export { everything };
