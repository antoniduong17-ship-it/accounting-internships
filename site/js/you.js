// Two windows: your details, and how to hear about new postings.
import { $, el, fill, icon, away, copy, toast, openDialog, closeDialog, localDay } from "./util.js?v=dev";
import { db, me, saveMe, kit, saveKit, forgetMe, AREAS } from "./data.js?v=dev";
import { CLASSES, classYear, yearFrom, schoolYear } from "./match.js?v=dev";
import { resumeButton, leftOver } from "./apply.js?v=dev";

let act = {};
export const wire = actions => { act = actions; };
const TOP_GPA = 4.5;                                        // some schools give an A+ more than 4.0

function graduationDates() {
  const out = [], now = new Date(), first = now.getFullYear() * 12 + now.getMonth();
  for (let m = first; m < first + 60; m++) if ([4, 5, 7, 11].includes(m % 12)) out.push(`${Math.floor(m / 12)}-${String(m % 12 + 1).padStart(2, "0")}`);
  return me.grad && !out.includes(me.grad) ? [...out, me.grad].sort() : out;
}
const field = (label, input, hint) => el("label", { class: "field" }, el("span", null, label), input, hint && el("small", null, hint));
const text = (key, more) => el("input", { type: "text", value: me[key], autocomplete: "off", ...more, oninput: e => { me[key] = e.target.value.trim(); saveMe(); } });

export function openMe() {
  const redraw = () => { saveMe(); act.draw(); };
  const grad = el("select", { onchange: e => { me.grad = e.target.value; showYear(); redraw(); } }, el("option", { value: "" }, "Choose"), graduationDates().map(g => el("option", { value: g, selected: g === me.grad }, localDay(g + "-01").toLocaleDateString("en-US", { month: "long", year: "numeric" }))));
  // The date alone can't tell: someone who graduates next December may be a junior or a senior now.
  const year = el("select", { onchange: e => { me.year = e.target.value; me.yearIn = me.year ? schoolYear() : 0; redraw(); } }), showYear = () => {
    const guess = yearFrom(me.grad);
    fill(year, el("option", { value: "" }, guess ? `${guess}, going by that date` : "Choose"), [...CLASSES].reverse().map(c => el("option", { value: c }, c)));
    year.value = me.year ? classYear() : "";
  };
  const wrong = el("small", { class: "wrong", role: "alert", hidden: true }, `Enter a number from 0 to ${TOP_GPA}, such as 3.5.`), gpa = el("input", { type: "text", inputmode: "decimal", value: me.gpa, placeholder: "3.50", autocomplete: "off", onchange: e => {
    const typed = e.target.value.trim().replace(",", "."), n = Number(typed), good = !typed || n > 0 && n <= TOP_GPA;
    wrong.hidden = good; good ? e.target.removeAttribute("aria-invalid") : e.target.setAttribute("aria-invalid", "true");
    me.gpa = typed && good ? String(n) : ""; redraw();
  } });
  const towns = Object.keys(db.towns), from = el("select", { onchange: e => { me.from = e.target.value; act.home(); redraw(); } }, el("option", { value: "" }, "Not set"), towns.map(t => el("option", { value: t, selected: t === me.from }, t)));
  showYear();
  fill($("me-body"),
    el("p", { class: "lead" }, "Fill in what you like. Postings then show whether they fit you and how long the train takes, and your messages start filled in. Everything stays in this browser."),
    el("p", null, resumeButton(me.resume ? "Read my resume again" : "Fill this in from my resume", openMe)),
    el("div", { class: "two" }, field("Graduating", grad), field("Class this school year", year)),
    el("div", { class: "two" }, el("label", { class: "field" }, el("span", null, "GPA"), gpa, wrong), field("Major", text("major", { placeholder: "Accounting", onchange: redraw }))),
    el("div", { class: "two" }, field("Your town", from, "In Massachusetts, for miles and train times"), field("School", text("school", { onchange: redraw }), "For messages and finding alumni")),
    el("label", { class: "switch" }, el("input", { type: "checkbox", checked: me.visa, onchange: e => { me.visa = e.target.checked; kit.sponsor = me.visa ? "yes" : kit.sponsor && "no"; saveKit(); redraw(); } }), el("span", { class: "text" }, "I need visa sponsorship", el("small", null, "Now or later, for example after a student visa"))),
    el("label", { class: "switch" }, el("input", { type: "checkbox", checked: me.cpa, onchange: e => { me.cpa = e.target.checked; redraw(); } }), el("span", { class: "text" }, "I plan to become a CPA")),
    field("Your name", text("name", { autocomplete: "name", onchange: () => { kit.first = kit.last = ""; saveKit(); } }), "For messages"),
    field("Your resume, as text", el("textarea", { rows: "6", value: me.resume, placeholder: "Choose the file above, or paste the text here", oninput: e => { me.resume = e.target.value; saveMe(); }, onchange: redraw }), "Compared with the skills that postings name. It isn't sent anywhere."),
    el("p", { class: "gap" }, el("button", { type: "button", class: "button", "data-key": "kit from details", onclick: () => { closeDialog($("me")); act.kit(); } }, icon("copy"), "Answers and files for application forms")));
  openDialog($("me"));
}
export async function forget() {
  const old = forgetMe();
  act.home(); act.draw(); closeDialog($("me"));
  toast(`Your details are gone from this browser.${await leftOver() ? " Your answers and files for application forms are still here. Clear those in their own window." : ""}`, "Undo", () => { Object.assign(me, old); saveMe(); act.home(); act.draw(); }, "me");
}

// ---------- as an app ----------
// Chrome and Edge can put the page among the apps when asked. On an iPhone one does it by hand.
let offer = null;
addEventListener("beforeinstallprompt", e => { e.preventDefault(); offer = e; });
function appPart() {
  const apple = /iP(hone|ad|od)/.test(navigator.userAgent) || /Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints > 1;
  if (matchMedia("(display-mode: standalone)").matches || navigator.standalone || !offer && !apple) return null;
  return el("section", null, el("h3", null, icon("get"), "As an app"), el("p", null, offer ? "It then opens from your home screen or dock, at once and also without a connection." : "In Safari, tap Share and then Add to Home Screen. It then opens at once, also without a connection. The app starts with an empty list, so save a copy under My list first and load it there."),
    offer && el("div", { class: "row" }, el("button", { type: "button", class: "button main", onclick: async () => { const ask = offer; offer = null; await ask.prompt(); openUpdates(); } }, "Install it")));
}

// ---------- updates ----------
let which = "all";
export function openUpdates() {
  const base = new URL("data/", location.href.split("#")[0]).href, feed = base + `new-${which}.xml`, cal = base + `closing-${which}.ics`, web = cal.replace(/^https?:/, "webcal:"), q = encodeURIComponent;
  fill($("updates-body"),
    el("div", { class: "chips", role: "group", "aria-label": "Area" }, [["all", "All three"], ...Object.entries(AREAS).map(([a, { name }]) => [a, name])].map(([k, name]) => el("button", { type: "button", class: "chip", "aria-pressed": String(k === which), onclick: () => { which = k; openUpdates(); $("updates-body").querySelector('[aria-pressed="true"]').focus(); } }, name))),
    el("section", null, el("h3", null, icon("calendar"), "Closing dates in your calendar"), el("p", null, "Subscribe once. New deadlines then show up by themselves, usually within a day."),
      el("div", { class: "row" }, el("a", { class: "button main", href: web }, "Apple Calendar"), el("a", { class: "button", ...away("https://calendar.google.com/calendar/render?cid=" + q(web)) }, "Google"), el("a", { class: "button", ...away(`https://outlook.office.com/calendar/0/addfromweb?url=${q(cal)}&name=${q("Accounting internships closing")}`) }, "Outlook"), el("button", { type: "button", class: "button", onclick: () => copy(cal, "Calendar link copied.") }, icon("copy"), "Copy link"))),
    el("section", null, el("h3", null, icon("feed"), "New postings by email or in a feed reader"), el("p", null, "This link lists new postings as they come in. A feed reader shows them next to your other news, and a feed-to-email service sends them to your inbox: you paste the link there and enter your address."),
      el("div", { class: "row" }, el("button", { type: "button", class: "button main", onclick: () => copy(feed, "Feed link copied.") }, icon("copy"), "Copy the feed link"), el("a", { class: "button", ...away(feed) }, "Open it"))),
    appPart(),
    el("p", { class: "hint" }, "Or keep this page open in a tab. It looks for new postings every 10 minutes and counts them in the tab's title."));
  openDialog($("updates"));
}
