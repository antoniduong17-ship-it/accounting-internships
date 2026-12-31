// After you apply: what comes next at an employer, where to look it up, how to find a person with a real address, and how to talk with them.
// The text is in guide.json. This puts it on the page and joins it with what the page knows about the employer you pick.
import { $, el, fill, icon, away, isLink, plural, copy, shortDate } from "./util.js?v=dev";
import { db, marks, employer, stepsAt } from "./data.js?v=dev";
import { pick, openNow } from "./filters.js?v=dev";
import { logo, stepList, source, siteSearch } from "./parts.js?v=dev";
import { whoToWrite } from "./detail.js?v=dev";
import { calledSo, employerNames, employerList, openPerson } from "./known.js?v=dev";
import { compose } from "./write.js?v=dev";

let act = {}, field = "", unknown = "", spy = null;
export const wire = actions => { act = actions; };
const FEW = 8, HERE = "g-";                                 // employers from your own list; what the parts' ids start with
const first = name => name.split(", ")[0];

// ---------- the employer ----------
// The ones on your own list, those you applied to first.
function yours() {
  const all = [...Object.values(marks.applied).filter(m => m.stage !== "closed"), ...Object.values(marks.saved)].filter(m => m.job && m.job.company).map(m => first(m.job.company));
  return [...new Set(all)].slice(0, FEW);
}
export const kindOf = name => (db.jobs.find(j => first(j.company) === name) || (db.status.ask || []).find(a => a.name === name) || {}).kind || "firm";
function choose(name) { pick.about = name; unknown = ""; act.draw(); }
function picker() {
  const names = new Set(employerNames()), mine = yours();
  return [el("div", { class: "whose" },
    el("label", { class: "search" }, el("span", { class: "sr" }, "Employer"), icon("search"), el("input", { type: "search", value: pick.about, placeholder: "Which employer?", list: "guide-firms", "data-key": "guide firm", autocomplete: "off", spellcheck: "false",
      oninput: e => { const v = e.target.value; if (names.has(v) || !v && pick.about) choose(v); },
      onchange: e => {
        const v = e.target.value.trim(), low = v.toLowerCase(), name = names.has(v) ? v : calledSo(v) || [...names].find(n => low && n.toLowerCase().startsWith(low)) || "";
        if (name && name !== pick.about) choose(name); else if (v && !name) { unknown = v; pick.about = ""; act.draw(); }
      } })), employerList("guide-firms"),
    mine.length > 0 && el("div", { class: "chips", role: "group", "aria-label": "From your list" }, mine.map(n => el("button", { type: "button", class: "chip", "data-key": "guide " + n, "aria-pressed": String(n === pick.about), onclick: () => choose(n === pick.about ? "" : n) }, n)))),
    unknown && el("p", { class: "hint" }, `Nobody called "${unknown}" is on this page. This is how it usually goes.`)];
}

// Where to read about an employer. What there is depends on what it is.
function lookups(name) {
  const e = employer(name), refs = (db.guide.refs || {})[name] || {}, kind = refs.kind || kindOf(name), q = encodeURIComponent;
  const rows = (db.guide.lookup || []).map(l => {
    const url = l.site ? e.site : l.ref ? refs[l.ref] && l.url.replace("{ref}", q(refs[l.ref])) : !l.for || l.for.includes(kind) ? l.url.replace("{name}", q(name)) : "";
    return isLink(url) && el("li", null, el("a", away(url), l.name), el("span", null, l.what));
  });
  return el("ul", { class: "outs" }, rows.filter(Boolean));
}
function card(name) {
  const e = employer(name), g = stepsAt(name), n = openNow().filter(j => first(j.company) === name).length, small = kindOf(name) === "firm" && !g && e.phone, usual = db.guide.usual || {};
  const known = g && g.steps.length > 0, tips = g && (g.tips || []).length > 0 && el("ul", { class: "bullets" }, g.tips.map(t => el("li", null, t.text, " ", source(t, name))));
  return el("section", { class: "firm-card", "aria-labelledby": "firm-card-title" },
    el("div", { class: "title" }, logo(name, "big"), el("div", null, el("h2", { id: "firm-card-title", tabindex: "-1" }, name), e.about && el("p", null, e.about)), el("button", { type: "button", class: "round", "aria-label": `Close ${name}`, "data-key": "guide close", onclick: () => choose("") }, icon("hide"))),
    n > 0 && el("p", { class: "row" }, el("button", { type: "button", class: "link", "data-key": "openings " + name, onclick: () => act.search(name) }, `${plural(n, "opening")} on the list`)),
    el("div", { class: "cols" },
      el("div", null, el("h3", null, "What comes next"),
        known ? [el("p", { class: "hint" }, `As its own pages and schools described it on ${shortDate(g.checked)}.`), stepList(g.steps, false, name), tips && el("h3", null, "Good to know"), tips]
        : [tips && [el("p", { class: "hint" }, `It doesn't describe all of its steps. This is what it says itself, as of ${shortDate(g.checked)}.`), tips, el("h3", null, "How it usually goes")],
          !tips && el("p", { class: "hint" }, "We haven't found what it says about its own steps. This is how it usually goes."), stepList((small ? usual.small : usual.big) || [])]),
      el("div", null, el("h3", null, "Look it up"), lookups(name), el("h3", null, "Who to write to"), whoToWrite(name))));
}
// Without an employer: the usual way, and those whose own steps we know.
function usualCard() {
  const firms = Object.keys(db.guide.firms || {}).filter(n => stepsAt(n).steps.length).sort((a, b) => a.localeCompare(b)), { big, small } = db.guide.usual;
  return el("section", { class: "firm-card" }, el("div", { class: "cols" },
    el("div", null, el("h2", null, "At a bigger employer"), stepList(big)), el("div", null, el("h2", null, "At a small firm"), stepList(small))),
    firms.length > 0 && el("div", { class: "whose-steps" }, el("h3", null, `How it goes at ${firms.length} employers`), el("ul", null, firms.map(n => el("li", null, el("button", { type: "button", "data-key": "steps " + n, onclick: () => { choose(n); act.top(); } }, logo(n), el("span", null, n)))))));
}

// ---------- the parts ----------
const button = (glyph, text, go) => el("button", { type: "button", class: "button", "data-key": "guide do " + text, onclick: go }, icon(glyph), text);
const writing = (kind, text) => () => button("mail", text, () => compose({ firm: pick.about, kind }));
const BUTTONS = {
  "ask for a call": writing("alumni", "Write the message"), "write once more": writing("again", "Write once more"), "say thank you": writing("thanks", "Say thank you"), "stay in touch": writing("later", "Write again"), "follow up": writing("followup", "Write the message"), "ask for an internship": writing("firm", "Write to a small firm"),
  "add someone": () => button("add", "Add someone", () => openPerson(null, { firm: pick.about })), "your contacts": () => button("people", "Your contacts", () => act.people("known")), "my list": () => button("save", "My list", () => act.view("mine")), "firms": () => button("find", "Firms with an address", () => act.people("firms", { inbox: true })), "events": () => button("calendar", "Events", () => act.people("events")),
  "search its site": () => pick.about && siteSearch(pick.about) && el("a", { ...away(siteSearch(pick.about)), class: "button" }, icon("search"), `Search ${pick.about}'s site`),
};
// What to read up on for the kind of work, from prep.json.
function prep() {
  const all = Object.keys(db.prep).filter(k => k !== "any");
  if (!all.length) return null;
  field = db.prep[field] && field !== "any" ? field : all[0];
  const p = db.prep[field], qa = q => el("details", null, el("summary", null, q.q), el("p", null, q.a));
  return [el("div", { class: "chips", role: "group", "aria-label": "Kind of work" }, all.map(k => el("button", { type: "button", class: "chip", "data-key": "prep " + k, "aria-pressed": String(k === field), onclick: () => { field = k; act.draw(); } }, k))),
    el("h4", null, "Questions they ask"), el("div", { class: "qa" }, p.expect.map(qa), ((db.prep.any || {}).expect || []).slice(0, 4).map(qa)), el("h4", null, "Read up on"), el("ul", { class: "bullets" }, p.know.map(t => el("li", null, t))), el("h4", null, "Ask them"), el("ul", { class: "bullets" }, p.ask.map(t => el("li", null, t)))];
}
function block(b) {
  return [b.title && el("h3", null, b.title),
    b.points && el(b.inOrder ? "ol" : "ul", { class: "points" + (b.inOrder ? " numbered" : "") }, b.points.map(p => el("li", null, p.do && el("b", null, p.do), p.do && " ", p.how, " ", source(p)))),
    b.items && el("ul", { class: "bullets" }, b.items.map(t => el("li", null, t))),
    b.links && el("ul", { class: "outs" }, b.links.filter(l => isLink(l.url)).map(l => el("li", null, el("a", away(l.url), l.name), el("span", null, l.what)))),
    b.say && el("div", { class: "say" }, el("p", null, b.say), el("button", { type: "button", class: "button", "data-key": "say " + b.title, "aria-label": `Copy: ${b.title}`, onclick: () => copy(b.say, "Copied.") }, icon("copy"), "Copy")),
    b.more && el("div", { class: "qa" }, b.more.map(m => el("details", null, el("summary", null, m.title), el("ul", { class: "bullets" }, m.items.map(t => el("li", null, t)))))),
    b.prep && prep(),
    b.go && el("p", { class: "row" }, b.go.map(k => BUTTONS[k] && BUTTONS[k]()).filter(Boolean))];
}
const part = p => el("section", { class: "chapter", id: HERE + p.id, "aria-labelledby": HERE + p.id + "-title" }, el("h2", { id: HERE + p.id + "-title", tabindex: "-1" }, p.title), p.lead && el("p", { class: "lead" }, p.lead), p.blocks.map(block));
export function goTo(id) {
  const node = $(HERE + id);
  if (!node) return;
  node.scrollIntoView({ block: "start" }); node.querySelector("h2").focus({ preventScroll: true });
}
// Marks the part that you are reading in the list beside it.
function follow(box) {
  spy?.disconnect();
  if (!("IntersectionObserver" in window)) return;
  const links = [...box.querySelectorAll(".index a")];
  spy = new IntersectionObserver(seen => {
    const now = seen.filter(x => x.isIntersecting).pop();
    if (!now) return;
    for (const a of links) if (HERE + a.dataset.part === now.target.id) { a.setAttribute("aria-current", "true"); a.parentNode.scrollLeft = a.offsetLeft - (a.parentNode.clientWidth - a.offsetWidth) / 2; } else a.removeAttribute("aria-current");      // on a phone the list is a row that scrolls
  }, { rootMargin: "-18% 0px -72% 0px" });
  for (const s of box.querySelectorAll(".chapter")) spy.observe(s);
}

export function drawGuide() {
  const box = $("guide"), parts = db.guide.parts;
  fill(box, el("h1", { tabindex: "-1" }, "After you apply"), el("p", { class: "lead" }, "What comes next, whom to write to and what to say. Pick an employer to see its own steps, its addresses and where to look it up."),
    !parts ? el("p", { class: "empty" }, Object.keys(db.employers).length ? "This part didn't load. Load the page again." : "One moment.") : [picker(), pick.about ? card(pick.about) : usualCard(),
      el("div", { class: "chapters" }, el("nav", { class: "index", "aria-label": "On this page" }, parts.map(p => el("a", { href: `#view=guide&part=${p.id}`, "data-part": p.id, "data-key": "part " + p.id, onclick: e => { if (e.metaKey || e.ctrlKey || e.shiftKey) return; e.preventDefault(); goTo(p.id); } }, p.title))), el("div", null, parts.map(part)))]);
  if (!parts) return;
  follow(box);
  if (pick.part) { const id = pick.part; pick.part = ""; requestAnimationFrame(() => goTo(id)); }
}
