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
  node.append(...kids.flat().filter(k => k != null && k !== false));
  return node;
}
function icon(name) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg"), use = document.createElementNS(ns, "use");
  svg.setAttribute("class", "icon"); svg.setAttribute("aria-hidden", "true");
  use.setAttribute("href", "#i-" + name); svg.append(use);
  return svg;
}
const plural = (n, word) => `${n.toLocaleString("en-US")} ${word}${n === 1 ? "" : "s"}`;
const HOUR = 36e5, DAY = 24 * HOUR;
const localDay = s => { const [y, m, d] = s.split("-").map(Number); return new Date(y, m - 1, d); };
const today = () => { const d = new Date(); d.setHours(0, 0, 0, 0); return d; };
const daysFrom = s => Math.round((localDay(s) - today()) / DAY);
function shortDate(s) {
  const d = localDay(s);
  const opts = { month: "short", day: "numeric" };
  // A closing date next month can be next year; only spell the year out when it could mislead.
  return Math.abs(d - today()) > 300 * DAY ? d.toLocaleDateString("en-US", { month: "short", year: "numeric" }) : d.toLocaleDateString("en-US", opts);
}
function ago(iso) {
  const min = Math.round((Date.now() - new Date(iso)) / 6e4);
  if (min < 1) return "just now";
  if (min < 60) return plural(min, "minute") + " ago";
  if (min < 48 * 60) return plural(Math.round(min / 60), "hour") + " ago";
  return plural(Math.round(min / 1440), "day") + " ago";
}

// ---------- what this browser remembers ----------
const store = {
  get(key, fallback) { try { return JSON.parse(localStorage.getItem("ai:" + key)) ?? fallback; } catch { return fallback; } },
  set(key, value) { try { localStorage.setItem("ai:" + key, JSON.stringify(value)); } catch { /* private window */ } },
};
const marks = { saved: {}, applied: {}, hidden: {} };
for (const k in marks) marks[k] = store.get(k, {});
// "New" means it arrived after your last visit. Reloads within half an hour are the same visit.
const visit = store.get("visit", {});
if (!visit.now || Date.now() - visit.now > HOUR / 2) { visit.before = visit.now || null; }
visit.now = Date.now();
store.set("visit", visit);
const isNew = job => Boolean(visit.before && new Date(job.firstSeen) > visit.before);

// ---------- places ----------
const STATES = { AL: "Alabama", AK: "Alaska", AZ: "Arizona", AR: "Arkansas", CA: "California", CO: "Colorado", CT: "Connecticut", DE: "Delaware", DC: "Washington, DC", FL: "Florida", GA: "Georgia", HI: "Hawaii", ID: "Idaho", IL: "Illinois", IN: "Indiana", IA: "Iowa", KS: "Kansas", KY: "Kentucky", LA: "Louisiana", ME: "Maine", MD: "Maryland", MA: "Massachusetts", MI: "Michigan", MN: "Minnesota", MS: "Mississippi", MO: "Missouri", MT: "Montana", NE: "Nebraska", NV: "Nevada", NH: "New Hampshire", NJ: "New Jersey", NM: "New Mexico", NY: "New York", NC: "North Carolina", ND: "North Dakota", OH: "Ohio", OK: "Oklahoma", OR: "Oregon", PA: "Pennsylvania", PR: "Puerto Rico", RI: "Rhode Island", SC: "South Carolina", SD: "South Dakota", TN: "Tennessee", TX: "Texas", UT: "Utah", VT: "Vermont", VA: "Virginia", WA: "Washington", WV: "West Virginia", WI: "Wisconsin", WY: "Wyoming" };
const REGIONS = {
  "New England": "CT ME MA NH RI VT", "Mid-Atlantic": "DE DC MD NJ NY PA", "South": "AL AR FL GA KY LA MS NC OK SC TN TX VA WV PR",
  "Midwest": "IL IN IA KS MI MN MO NE ND OH SD WI", "West": "AK AZ CA CO HI ID MT NV NM OR UT WA WY",
};
for (const k in REGIONS) REGIONS[k] = REGIONS[k].split(" ");

// ---------- state ----------
const FIELDS = ["Tax", "Audit", "Accounting", "Advisory"];
const KINDS = { firm: "Accounting firms", company: "Other companies" };
const VIEWS = { all: "Open", saved: "Saved", applied: "Applied", hidden: "Hidden" };
const NO_SEASON = "none";
const SEASON_ORDER = { Winter: 0, Spring: 1, Summer: 2, Fall: 3 };
let jobs = [], status = {}, expanded = new Set(), lastLoad = 0;
const pick = { q: "", field: [], season: [], kind: [], place: "", sort: "new", view: "all" };

function readAddress() {
  const p = new URLSearchParams(location.hash.slice(1));
  for (const k of ["field", "season", "kind"]) pick[k] = (p.get(k) || "").split("~").filter(Boolean);
  for (const k of ["q", "place"]) pick[k] = p.get(k) || "";
  pick.sort = ["closing", "pay", "employer"].includes(p.get("sort")) ? p.get("sort") : "new";
  pick.view = p.get("view") in VIEWS ? p.get("view") : "all";
}
function writeAddress() {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(pick)) {
    const text = Array.isArray(v) ? v.join("~") : v;
    if (text && !(k === "sort" && v === "new") && !(k === "view" && v === "all")) p.set(k, text);
  }
  history.replaceState(null, "", String(p) ? "#" + p : location.pathname + location.search);
}

// ---------- filtering ----------
const haystack = new WeakMap();
function textOf(job) {
  if (!haystack.has(job)) haystack.set(job, [job.title, job.company, ...job.places, ...job.states.map(s => STATES[s]), ...job.fields, ...job.seasons].join(" ").toLowerCase());
  return haystack.get(job);
}
const tests = {
  q: j => pick.q.toLowerCase().split(/\s+/).every(w => textOf(j).includes(w)),
  field: j => !pick.field.length || pick.field.some(f => j.fields.includes(f)),
  season: j => !pick.season.length || pick.season.some(s => s === NO_SEASON ? !j.seasons.length : j.seasons.includes(s)),
  kind: j => !pick.kind.length || pick.kind.includes(j.kind),
  place: j => !pick.place || (pick.place === "remote" ? j.remote : pick.place in REGIONS ? j.states.some(s => REGIONS[pick.place].includes(s)) : j.states.includes(pick.place)),
};
const stillOpen = j => !j.deadline || daysFrom(j.deadline) >= 0;
function inView(j) {
  if (pick.view === "all") return !marks.hidden[j.id] && stillOpen(j);
  return Boolean(marks[pick.view][j.id]);
}
// Skip one filter to count what choosing another of its options would show.
const matching = skip => jobs.filter(j => inView(j) && Object.keys(tests).every(k => k === skip || tests[k](j)));

const topPay = j => { const n = (j.pay.match(/[\d.]+/g) || [0]).map(Number); const v = Math.max(...n); return j.pay.endsWith("/yr") ? v * 1000 / 2080 : v; };
const postedOn = j => j.posted || j.firstSeen.slice(0, 10);
const SORTS = {
  new: (a, b) => postedOn(b).localeCompare(postedOn(a)) || a.company.localeCompare(b.company) || a.title.localeCompare(b.title),
  closing: (a, b) => (a.deadline || "9999").localeCompare(b.deadline || "9999") || SORTS.new(a, b),
  pay: (a, b) => topPay(b) - topPay(a) || SORTS.new(a, b),
  employer: (a, b) => a.company.localeCompare(b.company) || a.title.localeCompare(b.title) || (a.places[0] || "").localeCompare(b.places[0] || ""),
};
function groupOf(j) {
  if (pick.sort === "employer") return j.company;
  if (pick.sort === "pay") return j.pay ? "Pay listed" : "Pay not listed";
  if (pick.sort === "closing") {
    if (!j.deadline) return "No closing date given";
    const d = daysFrom(j.deadline);
    return d < 0 ? "Closed" : d <= 7 ? "Closing within a week" : d <= 31 ? "Closing within a month" : "Closing later";
  }
  const d = -daysFrom(postedOn(j));
  return d <= 0 ? "Today" : d <= 7 ? "Past week" : d <= 31 ? "Past month" : d <= 92 ? "Past three months" : "Older";
}

// ---------- drawing ----------
function row(job) {
  const left = job.deadline ? daysFrom(job.deadline) : null;
  const link = { href: job.url, target: "_blank", rel: "noopener noreferrer" };
  const where = job.places.length > 3 ? job.places.slice(0, 3).join("; ") + ` and ${job.places.length - 3} more` : job.places.join("; ");
  const mark = (name, on, off, glyph) => el("button", {
    type: "button", class: "mark", "data-mark": name, "aria-pressed": String(Boolean(marks[name][job.id])),
    title: marks[name][job.id] ? on : off, "aria-label": `${marks[name][job.id] ? on : off}: ${job.title}, ${job.company}`,
    onclick: () => setMark(name, job),
  }, icon(glyph));
  return el("li", { class: "job", "data-id": job.id },
    el("div", { class: "date" }, shortDate(postedOn(job))),
    el("div", { class: "role" },
      el("h3", null, el("a", link, job.title), isNew(job) && el("span", { class: "new" }, "New")),
      el("p", { title: job.places.length > 3 ? job.places.join("; ") : null }, el("b", null, job.company), where && ", " + where),
      job.graduation && el("p", null, "For students graduating " + job.graduation)),
    job.seasons.length ? el("div", { class: "start" }, job.seasons.join(", ")) : blank("start"),
    job.pay ? el("div", { class: "pay" }, job.pay) : blank("pay"),
    job.deadline
      ? el("div", { class: "closes" + (left <= 7 ? " soon" : "") }, shortDate(job.deadline),
          left <= 31 && el("small", null, left < 0 ? "closed" : left === 0 ? "today" : left === 1 ? "tomorrow" : `in ${left} days`))
      : blank("closes"),
    el("div", { class: "acts" },
      el("a", { ...link, class: "open", "aria-label": `Open posting: ${job.title}, ${job.company}` }, "Open posting", icon("out")),
      el("div", { class: "marks" },
        mark("saved", "Remove from saved", "Save", "save"),
        mark("applied", "Mark as not applied", "Mark as applied", "done"),
        mark("hidden", "Stop hiding", "Hide", "hide"))));
}

function blank(column) {
  return el("div", { class: column + " blank" }, el("span", { "aria-hidden": "true" }, "–"), el("span", { class: "sr" }, "not listed"));
}

const PER_EMPLOYER = 4;
function drawList() {
  const found = matching().sort(SORTS[pick.sort]);
  const groups = new Map();
  for (const j of found) {
    const g = groupOf(j);
    if (!groups.has(g)) groups.set(g, []);
    groups.get(g).push(j);
  }
  const out = [];
  for (const [name, list] of groups) {
    out.push(el("h2", { class: "group" }, name, el("span", null, String(list.length))));
    const ul = el("ul");
    // One employer can post the same job in 20 cities. Show a few, then offer the rest.
    const fold = pick.sort !== "employer" && pick.view === "all" && !pick.q;
    const byEmployer = Map.groupBy ? Map.groupBy(list, j => j.company) : list.reduce((m, j) => m.set(j.company, [...(m.get(j.company) || []), j]), new Map());
    const shown = new Map();
    for (const j of list) {
      const all = byEmployer.get(j.company), key = name + "|" + j.company, n = (shown.get(j.company) || 0) + 1;
      shown.set(j.company, n);
      const folding = fold && all.length > PER_EMPLOYER + 1 && !expanded.has(key);
      if (folding && n > PER_EMPLOYER) continue;
      ul.append(row(j));
      if (folding && n === PER_EMPLOYER) {
        ul.append(el("li", { class: "more" }, el("button", { type: "button", onclick: () => {
          expanded.add(key); drawList();
          document.querySelector(`[data-id="${CSS.escape(all[PER_EMPLOYER].id)}"] h3 a`)?.focus({ preventScroll: true });
        } }, `Show ${all.length - PER_EMPLOYER} more from ${j.company}`)));
      }
    }
    out.push(ul);
  }
  if (!found.length) out.push(emptyMessage());
  $("list").replaceChildren(...out);
}
function emptyMessage() {
  const filtered = filterCount() || pick.q;
  const [title, text] = filtered ? ["Nothing matches those filters", "Try removing one, or search for an employer or a state."]
    : pick.view === "saved" ? ["Nothing saved yet", "Use the bookmark next to a posting to keep it here."]
    : pick.view === "applied" ? ["No applications marked yet", "Use the check mark next to a posting once you've applied."]
    : pick.view === "hidden" ? ["Nothing hidden", ""]
    : ["No open postings right now", "New ones appear here as employers add them."];
  return el("div", { class: "empty" }, el("p", null, title), text && el("p", null, text),
    filtered && el("button", { type: "button", class: "plain", onclick: clearFilters }, "Clear filters"));
}

function seasonsInUse() {
  const all = [...new Set([...jobs.flatMap(j => j.seasons), ...pick.season.filter(s => s !== NO_SEASON)])];
  const rank = s => { const p = s.split(" "); return Number(p[p.length - 1]) * 10 + (p.length === 2 ? SEASON_ORDER[p[0]] ?? 8 : 9); };
  return all.sort((a, b) => rank(a) - rank(b));
}
function drawChecks(id, name, options) {
  const found = matching(name);
  const has = { field: (j, v) => j.fields.includes(v), kind: (j, v) => j.kind === v, season: (j, v) => v === NO_SEASON ? !j.seasons.length : j.seasons.includes(v) }[name];
  $(id).replaceChildren(...options.map(([value, label]) => {
    const n = found.filter(j => has(j, value)).length, on = pick[name].includes(value);
    return el("label", { class: "check" + (n || on ? "" : " none") },
      el("input", { type: "checkbox", value, checked: on, "data-filter": name }), label, el("span", { class: "n" }, String(n)));
  }));
}
function drawFilters() {
  const focus = document.activeElement?.dataset?.filter && [document.activeElement.dataset.filter, document.activeElement.value];
  drawChecks("f-field", "field", FIELDS.map(f => [f, f]));
  drawChecks("f-kind", "kind", Object.entries(KINDS));
  drawChecks("f-season", "season", [...seasonsInUse().map(s => [s, /^\d+$/.test(s) ? s + ", season not listed" : s]), [NO_SEASON, "Not listed"]]);
  if (focus) document.querySelector(`[data-filter="${focus[0]}"][value="${CSS.escape(focus[1])}"]`)?.focus();

  const found = matching("place"), count = codes => found.filter(j => j.states.some(s => codes.includes(s))).length;
  const option = (value, label, n) => el("option", { value, selected: pick.place === value }, n == null ? label : `${label} (${n})`);
  const states = Object.keys(STATES).filter(s => count([s]) || pick.place === s).sort((a, b) => STATES[a].localeCompare(STATES[b]));
  $("f-place").replaceChildren(option("", "Anywhere in the US"), option("remote", "Remote", found.filter(j => j.remote).length),
    el("optgroup", { label: "Regions" }, Object.keys(REGIONS).map(r => option(r, r, count(REGIONS[r])))),
    el("optgroup", { label: "States" }, states.map(s => option(s, STATES[s], count([s])))));

  const n = filterCount();
  $("clear").hidden = !n;
  $("toggle").textContent = n ? `Filters (${n})` : "Filters";
}
const filterCount = () => pick.field.length + pick.season.length + pick.kind.length + (pick.place ? 1 : 0);

function drawTop() {
  const open = jobs.filter(j => stillOpen(j) && !marks.hidden[j.id]);
  const fresh = open.filter(isNew).length;
  $("summary").replaceChildren(el("strong", null, plural(open.length, "open posting")), ` at ${plural(new Set(open.map(j => j.company)).size, "employer")}.`,
    fresh ? ` ${fresh} new since your last visit.` : "", status.checked ? ` Checked ${ago(status.checked)}.` : "");
  const late = status.checked && Date.now() - new Date(status.checked) > 3 * HOUR;
  $("notice").hidden = !late;
  if (late) $("notice").textContent = `The last check was ${ago(status.checked)}, so some postings may have closed since then.`;
  $("views").replaceChildren(...Object.entries(VIEWS).filter(([k]) => k !== "hidden" || pick.view === "hidden" || jobs.some(j => marks.hidden[j.id])).map(([k, label]) => {
    const n = k === "all" ? open.length : jobs.filter(j => marks[k][j.id]).length;
    return el("button", { type: "button", class: "view", "data-view": k, "aria-pressed": String(pick.view === k), onclick: () => { pick.view = k; draw(); document.querySelector(`[data-view="${k}"]`)?.focus(); } }, `${label} (${n})`);
  }));
}
function drawSources() {
  const rows = Object.values(status.boards || {}).sort((a, b) => a.name.localeCompare(b.name));
  $("sources-title").textContent = `Employers checked (${rows.length})`;
  $("sources").replaceChildren(...rows.map(b => el("li", null, el("span", null, b.name),
    el("span", null, b.error ? (b.ok ? `Couldn't read it. Last read ${ago(b.ok)}` : "Couldn't read it yet") : b.ok ? `${b.open} open, ${ago(b.ok)}` : "Waiting for its first check"))));
}
function draw() { writeAddress(); drawTop(); drawFilters(); drawList(); }

// ---------- actions ----------
let toastTimer;
function toast(text, undo) {
  clearTimeout(toastTimer);
  $("toast").replaceChildren(text, el("button", { type: "button", onclick: () => { undo(); $("toast").hidden = true; } }, "Undo"));
  $("toast").hidden = false;
  toastTimer = setTimeout(() => { $("toast").hidden = true; }, 7000);
}
function setMark(name, job, quiet) {
  const on = !marks[name][job.id];
  if (on) marks[name][job.id] = Date.now(); else delete marks[name][job.id];
  store.set(name, marks[name]);
  drawTop(); drawFilters(); drawList();
  const again = document.querySelector(`[data-id="${CSS.escape(job.id)}"] [data-mark="${name}"]`);
  if (again) again.focus({ preventScroll: true });
  if (!quiet && !again) toast(name === "hidden" ? (on ? "Posting hidden." : "Posting is back in the list.") : `Removed from ${VIEWS[name].toLowerCase()}.`, () => setMark(name, job, true));
}
function clearFilters() {
  Object.assign(pick, { q: "", field: [], season: [], kind: [], place: "" });
  $("q").value = ""; draw(); $("q").focus();
}

$("filters").addEventListener("change", e => {
  const name = e.target.dataset.filter;
  if (name) pick[name] = [...document.querySelectorAll(`[data-filter="${name}"]:checked`)].map(i => i.value);
  else if (e.target.id === "f-place") pick.place = e.target.value;
  draw();
});
$("filters").addEventListener("submit", e => e.preventDefault());
$("q").addEventListener("input", e => { pick.q = e.target.value.trim(); draw(); });
$("sort").addEventListener("change", e => { pick.sort = e.target.value; draw(); });
$("clear").addEventListener("click", clearFilters);
$("toggle").addEventListener("click", e => e.currentTarget.setAttribute("aria-expanded", String(e.currentTarget.getAttribute("aria-expanded") !== "true")));
addEventListener("hashchange", () => { readAddress(); $("q").value = pick.q; $("sort").value = pick.sort; draw(); });
addEventListener("keydown", e => {
  if (e.key === "/" && !/^(INPUT|SELECT|TEXTAREA)$/.test(document.activeElement.tagName)) { e.preventDefault(); $("q").focus(); }
});

const DIRECT = [["Deloitte", "https://apply.deloitte.com/"], ["EY", "https://careers.ey.com/"], ["KPMG", "https://www.kpmguscareers.com/"]];
$("direct").append(...DIRECT.flatMap(([name, href], i) => [i ? (i === DIRECT.length - 1 ? " and " : ", ") : "", el("a", { href, target: "_blank", rel: "noopener noreferrer" }, name)]));

// ---------- data ----------
async function load() {
  lastLoad = Date.now();
  const get = async name => { const r = await fetch(`data/${name}.json`, { cache: "no-cache" }); if (!r.ok) throw new Error(r.status); return r.json(); };
  const [list, state] = await Promise.allSettled([get("jobs"), get("status")]);
  if (list.status === "rejected") {
    if (!jobs.length) { $("summary").textContent = "The postings didn't load. Check your connection and reload the page."; }
    return;
  }
  jobs = list.value.jobs.filter(j => /^https:\/\//.test(j.url));
  status = state.status === "fulfilled" ? state.value : {};
  draw(); drawSources();
}
readAddress();
$("q").value = pick.q; $("sort").value = pick.sort;
load();
// Pick up new postings when you come back to a tab you left open.
document.addEventListener("visibilitychange", () => { if (!document.hidden && Date.now() - lastLoad > 5 * 6e4) load(); });
setInterval(() => { if (jobs.length) drawTop(); }, 6e4);
