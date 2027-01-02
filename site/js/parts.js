// Pieces that several views share: logos, tags, places and the buttons for your marks.
import { el, fill, icon, cityOf, plural, daysFrom, shortDate, leftText, dayText, away, isLink, shortId, store, toast } from "./util.js?v=dev";
import { db, marks, keepMarks, home, AREAS, miles, trip, hasTrain, byMiles, isNew, postedOn, employer, boxesOf, shownAt, copyOf, areaOf, isRemote, look } from "./data.js?v=dev";
import { placeName } from "./filters.js?v=dev";

const LITTLE = /^(the|of|and|for|a|an|de|llp|llc|inc|co|company|cpas?|pc|group|&)$/i;
export function initials(name) {
  const w = name.replace(/\(.*?\)/g, "").split(/[\s,./&-]+/).filter(x => /[a-z0-9]/i.test(x) && !LITTLE.test(x));
  return w.length > 1 ? (w[0][0] + w[1][0]).toUpperCase() : (w[0] || name).slice(0, w[0] && /^[A-Z0-9]{2,4}$/.test(w[0]) ? 4 : 2).replace(/^./, c => c.toUpperCase());
}
export function logo(name, size) {
  const l = db.logos[name] || db.logos[name.split(", ")[0]], box = el("span", { class: "logo" + (size ? " " + size : "") + (l ? l.fill ? " fill" : "" : " letters"), "aria-hidden": "true" });
  if (l) box.append(el("img", { src: "logos/" + l.file, alt: "", loading: "lazy", decoding: "async", onerror: e => { box.className = box.className.replace(" fill", "") + " letters"; fill(box, initials(name)); } }));
  else { box.append(initials(name)); let h = 0; for (const c of name) h = (h * 31 + c.charCodeAt(0)) % 997; box.dataset.tone = h % 5; }
  return box;
}
export const bullet = a => el("span", { class: "bullet", "data-area": a, "aria-hidden": "true" }, a === "remote" ? icon("home") : AREAS[a].letter);
export const tag = (text, kind, title) => el("span", { class: "tag" + (kind ? " " + kind : ""), title }, text);

// "25 min by train", "7 mi, no train" or "10 mi from Boston".
export function farText(place, brief) {
  if (areaOf(place) !== "ma") return "";
  const t = trip(place), m = miles(place);
  if (m == null) return "";
  const mi = m < .5 ? "" : `${Math.round(m)} mi`;
  if (!home()) return mi && (brief ? mi : mi + " from Boston");
  if (t && t.minutes) return `${t.minutes} min by train`;
  return mi && !hasTrain(place) ? `${mi}, no train` : mi;
}
// The nearest town first, then how many more there are, then the other cities.
export function placesText(job, first) {
  const areas = Object.keys(job.near).sort((a, b) => (b === first) - (a === first)), out = [];
  if (!areas.length) return job.where ? [el("span", { class: "place" }, job.where)] : isRemote(job) && !job.own ? [el("span", { class: "place" }, "Remote"), el("span", null, "anywhere in the U.S.")] : [];
  if (isRemote(job)) return [el("span", { class: "place" }, "Remote"), el("span", null, `office in ${placeName(job.near[areas[0]][0])}`)];
  if (job.noOffice) return [el("span", { class: "place" }, "Office not named"), el("span", null, `maybe ${placeName(job.near[areas[0]][0])}`)];
  const ma = [...(job.near[areas[0]] || [])].sort(byMiles), far = farText(ma[0]);
  out.push(el("span", { class: "place" }, placeName(ma[0]), far && el("span", { class: "far" }, " " + far)));
  if (ma.length > 1) out.push(el("span", { title: ma.slice(1).map(cityOf).join(", ") }, areas[0] === "ma" ? [`${ma.length - 1} more `, el("span", { class: "wide" }, ma.length > 2 ? "offices " : "office "), "nearby"] : ma.slice(1).map(cityOf).join(", ")));
  if (areas.length > 1) out.push(el("span", null, "also " + areas.slice(1).map(a => AREAS[a].brief || AREAS[a].name).join(", ")));
  return out;
}
export function tagsOf(job) {
  const out = [], left = job.deadline ? daysFrom(job.deadline) : null;
  if (job.own) return [tag("Added by you")];
  if (job.gone) out.push(tag("No longer listed"));
  else if (isNew(job)) out.push(tag("New", "good"));
  if (left === 0 || left === 1) out.push(tag(left ? "Closes tomorrow" : "Closes today", "hot"));
  if (opensLater(job)) out.push(tag("Opens " + shortDate(job.opens), "warn", "You can't apply yet"));
  if (job.short) out.push(tag("Short program", "", "A few days at the firm, not an internship"));
  if (job.unsure) out.push(tag("Not confirmed", "warn", "Seen on a job board or a university's page, but not on the employer's own"));
  else if (job.by === "hand") out.push(tag("Added by hand", "", "A program can't read its job list. A person last saw this posting on " + shortDate(job.seen)));
  if (!job.gone && upFor(job) >= 90) out.push(tag("Up " + upText(upFor(job)), "warn", `Posted ${dayText(postedOn(job))}, so it may be filled. Ask before you spend much time on it`));
  return out;
}
// How long a posting has been up: "4 months", "3 years".
export const upFor = job => job.posted ? -daysFrom(job.posted) : 0;
export const upText = days => days < 730 ? plural(Math.round(days / 30.4), "month") : plural(Math.floor(days / 365), "year");
export const opensLater = job => Boolean(job.opens) && daysFrom(job.opens) > 0;
export const closesText = job => { const n = daysFrom(job.deadline); return n < 0 ? "Closed " + shortDate(job.deadline) : n > 1 ? `Closes ${shortDate(job.deadline)}` : `Closes ${leftText(n)}`; };
export const postedText = job => (job.posted ? "Posted " : "First seen ") + dayText(postedOn(job));

// ---------- your marks ----------
let changed = () => {};
export const onMark = f => { changed = f; };                // called with what was marked, the posting, and whether it is now
export const stageOf = id => marks.applied[id] ? marks.applied[id].stage || "applied" : marks.saved[id] ? "saved" : "";
const keep = keepMarks;
export const markOf = job => marks.applied[job.id] || marks.saved[job.id];
export function setMark(name, job) {
  const was = marks[name][job.id], note = !was && name === "applied" && (marks.saved[job.id] || {}).note;
  if (was) delete marks[name][job.id]; else marks[name][job.id] = { at: Date.now(), job: copyOf(job), ...(note ? { note } : {}) };
  if (was && was.note && name === "applied" && marks.saved[job.id]) { marks.saved[job.id].note = was.note; keep("saved"); }
  keep(name); changed(name, job, !was);
  const undo = () => { if (was) marks[name][job.id] = was; else delete marks[name][job.id]; keep(name); changed(name, job, Boolean(was)); };
  if (!store.set("test", 1)) toast("This browser doesn't let the page remember anything, so your list is gone once you close it.");
  else toast(name === "hidden" ? (was ? "Back in the list." : "Hidden from the list.") : name === "saved" ? (was ? "Removed from your list." : "Saved to your list.") : was ? "Marked as not applied." : "Marked as applied.", "Undo", undo, `${name} ${job.id}`);
}
// Going back to "Saved" keeps what you noted while applying ("was"), in case it was a slip.
export function setStage(job, stage) {
  const saved = marks.saved[job.id] || {}, applied = marks.applied[job.id], at = Date.now(), both = { job: (applied || saved).job || copyOf(job), note: (applied || saved).note, changed: at };
  if (stage === "saved") {
    marks.saved[job.id] = { at, ...saved, ...(applied ? { was: { ...applied, job: null } } : {}), ...both };
    delete marks.applied[job.id];
  } else marks.applied[job.id] = { at, ...(applied || saved.was), ...both, stage };
  keep("saved"); keep("applied"); changed();
}
// Changes what you noted about a posting: a note, or the day you applied, interview or have to answer. The list isn't drawn again.
export function setFacts(job, facts) {
  const m = markOf(job);
  if (m) { Object.assign(m, facts, { changed: Date.now() }); keep(marks.applied[job.id] ? "applied" : "saved"); }
}
export function drop(job) {
  const old = { saved: marks.saved[job.id], applied: marks.applied[job.id] };
  delete marks.saved[job.id]; delete marks.applied[job.id]; keep("saved"); keep("applied"); changed();
  toast("Removed from your list.", "Undo", () => { for (const k in old) if (old[k]) marks[k][job.id] = old[k]; keep("saved"); keep("applied"); changed(); }, "job " + job.id);
}
const WORDS = { saved: ["Save", "Saved", "save"], applied: ["Mark as applied", "Applied", "done"], hidden: ["Hide from the list", "Hidden", "eye"] };
export function markButton(name, job, wide) {
  const on = Boolean(marks[name][job.id]), [off, yes, glyph] = WORDS[name];
  return el("button", { type: "button", class: (wide ? "button" : "round") + (on ? " on" : ""), "data-key": `${wide ? "d " : ""}${name} ${job.id}`, "data-mark": name, "aria-pressed": String(on),
    title: wide ? null : on ? yes : off, "aria-label": wide ? null : `${on ? yes : off}: ${job.title}, ${job.company}`, onclick: e => { e.stopPropagation(); setMark(name, job); } }, icon(glyph), wide && (on ? yes : off));
}
// ---------- people at an employer ----------
// The quickest ways to reach it: a shared address, the main office, or the page that names people.
export function contactBits(name) {
  const e = employer(name), box = boxesOf(name)[0], page = shownAt(name)[0], named = ownPeople(name);
  return [box ? el("span", { class: "long" }, icon("mail"), box.to) : page && el("a", { ...away(page.url), class: "quiet" }, icon("mail"), "Address on its page"),
    e.phone && el("a", { href: "tel:" + e.phone.replace(/[^\d+]/g, ""), class: "quiet" }, icon("phone"), e.phone),
    named && el("a", { ...away(named.url), class: "quiet" }, icon("people"), /form/i.test(named.what) ? "Contact form" : "People to write to")];
}
// The page of its own site that names people or has a form for them.
export const ownPeople = name => { const p = employer(name).people; return p && isLink(p.url) ? p : null; };
export function peopleSearch(name, words) {
  const slug = employer(name).linkedin, q = encodeURIComponent;
  return slug ? `https://www.linkedin.com/company/${encodeURIComponent(slug)}/people/?keywords=${q(words)}` : `https://www.linkedin.com/search/results/people/?keywords=${q(`${words} ${name.split(", ")[0]}`)}`;
}

// A web search for the addresses that an employer prints on its own pages, in articles and in PDFs.
export function siteSearch(name) {
  const e = employer(name), site = /^https?:\/\/(?:www\d?\.)?([^/:]+)/.exec(e.site || ""), box = (e.email || []).map(m => m.to.split("@")[1])[0], mail = (e.form || {}).at || box || site && site[1];
  return site ? `https://www.google.com/search?q=${encodeURIComponent(`site:${site[1]} "@${mail}" recruiting OR campus OR tax OR audit`)}` : "";
}

// ---------- after applying ----------
// Where something is from. An employer's own page (own: its name) needs no name beside it, only the way there.
export const source = (x, own) => isLink(x.from) && (own && x.by === own ? el("a", { ...away(x.from), class: "quiet src own", title: `On ${own}'s own page`, "aria-label": `Source: ${own}'s own page` }, icon("out")) : el("a", { ...away(x.from), class: "quiet src" }, x.by || "Source"));
// The steps from applying to an answer, like stops on a line. brief: only what they are and when. own: the employer whose steps they are.
export const stepList = (steps, brief, own) => el("ol", { class: "way" + (brief ? " brief" : "") }, steps.map(s => el("li", null, el("b", null, s.name), s.when && el("span", { class: "when" }, s.when), !brief && el("p", null, s.text, " ", source(s, own)))));

// ---------- the form filler ----------
// It says in the page's own <html> that it is installed, which version, and on which servers it is at home, see extension/site.js.
const told = document.documentElement.dataset;
export const filler = () => told.filler || "";
// Whether it can begin by itself on this posting's form. An address with gh_jid shows a Greenhouse form inside of the employer's own page.
export const fills = job => filler() && isLink(job.url) && (/[?&]gh_jid=\d/.test(job.url) || (told.fillerOn || "").split(" ").some(p => {
  const [, scheme, host, path] = /^(https?:)\/\/([^/]+)(\/.*)\*$/.exec(p) || [], to = new URL(job.url);
  return scheme === to.protocol && (host.startsWith("*.") ? to.hostname.endsWith(host.slice(1)) : to.hostname === host) && to.pathname.startsWith(path);
}));
// data-posting tells it which posting you went to, and data-fill that it should fill in the form there without asking once more.
export const toPosting = (job, fill) => ({ ...away(job.url), "data-posting": shortId(job.id), "data-fill": Boolean(fill) });
export const openAndFill = job => el("a", { ...toPosting(job, true), class: "button main", "data-key": "fill " + job.id, onclick: () => look(job) }, "Open and fill in", icon("out"));
export const openLink = (job, wide, second) => isLink(job.url) && el("a", { ...toPosting(job), class: wide ? `button${second ? "" : " main"}` : "round", title: wide ? null : "Open the posting", "aria-label": wide ? null : `Open the posting: ${job.title}, ${job.company}`, onclick: e => { e.stopPropagation(); look(job); } }, wide && "Open the posting", icon("out"));
