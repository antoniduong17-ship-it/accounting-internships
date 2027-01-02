// People you know at an employer, or would like to: whom you wrote to, when you talk, and when to write again. Only this browser has them.
import { $, el, fill, icon, plural, list, daysFrom, weekday, dayText, leftText, isoDay, localDay, copy, toast, saveCalendar, openDialog, closeDialog, isLink, away } from "./util.js?v=dev";
import { db, marks, known, keepKnown, namesOf, employer } from "./data.js?v=dev";
import { logo, tag } from "./parts.js?v=dev";
import { compose, onSent } from "./write.js?v=dev";

let act = {};
export const wire = actions => { act = actions; };
const WAIT = 7, QUIET = 75, FEW = 30;                       // days until it's time to write once more, and to say hello again; rows shown at first
const since = t => -daysFrom(isoDay(new Date(t))), dayOf = t => dayText(isoDay(new Date(t)));

// ---------- where things stand with someone ----------
const GROUPS = { thank: "Say thank you", talk: "A day is set", wait: "Waiting for an answer", write: "Still to write to", touch: "Stay in touch", quiet: "No answer so far" };
export function stepOf(p) {
  if (p.day && daysFrom(p.day) >= 0) return "talk";
  if (p.day && !(p.thanked >= localDay(p.day).getTime())) return "thank";
  if (p.day || p.touched) return "touch";
  return !p.wrote ? "write" : p.again && since(p.again) > 2 * WAIT ? "quiet" : "wait";
}
const lastOf = p => Math.max(p.wrote || 0, p.again || 0, p.thanked || 0, p.touched || 0, p.day ? localDay(p.day).getTime() : 0);
const isDue = (p, step = stepOf(p)) => step === "thank" || step === "wait" && !p.again && since(p.wrote) >= WAIT || step === "touch" && since(lastOf(p)) >= QUIET;
// Another tab may have read the list anew since p was drawn, so what counts is its id.
function note(p, facts) { known[p.id] = Object.assign(known[p.id] || p, facts, { changed: Date.now() }); keepKnown(); }
onSent((p, step, address) => note(p, { [step === "wrote" && p.wrote ? "again" : step]: Date.now(), ...(address && !p.email ? { email: address } : {}) }));

const write = (p, kind) => compose({ firm: p.firm, person: p, kind });
// The first message: about the posting there that you applied to or saved, if there is one.
const HIRES = /recruit|talent|human res|\bhr\b|campus|people/i;
export function writeFirst(p) {
  const at = name => Object.values(marks[name]).filter(m => m.job && p.firm && m.job.company.split(", ")[0] === p.firm.split(", ")[0] && m.stage !== "closed").sort((a, b) => b.at - a.at)[0], applied = at("applied"), m = applied || at("saved");
  compose({ job: m && m.job, firm: p.firm, person: p, kind: !HIRES.test(p.role || "") ? "alumni" : applied ? "followup" : m || db.jobs.some(j => p.firm && j.company.split(", ")[0] === p.firm) ? "question" : "firm" });
}
const button = (p, text, go, main) => el("button", { type: "button", class: "button" + (main ? " main" : ""), "data-key": `person ${text} ${p.id}`, "aria-label": `${text}: ${p.name}`, onclick: go }, text);
const quietly = (p, text, facts) => el("button", { type: "button", class: "link", "data-key": `person ${text} ${p.id}`, "aria-label": `${text}: ${p.name}`, onclick: () => { note(p, facts()); act.draw(); } }, text);
// What to do next about someone, for "Next steps" in your own list.
export function peopleSteps() {
  const out = [];
  for (const p of Object.values(known)) {
    const step = stepOf(p), n = p.day ? daysFrom(p.day) : 0, add = (when, glyph, text, ...more) => out.push({ when, person: p, glyph, text, brief: step === "wait" ? `Write to ${p.name} once more` : text, more });
    if (step === "talk" && n <= 14) add(n, "people", `Talk with ${p.name} ${n < 2 ? leftText(n) : "on " + weekday(p.day)}`, button(p, "Get ready", () => act.guide(p.firm, "chats")));
    if (step === "thank" && n >= -14) add(0, "mail", `Thank ${p.name} for the talk`, button(p, "Write", () => write(p, "thanks")), quietly(p, "Already done", () => ({ thanked: Date.now() })));
    if (step === "wait" && isDue(p, step)) add(16, "mail", `No answer from ${p.name} for ${plural(since(p.wrote), "day")}`, button(p, "Write once more", () => write(p, "again")), quietly(p, "Already done", () => ({ again: Date.now() })));
    if (step === "touch" && isDue(p, step)) add(40, "people", `Let ${p.name} hear from you again`, button(p, "Write", () => write(p, "later")), quietly(p, "Already done", () => ({ touched: Date.now() })));
  }
  return out;
}

// ---------- one person ----------
export const personLine = p => [p.role, p.firm, p.covers].filter(Boolean).join(", ");
export function reachBits(p) {
  return [p.email && el("button", { type: "button", class: "link", "data-key": "mail " + p.id, onclick: () => copy(p.email, "Address copied.") }, p.email),
    p.phone && el("a", { href: "tel:" + p.phone.replace(/[^\d+]/g, ""), class: "quiet" }, icon("phone"), p.phone),
    isLink(p.link) && el("a", { ...away(p.link), class: "quiet" }, "Where it's from")];
}
function row(p, openings) {
  const step = stepOf(p), due = isDue(p, step), n = p.day ? daysFrom(p.day) : 0;
  const said = {
    write: () => "", talk: () => `You talk ${n < 2 ? leftText(n) : "on " + weekday(p.day)}.`, thank: () => `You talked ${dayText(p.day)}.`, touch: () => `Last contact ${dayOf(lastOf(p))}.${due ? " A good moment to write again." : ""}`,
    wait: () => p.again ? `You wrote twice, the second time ${dayOf(p.again)}.` : `You wrote ${dayOf(p.wrote)}.${due ? " Time to write once more." : " Give it a week."}`, quiet: () => `You wrote twice, the second time ${dayOf(p.again)}. Better ask someone else.`,
  }[step]();
  const day = el("label", { class: "day" }, el("span", null, step === "talk" ? "Day of the talk" : "They said yes? Day of the talk"), el("input", { type: "date", value: step === "talk" ? p.day : "", min: "2020-01-01", "data-key": "person day " + p.id, onchange: e => { if (!e.target.value || e.target.checkValidity()) { note(p, { day: e.target.value || "" }); act.draw(); } } }));
  return el("li", { class: "firm" }, logo(p.firm || p.name),
    el("div", { class: "about" }, el("h3", null, p.name, " ", openings > 0 && tag(plural(openings, "opening"), "good")), el("p", { class: "who" }, [p.role, p.firm, p.covers].filter(Boolean).map(t => el("span", null, t))),
      p.met && el("p", { class: "does" }, p.met), p.note && el("p", { class: "does" }, p.note), el("p", { class: "facts" }, reachBits(p)), said && el("p", { class: "said" + (due ? " late" : "") }, said), (step === "wait" || step === "talk") && day),
    el("div", { class: "row" },
      step === "write" && button(p, "Write", () => writeFirst(p)),
      step === "wait" && [due && button(p, "Write once more", () => write(p, "again")), quietly(p, "They answered", () => ({ touched: Date.now() }))],
      step === "talk" && [button(p, "Get ready", () => act.guide(p.firm, "chats")), el("button", { type: "button", class: "round", title: "Add to a calendar", "aria-label": `Add the talk with ${p.name} to a calendar`, onclick: () => saveCalendar([{ title: `Talk with ${p.name}${p.firm ? ", " + p.firm : ""}`, day: p.day, text: [p.phone, p.email].filter(Boolean).join(", "), warn: 1 }], "talk") }, icon("calendar"))],
      step === "thank" && [button(p, "Say thank you", () => write(p, "thanks")), quietly(p, "Already done", () => ({ thanked: Date.now() }))],
      step === "touch" && button(p, "Write again", () => write(p, "later")),
      el("button", { type: "button", class: "round", title: "Change", "aria-label": `Change ${p.name}`, "data-key": "person change " + p.id, onclick: () => openPerson(p) }, icon("edit"))));
}

// ---------- the list ----------
const show = { q: "", all: false };
export function knownTab() {
  const everyone = Object.values(known), words = show.q.toLowerCase().split(/\s+/).filter(Boolean), open = new Map();
  for (const j of db.jobs) { const name = j.company.split(", ")[0]; if (!marks.hidden[j.id]) open.set(name, (open.get(name) || 0) + 1); }
  const wanted = new Set([...Object.values(marks.saved), ...Object.values(marks.applied)].map(m => m.job && m.job.company)), n = p => open.get((p.firm || "").split(", ")[0]) || 0;
  const found = everyone.filter(p => words.every(w => [p.name, p.firm, p.role, p.covers, p.met].join(" ").toLowerCase().includes(w)));
  const add = el("button", { type: "button", class: "button main", "data-key": "person add", onclick: () => openPerson() }, icon("add"), "Add someone"), paste = el("button", { type: "button", class: "button", "data-key": "person paste", onclick: openPaste }, icon("put"), "Bring in a list");
  const lead = el("p", { class: "lead" }, "Whom you met, whom you wrote to and when you talk. My list then reminds you to write once more, to say thank you and to stay in touch. It all stays in this browser.");
  if (!everyone.length) return [lead, el("div", { class: "empty big" },
    el("ol", { class: "how" }, el("li", null, icon("find"), el("b", null, "Write someone down"), "from a fair, a class, LinkedIn or an employer's page"), el("li", null, icon("mail"), el("b", null, "Ask for 15 minutes"), "with a message that starts filled in, and a reminder after a week"), el("li", null, icon("people"), el("b", null, "Talk, thank, stay in touch"), "each step has its day and its message")),
    el("div", { class: "row" }, add, paste, el("button", { type: "button", class: "link", "data-key": "chats", onclick: () => act.guide("", "chats") }, "How a coffee chat goes")))];
  const groups = Object.entries(GROUPS).map(([step, title]) => {
    const here = found.filter(p => stepOf(p) === step).sort((a, b) => isDue(b) - isDue(a) || (step === "talk" ? a.day.localeCompare(b.day) : step === "write" ? wanted.has(b.firm) - wanted.has(a.firm) || Boolean(n(b)) - Boolean(n(a)) || (a.firm || "").localeCompare(b.firm || "") : lastOf(b) - lastOf(a)) || a.name.localeCompare(b.name));
    const few = show.all || step !== "write" ? here : here.slice(0, FEW);
    return here.length > 0 && el("section", { class: "month" }, el("h2", null, title, el("span", { class: "n" }, String(here.length))), el("ul", { class: "rows" }, few.map(p => row(p, n(p)))),
      here.length > few.length && el("p", { class: "rest" }, el("button", { type: "button", class: "button", "data-key": "all people", onclick: () => { show.all = true; act.draw(); } }, `Show all ${here.length}`)));
  });
  return [lead, el("div", { class: "find" }, everyone.length > 6 && el("label", { class: "search" }, el("span", { class: "sr" }, "Search your contacts"), icon("search"), el("input", { type: "search", value: show.q, placeholder: "Name or employer", "data-key": "person q", autocomplete: "off", spellcheck: "false", oninput: e => { show.q = e.target.value; act.draw(); } })), add, paste),
    ...groups, !found.length && el("div", { class: "empty" }, el("p", null, "Nobody by that name."))];
}

// ---------- adding and changing ----------
const box = (type, value, more) => el("input", { type, value: value || "", autocomplete: "off", ...more }), field = (text, node, hint) => el("label", { class: "field" }, el("span", null, text), node, hint && el("small", null, hint));
export const employerNames = () => [...new Set([...Object.keys(db.employers), ...db.jobs.map(j => j.company.split(", ")[0])])].sort((a, b) => a.localeCompare(b));
export const employerList = id => el("datalist", { id }, employerNames().map(n => el("option", { value: n })));
export function openPerson(old, start = {}) {
  const p = old || start, name = box("text", p.name, { required: true, maxlength: 80 }), firm = box("text", p.firm, { list: "person-firms", maxlength: 80 }), role = box("text", p.role, { maxlength: 80 }), email = box("email", p.email, { spellcheck: "false", maxlength: 120 }), phone = box("tel", p.phone, { maxlength: 40 });
  const met = box("text", p.met, { maxlength: 120, placeholder: "Career fair in October" }), link = box("url", p.link, { placeholder: "https://", inputmode: "url" }), notes = el("textarea", { rows: "3", value: p.note || "", placeholder: "What you talked about, what they advised" }), wrong = el("p", { class: "wrong", role: "alert", hidden: true }), guess = el("p", { class: "hint", role: "status" });
  // Where an employer prints its people's addresses, the page knows what they look like there.
  const suggest = () => {
    const at = calledSo(firm.value), form = at && employer(at).form, may = form && likely(name.value, form);
    fill(guess, may && !email.value.trim() ? [`Addresses there look like ${form.like}@${form.at}. `, el("button", { type: "button", class: "link", onclick: () => { email.value = may; suggest(); } }, `Try ${may}`)] : may && may === email.value.trim() ? "A guess from how its other addresses look. If it comes back, don't try others. Call or use LinkedIn." : "");
  };
  for (const n of [name, firm, email]) n.addEventListener("input", suggest);
  const save = () => {
    const fault = !name.value.trim() ? [name, "Fill in a name."] : email.value && !email.checkValidity() ? [email, "Check this address."] : link.value.trim() && !isLink(link.value.trim()) ? [link, "The link has to start with https:// or http://."] : null;
    wrong.hidden = !fault; wrong.textContent = fault ? fault[1] : "";
    if (fault) { fault[0].focus(); return; }
    const facts = { name: name.value.trim(), firm: calledSo(firm.value) || firm.value.trim(), role: role.value.trim(), email: email.value.trim(), phone: phone.value.trim(), met: met.value.trim(), link: link.value.trim(), note: notes.value.trim() };
    const goal = old || (known[newId()] = { id: lastId, added: Date.now() });
    note(goal, facts); closeDialog($("person")); act.draw();
    if (old) toast("Changed."); else toast(`${facts.name} is in your contacts.`, "See them all", () => act.people("known"));
  };
  $("person-title").textContent = old ? "Change a contact" : "Add someone";
  fill($("person-body"), el("div", { class: "two" }, field("Name", name), field("Employer", firm)), el("div", { class: "two" }, field("What they do", role), el("div", null, field("Email", email), guess)), el("div", { class: "two" }, field("Phone", phone), field("Where you know them from", met)), field("Link", link, "Their profile, or the page with their address"), field("Notes", notes), wrong, employerList("person-firms"));
  suggest();
  $("person-drop").hidden = !old;
  $("person-drop").onclick = () => { delete known[old.id]; keepKnown(); closeDialog($("person")); act.draw(); toast(`${old.name} is gone from your contacts.`, "Undo", () => { known[old.id] = old; keepKnown(); act.draw(); }, "person add"); };
  $("person-save").onclick = save;
  $("person-body").onkeydown = e => { if (e.key === "Enter" && e.target.tagName === "INPUT") { e.preventDefault(); save(); } };
  openDialog($("person")); if (!old) (name.value ? role : name).focus();
}
// "flast" with "Dana Smith" is "dsmith". Titles after a comma and nicknames in brackets don't count.
export function likely(name, form) {
  const w = name.replace(/\(.*?\)|".*?"|,.*$/g, " ").normalize("NFD").replace(/[\u0300-\u036f'’]/g, "").toLowerCase().split(/\s+/).filter(x => /^[a-z][a-z-]+$/.test(x) && !/^(jr|sr|ii|iii|iv|cpa|mba)$/.test(x)), f = w[0], l = w[w.length - 1];
  const how = w.length > 1 && { "first.last": `${f}.${l}`, first_last: `${f}_${l}`, "first-last": `${f}-${l}`, firstlast: f + l, flast: f[0] + l, "f.last": `${f[0]}.${l}`, firstl: f + l[0], first: f, last: l, lastf: l + f[0], "last.first": `${l}.${f}` }[form.like];
  return how ? `${how}@${form.at}` : "";
}
let lastId = "";
const newId = () => { do lastId = Date.now().toString(36) + Math.random().toString(36).slice(2, 6); while (known[lastId]); return lastId; };

// ---------- a whole list at once ----------
const squeeze = s => s.normalize("NFD").replace(/[\u0300-\u036f.'’]/g, "").toLowerCase().replace(/&/g, " and ").replace(/\b(llp|llc|lp|inc|pc|pllc|cpas?|us|usa|company|co|the|and|group|advisors)\b/g, "").replace(/[^a-z0-9]/g, "");
// The employer on this page that someone means by "Grant Thornton LLP (US)", or "".
export function calledSo(text) {
  const s = squeeze(text || "");
  return s && employerNames().find(n => namesOf(n).some(x => squeeze(x) === s)) || "";
}
// Rows of a table that someone copied or saved: tabs, commas or semicolons, with or without quotes.
function cellsOf(text) {
  const mark = /\t/.test(text) ? "\t" : (text.match(/;/g) || []).length > (text.match(/,/g) || []).length ? ";" : ",", rows = [[]];
  for (let i = 0, cell = "", quoted = false; i <= text.length; i++) {
    const c = text[i];
    if (quoted && c != null) { if (c !== '"') cell += c; else if (text[i + 1] === '"') { cell += c; i++; } else quoted = false; }
    else if (c === '"' && !cell.trim()) { quoted = true; cell = ""; }
    else if (c === mark || c === "\n" || c == null) { rows[rows.length - 1].push(cell.trim()); cell = ""; if (c === "\n") rows.push([]); }
    else if (c !== "\r") cell += c;
  }
  return rows.filter(r => r.some(Boolean));
}
const HEADS = { first: /^first name$/i, last: /^last name$/i, name: /^(full )?name$/i, firm: /^(firm|employer|company|organi[sz]ation)$/i, role: /^(role|title|job title|position)$/i, email: /mail/i, phone: /phone|mobile|^tel/i, covers: /^(covers|city|office|region|location)$/i, met: /^(met|where)/i, link: /^(link|url|source|from|profile)/i, note: /^notes?$/i };
export function readPeople(text) {
  const rows = cellsOf(text), top = rows.findIndex(r => r.filter(c => Object.values(HEADS).some(h => h.test(c))).length > 2), out = [], heads = top < 0 ? null : rows[top].map(c => Object.keys(HEADS).find(k => HEADS[k].test(c)));
  for (const r of rows.slice(top + 1)) {
    const p = {};
    if (heads) heads.forEach((k, i) => { if (k && r[i] && !p[k]) p[k] = r[i]; });
    else {                                                  // without a first line that says what is what: an address, a link and a number look like it, and the rest comes in the usual order
      const rest = r.filter(c => c && !(!p.email && /^\S+@\S+\.\S+$/.test(c) && (p.email = c)) && !(!p.link && isLink(c) && (p.link = c)) && !(!p.phone && /^[+(]?\d[\d\s().-]{8,}$/.test(c) && (p.phone = c)));
      [p.name, p.firm, p.role, p.covers, p.met] = rest;
    }
    if (p.first || p.last) p.name = [p.first, p.last].filter(Boolean).join(" ");
    if (!p.name || /@/.test(p.name)) continue;
    const here = calledSo(p.firm);
    out.push({ here: Boolean(here), person: Object.fromEntries(["name", "firm", "role", "email", "phone", "covers", "met", "link", "note"].map(k => [k, String((k === "firm" && here) || p[k] || "").slice(0, 200)]).filter(([k, v]) => v && (k !== "link" || isLink(v)))) });
  }
  // LinkedIn's file has everyone you ever added. Only those at employers on this page help here.
  const linkedin = Boolean(heads && heads.includes("first"));
  return { all: out.length, linkedin, people: out.filter(x => !linkedin || x.here).map(x => x.person).slice(0, 1000) };
}
function takeIn(people) {
  let n = 0;
  const is = (a, b) => (a || "").toLowerCase() === (b || "").toLowerCase(), surname = p => p.name.trim().split(/\s+/).pop();
  for (const p of people) {
    const same = Object.values(known).find(k => p.email && is(k.email, p.email) && is(surname(k), surname(p)) || is(k.name, p.name) && is(k.firm, p.firm));      // a team can share one address, so that alone doesn't make it the same person
    if (same) { for (const k in p) if (!same[k]) same[k] = p[k]; }
    else { known[newId()] = { id: lastId, added: Date.now(), changed: Date.now(), ...p }; n++; }
  }
  keepKnown();
  return n;
}
export function openPaste() {
  let ready = [];
  const area = el("textarea", { rows: "8", spellcheck: "false", placeholder: "Dana Smith, Example & Co, Campus recruiter, dana.smith@example.com" }), says = el("p", { class: "hint", role: "status" }), go = $("paste-save");
  const look = () => {
    const { people, all, linkedin } = readPeople(area.value); ready = people;
    says.textContent = !area.value.trim() ? "" : !all ? "No names in there that this page can read." : `${linkedin ? `${plural(all, "person", "people")}, ${people.length} of them at employers on this page` : plural(all, "person", "people")}${people.length ? ": " + list([...people.slice(0, 4).map(p => p.name + (p.firm ? ` (${p.firm})` : "")), ...(people.length > 4 ? [`${people.length - 4} more`] : [])]) : ""}.`;
    go.disabled = !ready.length; go.textContent = ready.length ? `Add ${plural(ready.length, "person", "people")}` : "Add them";
  };
  const file = el("input", { type: "file", accept: ".csv,.tsv,.txt,text/csv", hidden: true, onchange: async e => { const f = e.target.files[0]; if (f && f.size < 5e6) { area.value = await f.text(); look(); } e.target.value = ""; } });
  area.addEventListener("input", look);
  go.onclick = () => { const n = takeIn(ready); closeDialog($("paste")); act.draw(); toast(n ? `${plural(n, "person", "people")} added.` : "They were all here already."); };
  fill($("paste-body"), el("p", { class: "lead" }, "One person on each line: name, employer, what they do, email, phone. Rows copied from a spreadsheet work too."), field("Your list", area), says,
    el("p", { class: "row" }, el("button", { type: "button", class: "button", onclick: () => file.click() }, icon("put"), "Choose a file"), file),
    el("p", { class: "hint" }, "LinkedIn gives you your own connections as a file: Settings, Data privacy, Get a copy of your data, Connections. Of those, only people at employers on this page come in. Nothing is sent anywhere."));
  look(); openDialog($("paste"));
}
