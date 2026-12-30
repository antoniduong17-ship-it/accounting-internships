"use strict";

// ---------- small helpers ----------
const $ = id => document.getElementById(id);
// Everything from a job board goes in as text, never as HTML.
function el(tag, props, ...kids) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === false || v == null) continue;
    if (k === "class") node.className = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v === true ? "" : v);
  }
  node.append(...kids.flat(9).filter(k => k != null && k !== false && k !== ""));
  return node;
}
function icon(name) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg"), use = document.createElementNS(ns, "use");
  svg.setAttribute("class", "icon"); svg.setAttribute("aria-hidden", "true");
  use.setAttribute("href", "#i-" + name); svg.append(use);
  return svg;
}
const sr = text => el("span", { class: "sr" }, text);
const isLink = url => /^https:\/\//.test(url);
const away = href => ({ href, target: "_blank", rel: "noopener noreferrer" });
const plural = (n, word) => `${n.toLocaleString("en-US")} ${word}${n === 1 ? "" : "s"}`;
const HOUR = 36e5, DAY = 24 * HOUR;
const localDay = s => { const [y, m, d] = s.split("-").map(Number); return new Date(y, m - 1, d); };
const today = () => { const d = new Date(); d.setHours(0, 0, 0, 0); return d; };
const daysFrom = s => Math.round((localDay(s) - today()) / DAY);
function shortDate(s) {
  const d = localDay(s);
  // A closing date next month can be next year; only spell the year out when it could mislead.
  return d.toLocaleDateString("en-US", Math.abs(d - today()) > 300 * DAY ? { month: "short", year: "numeric" } : { month: "short", day: "numeric" });
}
function postedText(s) {
  const d = -daysFrom(s);
  return d <= 0 ? "today" : d === 1 ? "yesterday" : shortDate(s);
}
function ago(iso) {
  const min = Math.round((Date.now() - new Date(iso)) / 6e4);
  if (min < 1) return "just now";
  if (min < 60) return plural(min, "minute") + " ago";
  if (min < 48 * 60) return plural(Math.round(min / 60), "hour") + " ago";
  return plural(Math.round(min / 1440), "day") + " ago";
}
// A short stand-in for a posting's long id, for links that carry a list.
function shortId(id) {
  let h = 2166136261;
  for (let i = 0; i < id.length; i++) h = Math.imul(h ^ id.charCodeAt(i), 16777619);
  return (h >>> 0).toString(36);
}

// ---------- what this browser remembers ----------
const store = {
  get(key, fallback) { try { return JSON.parse(localStorage.getItem("ai:" + key)) ?? fallback; } catch { return fallback; } },
  set(key, value) { try { localStorage.setItem("ai:" + key, JSON.stringify(value)); } catch { /* private window */ } },
};
// Each mark keeps when it was made and a copy of the posting, so your list outlives the posting.
const marks = { saved: {}, applied: {}, hidden: {} };
for (const k in marks) {
  marks[k] = store.get(k, {});
  for (const id in marks[k]) if (typeof marks[k][id] === "number") marks[k][id] = { at: marks[k][id] };
}
// "New" means it arrived after your last visit. Reloads within half an hour are the same visit.
const visit = store.get("visit", {});
if (!visit.now || Date.now() - visit.now > HOUR / 2) visit.before = visit.now || null;
visit.now = Date.now();
store.set("visit", visit);

// ---------- places ----------
const AREAS = { boston: ["B", "Boston area"], mass: ["M", "Rest of Massachusetts", "Rest of Mass."], nyc: ["N", "New York City"], chicago: ["C", "Chicago"] };
let towns = {};              // every Massachusetts town: [latitude, longitude, trains that stop there]
const cityOf = place => place.replace(/, [A-Z]{2}$/, "");
const townOf = place => towns[/, MA$/.test(place) ? cityOf(place) : ""];
function milesTo(place) {
  const a = townOf(place), b = towns[pick.from], r = Math.PI / 180;
  if (!a || !b) return null;
  const h = Math.sin((b[0] - a[0]) * r / 2) ** 2 + Math.cos(a[0] * r) * Math.cos(b[0] * r) * Math.sin((b[1] - a[1]) * r / 2) ** 2;
  return 7917.5 * Math.asin(Math.sqrt(h));
}
const milesText = place => { const m = milesTo(place); return m == null || m < .5 ? "" : `${Math.round(m)} mi`; };
const byMiles = (a, b) => (milesTo(a) ?? 999) - (milesTo(b) ?? 999) || a.localeCompare(b);

// ---------- state ----------
const FIELDS = ["Tax", "Audit", "Accounting", "Advisory", "Finance"];
const KINDS = { firm: "Accounting firms", company: "Other companies" };
const VIEWS = { all: "Open", saved: "Saved", applied: "Applied", hidden: "Hidden" };
const ORDERS = ["place", "near", "new", "closing", "pay", "employer"];
const NO_SEASON = "none", MAX_STOPS = 12, PER_EMPLOYER = 4, PER_ASK = 10;
const SEASON_ORDER = { Winter: 0, Spring: 1, Summer: 2, Fall: 3 };
const LISTS = ["area", "stop", "field", "season", "kind"];
const NOTHING = () => ({ q: "", area: [], stop: [], field: [], season: [], kind: [], only: "", grad: "", train: false, visa: false });
const pick = { ...NOTHING(), sort: "place", view: "all", from: "Boston" };
let jobs = [], status = {}, known = new Set(), expanded = new Set(), lastLoad = 0, lastText = "", carried = null, arrived = 0;

// Someone who names their town wants what is near it, unless they had already picked an order.
function nearestFirst() { if (pick.from !== "Boston" && pick.sort === "place") pick.sort = "near"; }

function readAddress() {
  const p = new URLSearchParams(location.hash.slice(1));
  // A link that filters replaces the filters remembered from last time.
  const kept = store.get("pick", {}), old = [...LISTS, "q", "only", "sort", "view"].some(k => p.has(k)) ? {} : kept;
  const strings = v => Array.isArray(v) ? v.filter(x => typeof x === "string") : [];
  for (const k of LISTS) pick[k] = p.has(k) ? p.get(k).split("~").filter(Boolean) : strings(old[k]);
  pick.q = p.get("q") || "";
  pick.only = ["new", "soon"].includes(p.get("only")) ? p.get("only") : "";
  pick.view = p.get("view") in VIEWS ? p.get("view") : "all";
  const sort = p.get("sort") || old.sort, grad = p.get("grad") || kept.grad;
  pick.sort = ORDERS.includes(sort) ? sort : "place";
  // These are about you, so they are remembered but left out of the address.
  pick.grad = /^20\d\d-\d\d$/.test(grad) ? grad : "";
  pick.train = kept.train === true;
  pick.visa = kept.visa === true;
  pick.from = p.get("from") || kept.from || "Boston";
  if (p.has("from") && !p.has("sort")) nearestFirst();
  if (p.has("keep")) carried = p.get("keep");
}
function writeAddress() {
  const p = new URLSearchParams();
  for (const k of [...LISTS, "q", "only", "sort", "view"]) {
    const text = Array.isArray(pick[k]) ? pick[k].join("~") : pick[k];
    if (text && !(k === "sort" && text === "place") && !(k === "view" && text === "all")) p.set(k, text);
  }
  try { history.replaceState(null, "", String(p) ? "#" + p : location.pathname + location.search); } catch { /* too many in a row */ }
  const { area, stop, field, season, kind, sort, grad, train, visa, from } = pick;
  store.set("pick", { area, stop, field, season, kind, sort, grad, train, visa, from });
}

// ---------- filtering ----------
const isNew = j => Boolean(visit.before && new Date(j.firstSeen) > visit.before);
const stillOpen = j => !j.deadline || daysFrom(j.deadline) >= 0;
const closesSoon = j => Boolean(j.deadline) && daysFrom(j.deadline) >= 0 && daysFrom(j.deadline) <= 7;
const haystack = new WeakMap();
function textOf(j) {
  if (!haystack.has(j)) haystack.set(j, [j.title, j.company, ...j.places, ...Object.keys(j.spots).map(a => AREAS[a][1]), ...j.fields, ...j.seasons, j.setting, j.hours, j.standing, j.visa].join(" ").toLowerCase());
  return haystack.get(j);
}
// Where a posting is open in one area; with the train setting on, only the towns that have a station.
const spotsIn = (j, a) => (j.spots[a] || []).filter(p => !pick.train || /, (NY|IL)$/.test(p) || (townOf(p) || [])[2]);
// The areas a posting counts for right now. Choosing a town narrows its area to that town.
function areasShown(j) {
  const mine = Object.keys(AREAS).filter(a => spotsIn(j, a).length);
  if (!pick.area.length && !pick.stop.length) return mine;
  return mine.filter(a => {
    const stops = pick.stop.filter(s => s.startsWith(a + "/")).map(s => s.slice(a.length + 1));
    return stops.length ? stops.some(s => spotsIn(j, a).includes(s)) : pick.area.includes(a);
  });
}
// true or false when the posting says who it wants, null when it doesn't.
const fits = j => pick.grad && j.graduates && j.graduates.length ? pick.grad >= j.graduates[0] && (!j.graduates[1] || pick.grad <= j.graduates[1]) : null;
const tests = {
  q: j => pick.q.toLowerCase().split(/\s+/).every(w => textOf(j).includes(w)),
  place: j => areasShown(j).length > 0,
  field: j => !pick.field.length || pick.field.some(f => j.fields.includes(f)),
  season: j => !pick.season.length || pick.season.some(s => s === NO_SEASON ? !j.seasons.length : j.seasons.includes(s)),
  kind: j => !pick.kind.length || pick.kind.includes(j.kind),
  grad: j => fits(j) !== false,
  train: j => Object.keys(AREAS).some(a => spotsIn(j, a).length),
  visa: j => !pick.visa || !j.visa,
  only: j => !pick.only || (pick.only === "new" ? isNew(j) : closesSoon(j)),
};
// Postings on the list, plus saved and applied ones that have left it.
function everything() {
  const all = [...jobs], here = new Set(jobs.map(j => j.id));
  for (const name of ["saved", "applied"]) {
    for (const [id, mark] of Object.entries(marks[name])) if (!here.has(id) && mark.job) { here.add(id); all.push({ ...mark.job, gone: true }); }
  }
  return all;
}
const inView = (j, view) => view === "all" ? !j.gone && !marks.hidden[j.id] && stillOpen(j) : Boolean(marks[view][j.id]);
// Your own lists show everything on them; filters only apply to open postings.
// Skip one filter to count what choosing another of its options would show.
const matching = (skip, view = pick.view) => everything().filter(j => inView(j, view) && tests.q(j) && (view !== "all" || Object.keys(tests).every(k => k === skip || tests[k](j))));
const filterCount = () => pick.area.length + pick.stop.length + pick.field.length + pick.season.length + pick.kind.length + (pick.only ? 1 : 0) + (pick.grad ? 1 : 0) + (pick.train ? 1 : 0) + (pick.visa ? 1 : 0);

// ---------- order and groups ----------
const topPay = j => {
  const v = Math.max(...(j.pay.replace(/,/g, "").match(/[\d.]+/g) || [0]).map(Number));
  return { yr: v * 1000 / 2080, mo: v * 12 / 2080, wk: v / 40 }[j.pay.slice(-2)] || v;
};
const postedOn = j => j.posted || j.firstSeen.slice(0, 10);
const nearest = j => Math.min(...[...(j.spots.boston || []), ...(j.spots.mass || [])].map(p => milesTo(p) ?? 999), 9999);
const SORTS = {
  new: (a, b) => postedOn(b).localeCompare(postedOn(a)) || a.company.localeCompare(b.company) || a.title.localeCompare(b.title),
  place: (a, b) => (a.fields[0] === "Finance") - (b.fields[0] === "Finance") || SORTS.new(a, b),
  near: (a, b) => nearest(a) - nearest(b) || SORTS.new(a, b),
  closing: (a, b) => (a.deadline || "9999").localeCompare(b.deadline || "9999") || SORTS.new(a, b),
  pay: (a, b) => topPay(b) - topPay(a) || SORTS.new(a, b),
  employer: (a, b) => a.company.localeCompare(b.company) || a.title.localeCompare(b.title),
};
// [name, area]: the area gives a group its line color.
function groupOf(j) {
  const byArea = () => { const a = areasShown(j)[0] || Object.keys(AREAS).find(k => j.spots[k]); return [AREAS[a][1], a]; };
  if (pick.sort === "place") return byArea();
  if (pick.sort === "employer") return [j.company];
  if (pick.sort === "pay") return [j.pay ? "Pay listed" : "Pay not listed"];
  if (pick.sort === "near") {
    const m = nearest(j);
    if (m > 999) return byArea();
    const from = pick.from === "Boston" ? "downtown Boston" : pick.from;
    return [m < .5 ? `In ${pick.from}` : m < 10 ? `Within 10 miles of ${from}` : m < 20 ? "10 to 20 miles" : m < 30 ? "20 to 30 miles" : m === 999 ? "Town not listed" : "Farther"];
  }
  if (pick.sort === "closing") {
    if (!j.deadline) return ["No closing date given"];
    const d = daysFrom(j.deadline);
    return [d < 0 ? "Closed" : d <= 7 ? "Closing within a week" : d <= 31 ? "Closing within a month" : "Closing later"];
  }
  const d = -daysFrom(postedOn(j));
  return [d <= 0 ? "Today" : d <= 7 ? "Past week" : d <= 31 ? "Past month" : d <= 92 ? "Past three months" : "Older"];
}

// ---------- drawing the list ----------
const bullet = a => el("span", { class: "bullet", "data-area": a, title: AREAS[a][1], "aria-hidden": "true" }, AREAS[a][0]);
const NAMES = { start: "Starts", pay: "Pay", closes: "Closes", posted: "Posted", seen: "First seen" };
const cell = (column, ...kids) => el("div", { class: column }, el("span", { class: "label" }, NAMES[column] + " "), kids);
const blank = column => el("div", { class: column + " blank" }, el("span", { "aria-hidden": "true" }, "–"), sr(`${NAMES[column]}: not listed`));

// Towns in the group's own area by name, then a bullet for each other area, then a count of the rest.
function placesOf(job, own) {
  const areas = Object.keys(AREAS).filter(a => job.spots[a]).sort((a, b) => (b === own) - (a === own));
  const names = [...job.spots[areas[0]]].sort(byMiles), others = areas.slice(1), out = [];
  names.slice(0, 4).forEach((p, i) => out.push(el("span", { class: "town" }, !i && !own && bullet(areas[0]), cityOf(p),
    milesText(p) && [" ", el("small", null, milesText(p))], (i < Math.min(names.length, 4) - 1 || (names.length < 5 && others.length > 0)) && ","), " "));
  if (names.length > 4) out.push(`and ${names.length - 4} more towns `);
  if (others.length) out.push(el("span", { class: "town" }, own ? "also " : "", ...others.map(a => bullet(a)), sr(others.map(a => AREAS[a][1]).join(" and "))));
  const rest = job.places.length - Object.values(job.spots).reduce((n, list) => n + list.length, 0);
  if (rest > 0) out.push(el("span", { class: "rest", title: job.places.map(cityOf).join(", ") }, ` and ${rest} more`));
  return out;
}

function row(job, area) {
  const left = job.deadline ? daysFrom(job.deadline) : null;
  const link = away(job.url);
  const fit = fits(job);
  const mark = (name, on, off, glyph, word) => el("button", {
    type: "button", class: "mark", "data-key": `${name} ${job.id}`, "data-mark": name, "aria-pressed": String(Boolean(marks[name][job.id])),
    title: marks[name][job.id] ? on : off, "aria-label": `${marks[name][job.id] ? on : off}: ${job.title}, ${job.company}`,
    onclick: e => setMark(name, job, !e.detail),
  }, icon(glyph), el("span", { class: "word" }, word));
  // An en space, because unlike a margin it goes away when the tag starts a new line.
  const tag = (text, quiet, title) => ["\u2002", el("span", { class: "tag" + (quiet ? " quiet" : ""), title }, text)];
  // Who may apply, then hours and days. A class year says less than a graduation date, so it only stands in for one.
  const terms = [job.graduation && el("span", { class: fit ? "fits" : null }, fit && icon("done"), "Graduating " + job.graduation, fit && sr(", which fits your date")),
    ...[!job.graduation && job.standing, job.gpa && "GPA " + job.gpa, job.hours, job.setting, job.visa].filter(Boolean).map(text => el("span", null, text))].filter(Boolean);
  return el("li", { class: "job", "data-id": job.id },
    el("div", { class: "role" },
      el("h3", null, el("a", link, job.title),
        job.gone ? tag("No longer listed", true) : isNew(job) && tag("New"),
        job.short && tag("Short program", true, "A few days at the firm, not an internship"),
        !job.gone && -daysFrom(postedOn(job)) > 365 && tag("Old posting", true, "It has been up for more than a year, so ask whether it's still active"),
        marks.applied[job.id] && pick.view !== "applied" && tag("Applied", true)),
      el("p", { class: "who" }, el("b", null, job.company), " ", el("span", { class: "at" }, placesOf(job, area)))),
    job.seasons.length ? cell("start", job.seasons.join(", ")) : blank("start"),
    job.pay ? cell("pay", job.pay) : blank("pay"),
    job.deadline
      ? cell("closes", el("span", { class: left >= 0 && left <= 7 ? "soon" : null }, shortDate(job.deadline)),
          left <= 31 && [" ", el("small", null, left < 0 ? "closed" : left === 0 ? "today" : left === 1 ? "tomorrow" : `in ${left} days`)])
      : blank("closes"),
    job.posted ? cell("posted", el("span", { class: "day" }, postedText(job.posted)))
      : cell("seen", el("span", { class: "day" }, postedText(postedOn(job))), " ", el("small", { "aria-hidden": "true", title: "The posting gives no date" }, "first seen")),
    terms.length > 0 && el("p", { class: "terms" }, terms),
    el("div", { class: "acts" },
      // The same link as the title, so the Tab key stops at only one of them.
      el("a", { ...link, class: "open", tabindex: "-1", "aria-label": `Open posting: ${job.title}, ${job.company}` }, "Open posting", icon("out")),
      el("div", { class: "marks" },
        mark("saved", "Remove from saved", "Save", "save", marks.saved[job.id] ? "Saved" : "Save"),
        mark("applied", "Mark as not applied", "Mark as applied", "done", marks.applied[job.id] ? "Applied" : "Applied?"),
        mark("hidden", "Unhide", "Hide", "hide", marks.hidden[job.id] ? "Unhide" : "Hide"))));
}

const HEADINGS = [["pay", "Pay", "Sort by highest pay"], ["closing", "Closes", "Sort by closing date"], ["new", "Posted", "Sort by newest"]];
function drawList() {
  const found = matching().sort(SORTS[pick.sort]);
  const groups = new Map();
  for (const j of found) {
    const [name, area] = groupOf(j);
    if (!groups.has(name)) groups.set(name, { name, area, jobs: [] });
    groups.get(name).jobs.push(j);
  }
  const rank = g => pick.sort === "place" || pick.sort === "near" ? Object.keys(AREAS).indexOf(g.area) : 0;
  const out = [...groups.values()].sort((a, b) => rank(a) - rank(b)).map(group);
  // In the place order a posting shows once, so say how many more an area has further up.
  function group(g) {
    const above = pick.sort === "place" && pick.view === "all" && g.area ? found.filter(j => j.spots[g.area] && areasShown(j).includes(g.area)).length - g.jobs.length : 0;
    return el("section", { class: "group", "data-area": g.area },
      el("div", { class: "head" },
        el("h2", null, g.area && bullet(g.area), g.name, el("span", { class: "n" }, String(g.jobs.length))),
        el("span", null, "Starts"), HEADINGS.map(([sort, text, title]) => el("button", { type: "button", title, "data-key": `sort ${sort} ${g.name}`,
          "aria-pressed": String(pick.sort === sort), onclick: () => { pick.sort = pick.sort === sort ? "place" : sort; draw(); } }, text))),
      above > 0 && el("p", { class: "above" }, `${plural(above, "posting")} above ${above === 1 ? "is" : "are"} open here too. `,
        el("button", { type: "button", class: "link", "data-key": "just " + g.area, onclick: () => { pick.area = [g.area]; pick.stop = []; draw(); scrollTo(0, 0); } }, `Show only ${g.name}`)),
      rowsOf(g));
  }
  if (!found.length) out.push(emptyMessage());
  for (const [k, why] of [["grad", "for wanting another graduation date"], ["visa", "for not sponsoring a visa"]]) {
    const n = pick.view === "all" && pick[k] ? matching(k).length - found.length : 0;
    if (n) out.push(el("p", { class: "left-out" }, `${plural(n, "posting")} left out ${why}. `,
      el("button", { type: "button", class: "link", onclick: () => { pick[k] = NOTHING()[k]; draw(); } }, "Show all")));
  }
  $("list").replaceChildren(...out);
}
// One employer can post a job for every team. Show a few, then offer the rest.
function rowsOf(g) {
  const parts = [], fold = pick.sort !== "employer" && pick.view === "all" && !pick.q;
  const counts = new Map(), shown = new Map();
  for (const j of g.jobs) counts.set(j.company, (counts.get(j.company) || 0) + 1);
  let ul = el("ul"), finance = false;
  for (const j of g.jobs) {
    if (pick.sort === "place" && !finance && j.fields[0] === "Finance" && g.jobs[0].fields[0] !== "Finance") {
      finance = true; parts.push(ul, el("p", { class: "sub" }, "Finance roles and general programs that suit accounting students")); ul = el("ul");
    }
    const key = g.name + "|" + j.company, all = counts.get(j.company), n = (shown.get(j.company) || 0) + 1;
    shown.set(j.company, n);
    const folding = fold && all > PER_EMPLOYER + 1 && !expanded.has(key);
    if (folding && n > PER_EMPLOYER) continue;
    ul.append(row(j, g.area));
    if (folding && n === PER_EMPLOYER) {
      const next = g.jobs.filter(x => x.company === j.company)[PER_EMPLOYER];
      ul.append(el("li", { class: "more" }, el("button", { type: "button", class: "link", onclick: () => {
        expanded.add(key); drawList();
        document.querySelector(`[data-id="${CSS.escape(next.id)}"] h3 a`)?.focus({ preventScroll: true });
      } }, `Show ${all - PER_EMPLOYER} more from ${j.company}`)));
    }
  }
  parts.push(ul);
  return parts;
}
function emptyMessage() {
  const filtered = pick.view === "all" ? filterCount() || pick.q : pick.q;
  const [title, text] = filtered ? ["Nothing matches", "Try removing a filter or searching for something shorter."]
    : pick.view === "saved" ? ["Nothing saved yet", "Use the bookmark next to a posting to keep it here."]
    : pick.view === "applied" ? ["No applications marked yet", "Use the check mark next to a posting once you've applied."]
    : pick.view === "hidden" ? ["Nothing hidden", ""]
    : ["No open postings right now", "New ones appear here as employers add them."];
  return el("div", { class: "group empty" }, el("p", null, title), text && el("p", null, text),
    filtered && el("button", { type: "button", class: "link", onclick: clearFilters }, "Clear all filters"));
}

// ---------- drawing the rest ----------
function toggleIn(list, value) { const i = pick[list].indexOf(value); if (i < 0) pick[list].push(value); else pick[list].splice(i, 1); }
function drawMap() {
  const found = matching("place"), at = document.querySelector(".stops")?.scrollLeft;
  $("lines").replaceChildren(...Object.entries(AREAS).map(([a, [, name, brief]]) => {
    const counts = new Map(), n = found.filter(j => spotsIn(j, a).length).length;
    for (const j of found) for (const p of spotsIn(j, a)) counts.set(p, (counts.get(p) || 0) + 1);
    const chosen = pick.stop.filter(s => s.startsWith(a + "/")).map(s => s.slice(a.length + 1));
    for (const p of chosen) if (!counts.has(p)) counts.set(p, 0);
    let stops = [...counts.keys()].sort(byMiles);
    const all = stops.length, open = expanded.has("map " + a) || all <= MAX_STOPS + 1;
    if (!open) stops = stops.filter((p, i) => i < MAX_STOPS || chosen.includes(p));
    const town = a === "boston" || a === "mass";
    return el("div", { class: "line", "data-area": a },
      el("button", { type: "button", class: "area" + (n ? "" : " none"), "data-key": "area " + a, "aria-pressed": pick.area.includes(a) ? "true" : chosen.length ? "mixed" : "false", onclick: () => {
        pick.stop = pick.stop.filter(s => !s.startsWith(a + "/"));     // from one town to the whole area
        toggleIn("area", a);
        draw();
      } }, bullet(a), el("span", { class: "name" }, a === "nyc" ? ["New York", el("span", { class: "roomy" }, " City")] : [el("span", { class: brief ? "full" : null }, name), brief && el("span", { class: "brief" }, brief)]), el("span", { class: "n" }, String(n))),
      (town ? all > 0 : all > 1) && el("ul", { class: "stops" },
        stops.map(p => {
          const info = [milesText(p), town && townOf(p) && !townOf(p)[2] && "no train"].filter(Boolean).join(", ");
          return el("li", null, el("button", { type: "button", class: "stop", "data-key": "stop " + p, "aria-pressed": String(chosen.includes(p)),
            title: (townOf(p) || [])[2] ? `${cityOf(p)}: ${townOf(p)[2]}` : null,
            onclick: () => { toggleIn("stop", a + "/" + p); pick.area = pick.area.filter(x => x !== a); draw(); } },
            el("span", { class: "dot" }), el("span", { class: "name" }, cityOf(p), info && [" ", el("small", null, info)]), el("span", { class: "n" }, String(counts.get(p)))));
        }),
        !open && el("li", { class: "rest" }, el("button", { type: "button", class: "link", onclick: () => { expanded.add("map " + a); drawMap(); } }, `Show ${all - stops.length} more towns`))));
  }));
  $("train").checked = pick.train; $("visa").checked = pick.visa;
  // On a phone the towns scroll sideways: stay where you were, and never leave the one you chose out of sight.
  const strip = document.querySelector(".stops"), chosen = strip ? [...strip.querySelectorAll('.stop[aria-pressed="true"]')].map(b => b.getBoundingClientRect()) : [];
  if (!strip) return;
  strip.scrollLeft = at || 0;
  const box = strip.getBoundingClientRect(), left = r => r.left - box.left - strip.scrollLeft;
  if (chosen.length && !chosen.some(r => left(r) >= 0 && left(r) + r.width <= box.width)) strip.scrollLeft = chosen[0].left - box.left - (box.width - chosen[0].width) / 2;
}

function seasonsInUse() {
  const all = [...new Set([...jobs.flatMap(j => j.seasons), ...pick.season.filter(s => s !== NO_SEASON)])];
  const rank = s => { const p = s.split(" "); return Number(p[p.length - 1]) * 10 + (p.length === 2 ? SEASON_ORDER[p[0]] ?? 8 : 9); };
  return all.sort((a, b) => rank(a) - rank(b));
}
function drawMenu(name, label, options) {
  const has = { field: (j, v) => j.fields.includes(v), kind: (j, v) => j.kind === v, season: (j, v) => v === NO_SEASON ? !j.seasons.length : j.seasons.includes(v) }[name];
  const found = matching(name), menu = $("m-" + name), chosen = options.filter(([v]) => pick[name].includes(v));
  menu.querySelector("summary").replaceChildren(!chosen.length ? label : chosen.length === 1 ? chosen[0][1] : `${label} (${chosen.length})`, icon("down"));
  menu.classList.toggle("on", chosen.length > 0);
  menu.querySelector(".panel").replaceChildren(...options.map(([value, text]) => {
    const n = found.filter(j => has(j, value)).length, on = pick[name].includes(value);
    return el("label", { class: "check" + (n || on ? "" : " none") },
      el("input", { type: "checkbox", value, checked: on, "data-filter": name, "data-key": name + " " + value }), el("span", null, text), el("span", { class: "n" }, String(n)));
  }));
}
function graduationDates() {
  const out = [], now = new Date(), first = now.getFullYear() * 12 + now.getMonth();
  for (let m = first; m < first + 48; m++) if ([4, 7, 11].includes(m % 12)) out.push(`${Math.floor(m / 12)}-${String(m % 12 + 1).padStart(2, "0")}`);
  return pick.grad && !out.includes(pick.grad) ? [...out, pick.grad].sort() : out;
}
function drawTools() {
  drawMenu("field", "Work", FIELDS.map(f => [f, f]));
  drawMenu("season", "Starts", [...seasonsInUse().map(s => [s, /^\d+$/.test(s) ? s + ", season not given" : s]), [NO_SEASON, "Not given"]]);
  drawMenu("kind", "Employer", Object.entries(KINDS));
  $("grad").replaceChildren(el("option", { value: "" }, "Graduation date"), ...graduationDates().map(g =>
    el("option", { value: g, selected: g === pick.grad }, "Graduating " + localDay(g + "-01").toLocaleDateString("en-US", { month: "short", year: "numeric" }))));
  $("grad").closest(".box").classList.toggle("on", Boolean(pick.grad));
  const n = pick.field.length + pick.season.length + pick.kind.length + (pick.grad ? 1 : 0) + (narrow.matches ? pick.train + pick.visa : 0);
  $("toggle").textContent = n ? `Filters (${n})` : "Filters";
  $("toggle").classList.toggle("on", n > 0);
  $("done").textContent = `Show ${plural(matching().length, "posting")}`;
}

function drawChecked() {
  $("checked").textContent = status.checked ? `Checked ${narrow.matches ? ago(status.checked).replace(/ minutes?/, " min") : ago(status.checked)}.` : "";
  const late = status.checked && Date.now() - new Date(status.checked) > 3 * HOUR;
  $("notice").hidden = !late;
  if (late) $("notice").textContent = `The last check was ${ago(status.checked)}, so some postings may have closed since then.`;
}
function drawTop() {
  document.body.dataset.view = pick.view;
  const all = everything(), open = all.filter(j => inView(j, "all"));
  $("summary").replaceChildren(el("strong", null, `${open.length} open`), el("span", { class: "roomy" }, " around Boston and in New York City and Chicago,"),
    ` at ${plural(new Set(open.map(j => j.company)).size, "employer")}.`);
  const could = matching("only", "all");      // what a flag would show with the other choices as they are
  const flag = (name, n, text, more) => (n > 0 || pick.only === name) && el("button", { type: "button", class: "flag flag-" + name, "data-key": "flag " + name, "aria-pressed": String(pick.only === name), "aria-label": more && `${n} ${text}${more}`,
    onclick: () => { pick.only = pick.only === name ? "" : name; pick.view = "all"; draw(); } }, `${n} ${text}`, more && el("span", { class: "roomy" }, more));
  $("flags").replaceChildren(...[
    flag("new", could.filter(isNew).length, "new", " since your last visit"), flag("soon", could.filter(closesSoon).length, could.filter(closesSoon).length === 1 ? "closes within a week" : "close within a week"),
    pick.view === "all" && filterCount() > 0 && el("button", { type: "button", class: "flag flag-clear", "data-key": "clear", onclick: clearFilters }, "Clear ", el("span", { class: "roomy" }, "all "), "filters"),
  ].filter(Boolean));
  $("views").replaceChildren(...Object.entries(VIEWS).filter(([k]) => k !== "hidden" || pick.view === "hidden" || jobs.some(j => marks.hidden[j.id])).map(([k, label]) =>
    el("button", { type: "button", class: "view", "data-key": "view " + k, "aria-pressed": String(pick.view === k), onclick: () => { pick.view = k; draw(); } },
      label, " ", el("span", { class: "n" }, String(all.filter(j => inView(j, k)).length)))));
  drawChecked();
}
function drawExtras() {
  const mine = pick.view === "saved" || pick.view === "applied" ? everything().filter(j => inView(j, pick.view)) : [];
  const dated = mine.filter(j => pick.view === "saved" && j.deadline && daysFrom(j.deadline) >= 0 && !marks.applied[j.id]);
  const kids = [];
  if (carried && jobs.length) {
    const lists = readCarried(carried), n = lists.saved.length + lists.applied.length;
    kids.push(el("p", null, n ? `This link carries ${plural(n, "posting")} from another device.` : "This link's postings are no longer listed."),
      n > 0 && el("button", { type: "button", class: "button", onclick: () => {
        for (const name of ["saved", "applied"]) { for (const j of lists[name]) marks[name][j.id] = marks[name][j.id] || { at: Date.now(), job: copyOf(j) }; store.set(name, marks[name]); }
        carried = null; pick.view = lists.saved.length ? "saved" : "applied"; draw();
      } }, "Add them to this browser"),
      el("button", { type: "button", class: "button", onclick: () => { carried = null; draw(); } }, n ? "Not now" : "OK"));
  } else if (mine.length) {
    kids.push(el("button", { type: "button", class: "button", onclick: copyLink }, "Copy a link to open this list on another device"),
      dated.length > 0 && el("button", { type: "button", class: "button", onclick: () => saveCalendar(dated) }, `Add ${plural(dated.length, "closing date")} to a calendar`));
  }
  $("extras").hidden = !kids.length;
  $("extras").replaceChildren(...kids.filter(Boolean));
}
function drawSources() {
  // An employer with two boards gets one line.
  const rows = new Map();
  for (const b of Object.values(status.boards || {})) {
    const r = rows.get(b.name);
    rows.set(b.name, r ? { name: b.name, open: r.open + b.open, ok: r.ok > b.ok ? r.ok : b.ok, error: r.error && b.error } : { ...b });
  }
  const box = $("sources");
  box.querySelector("summary").textContent = `Employers checked (${rows.size})`;
  box.querySelector("ul").replaceChildren(...(box.open ? [...rows.values()].sort((a, b) => b.open - a.open || a.name.localeCompare(b.name)) : []).map(b => el("li", null, el("span", null, b.name),
    el("span", null, b.error ? (b.ok ? `Couldn't read it. Last read ${ago(b.ok)}` : "Couldn't read it yet") : b.ok ? `${b.open} open, ${ago(b.ok)}` : "Waiting for its first check"))));
  const maybe = (status.maybe || []).filter(m => isLink(m.url));
  $("maybe").hidden = !maybe.length;
  $("maybe").querySelector("summary").textContent = `Might also be open here (${maybe.length})`;
  $("maybe").querySelector("ul").replaceChildren(...maybe.map(m => el("li", null, el("span", null, el("a", { ...away(m.url) }, m.title), ", " + m.company), el("span", null, m.places.map(cityOf).join(", ")))));
}
// Employers to ask or look up by hand, in the places you've chosen.
const ASK = ["Openings found by hand", "Known to take interns", "Others whose job lists can't be read here"], askGroup = f => f.open ? 0 : f.takes ? 1 : 2;
function drawAsk() {
  const words = pick.q.toLowerCase().split(/\s+/), text = f => [f.name, f.note, ...f.places].join(" ").toLowerCase();
  const found = pick.view !== "all" ? [] : (status.ask || []).filter(f => isLink(f.url) && tests.place(f) && tests.kind(f) && tests.train(f) && words.every(w => text(f).includes(w)))
    .sort((a, b) => askGroup(a) - askGroup(b) || nearest(a) - nearest(b));
  const few = Math.max(PER_ASK, found.filter(f => f.open).length), open = expanded.has("ask") || found.length <= few + 2, shown = open ? found : found.slice(0, few), out = [];
  ASK.forEach((text, group) => {
    const some = shown.filter(f => askGroup(f) === group);
    if (some.length) out.push(el("p", { class: "sub" }, text), el("ul", null, some.map(f => {
      const areas = areasShown(f);
      return el("li", { class: "firm" },
        el("h3", null, el("a", away(f.url), f.name)),
        el("p", { class: "at" }, placesOf(f, areas.length === 1 && pick.area.length + pick.stop.length > 0 ? areas[0] : "")),
        el("p", null, f.note));
    })));
  });
  if (!open) out.push(el("p", { class: "more" }, el("button", { type: "button", class: "link", onclick: () => { expanded.add("ask"); drawAsk(); } }, `Show ${found.length - few} more`)));
  $("ask").hidden = !found.length;
  $("ask").querySelector(".n").textContent = found.length;
  $("ask").querySelector(".head + *").replaceChildren(...out);
  $("jump").hidden = !found.length;
  $("jump").textContent = found.length === 1 ? "1 employer to check yourself" : `${found.length} employers to check yourself`;
}
// Everything is redrawn on each change, so put the focus back where it was.
function draw() {
  const key = document.activeElement?.dataset?.key;
  writeAddress(); drawTop(); drawExtras(); drawMap(); drawTools(); drawList(); drawAsk();
  $("q").value = $("q").value.trim() === pick.q ? $("q").value : pick.q;
  $("sort").value = pick.sort;
  if (key && document.activeElement?.dataset?.key !== key) document.querySelector(`[data-key="${CSS.escape(key)}"]`)?.focus({ preventScroll: true });
}

// ---------- actions ----------
let toastTimer;
function toast(text, label, action) {
  clearTimeout(toastTimer);
  $("toast").replaceChildren(text, label ? el("button", { type: "button", onclick: e => { action(!e.detail); $("toast").hidden = true; } }, label) : "");
  $("toast").hidden = false;
  toastTimer = setTimeout(() => { $("toast").hidden = true; }, 7000);
}
const COPIED = "id title company url places spots fields kind seasons pay graduation graduates gpa standing visa hours setting short deadline posted firstSeen".split(" ");
const copyOf = job => Object.fromEntries(COPIED.filter(k => k in job).map(k => [k, job[k]]));
// A click made with a key or a screen reader, not a mouse or a finger, has no count: then the focus must not get lost.
function setMark(name, job, byKey, undoing) {
  const old = marks[name][job.id], here = () => document.querySelector(`[data-id="${CSS.escape(job.id)}"]`), row = [...document.querySelectorAll(".job")].indexOf(here());
  if (old) delete marks[name][job.id]; else marks[name][job.id] = { at: Date.now(), job: copyOf(job) };
  store.set(name, marks[name]);
  draw();
  const button = r => r && r.querySelector(`[data-mark="${name}"]`);
  if (here()) { if (undoing && byKey) button(here()).focus(); return; }
  if (byKey) (button([...document.querySelectorAll(".job")].slice(0, row + 1).pop()) || document.querySelector(`[data-key="view ${pick.view}"]`)).focus({ preventScroll: true });
  if (!undoing) toast(name === "hidden" ? (old ? "Posting is back in the list." : "Posting hidden.") : `Removed from ${VIEWS[name].toLowerCase()}.`, "Undo", byKey => setMark(name, job, byKey, true));
}
function clearFilters() { Object.assign(pick, NOTHING()); $("q").value = ""; draw(); $("q").focus({ preventScroll: true }); }

function readCarried(text) {
  const byShort = new Map(jobs.map(j => [shortId(j.id), j])), out = { saved: [], applied: [] };
  for (const part of text.split("*")) {
    const [name, ids] = part.split(".");
    if (name in out) out[name] = (ids || "").split("-").map(s => byShort.get(s)).filter(Boolean);
  }
  return out;
}
async function copyLink() {
  const ids = name => Object.keys(marks[name]).map(shortId).join("-");
  const link = `${location.origin}${location.pathname}#keep=saved.${ids("saved")}*applied.${ids("applied")}`;
  try { await navigator.clipboard.writeText(link); toast("Link copied. Open it on the other device."); }
  catch { prompt("Copy this link and open it on the other device:", link); }
}
function saveCalendar(list) {
  const safe = s => s.replace(/[\\;,]/g, "\\$&").replace(/\s+/g, " ");
  const stamp = new Date().toISOString().replace(/[-:]|\.\d+/g, "");
  const lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Accounting internships//EN", ...list.flatMap(j => [
    "BEGIN:VEVENT", `UID:${shortId(j.id)}@accounting-internships`, "DTSTAMP:" + stamp, "DTSTART;VALUE=DATE:" + j.deadline.replace(/-/g, ""),
    "SUMMARY:" + safe(`Last day to apply: ${j.title}, ${j.company}`), "URL:" + j.url, "DESCRIPTION:" + safe(j.url), "TRANSP:TRANSPARENT",
    "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:" + safe(`Apply: ${j.company}`), "TRIGGER:-P2D", "END:VALARM", "END:VEVENT"]), "END:VCALENDAR"];
  const url = URL.createObjectURL(new Blob([lines.map(l => l.replace(/(.{70})(?=.)/gu, "$1\r\n ")).join("\r\n") + "\r\n"], { type: "text/calendar" }));
  const a = el("a", { href: url, download: "closing-dates.ics" });
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1e4);
}

$("filters").addEventListener("change", e => {
  const name = e.target.dataset.filter;
  if (!name) return;
  pick[name] = [...document.querySelectorAll(`[data-filter="${name}"]:checked`)].map(i => i.value);
  draw();
});
$("grad").addEventListener("change", e => { pick.grad = e.target.value; draw(); });
$("q").addEventListener("input", e => { pick.q = e.target.value.trim(); draw(); });
$("sort").addEventListener("change", e => { pick.sort = e.target.value; draw(); });
$("from").addEventListener("change", e => { pick.from = e.target.value; nearestFirst(); draw(); });
for (const k of ["train", "visa"]) $(k).addEventListener("change", e => { pick[k] = e.target.checked; draw(); });
$("sources").addEventListener("toggle", drawSources);
$("skip").addEventListener("click", () => (document.querySelector(".job a") || document.querySelector("#list button, #ask a"))?.focus());
$("jump").addEventListener("click", () => { $("ask").scrollIntoView({ block: "start" }); $("ask").querySelector("a").focus({ preventScroll: true }); });
$("up").addEventListener("click", () => { scrollTo(0, 0); $("jump").focus({ preventScroll: true }); });
// On a phone the filters take the whole screen: start them at its top, and end with a button back to the postings.
const listTop = () => document.querySelector("main").getBoundingClientRect().top + scrollY;
$("toggle").addEventListener("click", () => {
  const open = $("toggle").getAttribute("aria-expanded") !== "true";
  $("toggle").setAttribute("aria-expanded", String(open));
  if (open && narrow.matches && scrollY < listTop()) scrollTo(0, listTop());
});
$("done").addEventListener("click", () => { $("toggle").setAttribute("aria-expanded", "false"); $("toggle").focus({ preventScroll: true }); scrollTo(0, listTop()); });
// On a phone, sorting and the settings around the line map move in with the filters.
const narrow = matchMedia("(max-width: 52rem)");
function settle() {
  const [from, checks, sort] = [".from", ".checks", ".sort"].map(c => document.querySelector(c));
  if (narrow.matches) { $("filters").prepend(sort); $("filters").append(from, checks, $("done")); }
  else { $("map").prepend(from); $("map").append(checks); $("filters").after(sort); }
}
narrow.addListener(() => { settle(); drawChecked(); }); settle();
// Menus close when you click elsewhere, open another or press Escape.
const menus = [...document.querySelectorAll(".menu")];
document.addEventListener("click", e => { for (const m of menus) if (m.open && !m.contains(e.target)) m.open = false; });
addEventListener("keydown", e => {
  const open = menus.find(m => m.open);
  if (e.key === "Escape" && open) { open.open = false; open.querySelector("summary").focus(); }
  if (e.key === "/" && !/^(INPUT|SELECT|TEXTAREA)$/.test(document.activeElement.tagName)) { e.preventDefault(); $("q").focus(); }
});
addEventListener("hashchange", () => { readAddress(); $("q").value = pick.q; drawFrom(); draw(); });

// ---------- data ----------
function drawFrom() {
  if (!towns[pick.from]) pick.from = "Boston";
  const names = Object.keys(towns).filter(t => t !== "Boston");
  $("from").replaceChildren(el("option", { value: "Boston" }, "Downtown Boston"), ...names.map(t => el("option", { value: t, selected: t === pick.from }, t)));
}
async function load() {
  lastLoad = Date.now();
  const get = async path => { const r = await fetch(path, { cache: "no-cache" }); if (!r.ok) throw new Error(r.status); return r.text(); };
  const [list, state, places] = await Promise.allSettled([get("data/jobs.json"), get("data/status.json"), Object.keys(towns).length ? "" : get("towns.json")]);
  if (list.status === "rejected") {
    if (!jobs.length) $("summary").textContent = "The postings didn't load. Check your connection and reload the page.";
    return;
  }
  status = state.status === "fulfilled" ? JSON.parse(state.value) : status;
  if (places.status === "fulfilled" && places.value) { towns = JSON.parse(places.value); drawFrom(); }
  if (list.value === lastText) { drawChecked(); drawSources(); drawAsk(); return; }
  lastText = list.value;
  jobs = JSON.parse(list.value).jobs.filter(j => isLink(j.url) && j.spots);
  // Keep the copies of saved and applied postings up to date while the postings are still listed.
  for (const name of ["saved", "applied"]) {
    for (const j of jobs) if (marks[name][j.id]) marks[name][j.id].job = copyOf(j);
    store.set(name, marks[name]);
  }
  const fresh = known.size ? jobs.filter(j => !known.has(j.id) && !marks.hidden[j.id]).length : 0;
  known = new Set(jobs.map(j => j.id));
  draw(); drawSources();
  if (fresh) {
    toast(`${plural(fresh, "new posting")} just came in.`);
    if (document.hidden) { arrived += fresh; document.title = `(${arrived}) Accounting internships`; }
  }
}
readAddress();
$("q").value = pick.q;
load();
// Pick up new postings while the page is open, and count them in the tab's title while you're away.
document.addEventListener("visibilitychange", () => {
  if (document.hidden) return;
  arrived = 0; document.title = "Accounting internships";
  if (Date.now() - lastLoad > 5 * 6e4) load();
});
setInterval(() => { drawChecked(); if (Date.now() - lastLoad > 10 * 6e4) load(); }, 6e4);
