// Your own list: what to do next, and each posting by how far you are with it.
import { $, el, fill, icon, plural, list, daysFrom, weekday, dayText, leftText, isoDay, localDay, shortId, capital, copy, toast, store, saveFile, saveCalendar, openDialog, closeDialog, isLink, DAY } from "./util.js?v=dev";
import { db, me, kit, saveKit, letters, keepLetters, marks, keepMarks, written, known, keepKnown, everything, copyOf, saveMe, stepsAt, beenHere, isNew, isLooked } from "./data.js?v=dev";
import { logo, closesText, setStage, stageOf, markOf, toPosting, filler, fills } from "./parts.js?v=dev";
import { compose } from "./write.js?v=dev";
import { peopleSteps, personLine } from "./known.js?v=dev";
import { queue, filesOut, filesIn } from "./apply.js?v=dev";
import { matching, pick, isDay } from "./filters.js?v=dev";
import { hasDetails, verdict } from "./match.js?v=dev";

export const STAGES = { saved: "Saved", applied: "Applied", interview: "Interview", offer: "Offer", closed: "Ended" };
const FOLLOW_UP = 10, FRESH = 4, FEW = 6;                   // days after applying: until you follow up, and in which someone there is best asked for a call; steps shown at first
let act = {}, allSteps = false;
export const wire = actions => { act = actions; };

const since = t => -daysFrom(isoDay(new Date(t)));          // in days of the calendar, whatever the hour
export const mineCount = () => new Set([...Object.keys(marks.saved), ...Object.keys(marks.applied)]).size;
const mine = () => everything().filter(j => marks.saved[j.id] || marks.applied[j.id]);

function steps(jobs) {
  const out = [];
  for (const j of jobs) {
    const stage = stageOf(j.id), m = markOf(j), left = j.deadline ? daysFrom(j.deadline) : null, firm = j.company.split(", ")[0], add = (when, glyph, text, brief, ...more) => out.push({ when, job: j, glyph, text, brief, more });
    const posting = () => isLink(j.url) && el("a", { ...toPosting(j), class: "button", "data-key": "step open " + j.id }, "Open the posting");
    const write = (kind, text) => el("button", { type: "button", class: "button", "data-key": "step write " + j.id, onclick: () => compose({ job: j, kind }) }, text);
    const done = key => el("button", { type: "button", class: "link", "data-key": "step done " + j.id, onclick: () => { m[key] = Date.now(); keepMarks("applied"); act.draw(); } }, "Already done");
    if (stage === "saved" && j.opens && daysFrom(j.opens) > 0) add(daysFrom(j.opens), "calendar", `You can apply from ${weekday(j.opens)}`, `${firm} opens ${weekday(j.opens)}`, posting());
    else if (stage === "saved" && left != null && left >= 0 && left <= 14) add(left, "clock", left === 0 ? "Apply today" : left === 1 ? "Apply by tomorrow" : `Apply by ${weekday(j.deadline)}`, `Apply to ${firm} ${left === 0 ? "today" : left === 1 ? "by tomorrow" : "by " + weekday(j.deadline)}`, posting());
    if (stage === "saved" && j.gone && !(left < 0)) add(30, "ask", "It has left the employer's list. Check whether it's still open", "", posting());
    if (stage === "applied" && since(m.at) <= FRESH && !m.looked && !((written[j.company] || {}).at >= m.at)) add(15, "guide", `You applied ${dayText(isoDay(new Date(m.at)))}. Look for someone there to talk to`, `Find someone at ${firm}`, el("button", { type: "button", class: "button", "data-key": "step guide " + j.id, onclick: () => act.guide(j.company.split(", ")[0]) }, "What comes next"), done("looked"));
    const hear = (stepsAt(j.company) || {}).hear;             // how long the employer itself says it takes
    if (stage === "applied" && !m.followed && since(m.at) >= (hear ? hear.days + 1 : FOLLOW_UP)) add(20 - since(m.at) / 100, "mail", `You applied ${plural(since(m.at), "day")} ago. ${hear ? hear.text + " " : ""}Time to follow up`, `Follow up with ${firm}`, write("followup", "Write"), done("followed"));
    if (stage === "interview" && m.day) {
      const n = daysFrom(m.day);
      if (n >= 0) add(n, "calendar", `Interview ${n < 2 ? leftText(n) : "on " + weekday(m.day)}`, `Interview at ${firm} ${n < 2 ? leftText(n) : "on " + weekday(m.day)}`, el("button", { type: "button", class: "button", "data-key": "step open " + j.id, onclick: e => act.open(j, e) }, "Get ready"));
      else if (n >= -3 && !m.thanked) add(0, "mail", "Say thank you for the interview", `Thank ${firm} for the interview`, write("thanks", "Write"), done("thanked"));
    }
    if (stage === "offer" && m.answer && daysFrom(m.answer) >= 0) add(daysFrom(m.answer), "clock", `Answer the offer by ${weekday(m.answer)}`, `Answer ${firm} by ${weekday(m.answer)}`);
  }
  return [...out, ...peopleSteps()].sort((a, b) => a.when - b.when);
}
// What today is about, at the top of the openings: a few words each, and a click leads there.
const AHEAD = 20, ATMOST = 3;                               // follow-ups count as soon as they are due; what lies further off can wait
export function drawDay() {
  const fresh = beenHere() ? matching().filter(j => isNew(j) && !isLooked(j)) : [], fit = hasDetails() ? fresh.filter(j => verdict(j).state === "yes") : [], todo = steps(mine()).filter(s => s.brief && s.when <= AHEAD), line = queue();
  const pill = (key, glyph, text, go) => el("li", null, el("button", { type: "button", class: "chip", "data-key": "day " + key, onclick: go }, icon(glyph), text));
  const first = fit.length ? [...fit, ...fresh.filter(j => !fit.includes(j))] : fresh, rest = todo.length - ATMOST;
  const pills = [
    fresh.length > 0 && pill("new", "dot", `${fresh.length} new since your last visit${fit.length && fit.length < fresh.length ? `, ${fit.length} ${fit.length === 1 ? "fits" : "fit"} you` : ""}`, e => act.open(first[0], e, first)),
    todo.slice(0, ATMOST).map(s => pill((s.person || s.job).id, s.glyph, s.brief, e => s.person ? act.people("known") : act.open(s.job, e))),
    rest > 0 ? pill("more", "list", `${rest} more`, () => act.view("mine")) : line.length > 0 && !todo.some(s => line.includes(s.job)) && pill("queue", "save", `${plural(line.length, "saved opening")} to apply to`, () => act.view("mine")),
  ].flat().filter(Boolean);
  $("day").hidden = !pills.length;
  fill($("day"), ...pills);
}

function card(j, column) {
  const stage = stageOf(j.id), m = markOf(j), left = j.deadline ? daysFrom(j.deadline) : null;
  const line = stage === "saved" ? (j.gone ? "No longer listed" : j.deadline ? closesText(j) : `Saved ${dayText(isoDay(new Date(m.at)))}`) : stage === "interview" && m.day ? weekday(m.day) : `Applied ${dayText(isoDay(new Date(m.at)))}`;
  return el("li", { class: "card", draggable: "true", "data-id": j.id, ondragstart: e => { e.dataTransfer.setData("text/plain", j.id); e.dataTransfer.effectAllowed = "move"; e.currentTarget.classList.add("moving"); }, ondragend: e => e.currentTarget.classList.remove("moving"),
    onclick: e => { if (!e.target.closest("a, button, select")) act.open(j, e, column); } },
    el("div", { class: "top" }, logo(j.company), el("div", null, el("a", { href: "#job=" + shortId(j.id), draggable: "false", "data-key": "job " + j.id, onclick: e => act.open(j, e, column) }, j.title), el("span", null, j.company))),
    m.note && el("p", { class: "note" }, m.note),
    el("div", { class: "under" }, el("span", { class: stage === "saved" && left != null && left >= 0 && left <= 7 ? "soon" : "" }, line),
      el("select", { "aria-label": `Where ${j.title} at ${j.company} stands`, "data-key": "move " + j.id, onchange: e => setStage(j, e.target.value) }, Object.entries(STAGES).map(([k, t]) => el("option", { value: k, selected: k === stage }, t)))));
}

// ---------- an application from somewhere else ----------
const BY_YOU = { places: [], spots: {}, seasons: [], fields: ["Accounting"], kind: "company", own: true };
export function openOwn(job) {
  const old = job || {}, m = job ? markOf(job) : {}, stage = job ? stageOf(job.id) : "applied", today = isoDay(new Date());
  const box = (type, value, more) => el("input", { type, value: value || "", autocomplete: "off", ...more });
  const field = (text, node, hint) => el("label", { class: "field" }, el("span", null, text), node, hint && el("small", null, hint));
  const company = box("text", old.company, { required: true, maxlength: 120 }), title = box("text", old.title, { required: true, maxlength: 160 }), url = box("url", old.url, { placeholder: "https://", inputmode: "url" }), where = box("text", old.where, { maxlength: 80 });
  const stands = el("select", null, Object.entries(STAGES).map(([k, t]) => el("option", { value: k, selected: k === stage }, t)));
  const on = box("date", stage === "saved" ? today : isoDay(new Date(m.at || Date.now())), { max: today, min: "2020-01-01" }), by = box("date", old.deadline, { min: "2020-01-01" }), wrong = el("p", { class: "wrong", role: "alert", hidden: true });
  const save = () => {
    const missing = [[company, "the employer"], [title, "the position"]].find(([n]) => !n.value.trim()), link = url.value.trim();
    const fault = missing ? [missing[0], `Fill in ${missing[1]}.`] : link && !isLink(link) ? [url, "The link has to start with https:// or http://."] : [on, by].map(n => !n.checkValidity() && [n, "Check this date."]).find(Boolean);
    wrong.hidden = !fault; wrong.textContent = fault ? fault[1] : "";
    if (fault) { fault[0].focus(); return; }
    const id = old.id || "own:" + Date.now().toString(36), at = stands.value !== "saved" && on.value ? localDay(on.value).getTime() + DAY / 2 : m.at || Date.now();
    const mine = { ...BY_YOU, id, company: company.value.trim(), title: title.value.trim(), url: link, where: where.value.trim(), deadline: by.value };
    marks.saved[id] = { note: m.note, at: Math.min(at, Date.now()), job: mine };                 // setStage moves it on from here
    delete marks.applied[id];
    if (stands.value !== "saved") marks.applied[id] = { ...m, at: Math.min(at, Date.now()), job: mine }, delete marks.saved[id];
    closeDialog($("own")); setStage(mine, stands.value);
    toast(job ? "Changed." : "Added to your list.");
  };
  $("own-title").textContent = job ? "Change it" : "Add an application";
  fill($("own-body"), el("p", { class: "lead" }, "For something you found or sent elsewhere, so that all of them are in one list."),
    el("div", { class: "two" }, field("Employer", company), field("Position", title)), el("div", { class: "two" }, field("Link to the posting", url, "If there is one"), field("Place", where)),
    el("div", { class: "two" }, field("Where it stands", stands), field("Applied on", on, "If you have applied")), el("div", { class: "two" }, field("Last day to apply", by, "If you know it")), wrong);
  $("own-save").onclick = save;
  $("own-body").onkeydown = e => { if (e.key === "Enter" && e.target.tagName === "INPUT") { e.preventDefault(); save(); } };
  openDialog($("own"));
}

// ---------- your list on another device ----------
// The link carries each posting with its stage and dates: "id~day marked~stage~interview~answer". Links made earlier hold only ids.
let carried = null;
export const carry = text => { carried = text || null; };
const day36 = t => Math.floor((t - new Date(t).getTimezoneOffset() * 6e4) / DAY).toString(36), from36 = s => { const n = parseInt(s, 36); return n > 18000 && n < 40000 ? new Date(n * DAY).toISOString().slice(0, 10) : ""; };
const LETTERS = { a: "applied", i: "interview", o: "offer", c: "closed" };
function readCarried(text) {
  const byShort = new Map(db.jobs.map(j => [shortId(j.id), j])), out = { saved: [], applied: [] };
  for (const part of text.split("*")) {
    const [name, items] = part.split(".");
    if (!(name in out)) continue;
    for (const item of (items || "").split("-")) {
      const [short, at, stage, day, answer] = item.split("~"), job = byShort.get(short), on = at && from36(at);
      if (job) out[name].push({ job, mark: { at: on ? Math.min(localDay(on).getTime() + DAY / 2, Date.now()) : Date.now(), ...(name === "applied" && LETTERS[stage] ? { stage: LETTERS[stage] } : {}), ...(day && from36(day) ? { day: from36(day) } : {}), ...(answer && from36(answer) ? { answer: from36(answer) } : {}), job: copyOf(job) } });
    }
  }
  return out;
}
function carriedBox() {
  if (!carried || !db.ready) return null;
  const lists = readCarried(carried), n = new Set([...lists.saved, ...lists.applied].map(x => x.job.id)).size, end = () => { carried = null; act.draw(); };
  return el("div", { class: "notice row" }, el("p", null, n ? `This link carries ${plural(n, "posting")} from another device.` : "The postings in this link are no longer listed."),
    n > 0 && el("button", { type: "button", class: "button main", onclick: () => {
      for (const name of ["saved", "applied"]) { for (const { job, mark } of lists[name]) marks[name][job.id] = marks[name][job.id] || mark; keepMarks(name); }
      end();
    } }, "Add them to this browser"), el("button", { type: "button", class: "button", onclick: end }, n ? "Not now" : "OK"));
}
function copyLink() {
  const letter = stage => Object.keys(LETTERS).find(k => LETTERS[k] === stage) || "a", day = s => s ? day36(localDay(s).getTime() + DAY / 2) : "";
  const items = name => Object.entries(marks[name]).filter(([, m]) => !(m.job && m.job.own)).map(([id, m]) => [shortId(id), day36(m.at), ...(name === "applied" ? [letter(m.stage), day(m.day), day(m.answer)] : [])].join("~").replace(/~+$/, "")).join("-");
  copy(`${location.origin}${location.pathname}#keep=saved.${items("saved")}*applied.${items("applied")}`, "Link copied. Open it on the other device.");
}

// ---------- a copy to keep, and to load again ----------
const APP = "accounting-internships";
async function saveCopy() {
  const files = await filesOut().catch(() => ({}));
  saveFile(JSON.stringify({ app: APP, made: new Date().toISOString(), saved: marks.saved, applied: marks.applied, hidden: marks.hidden, written, people: known, me, kit, start: pick.start, letters, files }, null, 1), `accounting-internships-${isoDay(new Date())}.json`, "application/json");
  store.set("copied", Date.now());
  act.draw();
}
// Takes over what the file has and this browser doesn't. Where both know a posting, the one changed last stays.
async function loadCopy(file) {
  let data = null;
  try { data = JSON.parse(await file.text()); } catch { /* not a copy of ours */ }
  if (!data || data.app !== APP) { toast("That file isn't a copy from this page."); return; }
  const before = JSON.stringify([me, kit]), when = m => m.changed || m.at || 0, good = m => m && typeof m === "object" && typeof m.at === "number" && m.job && typeof m.job.id === "string" && typeof m.job.title === "string" && typeof m.job.company === "string" && m.job.spots && typeof m.job.spots === "object" && (isLink(m.job.url) || m.job.own);
  let n = 0;
  for (const name of ["saved", "applied", "hidden"]) {
    for (const [id, m] of Object.entries(data[name] || {})) if (good(m) && m.job.id === id && (!marks[name][id] || when(marks[name][id]) < when(m))) { marks[name][id] = m; if (name !== "hidden") n++; }
    keepMarks(name);
  }
  for (const [name, w] of Object.entries(data.written || {})) if (w && typeof w.at === "number" && !(written[name] && written[name].at >= w.at)) written[name] = { at: w.at, what: String(w.what || "") };
  store.set("written", written);
  let met = 0;
  for (const [id, p] of Object.entries(data.people || {})) if (p && p.id === id && typeof p.name === "string" && !((known[id] || {}).changed >= (p.changed || 0))) { known[id] = p; met++; }
  keepKnown();
  for (const k in me) if (!me[k] && data.me && typeof data.me[k] === typeof me[k]) me[k] = data.me[k];
  for (const k in kit) if (!kit[k].length && data.kit && typeof data.kit[k] === typeof kit[k] && Array.isArray(data.kit[k]) === Array.isArray(kit[k])) kit[k] = Array.isArray(kit[k]) ? data.kit[k].filter(x => x && typeof x.q === "string" && typeof x.a === "string") : data.kit[k];
  for (const [id, l] of Object.entries(data.letters || {})) if (l && typeof l.text === "string" && typeof l.at === "number" && !((letters[id] || {}).at >= l.at)) letters[id] = l;
  if (!pick.start && isDay(data.start)) pick.start = data.start;
  saveKit(); keepLetters(); saveMe(); act.home(); act.draw();
  const had = JSON.stringify([me, kit]) !== before, files = await filesIn(data.files);
  toast(n || met || files || had ? `${capital(list([n && plural(n, "posting"), met && plural(met, "contact"), files && plural(files, "file"), had && "your details"].filter(Boolean)))} loaded.` : "Everything in that copy was here already.");
}
function sheet(jobs) {
  const cell = v => { const s = String(v ?? ""); return `"${(/^[=+\-@\t\r]/.test(s) ? "'" + s : s).replace(/"/g, '""')}"`; };        // a cell that starts with = would run as a formula
  const rows = [["Employer", "Position", "Where it stands", "Place", "Pay", "Closes", "Applied on", "Interview on", "Notes", "Link"], ...jobs.map(j => { const m = markOf(j);
    return [j.company, j.title, STAGES[stageOf(j.id)], j.where || j.places.join("; "), j.pay, j.deadline, marks.applied[j.id] ? isoDay(new Date(m.at)) : "", m.day, m.note, j.url]; })];
  saveFile("\ufeff" + rows.map(r => r.map(cell).join(",")).join("\r\n"), "applications.csv", "text/csv");
}
// Safari, and every browser on an iPhone, erases what a page remembers when you haven't opened it for a week.
const agent = navigator.userAgent, phone = /iP(hone|ad|od)/.test(agent) || /Macintosh/.test(agent) && navigator.maxTouchPoints > 1, safari = /Safari\//.test(agent) && !/Chrom|Android|CriOS|FxiOS|Edg/.test(agent);
function keepPart(jobs) {
  const pick = el("input", { type: "file", accept: ".json,application/json", hidden: true, onchange: e => { const f = e.target.files[0]; if (f) loadCopy(f); e.target.value = ""; } }), last = store.get("copied", 0);
  const button = (key, glyph, text, go) => el("button", { type: "button", class: "button", "data-key": key, onclick: go }, icon(glyph), text);
  return el("section", { class: "keep" }, el("h2", null, "Keep it safe"),
    el("p", null, "Your list lives in this browser only.", (phone || safari) && ` ${safari && !phone ? "Safari" : "An iPhone or iPad"} can erase it when you haven't opened this page for seven days, so save a copy now and then.`, last ? ` You last saved one ${dayText(isoDay(new Date(last)))}.` : ""),
    el("div", { class: "row" }, (jobs.length > 0 || Object.keys(known).length > 0 || [...Object.values(kit), me.school, me.grad].some(v => v.length)) && button("copy save", "get", "Save a copy", saveCopy), button("copy load", "put", "Load a copy", () => pick.click()), pick,
      jobs.length > 0 && [button("copy link", "link", "Copy a link for another device", copyLink), button("copy sheet", "sheet", "Download as a spreadsheet", () => sheet(jobs))]),
    jobs.length > 0 && el("p", { class: "hint" }, "A copy holds your list, notes, contacts, details, answers, letters and files. The link carries the postings, how far you are and the dates, but no notes, no contacts and nothing you added yourself."));
}

export function drawMine() {
  const jobs = mine(), todo = steps(jobs), dated = jobs.filter(j => stageOf(j.id) === "saved" && j.deadline && daysFrom(j.deadline) >= 0);
  const add = el("button", { type: "button", class: "button", "data-key": "own", onclick: () => openOwn() }, icon("add"), "Add one from another site"), kids = [el("div", { class: "row head-row" }, el("h1", { tabindex: "-1" }, "My list"), jobs.length > 0 && add), carriedBox()];
  if (todo.length) kids.push(el("section", { class: "todo" }, el("h2", null, "Next steps"),
    el("ul", null, (allSteps ? todo : todo.slice(0, FEW)).map(s => el("li", null, icon(s.glyph), el("div", null, el("b", null, s.text), s.person ? el("span", null, personLine(s.person)) : el("a", { href: "#job=" + shortId(s.job.id), "data-key": "step " + s.job.id, onclick: e => act.open(s.job, e) }, `${s.job.title}, ${s.job.company}`)), el("div", { class: "row" }, s.more)))),
    todo.length > FEW && !allSteps && el("button", { type: "button", class: "link", "data-key": "steps", onclick: () => { allSteps = true; act.draw(); } }, `Show ${todo.length - FEW} more`)));
  const line = filler() ? queue() : [];
  if (line.length) kids.push(el("div", { class: "notice row" }, el("p", null, el("b", null, `${plural(line.length, "saved opening")} to apply to. `), "The form filler takes you from one to the next."), el("a", { ...toPosting(line[0], fills(line[0])), class: "button main", "data-key": "queue" }, "Start with ", line[0].company.split(", ")[0])));
  if (!jobs.length) {
    kids.push(el("div", { class: "empty big" }, el("p", null, "Save a posting and it lands here, even after the employer takes it down."),
      el("ol", { class: "how" }, el("li", null, icon("save"), el("b", null, "Save"), "what looks good, and see what closes first"), el("li", null, icon("done"), el("b", null, "Mark as applied"), `and get a reminder to follow up after ${FOLLOW_UP} days`), el("li", null, icon("calendar"), el("b", null, "Move it along"), "to interview and offer, with your notes next to it")),
      el("div", { class: "row" }, el("button", { type: "button", class: "button main", onclick: () => act.view("open") }, "See the openings"), add)));
  } else {
    kids.push(el("div", { class: "board" }, Object.entries(STAGES).map(([k, name]) => {
      const here = jobs.filter(j => stageOf(j.id) === k).sort((a, b) => k === "saved" ? (a.deadline || "9999").localeCompare(b.deadline || "9999") : (marks.applied[b.id] || {}).at - (marks.applied[a.id] || {}).at);
      const col = el("section", { class: "stage-" + k + (here.length ? "" : " none"), ondragover: e => { e.preventDefault(); col.classList.add("over"); }, ondragleave: e => { if (!col.contains(e.relatedTarget)) col.classList.remove("over"); },
        ondrop: e => { e.preventDefault(); col.classList.remove("over"); const j = jobs.find(x => x.id === e.dataTransfer.getData("text/plain")); if (j && stageOf(j.id) !== k) setStage(j, k); } },
        el("h2", null, name, el("span", { class: "n" }, String(here.length))), el("ul", null, here.map(j => card(j, here))));
      return col;
    })));
    if (dated.length) kids.push(el("p", { class: "row" }, el("button", { type: "button", class: "button", "data-key": "dates", onclick: () => saveCalendar(dated.map(j => ({ title: `Last day to apply: ${j.title}, ${j.company}`, day: j.deadline, url: j.url, warn: 2 })), "closing-dates") }, icon("calendar"), `Add ${plural(dated.length, "closing date")} to a calendar`)));
  }
  kids.push(keepPart(jobs));
  fill($("mine"), ...kids.filter(Boolean));
}
