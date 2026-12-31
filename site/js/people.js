// People to meet: firms to write to, events, programs, groups, and messages that work.
import { $, el, fill, icon, sr, away, isLink, plural, daysFrom, shortDate, monthYear, localDay, isoDay, dayText, saveCalendar } from "./util.js?v=dev";
import { db, home, AREAS, employer, namesOf, shownAt, stillOpen, stale, opensText, areaOf, near, tidy, known } from "./data.js?v=dev";
import { pick, toggle, placeName } from "./filters.js?v=dev";
import { logo, bullet, tag, placesText, contactBits } from "./parts.js?v=dev";
import { TEMPLATES, compose, lastWrote } from "./write.js?v=dev";
import { classYear, CLASSES } from "./match.js?v=dev";
import { opensPart, openAbout, nextOpening, remind, suggestLink } from "./ask.js?v=dev";
import { knownTab } from "./known.js?v=dev";

export const TABS = { firms: "Firms", known: "Your contacts", opens: "Opening dates", events: "Events", programs: "Programs", messages: "Messages" };
export const show = { tab: "firms", q: "", inbox: false, takes: false, small: false, all: false };
let act = {};
export const wire = actions => { act = actions; };

// ---------- firms ----------
const spotsOf = places => { const out = {}; for (const p of places) (out[areaOf(p) === "ma" ? "boston" : areaOf(p)] ||= []).push(p); return out; };
let cache = null;
export const forget = () => { cache = null; };
export function firms() {
  if (cache) return cache;
  const all = new Map();
  for (const f of db.status.ask || []) if (isLink(f.url)) all.set(f.name, { name: f.name, kind: f.kind, places: f.places, spots: f.spots, note: f.note, url: f.url, takes: f.takes || f.open });
  for (const [name, e] of Object.entries(db.employers)) {
    if (!(e.offices || []).length) continue;
    const old = all.get(name), places = [...new Set([...(old ? old.places : []), ...e.offices])];
    all.set(name, { kind: "firm", takes: Boolean(e.takes), url: e.page || e.students || e.site, ...old, name, places, spots: old && !e.offices.length ? old.spots : spotsOf(places) });
  }
  const open = new Map();
  for (const j of db.jobs) if (stillOpen(j) && !stale(j)) open.set(j.company, (open.get(j.company) || 0) + 1);
  cache = [...all.values()].map(f => ({ ...f, e: employer(f.name), n: open.get(f.name) || 0 })).filter(f => f.url).map(tidy);
  return cache;
}
const hasBox = f => (f.e.email || []).length > 0 || shownAt(f.name).length > 0;
const inArea = f => !pick.area.length && !pick.stop.length || Object.keys(f.near).some(a => pick.area.includes(a)) || pick.stop.some(s => f.places.includes(s));
function firmsShown() {
  const words = show.q.toLowerCase().split(/\s+/).filter(Boolean), text = f => [...namesOf(f.name), f.note, f.e.note, f.e.about, ...f.places].join(" ").toLowerCase();
  const rank = f => (f.takes ? 0 : 1) + (hasBox(f) ? 0 : 1);
  return firms().filter(f => inArea(f) && (!show.inbox || hasBox(f)) && (!show.takes || f.takes) && (!show.small || f.e.phone) && words.every(w => text(f).includes(w)))
    .sort((a, b) => home() && (!pick.area.length || pick.area.includes("ma")) ? near(a) - near(b) || rank(a) - rank(b) : rank(a) - rank(b) || a.name.localeCompare(b.name));
}
export const firmsFound = () => firmsShown().length;
export function firmCounts() {
  const out = new Map();
  for (const f of firms()) if ((!show.inbox || hasBox(f)) && (!show.takes || f.takes) && (!show.small || f.e.phone)) for (const p of Object.values(f.near).flat()) out.set(p, (out.get(p) || 0) + 1);
  return out;
}
function firmRow(f) {
  const last = lastWrote(f.name);
  return el("li", { class: "firm" }, logo(f.name),
    el("div", { class: "about" }, el("h3", null, el("a", away(f.url), f.name), f.takes && tag("Takes interns", "good"), last && tag("You wrote " + dayText(isoDay(new Date(last.at))))),
      el("p", { class: "who" }, placesText(f)),
      (f.note || f.e.note || f.e.about) && el("p", { class: "does" }, f.note || f.e.note || f.e.about),
      el("p", { class: "facts" }, f.n > 0 && el("button", { type: "button", class: "link", "data-key": "openings " + f.name, onclick: () => act.search(f.name) }, `${plural(f.n, "opening")} on the list`),
        contactBits(f.name), f.e.opens && el("span", null, icon("calendar"), opensText(f.e.opens)))),
    el("button", { type: "button", class: "button", "data-key": "write " + f.name, onclick: () => compose({ firm: f.name, kind: "firm" }), "aria-label": "Write to " + f.name }, icon("mail"), "Write"));
}
function firmsTab() {
  const found = firmsShown(), few = show.all ? found : found.slice(0, 30), box = (key, text) => el("button", { type: "button", class: "chip", "data-key": "firm " + key, "aria-pressed": String(show[key]), onclick: () => { show[key] = !show[key]; act.draw(); } }, text);
  return [
    el("p", { class: "lead" }, "Accounting firms and other employers, most of them without an internship posted right now. Small firms often have no job page at all, so writing or calling is how you ask."),
    el("div", { class: "find" }, el("label", { class: "search" }, sr("Search firms"), icon("search"), el("input", { type: "search", value: show.q, placeholder: "Firm or town", "data-key": "firm q", autocomplete: "off", spellcheck: "false", oninput: e => { show.q = e.target.value; act.draw(); } })),
      el("div", { class: "chips" }, box("takes", "Takes interns"), box("inbox", "Has an email"), box("small", "Has a phone number"))),
    el("p", { class: "found", role: "status" }, plural(found.length, "employer")),
    found.length ? el("ul", { class: "rows" }, few.map(firmRow)) : el("div", { class: "empty" }, el("p", null, "No employer matches. Try fewer words or another area, or ", suggestLink("suggest it", show.q), " on GitHub.")),
    found.length > few.length && el("p", { class: "rest" }, el("button", { type: "button", class: "button", "data-key": "all firms", onclick: () => { show.all = true; act.draw(); $("people").querySelectorAll(".firm h3 a")[few.length]?.focus({ preventScroll: true }); } }, `Show all ${found.length}`)),
  ];
}

// ---------- when firms take applications ----------
const withDates = () => firms().filter(f => f.e.opens && inArea(f));
function openingRow(f) {
  const o = f.e.opens, page = f.e.students || f.url;
  return el("li", { class: "firm" }, logo(f.name),
    el("div", { class: "about" }, el("h3", null, el("a", away(page), f.name)), el("p", { class: "who" }, placesText(f)), el("p", { class: "does" }, opensPart(o)),
      f.n > 0 && el("p", { class: "facts" }, el("button", { type: "button", class: "link", "data-key": "openings " + f.name, onclick: () => act.search(f.name) }, `${plural(f.n, "opening")} on the list`))),
    remind(f.name, o, page));
}
function opensTab() {
  const groups = new Map(), day = f => nextOpening(f.e.opens);
  for (const f of withDates()) {
    const [title, order] = !day(f) ? ["All year", "9999"] : openAbout(f.e.opens) ? ["Open about now", "0"] : [monthYear(day(f)), day(f).slice(0, 7)];
    if (!groups.has(title)) groups.set(title, { title, order, rows: [] });
    groups.get(title).rows.push(f);
  }
  const inOrder = [...groups.values()].sort((a, b) => a.order.localeCompare(b.order));
  return [
    el("p", { class: "lead" }, "When accounting firms usually start taking applications, often a year or more before the internship, and when a few companies near Boston post their six-month co-ops. It comes from their own pages and from universities' career offices, and it can shift, so look a little earlier."),
    ...inOrder.map(g => el("section", { class: "month" }, el("h2", null, g.title), el("ul", { class: "rows" }, g.rows.sort((a, b) => day(a).localeCompare(day(b)) || a.name.localeCompare(b.name)).map(openingRow)))),
    !inOrder.length && el("div", { class: "empty" }, el("p", null, "Nothing known for this area yet.")),
  ];
}

// ---------- events, programs and groups ----------
const inPlace = x => !pick.area.length || x.area === "online" || pick.area.includes(x.area === "boston" ? "ma" : x.area);
const coming = x => !(x.ends || x.date) || daysFrom(x.ends || x.date) >= 0;
export const eventsShown = kind => (db.events || []).filter(x => (kind ? x.kind === kind : true) && isLink(x.url) && inPlace(x) && coming(x) && (!x.apply_by || x.date || daysFrom(x.apply_by) >= 0));
// "online" also stands for programs and groups that belong to no city, so only an event without a place is really online.
const placeOf = x => x.place || (x.area === "online" && x.kind === "event" ? "Online" : "");
const bySearch = x => /^https:\/\/www\.google\.com\/search/.test(x.url) && "Opens a search";                // its site doesn't want to be linked to
function eventRow(x) {
  const d = localDay(x.date), late = x.apply_by && daysFrom(x.apply_by) >= 0;
  return el("li", { class: "event" }, el("div", { class: "date" }, el("span", null, d.toLocaleDateString("en-US", { month: "short" })), el("b", null, String(d.getDate())), el("span", null, d.toLocaleDateString("en-US", { weekday: "short" }))),
    el("div", { class: "about" }, el("h3", null, el("a", away(x.url), x.name)), el("p", { class: "who" }, [x.by, placeOf(x), x.time, x.cost, bySearch(x)].filter(Boolean).map(t => el("span", null, t))), x.note && el("p", { class: "does" }, x.note), late && el("p", { class: "facts" }, tag(`Sign up by ${shortDate(x.apply_by)}`, daysFrom(x.apply_by) <= 7 ? "warn" : ""))),
    el("button", { type: "button", class: "round", title: "Add to a calendar", "aria-label": `Add ${x.name} to a calendar`, onclick: () => saveCalendar([{ title: `${x.name}, ${x.by}`, day: x.date, url: x.url, text: [x.time, placeOf(x), x.cost].filter(Boolean).join(", "), warn: 1 }], "event") }, icon("calendar")));
}
function eventsTab() {
  const found = eventsShown("event").sort((a, b) => a.date.localeCompare(b.date)), months = new Map();
  for (const x of found) { const m = localDay(x.date).toLocaleDateString("en-US", { month: "long", year: "numeric" }); if (!months.has(m)) months.set(m, []); months.get(m).push(x); }
  return [el("p", { class: "lead" }, "Career fairs, society evenings and firms' own sessions where students meet the people who hire."),
    ...(found.length ? [...months].map(([m, xs]) => el("section", { class: "month" }, el("h2", null, m), el("ul", { class: "rows" }, xs.map(eventRow)))) : [el("div", { class: "empty" }, el("p", null, "Nothing with a date here right now."))])];
}
// Which classes a program is for, from words such as "Second-year students" or "Students three or more years from graduating".
const WHO = [/graduate student|\bmba\b|master/, /senior|\bfourth[- ]year/, /junior|\bthird[- ]year|to third year/, /sophomore|\bsecond[- ](or third )?year|first to third year/, /freshm[ae]n|\bfirst[- ](or second |to third )?year/], COUNT = { one: 1, two: 2, three: 3 };
function classesFor(who) {
  const s = who.toLowerCase(), left = /\b(one|two|three)( or more| to (one|two|three))? years from graduat|\b(two|three) or more years/.exec(s);
  if (/undergraduate|high school|college and graduate|any year/.test(s)) return [];
  if (left) { const from = COUNT[left[1] || left[4]] + 1, to = left[3] ? COUNT[left[3]] : /or more/.test(left[0]) ? 4 : from; return CLASSES.filter((_, i) => i >= from && i <= to); }
  const named = CLASSES.map((_, i) => i).filter(i => WHO[i].test(s)), all = /and up|or above|or higher/.test(s) ? CLASSES.map((_, i) => i).filter(i => i <= Math.max(...named)) : named;
  return all.map(i => CLASSES[i + (/rising|about to start/.test(s) ? 1 : 0)]).filter(Boolean);              // a rising senior is a junior today
}
// 0: for your class, 1: it doesn't say or you haven't, 2: for another class.
function forYou(x) {
  const mine = classYear(), who = mine && x.who ? classesFor(x.who) : [];
  return !who.length ? 1 : who.includes(mine) ? 0 : 2;
}
const thing = x => el("li", { class: "thing" }, el("div", { class: "about" }, el("h3", null, el("a", away(x.url), x.name), forYou(x) === 0 && tag("For your class", "good"), x.apply_by && tag(`Apply by ${shortDate(x.apply_by)}`, daysFrom(x.apply_by) <= 14 ? "warn" : "")), el("p", { class: "who" }, [x.by, placeOf(x), x.date && (x.ends ? `${shortDate(x.date)} to ${shortDate(x.ends)}` : shortDate(x.date)), x.cost, x.who, bySearch(x)].filter(Boolean).map(t => el("span", null, t))), x.note && el("p", { class: "does" }, x.note)),
  x.apply_by && el("button", { type: "button", class: "round", title: "Add the last day to apply to a calendar", "aria-label": `Add the last day to apply for ${x.name} to a calendar`, onclick: () => saveCalendar([{ title: `Last day to apply: ${x.name}`, day: x.apply_by, url: x.url, warn: 3 }], "program") }, icon("calendar")));
function programsTab() {
  const programs = eventsShown("program").sort((a, b) => forYou(a) - forYou(b) || (a.apply_by || "9999").localeCompare(b.apply_by || "9999")), groups = eventsShown("group");
  return [programs.length > 0 && el("section", null, el("h2", null, "Programs and scholarships"), el("p", { class: "lead" }, "Early programs run by firms, and scholarships for accounting students."), el("ul", { class: "rows" }, programs.map(thing))),
    groups.length > 0 && el("section", null, el("h2", null, "Groups to join"), el("ul", { class: "rows" }, groups.map(thing))), !programs.length && !groups.length && el("div", { class: "empty" }, el("p", null, "Nothing here right now."))];
}
const messagesTab = () => [el("p", { class: "lead" }, "Eight messages for different moments. Each fills in from your details, marks what's left for you to write, and opens in your own mail."),
  el("ul", { class: "messages" }, Object.entries(TEMPLATES).map(([k, t]) => el("li", null, el("h3", null, t.name), el("p", null, t.when), el("ul", { class: "bullets" }, t.tips.slice(0, 2).map(x => el("li", null, x))), el("button", { type: "button", class: "button", "data-key": "message " + k, onclick: () => compose({ kind: k }), "aria-label": `Write: ${t.name}` }, "Write it"))))];

export function drawPeople() {
  const body = { firms: firmsTab, opens: opensTab, events: eventsTab, programs: programsTab, known: knownTab, messages: messagesTab }[show.tab](), ours = show.tab === "messages" || show.tab === "known";
  const n = { firms: firms().filter(inArea).length, opens: withDates().length, events: eventsShown("event").length, programs: eventsShown("program").length + eventsShown("group").length, known: Object.keys(known).length };
  fill($("people"), el("h1", { tabindex: "-1" }, "Meet people"),
    el("div", { class: "tabs-in", role: "group", "aria-label": "Show" }, Object.entries(TABS).map(([k, text]) => el("button", { type: "button", "data-key": "tab " + k, "aria-pressed": String(show.tab === k), onclick: () => { show.tab = k; act.draw(); } }, text, n[k] > 0 && el("span", { class: "n" }, String(n[k]))))),
    !ours && el("div", { class: "chips areas-in", role: "group", "aria-label": "Area" }, Object.entries(AREAS).map(([a, { name, brief }]) => el("button", { type: "button", class: "chip", "data-key": "people " + a, "aria-pressed": String(pick.area.includes(a)), onclick: () => act.area(a) }, bullet(a), brief || name)),
      show.tab === "firms" && pick.stop.map(s => el("button", { type: "button", class: "chip", "data-key": "people stop " + s, "aria-pressed": "true", onclick: () => { toggle("stop", s); act.draw(); } }, placeName(s)))),
    ...body.filter(Boolean));
}
