// The answer when someone looks for an employer that has nothing here: when it usually opens, and whom to ask.
import { el, icon, away, isLink, ago, plural, localDay, isoDay, today, daysFrom, saveCalendar, monthYear, REPO } from "./util.js?v=dev";
import { db, marks, employer, namesOf, opensText, JUST, pageFor, needReadings, stillOpen, stale } from "./data.js?v=dev";
import { logo, contactBits } from "./parts.js?v=dev";
import { compose } from "./write.js?v=dev";

let act = {};
export const wire = actions => { act = actions; };
const MOST = 5;

// A form on GitHub, filled in as far as the page can.
export const form = (template, facts) => `${REPO}/issues/new?${new URLSearchParams({ template: template + ".yml", ...facts })}`;
export const suggestLink = (text, name) => el("a", { ...away(form("suggest-an-employer", name ? { employer: name } : {})), "data-key": "suggest" }, text);

// ---------- which employers a search means ----------
const bare = s => s.normalize("NFD").replace(/[\u0300-\u036f'’.]/g, "").toLowerCase().replace(/&/g, " and ").replace(/[^a-z0-9]+/g, " ").trim();
const COMMON = /^(audit\w*|tax\w*|account\w*|financ\w*|advisory|intern\w*|co|coops?|jobs?|openings?|summer|winter|spring|fall|autumn|20\d\d|the|and|of|for|in|at|an?|llp|llc|inc|cpas?|firms?|group|company|student\w*|program\w*)$/;
function names() {
  const all = new Set(Object.keys(db.employers));
  for (const f of db.status.ask || []) all.add(f.name);
  for (const n of db.readings ? db.readings.keys() : []) all.add(n);
  return all;
}
const openAt = name => db.jobs.filter(j => (j.company === name || j.company.split(", ")[0] === name) && !marks.hidden[j.id] && stillOpen(j) && !stale(j));
const means = (called, words) => called.replace(/ /g, "").startsWith(words.join("")) || words.every(w => called.split(" ").some(x => x.startsWith(w)));
const wordsOf = q => bare(q).split(" ").filter(w => w && !COMMON.test(w));
// "Marcum is now part of CBIZ.", when that is why a search found something.
export function renamed(q, names) {
  const words = wordsOf(q);
  if (words.join("").length < 3) return [];
  return names.flatMap(name => { const was = (employer(name).was || []).find(w => means(bare(w), words)); return was && !means(bare(name), words) ? [`${was} is now part of ${name}.`] : []; });
}
const squeeze = s => bare(s).replace(/ /g, "");
// Whether the search is just this employer's name.
export const isName = (q, name) => { const kept = wordsOf(q).join(""); return kept !== "" && namesOf(name).some(n => [squeeze(q), kept].includes(squeeze(n))); };
// shown: what the search found. When it found something, only an employer that is called exactly so gets an answer.
export function asked(q, shown) {
  const words = wordsOf(q), kept = words.join("");
  if (!words.length || squeeze(q).length < 2) return [];
  needReadings(() => act.draw());
  const here = new Set(shown.flatMap(j => [j.company, j.company.split(", ")[0]])), out = [];
  for (const name of names()) {
    if (here.has(name)) continue;
    const exact = isName(q, name);
    if (exact || !shown.length && kept.length > 2 && namesOf(name).some(n => means(bare(n), words))) out.push({ name, exact });
  }
  const known = n => db.employers[n] ? 0 : 1;
  return out.sort((a, b) => b.exact - a.exact || known(a.name) - known(b.name) || a.name.length - b.name.length || a.name.localeCompare(b.name)).slice(0, MOST).map(({ name, exact }) => ({ name, exact, open: openAt(name), was: renamed(q, [name])[0] }));
}

// ---------- when it opens ----------
// "September and January" are two rounds, "August to October" is one long one.
const rounds = o => / and /.test(o.usual) ? o.months : o.months.slice(0, 1), allYear = o => o.months[0] === 1 && o.months[1] === 12;
// The day to look again: the one it announced, or the first of the month in which it usually starts. Never today.
export function nextOpening(o) {
  if (o.next && daysFrom(o.next) > 0) return o.next;
  const now = today(), first = m => new Date(now.getFullYear() + (new Date(now.getFullYear(), m - 1, 1) <= now ? 1 : 0), m - 1, 1);
  return allYear(o) ? "" : rounds(o).map(m => isoDay(first(m))).sort()[0];
}
// Whether the round it announced began today or a short while ago.
const begun = o => Boolean(o.next) && daysFrom(o.next) <= 0 && daysFrom(o.next) > -JUST;
// Whether that is so, or this is the time of year in which it takes applications.
export function openAbout(o) {
  if (o.next && daysFrom(o.next) > -JUST) return begun(o);
  const m = today().getMonth() + 1, [a, b] = o.months;
  return rounds(o).length > 1 ? o.months.includes(m) : a <= b ? m >= a && m <= b : m >= a || m <= b;
}
const monthName = s => localDay(s).toLocaleDateString("en-US", { month: "long" });
export const opensPart = o => [
  el("b", null, opensText(o) + "."), o.last && ` ${begun(o) ? "The round before" : "Its last round"} opened in ${monthYear(o.last.month + "-01")}${o.last.for ? `, for ${o.last.for.replace(/\b(Summer|Winter|Spring|Fall)\b/g, s => s.toLowerCase())}` : ""}.`, o.once && " We know of no round before that.", o.note && ` ${o.note}.`, " ",
  isLink(o.from) && el("a", { ...away(o.from), class: "quiet" }, o.sure === "firm" ? "Its own page says so" : `Source: ${o.by}`)];
export function remind(name, o, page) {
  const day = nextOpening(o);
  return day && el("button", { type: "button", class: "button", "data-key": "remind " + name, "aria-label": `Add a reminder for ${name} to a calendar`, onclick: () => saveCalendar([{ title: o.next === day ? `${name} opens its internship applications` : `${name} ${o.once ? "may open" : "usually opens"} its internship applications about now`, day, url: page, text: opensText(o) + ".", warn: 0 }], "opening") }, icon("calendar"), `Remind me ${o.next === day ? "that day" : "in " + monthName(day)}`);
}

// ---------- the answer ----------
const pageOf = (e, a) => [e.students, a && a.url, e.page, e.site].find(isLink);
// For an employer that has something on the list already: when its next round is.
export function nextRound(q, shown) {
  const name = [...new Set(shown.map(j => j.company.split(", ")[0]))].find(n => isName(q, n)), e = name && employer(name);
  if (!e || !e.opens || !nextOpening(e.opens)) return null;
  return el("section", { class: "answers" }, el("h2", null, begun(e.opens) ? "Its latest round" : "Its next round"), el("ul", null, el("li", { class: "answer" }, logo(name), el("div", { class: "about" }, el("h3", null, name),
    el("p", { class: "opens" }, icon("calendar"), el("span", null, opensPart(e.opens))), el("div", { class: "row" }, remind(name, e.opens, pageOf(e)))))));
}
export function answer({ name, open, was }) {
  const e = employer(name), a = (db.status.ask || []).find(x => x.name === name), read = db.readings && db.readings.get(name), o = e.opens;
  const page = pageOf(e, a), note = (a && a.note) || e.note, round = o && (!open.length || nextOpening(o));      // with something open, only a round that is still to come
  const state = open.length ? `${plural(open.length, "opening")} on the list, but ${open.length === 1 ? "it doesn't" : "they don't"} match everything you chose.`
    : read && read.ok ? `Nothing for accounting interns on its job list right now. ${read.error ? "Last" : "We"} read it ${ago(read.ok)}.`
    : db.readings ? "Nothing here for accounting interns right now. We can't read its job list, so look at its page too." : "Nothing here for accounting interns right now.";
  return el("li", { class: "answer" }, logo(name), el("div", { class: "about" },
    el("h3", null, name), e.about && el("p", { class: "who" }, e.about), was && el("p", null, was),
    el("p", null, state), !open.length && note && el("p", null, note),
    round && el("p", { class: "opens" }, icon("calendar"), el("span", null, opensPart(o))),
    !open.length && el("p", { class: "facts" }, contactBits(name)),
    el("div", { class: "row" }, open.length > 0 && el("button", { type: "button", class: "button main", "data-key": "show " + name, onclick: () => act.search(name) }, open.length === 1 ? "Show it" : `Show all ${open.length}`),
      open.length > 0 && round && remind(name, o, page),
      !open.length && [page ? el("a", { ...away(page), class: "button" }, "Its " + pageFor(page), icon("out")) : el("a", { ...away(`https://www.google.com/search?q=${encodeURIComponent(name + " accounting internship")}`), class: "button" }, "Search the web", icon("out")),
        el("button", { type: "button", class: "button", "data-key": "write " + name, onclick: () => compose({ firm: name, kind: "firm" }) }, icon("mail"), "Write to them"), o && remind(name, o, page)])));
}
