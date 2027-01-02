// Messages to recruiters, alumni and small firms: templates, filled in from your details, that you send from your own mail.
import { $, el, fill, icon, away, isLink, copy, toast, store, openDialog, closeDialog, monthYear, isoDay, localDay, dayText, cityOf, capital, list } from "./util.js?v=dev";
import { me, kit, marks, keepMarks, written, boxesOf, shownAt, pageFor, inbox, home, employer, byMiles, isRemote, knownAt, startsFrom, dayKnown } from "./data.js?v=dev";
import { pick, shownIn, placesIn, placeName } from "./filters.js?v=dev";
import { classYear } from "./match.js?v=dev";
import { ownPeople, peopleSearch, setMark } from "./parts.js?v=dev";

const an = word => (/^[aeiou]/i.test(word) ? "an " : "a ") + word;
// The office that a message is about: the only one, the one you picked or the one nearest to you. Otherwise a blank with all of them.
function placeFor(job) {
  if (isRemote(job)) return "";
  const here = shownIn(job).flatMap(a => placesIn(job, a)), all = here.length ? here : Object.values(job.near).flat(), picked = pick.stop.filter(p => all.includes(p)), near = all.filter(p => /, MA$/.test(p)).sort(byMiles);
  if (all.length < 2) return all.length ? placeName(all[0]) : job.where || "";
  if (picked.length === 1) return placeName(picked[0]);
  return home() && near.length ? cityOf(near[0]) : `[${list(all.slice(0, 5).map(placeName), "or")}]`;
}
// "summer 2027 tax internship", as someone would say it, where the title allows that.
function spoken(job) {
  const kind = /co-?op/i.test(job.title) ? "co-op" : /intern/i.test(job.title) ? "internship" : "", season = job.seasons.length === 1 && /^[A-Z]/.test(job.seasons[0]) ? job.seasons[0].toLowerCase() + " " : "";
  return kind ? `${season}${job.fields.length < 3 ? job.fields[0].toLowerCase() : "accounting"} ${kind}` : `${job.title} position`;
}
// What the posting says about its first day, and the question about it. Your own first day is the one under "Filters".
function firstDay(job) {
  const write = (s, how) => localDay(s).toLocaleDateString("en-US", how), day = s => write(s, { month: "long", day: "numeric" }), part = { 1: "early ", 10: "mid-", 21: "late " };
  const known = job ? startsFrom(job).filter(dayKnown) : [], exact = ([first, last]) => first === last, mine = `I can start on ${pick.start ? day(pick.start) : "[the first day you can work]"} or later.`;
  const text = ([first, last]) => exact([first, last]) ? day(first) : (first.endsWith("-01") && +last.slice(8) > 9 ? "" : part[+first.slice(8)] || "") + write(first, { month: "long" });
  const given = known.every(exact) ? "on " + list(known.map(text), "or") : list(known.map(x => (exact(x) ? "on " : "in ") + text(x)), "or");
  return !known.length ? `The posting doesn't give a first day. Could you tell me when it starts? ${mine}`
    : `The posting says that it starts ${given}. ${mine} ${pick.start && known.every(([, last]) => last < pick.start) ? "Could I start then, or is there a later group?" : "Is the day fixed, or is there a later group?"}`;
}
export const team = firm => firm.split(", ")[0].replace(/,? (LLP|LLC|Inc\.?|P\.?C\.?|CPAs?)$/i, "");
// "Dana" of "Dana Smith, CPA", and the whole name where it starts with an initial.
const firstName = name => /^[A-Z]\.?\s/.test(name) ? name.replace(/,.*$/, "") : name.split(/[\s,]/)[0];
// Your details where they are known, and a [blank] where they aren't.
function facts(job, firm, person) {
  const year = classYear().toLowerCase(), season = job && job.seasons[0], now = new Date(), next = now.getMonth() < 3 ? "summer " + now.getFullYear() : "summer " + (now.getFullYear() + 1);
  const applied = job && marks.applied[job.id], place = job ? placeFor(job) : "";
  return {
    me: me.name || "[your name]", school: me.school || "[your school]", major: me.major ? me.major.toLowerCase().replace(/\b(english|spanish|french)\b/g, capital) : "accounting",
    student: year ? an(year === "first-year" ? "first-year student" : year) : "a student", grad: me.grad ? `, graduating in ${monthYear(me.grad)}` : "",
    first: person ? firstName(person.name) : "[first name]", hello: person ? firstName(person.name) : "",
    firm: firm || "[employer]", team: firm ? team(firm) : "[employer]", files: list(["my resume", ...(job ? job.send : []).filter(s => !/resume/i.test(s)).map(s => /^(cover letter|transcript|writing sample)/i.test(s) ? "my " + s.toLowerCase() : s.toLowerCase())]), gpa: parseFloat(me.gpa) >= 3.3 ? `, with a ${me.gpa} GPA` : "", role: job ? job.title : "[position]", thing: job ? spoken(job) : "", where: place ? " in " + place : "",
    season: season ? season.replace(/^[A-Z]/, c => c.toLowerCase()) : next, link: job && job.url ? job.url : "", applied: Boolean(applied), on: applied ? new Date(applied.at).toLocaleDateString("en-US", { month: "long", day: "numeric" }) : "[date]", town: home(), day: firstDay(job),
  };
}
const sign = f => `\n\nThank you,\n${f.me}`;
export const TEMPLATES = {
  question: { name: "Ask the recruiting team", when: "Before you apply, when you have a real question.", inbox: true,
    subject: f => `Question about ${f.role}`,
    body: f => `Hello ${f.hello || f.team + " recruiting team"},\n\nI'm ${f.me}, ${f.student} at ${f.school} studying ${f.major}${f.grad}. I plan to apply for this position${f.where}: ${f.role}.\n\n[One sentence on why this employer: its clients, its office, or something a person there told you.]\n\nI have one question: [something the posting doesn't answer, for example whether interns can try both tax and audit].${sign(f)}${f.link ? "\n\nThe posting: " + f.link : ""}`,
    tips: ["Read the posting twice first. A question it already answers works against you.", "Ask one thing, and keep it short enough to read on a phone.", "Don't wait for the answer to apply. Postings can close early."] },
  start: { name: "Ask about the first day", when: "When the posting gives no first day, or one that is too early for you.", inbox: true,
    subject: f => `First day: ${f.role}`,
    body: f => `Hello ${f.hello || f.team + " recruiting team"},\n\nI'm ${f.me}, ${f.student} at ${f.school} studying ${f.major}${f.grad}. I'd like to apply for this position${f.where}: ${f.role}.\n\n${f.day}${sign(f)}${f.link ? "\n\nThe posting: " + f.link : ""}`,
    tips: ["Some employers have a second group that starts later in June.", "A reason helps, such as exams or another job that ends then.", "If it closes soon, apply first and ask right after."] },
  apply: { name: "Apply by email", when: "When the posting asks for applications by email, or a small firm has no form.", inbox: true, attach: true,
    subject: f => `Application: ${f.role}${f.me === "[your name]" ? "" : ", " + f.me}`,
    body: f => `Hello ${f.hello || f.team + " recruiting team"},\n\nI'd like to apply for this position${f.where}: ${f.role}. Attached you'll find ${f.files}.\n\nI'm ${f.student} at ${f.school} studying ${f.major}${f.grad}${f.gpa}. ${kit.experience || "[One or two sentences about what you have done that is closest to this work.]"}\n\n${pick.start ? `I can start on ${localDay(pick.start).toLocaleDateString("en-US", { month: "long", day: "numeric" })}. ` : ""}I'd be glad to talk by phone${kit.phone ? `. My number is ${kit.phone}` : ""}.${sign(f)}${f.link ? "\n\nThe posting: " + f.link : ""}`,
    tips: ["Attach PDFs, and put your name into the file names.", "If the posting asks for something in the subject line, such as a job number, use exactly that.", "Send it on a weekday morning. Then mark it as applied, and My list reminds you to follow up."] },
  alumni: { name: "Ask someone for a 15-minute call", when: "To a person who works there, best one who went to your school.", find: true,
    subject: f => `${f.school === "[your school]" ? "Student" : f.school + " student"} with a question about ${f.team}`,
    body: f => `Hi ${f.first},\n\nI'm ${f.me}, ${f.student} at ${f.school} studying ${f.major}. I found you through [our alumni page, LinkedIn or a professor], and ${f.applied ? `I've applied for the ${f.thing}` : `I'm thinking about applying${f.thing ? ` for the ${f.thing}` : ""}`} at ${f.team}.\n\nWould you have 15 minutes for a call in the next two weeks? I'd like to hear what your work is like and what you'd do in my place. I'm free [two or three days and times], and I can work around your schedule.${sign(f)}`,
    note: f => [` studying ${f.major}`, ""].flatMap(study => [`Thank you, ${f.me}`, f.me].map(end => `Hi ${f.first}, I'm ${f.student} at ${f.school}${study}. Could I ask you two quick questions about your work at ${f.team}? ${end}`)),
    tips: ["Ask for the call first, never for a job or a referral.", "Look for people one to four years ahead of you. They remember applying.", "No reply after a week? Write once more, then ask someone else."] },
  again: { name: "Write once more", when: "After a week without an answer to your first message. Once.", find: true,
    subject: f => `A question about your work at ${f.team}`,
    body: f => `Hi ${f.first},\n\nI know you're busy, so this is the last time I'll ask. I'm ${f.me}, ${f.student} at ${f.school}, and I wrote to you on [day] because I'd like to hear about your work at ${f.team}.\n\nWould 15 minutes by phone work in the next few weeks? If not, is there someone else I could ask?${sign(f)}`,
    tips: ["Reply to your first message, so that they find it right below.", "Still nothing? Leave it and ask someone else. It's rarely about you."] },
  firm: { name: "Ask about an internship", when: "For employers that haven't posted one. With small firms, asking is often the only way to find out.", inbox: true, attach: true,
    subject: f => `${capital(f.season)} internship: ${f.school === "[your school]" ? "accounting student" : f.school + " accounting student"}`,
    body: f => `Hello${f.hello && " " + f.hello},\n\nI'm ${f.me}, ${f.student} at ${f.school} studying ${f.major}${f.grad}.${f.town ? ` I live in ${f.town}.` : ""} I'm looking for an accounting internship for ${f.season}, and I'm writing to ${f.team} because [something from its website, for example the clients it works with].\n\n[One sentence on what you bring: a course you did well in, tax returns you prepared as a volunteer, or what you use Excel for.]\n\nAre you taking on an intern? My resume is attached. Could we talk by phone, or could I stop by?${sign(f)}`,
    tips: ["Avoid mid-March to April 15, when tax firms are at their busiest.", "Offer to start in tax season. It's when small firms need help most.", "Call the office two or three days later and say that you wrote."] },
  followup: { name: "Follow up after applying", when: "A week or two after you applied, once.", inbox: true,
    subject: f => `Following up on my application: ${f.role}`,
    body: f => `Hello ${f.hello || f.team + " recruiting team"},\n\nOn ${f.on} I applied for this position${f.where}: ${f.role}. I'm still very interested, and I wanted to ask whether you need anything else from me.\n\n[Anything new since then: a grade, an award, a project, a talk with someone from the firm.]${sign(f)}`,
    tips: ["If the posting says not to contact them, don't.", "Once is enough. After that, keep applying elsewhere."] },
  referral: { name: "Ask for a referral after a good call", when: "Only to someone who has already talked with you.", attach: true,
    subject: f => `One more question about ${f.team}`,
    body: f => `Hi ${f.first},\n\nThank you again for the call on [day]. What you said about [one thing they told you] stayed with me, and I've decided to apply for the ${f.thing || "[position]"}.\n\nIf you feel comfortable with it, would you pass my resume on to the recruiting team? It's attached, and here is the posting: ${f.link || "[link to the posting]"}\n\nI understand if that isn't possible, and I'm grateful for your help either way.${sign(f)}`,
    tips: ["Ask before you apply. At many employers a referral has to come first.", "Attach your resume, so that they only have to forward it."] },
  thanks: { name: "Say thank you", when: "Within a day of an interview, a call or an event.",
    subject: () => `Thank you for your time`,
    body: f => `Hi ${f.first},\n\nThank you for talking with me about ${f.thing ? `the ${f.thing}` : f.team} [today, yesterday or at the event]. I liked hearing about [one thing they said], and it made me more interested because [why].\n\n[If you promised to send something: it's attached.]${sign(f)}`,
    tips: ["Mention one thing only you two talked about.", "Write to each person you met, with a different sentence for each."] },
  later: { name: "Stay in touch", when: "Two or three months after you talked, when you have something to tell.", find: true,
    subject: f => `News from ${f.me}`,
    body: f => `Hi ${f.first},\n\nIn [month] you told me about [what you talked about]. I took your advice and [what you did with it].\n\n[Your news: a course, an interview, an offer.] I hope [something about them, for example that the busy season went well].\n\n[If you have one: a short question about your next step.]${sign(f)}`,
    tips: ["Start with what you did with their advice. It's what people like to hear most.", "Good moments: the start of a term, after April 15, and the day you accept an offer."] },
};
// What a message changes for the person it goes to.
export const DONE = { alumni: "wrote", question: "wrote", start: "wrote", apply: "wrote", firm: "wrote", again: "again", thanks: "thanked", later: "touched", referral: "touched", followup: "touched" };

let now = {};
const NOTE = 200;                                           // LinkedIn cuts a note on an invitation at this many characters
const blanks = text => text.match(/\[[^\]\n]+\]/g) || [];
export const lastWrote = name => written[name] || null;
export function wrote(name, what) { written[name] = { at: Date.now(), what }; store.set("written", written); }

// What helps when an employer publishes no address for applicants.
function without() {
  const own = ownPeople(now.firm), e = employer(now.firm), site = isLink(e.students) ? [e.students, "its " + pageFor(e.students)] : isLink(e.site) && [e.site, "its site"];
  if (own) return ["It has no shared address for applicants. This page on its site helps: ", el("a", away(own.url), own.what || "its people")];
  return ["We haven't found an address that it publishes for applicants. ", e.phone && ["Call ", el("a", { href: "tel:" + e.phone.replace(/[^\d+]/g, "") }, e.phone), site ? ", or look at " : "."], site && [e.phone ? "" : "Look at ", el("a", away(site[0]), site[1]), "."]].flat().filter(Boolean);
}
// Where to find a person to write to.
function finders() {
  const own = ownPeople(now.firm), field = now.job && now.job.fields[0] || "Accounting";
  return [!now.firm ? null : own && [own.url, own.what || "Its people", "on its own site"], me.school && [peopleSearch(now.firm, me.school), `People from ${me.school}`, "on LinkedIn"], [peopleSearch(now.firm, field.toLowerCase() + " intern"), `${field} interns, past and present`, "on LinkedIn"]].filter(Boolean);
}
// How far down in the text box a letter stands, measured on a copy with the same letters and width.
function depth(area, index) {
  const twin = el("div", { class: "twin", "aria-hidden": "true" }, area.value.slice(0, index), el("span", null, "[")), look = getComputedStyle(area);
  for (const k of ["fontFamily", "fontSize", "fontWeight", "letterSpacing", "lineHeight", "paddingLeft", "paddingRight", "paddingTop"]) twin.style[k] = look[k];
  twin.style.width = area.clientWidth + "px";
  area.after(twin);
  const y = twin.lastChild.offsetTop;
  twin.remove();
  return y;
}

let changed = () => {}, sent = () => {};
export const onWrote = f => { changed = f; };
export const onSent = f => { sent = f; };                   // known.js notes it for a person whom you wrote down

export function compose({ job, firm, kind, person }) {
  const name = firm || job && job.company || person && person.firm || "", boxes = job ? inbox(job) : boxesOf(name);
  now = { job, firm: name, pages: shownAt(name), kind: kind || (job && marks.applied[job.id] ? "followup" : job ? "question" : name ? "firm" : "alumni"), boxes, person };
  title();
  openDialog($("write")); draw();
  $("write").querySelector(".body").scrollTop = 0;
}
const title = () => { $("write-title").textContent = now.person ? `Write to ${now.person.name}` : now.firm ? `Write to ${now.firm}` : "Write a message"; };
function draw() {
  const t = TEMPLATES[now.kind], f = facts(now.job, now.firm, now.person), to = now.person ? now.person.email || "" : t.inbox && now.boxes[0] ? now.boxes[0].to : "", friends = now.firm ? knownAt(now.firm).filter(p => p !== now.person) : [], inner = $("write").querySelector(".body"), scroller = getComputedStyle(inner).overflowY === "visible" ? inner.parentElement : inner;
  fill($("write-kinds"), ...Object.entries(TEMPLATES).filter(([k]) => now.job || !["apply", "start"].includes(k)).map(([k, { name }]) => el("button", { type: "button", class: "chip", "aria-pressed": String(k === now.kind), onclick: () => { now.kind = k; draw(); $("write-kinds").querySelector('[aria-pressed="true"]').focus({ preventScroll: true }); } }, name)));
  $("write-kinds").querySelector('[aria-pressed="true"]').scrollIntoView({ block: "nearest", inline: "center" });
  const subject = el("input", { type: "text", id: "write-subject", value: t.subject(f), autocomplete: "off" }), body = el("textarea", { id: "write-body", rows: "10", spellcheck: "true", value: t.body(f) });
  const address = el("input", { type: "email", id: "write-to", value: to, placeholder: t.inbox ? "Their address" : "The person's address, if you have it", autocomplete: "off", spellcheck: "false" });
  const left = el("p", { class: "left", role: "status" });
  // The box is as tall as its text, so there is only one thing to scroll.
  const grow = () => { const at = scroller.scrollTop; body.style.height = "auto"; body.style.height = body.scrollHeight + 2 + "px"; scroller.scrollTop = at; };
  // A blank that you haven't filled in yet: jump to it and select it.
  const next = () => {
    const from = body.selectionEnd || 0, at = [...body.value.matchAll(/\[[^\]\n]+\]/g)], m = at.find(x => x.index >= from) || at[0];
    if (!m) { subject.focus(); return; }
    body.focus({ preventScroll: true }); body.setSelectionRange(m.index, m.index + m[0].length);
    scroller.scrollTop += body.getBoundingClientRect().top + depth(body, m.index) - scroller.getBoundingClientRect().top - scroller.clientHeight / 3;
  };
  const mail = el("a", { class: "button main" }, icon("mail"), el("span", null, el("span", { class: "wide" }, "Open in "), "Mail")), gmail = el("a", { ...away(""), class: "button" }, "Gmail"), outlook = el("a", { ...away(""), class: "button" }, "Outlook");
  let count = -1;
  const update = () => {
    const n = blanks(subject.value + "\n" + body.value).length, enc = encodeURIComponent, a = address.value.trim(), s = subject.value, b = body.value;
    mail.href = `mailto:${enc(a).replace(/%40/g, "@")}?subject=${enc(s)}&body=${enc(b.replace(/\n/g, "\r\n"))}`;
    gmail.href = `https://mail.google.com/mail/?view=cm&fs=1&to=${enc(a)}&su=${enc(s)}&body=${enc(b)}`;
    outlook.href = `https://outlook.office.com/mail/deeplink/compose?to=${enc(a)}&subject=${enc(s)}&body=${enc(b)}`;
    if (n === count) return;                                 // said only when it changes, not on every letter
    count = n;
    fill(left, ...(n ? [`${n} ${n === 1 ? "blank" : "blanks"} left to fill in, marked with [brackets]. `, el("button", { type: "button", class: "link", onclick: next }, "Go to the next one")] : [icon("done"), "Nothing left to fill in. Read it once more before you send it."]));
    left.classList.toggle("done", !n);
  };
  for (const node of [subject, body, address]) node.addEventListener("input", update);
  body.addEventListener("input", grow);
  const last = lastWrote(now.firm), notes = t.note && t.note(f), swap = person => { now.person = person; title(); draw(); };
  fill($("write-body-box"), ...[
    el("p", { class: "hint" }, t.when, last && ` You last wrote to ${now.firm} ${dayText(isoDay(new Date(last.at)))}.`),
    el("label", { class: "field" }, el("span", null, "To"), address),
    (friends.length > 0 || now.person) && el("ul", { class: "inboxes" }, friends.slice(0, 6).map(p => el("li", null, el("button", { type: "button", class: "link", onclick: () => swap(p) }, p.name), el("span", null, [p.role, p.email || "no address yet"].filter(Boolean).join(", ")))),
      now.person && now.boxes.length + now.pages.length > 0 && el("li", null, el("button", { type: "button", class: "link", onclick: () => swap(null) }, "Write to the shared address instead"))),
    t.inbox && !now.person && now.boxes.length > 0 && el("ul", { class: "inboxes" }, now.boxes.map(b => el("li", null, el("button", { type: "button", class: "link", onclick: () => { address.value = b.to; update(); } }, b.to), el("span", null, b.for), el("a", { ...away(b.from), class: "quiet" }, "Where it's published")))),
    t.inbox && !now.person && now.pages.length > 0 && el("ul", { class: "inboxes" }, now.pages.map(a => el("li", null, el("a", away(a.url), "See the address on its page"), el("span", null, a.for)))),
    t.inbox && !now.person && !now.boxes.length && !now.pages.length && now.firm && el("p", { class: "hint" }, ...without()),
    t.find && !now.person && now.firm && el("ul", { class: "inboxes" }, finders().map(([url, text, note]) => el("li", null, el("a", away(url), text), el("span", null, note)))),
    el("label", { class: "field" }, el("span", null, "Subject"), subject), el("label", { class: "field" }, el("span", null, "Message"), body),
    notes && noteBox(notes.find(n => n.length <= NOTE) || notes[notes.length - 1]),
    el("div", { class: "tips" }, el("h3", null, "What works"), el("ul", null, t.tips.map(x => el("li", null, x)))),
    (now.firm || now.person) && el("p", { class: "after" }, el("button", { type: "button", class: "button", onclick: () => {
      if (now.firm) wrote(now.firm, now.kind);
      const step = { followup: "followed", thanks: "thanked" }[now.kind], m = now.job && marks.applied[now.job.id];
      if (step && m) { m[step] = m.changed = Date.now(); keepMarks("applied"); }
      if (now.person) sent(now.person, DONE[now.kind], address.value.trim());
      if (now.kind === "apply" && !m) { closeDialog($("write")); setMark("applied", now.job); return; }
      closeDialog($("write")); toast(`Noted that you wrote to ${now.person ? now.person.name : now.firm}.`); changed();
    } }, icon("done"), "Mark as sent"), el("span", { class: "hint" }, "Only this browser remembers it.")),
    !(me.name && me.school) && el("p", { class: "hint" }, "Add your name and school to ", el("button", { type: "button", class: "link", onclick: () => { closeDialog($("write")); $("me-open").click(); } }, "your details"), " and they fill themselves in."),
  ].filter(Boolean));
  fill($("write-foot"), left, t.attach && el("p", { class: "hint attach" }, "Attach your resume in your mail before you send it."),
    el("div", { class: "send" }, mail, gmail, outlook, el("button", { type: "button", class: "button", "aria-label": "Copy the message", onclick: () => copy(body.value, "Message copied.") }, icon("copy"), el("span", null, "Copy"))));
  update(); grow();
}
function noteBox(text) {
  const area = el("textarea", { rows: "4", value: text, "aria-label": "Note for a LinkedIn invitation" }), count = el("span");
  const update = () => { count.textContent = `${area.value.length} of ${NOTE} characters`; count.className = area.value.length > NOTE ? "over" : ""; };
  area.addEventListener("input", update); update();
  return el("div", { class: "note" }, el("h3", null, "The same as a LinkedIn note"), area, el("div", { class: "under" }, count, el("button", { type: "button", class: "button", "aria-label": "Copy the note", onclick: () => copy(area.value, "Note copied.") }, icon("copy"), "Copy")));
}
