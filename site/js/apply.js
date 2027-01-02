// The application itself: your answers for the forms, your files, a cover letter for each posting, and the form filler.
import { $, el, fill, icon, isLink, copy, toast, openDialog, closeDialog, isoDay, localDay, monthYear, shortId, list, plural, daysFrom } from "./util.js?v=dev";
import { db, tell, me, saveMe, kit, saveKit, forgetKit, letters, keepLetters, marks, keepMarks, everything, jobBy, nameParts, inbox, employer, startsFrom, isRemote, stillOpen } from "./data.js?v=dev";
import { pick, shownIn, placesIn, placeName } from "./filters.js?v=dev";
import { classYear, skills } from "./match.js?v=dev";
import { compose, team } from "./write.js?v=dev";
import { setMark, closesText, filler, fills } from "./parts.js?v=dev";
import { letterPdf } from "./pdf.js?v=dev";

let act = {};
let rewritten = false;                                      // a letter was changed while its window was open
export function wire(actions) {
  act = actions;
  $("letter").addEventListener("close", () => { if (rewritten) act.draw(); rewritten = false; });
  let soon;
  addEventListener("ai:changed", () => { clearTimeout(soon); soon = setTimeout(share, 500); });
  document.addEventListener("visibilitychange", () => { if (document.hidden) share(); });      // you are on your way to a form
  addEventListener("ai:back", e => takeBack(JSON.parse(e.detail)));
  addEventListener("ai:answers", () => openKit());
}

// ---------- your files ----------
// Kept in the browser's own database, since they are too large for where the rest is.
const MOST = 8 * 1024 * 1024;
export const FILES = { resume: "Resume", transcript: "Transcript" }, ACCEPT = ".pdf,.doc,.docx,.rtf,.txt";
const disk = (mode, work) => new Promise((done, fail) => {
  const ask = indexedDB.open("ai", 1);
  ask.onupgradeneeded = () => ask.result.createObjectStore("files");
  ask.onerror = () => fail(ask.error);
  ask.onsuccess = () => { const t = ask.result.transaction("files", mode), said = work(t.objectStore("files")); t.oncomplete = () => { ask.result.close(); done(said && said.result); }; t.onerror = t.onabort = () => { ask.result.close(); fail(t.error); }; };
});
export const fileOf = kind => disk("readonly", s => s.get(kind)).catch(() => null);
const keepFile = (kind, file) => disk("readwrite", s => file ? s.put(file, kind) : s.delete(kind));
async function takeFile(kind, file) {
  if (!file) return;
  if (!/\.(pdf|docx?|rtf|txt)$/i.test(file.name)) { toast("Forms take a PDF or a Word file."); return; }
  if (file.size > MOST) { toast("That file is larger than 8 MB, and most forms don't take it."); return; }
  const bytes = await file.arrayBuffer();
  let said = `${FILES[kind]} kept in this browser.`;
  try { await keepFile(kind, { name: file.name, type: file.type || "application/pdf", bytes, at: Date.now() }); tell(); }
  catch { said = "This browser doesn't let the page keep a file."; }
  if (kind === "resume") said = await readResume(file.name, bytes).catch(() => "") || said;
  toast(said);
}
// The resume fills in what is still empty. What you have entered yourself stays.
async function readResume(name, bytes) {
  const { readFile, facts } = await import("./resume.js?v=dev"), got = await readFile(name, bytes);
  if (!got) return "";
  if (got.text.split(/\s+/).length < 40) return `Resume kept, but ${got.locked ? "it is protected, so its text" : "its text"} can't be read. The employers' systems can't read it either. Save it as a PDF from Word or Google Docs once more.`;
  const found = facts(got.text, got.links), { first, last } = nameParts(), filled = [], take = (on, key, label) => { if (!found[key] || on[key]) return false; on[key] = found[key]; filled.push(label); return true; };
  me.resume = got.text;
  if (!first && !last && found.last) { me.name = `${found.first} ${found.last}`; filled.push("name"); }
  take(kit, "email", "email"); take(kit, "phone", "phone"); take(kit, "linkedin", "LinkedIn"); take(kit, "degree", "degree");
  if (take(kit, "city", "city")) { kit.state ||= found.state; kit.zip ||= found.zip || ""; }
  take(me, "school", "school"); take(me, "major", "major"); take(me, "grad", "graduation date"); take(me, "gpa", "GPA");
  saveKit(); saveMe(); act.draw();
  return filled.length ? `Read from your resume: ${list(filled)}. Check them once.` : "Resume kept and read.";
}
export function resumeButton(text, then) {
  const input = el("input", { type: "file", accept: ACCEPT, hidden: true, onchange: async e => { await takeFile("resume", e.target.files[0]); then(); } });
  return [input, el("button", { type: "button", class: "button", "data-key": "read resume", onclick: () => input.click() }, icon("list"), text)];
}
// For a copy of everything: the files as text, and back. What is here already stays.
export async function filesOut() {
  const out = {};
  for (const kind of Object.keys(FILES)) { const f = await fileOf(kind); if (f) out[kind] = { name: f.name, type: f.type, at: f.at, data: await new Promise(done => { const r = new FileReader(); r.onload = () => done(r.result.split(",")[1]); r.readAsDataURL(new Blob([f.bytes])); }) }; }
  return out;
}
export async function filesIn(all) {
  let n = 0;
  for (const kind of Object.keys(FILES)) {
    const f = (all || {})[kind];
    if (!f || typeof f.name !== "string" || typeof f.data !== "string" || f.data.length > MOST * 1.4 || await fileOf(kind)) continue;
    try { await keepFile(kind, { name: f.name, type: String(f.type || "application/pdf"), at: Number(f.at) || Date.now(), bytes: Uint8Array.from(atob(f.data), c => c.charCodeAt(0)).buffer }); n++; } catch { /* not a file of ours, or no room */ }
  }
  for (const [id, l] of Object.entries(letters)) await keepFile("letter " + id, { name: l.name, type: "application/pdf", bytes: letterPdf(l.text).buffer, at: l.at }).catch(() => {});
  tell();
  return n;
}
// The letter as a file, for the form filler. Typing would write it over and over, so it waits for a pause.
let soon;
function keepLetterFile(id) {
  clearTimeout(soon);
  soon = setTimeout(async () => { const l = letters[id]; await keepFile("letter " + id, l ? { name: l.name, type: "application/pdf", bytes: letterPdf(l.text).buffer, at: l.at } : null).catch(() => {}); tell(); }, 400);
}

// ---------- your answers ----------
const YESNO = [["", "Not set"], ["yes", "Yes"], ["no", "No"]];
const DEGREES = ["Bachelor of Science", "Bachelor of Arts", "Bachelor of Business Administration", "Associate degree", "Master of Science", "Master of Business Administration", "Master of Accounting"];
const STATES = "AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split(" ");
const us = s => s ? localDay(s).toLocaleDateString("en-US", { month: "2-digit", day: "2-digit", year: "numeric" }) : "";
const usMonth = s => s ? `${s.slice(5, 7)}/${s.slice(0, 4)}` : "";
const keep = (key, value) => { kit[key] = value; saveKit(); };
const keepMine = (key, value) => { me[key] = value; saveMe(); };

// One line: what forms call it, your answer, and a button that copies it.
function line(label, input, text, hint) {
  const button = el("button", { type: "button", class: "round", "aria-label": `Copy: ${label}`, title: "Copy", onclick: () => copy(text(), `${label} copied.`) }, icon("copy"));
  const show = () => { button.disabled = !text(); };
  input.addEventListener("input", show); input.addEventListener("change", show); show();
  return el("div", { class: "answer-line" }, el("label", { class: "field" }, el("span", null, label), input, hint && el("small", null, hint)), button);
}
const box = (key, more) => el("input", { type: "text", value: kit[key], autocomplete: "off", ...more, oninput: e => keep(key, e.target.value.trim()) });
const own = (label, key, more, hint) => line(label, box(key, more), () => kit[key], hint);
const choice = (label, key, options, hint) => line(label, el("select", { onchange: e => { keep(key, e.target.value); if (key === "sponsor") { keepMine("visa", e.target.value === "yes"); act.draw(); } } }, options.map(([v, t]) => el("option", { value: v, selected: v === kit[key] }, t))), () => (options.find(([v]) => v && v === kit[key]) || [])[1] || "", hint);
const STARTERS = ["Why do you want to work here?", "Why accounting?", "Tell us about yourself", "A time you worked in a team", "A problem you solved", "Your greatest strength"];

export function openKit(goal) {
  const body = $("kit-body"), part = (id, title, ...kids) => el("section", { id: "kit-" + id }, el("h3", null, title), kids), { first, last } = nameParts();
  if (!kit.sponsor && me.visa) kit.sponsor = "yes";
  const named = (label, key, value, more) => line(label, el("input", { type: "text", value, autocomplete: "off", ...more, oninput: e => { Object.assign(kit, nameParts(), { [key]: e.target.value.trim() }); saveKit(); keepMine("name", [kit.first, kit.last].filter(Boolean).join(" ")); } }), () => nameParts()[key]);
  const mine = (label, key, more) => line(label, el("input", { type: "text", value: me[key], autocomplete: "off", ...more, oninput: e => keepMine(key, e.target.value.trim()), onchange: () => act.draw() }), () => me[key]);
  fill(body,
    el("p", { class: "lead" }, "Type it once. Then copy it from here into any application form, or let the form filler do that. Everything stays in this browser."),
    part("filler", filler() ? "The form filler is on" : "Let forms fill themselves in", ...fillerText()),
    part("files", "Your files", el("div", { id: "kit-rows", class: "files" })),
    part("you", "About you", el("div", { class: "lines" }, named("First name", "first", first, { autocomplete: "given-name" }), named("Last name", "last", last, { autocomplete: "family-name" }), own("Email", "email", { type: "email", autocomplete: "email", spellcheck: "false" }), own("Phone", "phone", { type: "tel", autocomplete: "tel" }),
      own("Street", "street", { autocomplete: "street-address" }), own("City", "city", { autocomplete: "address-level2" }), choice("State", "state", [["", "Not set"], ...STATES.map(s => [s, s])]), own("ZIP code", "zip", { inputmode: "numeric", autocomplete: "postal-code" }),
      own("LinkedIn", "linkedin", { type: "url", placeholder: "https://www.linkedin.com/in/", spellcheck: "false" }), own("Website", "site", { type: "url", spellcheck: "false" }, "If you have one"))),
    part("school", "School", el("div", { class: "lines" }, mine("School", "school"), choice("Degree", "degree", [["", "Not set"], ...DEGREES.map(d => [d, d])]), mine("Major", "major", { placeholder: "Accounting" }), own("Minor", "minor"),
      line("Started in", el("input", { type: "month", value: kit.began, oninput: e => keep("began", e.target.value) }), () => usMonth(kit.began)), line("Graduating in", el("input", { type: "month", value: me.grad, onchange: e => { keepMine("grad", /^20\d\d-\d\d$/.test(e.target.value) ? e.target.value : ""); act.draw(); } }), () => usMonth(me.grad)),
      line("GPA", el("input", { type: "text", value: me.gpa, inputmode: "decimal", autocomplete: "off", onchange: e => { const n = Number(e.target.value.trim().replace(",", ".")); keepMine("gpa", n > 0 && n <= 4.5 ? String(n) : ""); e.target.value = me.gpa; act.draw(); } }), () => me.gpa))),
    part("usual", "What they usually ask", el("div", { class: "lines" }, choice("Are you legally authorized to work in the U.S.?", "work", YESNO), choice("Will you need visa sponsorship, now or later?", "sponsor", YESNO), choice("Are you at least 18?", "adult", YESNO), choice("Have you worked for this employer before?", "before", YESNO, "The form filler leaves this one to you where your experience names the employer"), choice("Would you move for the job?", "move", YESNO), choice("Can you be in the office as often as the job asks?", "office", [["", "Ask me each time"], ["yes", "Yes"]], "Where a question names other places, dates or hours, it is left to you"),
      line("First day you can work", el("input", { type: "date", value: pick.start, onchange: e => { if (!e.target.value || e.target.checkValidity()) act.firstDay(e.target.value); } }), () => us(pick.start), "Also the filter “Not before”"), line("Last day", el("input", { type: "date", value: kit.until, onchange: e => keep("until", e.target.value) }), () => us(kit.until)),
      own("Pay you expect", "pay", { placeholder: "Open" }), own("How did you hear about us?", "heard", { placeholder: "Company website" }),
      choice("Gender, race, veteran and disability", "self", [["", "Leave them to me"], ["decline", "I don't wish to answer"]], "These questions are voluntary, and employers may not use the answers to choose"))),
    part("words", "In your own words", ownWords()));
  drawFiles();
  openDialog($("kit"));
  body.scrollTop = 0;
  if (goal) $("kit-" + goal)?.scrollIntoView({ block: "start" });
}
function ownWords() {
  const area = (label, key, hint, rows) => line(label, el("textarea", { rows, value: kit[key], spellcheck: "true", oninput: e => keep(key, e.target.value.trim()) }), () => kit[key], hint), holder = el("div", { class: "own-answers" });
  const draw = focus => {
    fill(holder, kit.answers.map((x, i) => el("div", { class: "own-answer" }, el("label", { class: "field" }, el("span", null, "Question"), el("input", { type: "text", value: x.q, maxlength: 300, oninput: e => { x.q = e.target.value; saveKit(); } })),
      line("Answer", el("textarea", { rows: "4", value: x.a, spellcheck: "true", oninput: e => { x.a = e.target.value; saveKit(); } }), () => x.a),
      el("button", { type: "button", class: "link quiet", onclick: () => { const [old] = kit.answers.splice(i, 1); saveKit(); draw(); toast("Answer removed.", "Undo", () => { kit.answers.splice(i, 0, old); saveKit(); draw(); }); } }, "Remove"))),
      el("div", { class: "chips" }, STARTERS.filter(q => !kit.answers.some(x => x.q === q)).map(q => el("button", { type: "button", class: "chip", onclick: () => add(q) }, icon("add"), q)), el("button", { type: "button", class: "chip", onclick: () => add("") }, icon("add"), "Another question")));
    if (focus) { const all = holder.querySelectorAll(focus); all[all.length - 1]?.focus(); }
  };
  const add = q => { kit.answers.push({ q, a: "" }); saveKit(); draw(q ? "textarea" : "input"); };
  draw();
  return [area("Your experience, in two or three sentences", "experience", "For cover letters and emails. What you did, where, and with what result", "4"), el("p", { class: "hint" }, "Answers to questions that come up again and again. The form filler uses the one whose question is closest."), holder];
}
async function drawFiles() {
  const box = $("kit-rows");
  if (!box) return;
  const rows = await Promise.all(Object.entries(FILES).map(async ([kind, name]) => {
    const file = await fileOf(kind), input = el("input", { type: "file", accept: ACCEPT, hidden: true, onchange: async e => { await takeFile(kind, e.target.files[0]); if (kind === "resume") openKit("files"); else drawFiles(); } });
    const save = () => { const url = URL.createObjectURL(new Blob([file.bytes], { type: file.type })), a = el("a", { href: url, download: file.name }); document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 1e4); };
    return el("div", { class: "file" }, icon("list"), el("div", null, el("b", null, name), el("span", null, file ? file.name : "Not chosen yet")), input,
      el("button", { type: "button", class: "button", onclick: () => input.click() }, file ? "Replace" : "Choose"), file && el("button", { type: "button", class: "round", "aria-label": `Save ${name.toLowerCase()} to this device`, title: "Save to this device", onclick: save }, icon("get")), file && el("button", { type: "button", class: "round", "aria-label": `Remove ${name.toLowerCase()}`, title: "Remove", onclick: async () => { await keepFile(kind, null).catch(() => {}); tell(); drawFiles(); } }, icon("hide")));
  }));
  fill(box, ...rows, me.resume && el("details", { class: "more" }, el("summary", null, "What a program reads in your resume"), el("p", { class: "hint" }, "Employers' systems read it much like this. If something is garbled or missing, save it as a PDF from Word or Google Docs once more."), el("div", { class: "read", tabindex: "0" }, me.resume)));
}
// Everything that forms would get: the answers, what they take from your details, the files, the letters, and what the form filler keeps of all that.
const FROM_ME = { name: "", school: "", major: "", grad: "", year: "", yearIn: 0, gpa: "", visa: false, resume: "" };
export async function forgetAnswers() {
  const there = forgetThere(), old = { me: { ...me }, letters: { ...letters }, kit: forgetKit() };      // the form filler first, in case you close the page right away
  Object.assign(me, FROM_ME); saveMe();
  for (const id in letters) delete letters[id];
  keepLetters(); closeDialog($("kit")); act.draw();
  const files = [];
  for (const kind of [...Object.keys(FILES), ...Object.keys(old.letters).map(id => "letter " + id)]) { const f = await fileOf(kind); if (f) { files.push([kind, f]); await keepFile(kind, null).catch(() => {}); } }
  const gone = await there; tell();
  toast(`Your answers, files and cover letters are gone${gone ? ", here and in the form filler" : " from this page"}.${gone === false ? " The form filler didn't answer. Remove it at chrome://extensions to be sure." : ""}`, "Undo", async () => { Object.assign(kit, old.kit); Object.assign(me, old.me); Object.assign(letters, old.letters); saveKit(); saveMe(); keepLetters(); for (const [kind, f] of files) await keepFile(kind, f).catch(() => {}); tell(); act.draw(); });
}
// true once the form filler has forgotten, false when it doesn't say so, and null when there is none.
const forgetThere = () => filler() ? new Promise(done => { const heard = e => { clearTimeout(late); done(e.detail === "yes"); }, late = setTimeout(() => { removeEventListener("ai:forgotten", heard); done(false); }, 3000); addEventListener("ai:forgotten", heard, { once: true }); dispatchEvent(new Event("ai:forget")); }) : Promise.resolve(null);
// What is still there after "Clear my details".
export const leftOver = async () => Object.entries(kit).some(([k, v]) => k !== "answers" && v) || kit.answers.length > 0 || Object.keys(letters).length > 0 || Boolean(await fileOf("resume") || await fileOf("transcript"));

// ---------- the form filler ----------
const NEWEST = "1.0";                                       // the version in extension/manifest.json
const ZIP = new URL("form-filler.zip", location.href.split("#")[0]).href, desktop = matchMedia("(hover: hover) and (pointer: fine)");
function fillerText() {
  const older = filler() && filler() !== NEWEST && el("p", { class: "notice" }, `Yours is version ${filler()}, and ${NEWEST} is out. `, el("a", { href: ZIP, download: "form-filler.zip" }, "Download it"), ", put it in place of the old folder, and press the round arrow next to it on ", el("button", { type: "button", class: "link", onclick: () => copy("chrome://extensions", "Copied. Paste it into the address bar.") }, "chrome://extensions"), ".");
  if (filler()) return [older, el("p", null, "It starts by itself only where you ask for it, with ", el("b", null, "Open and fill in"), " on a posting. Anywhere else, click ", el("b", null, "Fill in this form"), " on the page, or its button in the toolbar. A small window shows what went in and what is left for you. Read it through and press Submit yourself."),
    el("p", { class: "hint" }, "It keeps a copy of your answers and files in this browser. “Clear all of it” below clears that too, and so does a right click on its button in the toolbar, under Options.")];
  return [el("p", null, "A small extension for Chrome, Edge and Brave on a computer fills in application forms with what you enter here: Workday, Greenhouse, Oracle, ADP and most others. It attaches your files, shows what is left for you, and never presses Submit."),
    desktop.matches ? el("ol", { class: "numbered" }, el("li", null, el("a", { href: ZIP, download: "form-filler.zip" }, "Download it"), " and open the file, so that you have a folder."), el("li", null, "Go to ", el("button", { type: "button", class: "link", onclick: () => copy("chrome://extensions", "Copied. Paste it into the address bar.") }, "chrome://extensions"), " and turn on ", el("b", null, "Developer mode"), " at the upper right."), el("li", null, "Choose ", el("b", null, "Load unpacked"), " and pick the folder. Then load this page again."))
      : el("p", { class: "hint" }, "Open this page on your computer to set it up. On a phone, copy your answers from the list below.")];
}

// Saved, still open and not applied yet: what closes first comes first.
export const queue = () => everything().filter(j => marks.saved[j.id] && !marks.applied[j.id] && isLink(j.url) && !j.gone && stillOpen(j) && !(j.opens && daysFrom(j.opens) > 0)).sort((a, b) => (a.deadline || "9999").localeCompare(b.deadline || "9999") || marks.saved[a.id].at - marks.saved[b.id].at);
// Hands over what it needs, and hears what it has done since. Both stay in this browser. The other end is extension/site.js.
export async function share() {
  if (!filler() || !db.ready) return;
  const files = {}, brief = j => ({ id: shortId(j.id), title: j.title, company: j.company, url: j.url, places: j.places, closes: j.deadline ? closesText(j).toLowerCase() : "" });
  for (const kind of Object.keys(FILES)) { const f = await fileOf(kind); if (f) files[kind] = f.at; }
  const { school, major, grad, gpa, resume } = me, all = everything().filter(j => isLink(j.url) && !j.gone), ready = Object.entries(letters).filter(([, l]) => !blanks(l.text).length);      // a letter that still says [why this firm] is no letter yet
  dispatchEvent(new CustomEvent("ai:bundle", { detail: JSON.stringify({ me: { ...kit, ...nameParts(), school, major, grad, gpa, resume, year: classYear(), start: pick.start }, letters: Object.fromEntries(ready.map(([id, { text, at, name }]) => [id, { text, at, name }])), files, queue: queue().map(brief), open: all.map(brief) }) }));
}
function takeBack({ sent = [], learned = [] }) {
  if (!db.ready) return;                                     // it says so again once the list is here
  for (const s of sent) { const j = jobBy(s.id); if (j && !marks.applied[j.id]) { setMark("applied", j); marks.applied[j.id].at = s.at; keepMarks("applied"); } }
  if (learned.length) { kit.answers = [...kit.answers.filter(x => !learned.some(y => y.q === x.q)), ...learned.map(({ q, a }) => ({ q, a }))]; saveKit(); toast(`${plural(learned.length, "answer")} from a form added to yours.`); }
  dispatchEvent(new CustomEvent("ai:taken", { detail: JSON.stringify({ sent: sent.map(s => s.id), learned: learned.map(x => x.q) }) }));
}

// ---------- what a posting wants ----------
export function applyPart(job) {
  if (job.own || job.gone) return null;
  const write = job.write || /^(hand|page)\//.test(job.id) && employer(job.company).phone && inbox(job).length, letter = letters[shortId(job.id)], out = [];      // a small firm without a form, or an address in the posting itself
  out.push(el("p", null, job.send.length ? `It asks for ${list(job.send.map(s => s.toLowerCase()))}.` : "The posting doesn't say what to send. A resume is enough almost everywhere.", job.write ? ` It gives ${job.write} for applications or questions.` : ""));
  out.push(el("div", { class: "row" },
    el("button", { type: "button", class: "button", "data-key": "letter", onclick: () => openLetter(job) }, icon("edit"), letter ? "Your cover letter" : "Write a cover letter"),
    el("button", { type: "button", class: "button", "data-key": "kit", onclick: () => openKit() }, icon("copy"), "Your answers for the form"),
    write && el("button", { type: "button", class: "button", "data-key": "apply by mail", onclick: () => compose({ job, firm: job.company, kind: "apply" }) }, icon("mail"), "Apply by email")));
  const empty = letter ? blanks(letter.text).length : 0;
  if (filler() && empty) out.push(el("p", { class: "hint" }, `Your cover letter still has ${plural(empty, "blank")}. The form filler takes it along once ${empty === 1 ? "that is" : "they are"} filled in.`));
  out.push(el("p", { class: "hint" }, fills(job) ? "“Open and fill in” goes to the posting, and as soon as its form is there, the form filler fills it in. Read it through and press Submit yourself." : filler() ? "This employer has a form of its own. Open it, and then click the form filler's button in the toolbar." : [el("button", { type: "button", class: "link", "data-key": "filler", onclick: () => openKit("filler") }, "Let the form fill itself in"), ", with a small extension for your computer."]));
  return out;
}

// ---------- cover letters ----------
// The duties are in the posting's own words, and most start with what one would do: "Assist senior staff with audits".
const VERB = /^(analyze|assist|build|collaborate|collect|communicate|compile|complete|conduct|contribute|coordinate|create|develop|document|draft|ensure|evaluate|examine|execute|gain|gather|help|identify|interact|join|learn|maintain|monitor|organize|participate|perform|post|prepare|process|provide|reconcile|record|research|review|shadow|support|take|test|track|update|verify|work)\b/i;
const low = s => s.charAt(0).toLowerCase() + s.slice(1);
const long = s => localDay(s).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" });
export function draftLetter(job) {
  const { first, last } = nameParts(), name = [first, last].filter(Boolean).join(" ") || "[your name]", who = team(job.company), year = classYear().toLowerCase(), places = placesIn(job, shownIn(job)[0]), place = places.length === 1 && !isRemote(job) && !/new york|nyc|\bNY\b|chicago|boston/i.test(job.title) ? ` in ${placeName(places[0])}` : "";
  const title = `${/^(the|a|an) /i.test(job.title) ? "" : "the "}${job.title}${/\b(internships?|program|co-?op|opportunit(y|ies)|position|placement|experience)\)?$/i.test(job.title) ? "" : " position"}`, season = job.seasons.length === 1 && !/\b20\d\d\b/.test(job.title) ? ` for ${job.seasons[0].replace(/^[A-Z]/, c => c.toLowerCase())}` : "";
  const a = year ? (year === "first-year" ? "a first-year student" : `a ${year}`) : "a student", gpa = parseFloat(me.gpa) >= 3.3 ? ` My GPA is ${me.gpa}.` : "";
  const does = job.does.filter(t => VERB.test(t) && t.length < 150).slice(0, 2).map(t => low(t.replace(/[.;]$/, ""))), { has } = skills(job), named = job.tools.length + job.topics.length > 0;
  const start = pick.start && !(job.starts.length && !startsFrom(job, pick.start).length) ? ` I can start on ${long(pick.start)}${kit.until > pick.start ? ` and work until ${long(kit.until)}` : ""}.` : "";
  const contact = [[kit.city, kit.state].filter(Boolean).join(", "), kit.email, kit.phone, kit.linkedin.replace(/^https?:\/\/(www\.)?/, "").replace(/\/$/, "")].filter(Boolean).join("  |  ");
  return [
    [name, contact].filter(Boolean).join("\n"), long(isoDay(new Date())), `Dear ${who} recruiting team,`,
    `I'm applying for ${title}${season}${place}. I'm ${a} at ${me.school || "[your school]"}, where I study ${low(me.major || "accounting")}${me.grad ? ` and graduate in ${monthYear(me.grad)}` : ""}.${gpa}`,
    kit.experience || "[Two or three sentences about what you have done that is closest to this work: where, what, and with what result.]",
    [does.length > 0 && `In this internship I'd ${list(does)}. [Why that is the work you want to do.]`, named && has.length > 1 && `I already know ${list(has.slice(0, 4).map(s => job.tools.includes(s) || /^[A-Z]{2}/.test(s) ? s : low(s)))} from my own work.`].filter(Boolean).join(" "),
    `[Why ${who}: one thing from its website, an event, or a talk with someone who works there.]`,
    `${start ? start.trim() + " " : ""}Thank you for reading my application. I'd be glad to talk whenever it suits you.`,
    `Sincerely,\n${name}`,
  ].filter(Boolean).join("\n\n");
}
const blanks = text => text.match(/\[[^\]\n]+\]/g) || [];
export function openLetter(job) {
  const id = shortId(job.id), kept = letters[id], area = el("textarea", { id: "letter-text", rows: "18", spellcheck: "true", value: kept ? kept.text : draftLetter(job), "aria-label": "Your cover letter" }), left = el("p", { class: "left", role: "status" });
  const name = () => `${[nameParts().first, nameParts().last].filter(Boolean).join(" ") || "Cover letter"} - Cover letter - ${team(job.company)}`.replace(/[\\/:*?"<>|]+/g, " ").trim() + ".pdf";
  const save = () => { letters[id] = { text: area.value, at: Date.now(), title: job.title, company: job.company, name: name() }; rewritten = true; keepLetters(); keepLetterFile(id); };
  const next = () => { const from = area.selectionEnd || 0, all = [...area.value.matchAll(/\[[^\]\n]+\]/g)], m = all.find(x => x.index >= from) || all[0]; if (m) { area.focus(); area.setSelectionRange(m.index, m.index + m[0].length); } };
  const grow = () => { const sc = area.closest(".body"), at = sc.scrollTop; area.style.height = "auto"; area.style.height = area.scrollHeight + 2 + "px"; sc.scrollTop = at; };
  let count = -1;
  const update = () => {
    const n = blanks(area.value).length, words = area.value.split(/\s+/).filter(Boolean).length;
    $("letter-words").textContent = `${plural(words, "word")}${words > 420 ? ". Half a page to one page reads best." : ""}`;
    if (n === count) return;
    count = n;
    fill(left, ...(n ? [`${n} ${n === 1 ? "blank" : "blanks"} left that only you can fill in. `, el("button", { type: "button", class: "link", onclick: next }, "Go to the next one")] : [icon("done"), "Nothing left to fill in. Read it once more before you send it."]));
    left.classList.toggle("done", !n);
  };
  area.addEventListener("input", () => { save(); update(); grow(); });
  $("letter-title").textContent = `Cover letter for ${job.company}`;
  fill($("letter-body"), el("p", { class: "hint" }, `For ${job.title}. The draft takes what it can from the posting and your details. What you change stays in this browser.`), el("div", { class: "field" }, area), el("p", { id: "letter-words", class: "hint" }),
    el("div", { class: "tips" }, el("h3", null, "What works"), el("ul", null, ["Say one thing about this employer that wouldn't fit any other.", "Show one result with a number, such as hours saved or returns prepared.", "Use the posting's own words where they are true of you."].map(x => el("li", null, x)))));
  fill($("letter-foot"), left, el("div", { class: "send" },
    el("button", { type: "button", class: "button main", onclick: () => { save(); const pdf = letterPdf(area.value), url = URL.createObjectURL(new Blob([pdf], { type: "application/pdf" })), a = el("a", { href: url, download: name() }); document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 1e4); } }, icon("get"), "Save as PDF"),
    el("button", { type: "button", class: "button", onclick: () => copy(area.value, "Letter copied.") }, icon("copy"), "Copy"),
    kept && el("button", { type: "button", class: "button plain", onclick: () => { const old = letters[id]; delete letters[id]; rewritten = true; keepLetters(); keepLetterFile(id); openLetter(job); toast("A new draft.", "Undo", () => { letters[id] = old; keepLetters(); keepLetterFile(id); openLetter(job); }); } }, "Start over")));
  openDialog($("letter"));
  $("letter-body").scrollTop = 0; update(); grow();
}
