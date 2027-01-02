// Everything about one posting: the facts, what you'd do, how you match, how to get there and who to write to.
import { $, el, fill, icon, sr, styled, away, isLink, plural, list, cityOf, daysFrom, shortDate, weekday, leftText, dayText, isoDay, localDay, shortId, copy, saveCalendar, capital, DAY } from "./util.js?v=dev";
import { db, me, marks, home, miles, trip, hasTrain, byMiles, employer, inbox, boxesOf, shownAt, pageFor, stillOpen, stale, isRemote, anHour, opensText, postedOn, rightAway, runOf, startsFrom, dayKnown, knownAt, stepsAt } from "./data.js?v=dev";
import { logo, bullet, tagsOf, closesText, opensLater, markButton, openLink, openAndFill, fills, setMark, markOf, stageOf, setStage, setFacts, drop, peopleSearch, ownPeople, upFor, upText, siteSearch, stepList } from "./parts.js?v=dev";
import { form } from "./ask.js?v=dev";
import { verdict, hasDetails, skills } from "./match.js?v=dev";
import { payAmong, inAll } from "./pay.js?v=dev";
import { compose, lastWrote } from "./write.js?v=dev";
import { pick, placeName } from "./filters.js?v=dev";
import { STAGES, openOwn } from "./mine.js?v=dev";
import { openPerson, writeFirst, stepOf } from "./known.js?v=dev";
import { applyPart } from "./apply.js?v=dev";

let act = {}, route = 0;
export const wire = actions => { act = actions; };
const part = (title, ...kids) => { const has = kids.flat(9).filter(Boolean); return has.length ? el("section", null, el("h3", null, title), has) : null; };
const pairs = rows => el("dl", { class: "pairs" }, rows.filter(([, v]) => v).map(([k, v, note]) => el("div", null, el("dt", null, k), el("dd", null, v, note && el("small", null, note)))));

// ---------- getting there ----------
const time = n => n < 60 ? `${n} min` : `${Math.floor(n / 60)} hr${n % 60 ? ` ${n % 60} min` : ""}`;
const asOf = () => { const m = /^(\d{4})-(\d\d)$/.exec((db.rawTrains || {}).asof || ""); return m ? ` in the ${new Date(m[1], m[2] - 1).toLocaleDateString("en-US", { month: "long", year: "numeric" })} timetable` : ""; };
export function tripBox(place) {
  const t = trip(place), m = miles(place), town = cityOf(place);
  if (town === home()) return el("p", null, `It's in ${town}, your town.`);
  if (!t) return el("p", null, m == null ? "The posting doesn't say which town." : `${town} is ${Math.round(m)} miles from ${home() || "downtown Boston"} in a straight line. `, m != null && (hasTrain(place) ? "" : "No subway or commuter rail stops there, so you'd need a car or a bus."));
  if (!t.legs.length) return el("p", null, `It's in ${town}.`);
  const steps = t.legs.flatMap((leg, i) => {
    const next = t.legs[i + 1];
    return [styled(el("li", null, el("span", { class: "stop" }, leg.from), el("span", { class: "ride" }, styled(el("b", null, leg.name), { "--on": leg.color }), ` ${plural(leg.stops, "stop")}, ${leg.minutes} min`), !next && el("span", { class: "stop end" }, leg.to)), { "--on": leg.color }),
      next && next.from !== leg.to && el("li", { class: "walk" }, el("span", { class: "stop" }, leg.to), el("span", { class: "ride" }, `A short walk to ${next.from}`))];
  }).filter(Boolean);
  return el("div", { class: "trip" }, el("p", { class: "sum" }, el("b", null, time(t.minutes)), ` by train, ${t.changes ? plural(t.changes, "change") : "no changes"}`), t.departs && el("p", null, `For example at ${t.departs}, there by ${t.reaches}.${t.late ? " No good train gets there earlier." : ""}`),
    el("ol", null, steps), el("p", { class: "hint" }, `A weekday morning${asOf()}, from station to station. Getting to and from the stations comes on top.`));
}
const officesOf = job => list(Object.values(job.near).flat().slice(0, 3).map(placeName));
function gettingThere(job) {
  if (isRemote(job)) return [el("p", null, `You work from home${officesOf(job) ? `. The office is in ${officesOf(job)}` : ", anywhere in the U.S"}.`)];
  const towns = [...(job.near.ma || [])].sort(byMiles), out = [];
  if (towns.length) {
    if (!home()) out.push(el("p", null, `${list([...towns.slice(0, 4).map(cityOf), ...(towns.length > 4 ? [plural(towns.length - 4, "more town")] : [])])}. `, el("button", { type: "button", class: "link", "data-key": "choose town", onclick: act.me }, "Choose your town"), " to see the train trip."));
    else {
      const at = Math.min(route, towns.length - 1);
      if (towns.length > 1) out.push(el("div", { class: "chips", role: "group", "aria-label": "Office" }, towns.slice(0, 8).map((p, i) => el("button", { type: "button", class: "chip", "data-key": "route " + p, "aria-pressed": String(i === at), onclick: () => { route = i; act.route(p); act.draw(); } }, cityOf(p)))));
      out.push(tripBox(towns[at]));
    }
  }
  // Google Maps finds the office by the employer's name. The trip starts from your town if you've set one.
  const goal = towns[Math.min(route, towns.length - 1)] || (job.near.nyc || job.near.chicago || [])[0], q = encodeURIComponent;
  const rest = [...(job.near.nyc || []), ...(job.near.chicago || [])].map(placeName);
  if (rest.length) out.push(el("p", { class: "gap" }, `${towns.length ? "Also in" : "In"} ${list(rest)}${job.zip && !towns.length && rest.length === 1 ? `, ZIP code ${job.zip}` : ""}.`));
  if (goal) out.push(el("p", { class: "gap" }, el("a", away(`https://www.google.com/maps/dir/?api=1&travelmode=transit${/, MA$/.test(goal) && home() ? "&origin=" + q(home() + ", MA") : ""}&destination=${q([job.company.split(", ")[0], goal, job.zip].filter(Boolean).join(", "))}`), "Directions in Google Maps")));
  if ((job.perks || []).some(p => /Housing|Relocation/.test(p))) out.push(el("p", null, "The posting mentions ", list(job.perks.filter(p => /Housing|Relocation/.test(p)).map(p => p.toLowerCase())), "."));
  return out;
}
export const routeOf = job => [...(job.near.ma || [])].sort(byMiles)[route] || (job.near.ma || [])[0] || "";

// ---------- people ----------
const person = (glyph, title, text, ...more) => el("li", null, icon(glyph), el("div", null, el("b", null, title), text && el("span", null, text), more));
export function whoToWrite(name, job) {
  const e = employer(name), boxes = job ? inbox(job) : boxesOf(name), pages = shownAt(name), last = lastWrote(name), friends = knownAt(name), field = job && job.fields[0] !== "Accounting" ? job.fields[0].toLowerCase() : "accounting";
  return [
    friends.length > 0 && el("ul", { class: "people" }, friends.slice(0, 5).map(p => person("user", el("button", { type: "button", class: "link", "data-key": "friend " + p.id, onclick: () => openPerson(p) }, p.name), [p.role, p.email].filter(Boolean).join(", "), stepOf(p) === "write" && el("button", { type: "button", class: "link quiet", "data-key": "write friend " + p.id, "aria-label": `Write to ${p.name}`, onclick: () => writeFirst(p) }, "Write")))),
    boxes.length + pages.length > 0 ? el("ul", { class: "people" }, boxes.map(b => person("mail", el("button", { type: "button", class: "link", onclick: () => copy(b.to, "Address copied.") }, b.to), b.for, el("a", { ...away(b.from), class: "quiet" }, "Where it's published"))), pages.map(a => person("mail", el("a", away(a.url), "See the address on its page"), a.for)))
      : el("p", null, ownPeople(name) ? "It has no shared address for applicants, but its own site helps:" : e.site ? "It doesn't publish an address for applicants that we could find." : "We haven't looked up this employer's contacts yet."),
    el("ul", { class: "people" },
      ownPeople(name) && person("people", el("a", away(e.people.url), e.people.what || "Its people"), ""),
      e.students && isLink(e.students) && person("list", el("a", away(e.students), "Its " + pageFor(e.students)), ""),
      e.phone && person("phone", el("a", { href: "tel:" + e.phone.replace(/[^\d+]/g, "") }, e.phone), "Main office"),
      e.form && person("mail", `${e.form.like}@${e.form.at}`, "is how its people's addresses look", isLink(e.form.from) && el("a", { ...away(e.form.from), class: "quiet" }, "On its own page")),
      siteSearch(name) && person("search", el("a", away(siteSearch(name)), "Search its site for addresses"), "They are often in articles and PDFs"),
      person("find", "Find people on LinkedIn", "", el("span", { class: "links" }, el("a", away(peopleSearch(name, "campus recruiter")), "Campus recruiters"), el("a", away(peopleSearch(name, field + " intern")), `${capital(field)} interns, past and present`),
        me.school ? el("a", away(peopleSearch(name, me.school)), `People from ${me.school}`) : el("button", { type: "button", class: "link", "data-key": "add school", onclick: act.me }, "People from your school"))),
      !boxes.length && !pages.length && !e.people && !siteSearch(name) && person("search", el("a", away(`https://www.google.com/search?q=${encodeURIComponent(`${name.split(", ")[0]} campus recruiting contact`)}`), "Search the web for its recruiters"), "")),
    el("p", { class: "row" }, el("button", { type: "button", class: "button", "data-key": "write from posting", onclick: () => compose({ job, firm: name }) }, icon("mail"), "Write a message"), el("button", { type: "button", class: "button", "data-key": "add friend", onclick: () => openPerson(null, { firm: name.split(", ")[0] }) }, icon("add"), "Add someone"), last && el("span", { class: "hint" }, `You wrote ${dayText(isoDay(new Date(last.at)))}.`)),
  ];
}

// ---------- after applying ----------
function afterPart(job) {
  const name = job.company.split(", ")[0], g = stepsAt(job.company);
  return part("After you apply", g && g.steps.length ? stepList(g.steps, true) : el("p", null, "Look the employer up, find a person there and ask for a short call. The guide shows how."),
    el("p", { class: "row" }, el("button", { type: "button", class: "button", "data-key": "guide", onclick: () => act.guide(name) }, icon("guide"), g && g.steps.length ? "Each step, and what to do" : "Open the guide")));
}

// ---------- match ----------
const MARK = { yes: ["done", "Fits: "], no: ["hide", "Doesn't fit: "], check: ["ask", "Check: "] };
function matchPart(job) {
  if (!hasDetails()) return part("How you match", el("p", null, "Enter your graduation date and GPA once, and every posting shows whether you fit. ", el("button", { type: "button", class: "link", "data-key": "enter details", onclick: act.me }, "Enter them")));
  const { all } = verdict(job), s = skills(job);
  return part("How you match", all.length ? el("ul", { class: "checks" }, all.map(c => el("li", { class: c.state }, icon(MARK[c.state][0]), el("span", null, sr(MARK[c.state][1]), c.text)))) : el("p", null, "This posting doesn't name a class year, graduation date or GPA."),
    s.all.length > 0 && (me.resume ? el("div", { class: "skills" },
      el("p", null, s.others ? `This posting names no skills that we could pick out. Others in ${job.fields[0].toLowerCase()} most often name these, and your resume mentions ${s.has.length || "none"} of them:`
        : s.all.length === 1 ? `Your resume ${s.has.length ? "mentions" : "doesn't mention"} the one skill it names.` : `Your resume mentions ${s.has.length || "none"} of the ${s.all.length} skills it names.`),
      el("div", { class: "words" }, s.has.map(w => el("span", { class: "word has" }, icon("done"), w)), s.lacks.map(w => el("span", { class: "word" }, w))), s.lacks.length > 0 && el("p", { class: "hint" }, "Add the missing ones only where you've really used them."))
      : el("p", { class: "hint" }, el("button", { type: "button", class: "link", "data-key": "paste resume", onclick: act.me }, "Paste your resume"), " to compare it with the skills this posting names. It stays in this browser.")));
}

// ---------- interview ----------
function prepPart(job) {
  const field = job.fields.find(f => db.prep[f]), p = db.prep[field], any = db.prep.any;
  if (!p) return null;
  const seed = [...job.id].reduce((n, c) => (n * 31 + c.charCodeAt(0)) % 9973, 7), general = any ? [any.expect[seed % any.expect.length], any.expect[(seed + 3) % any.expect.length]] : [];
  const qa = q => el("details", null, el("summary", null, q.q), el("p", null, q.a));
  return part("Get ready for the interview", el("div", { class: "qa" }, p.expect.map(qa), general.map(qa)),
    el("details", { class: "more" }, el("summary", null, `What to know about ${field.toLowerCase()}, and what to ask them`), el("h4", null, "Read up on"), el("ul", null, p.know.map(t => el("li", null, t))), el("h4", null, "Ask them"), el("ul", null, p.ask.map(t => el("li", null, t)))));
}

// ---------- your side of it ----------
function minePart(job) {
  const stage = stageOf(job.id), m = markOf(job), today = isoDay(new Date());
  if (!stage) return null;
  // While someone types a year, the field holds dates such as 0202-01-07 for a moment. Those aren't kept.
  const day = (label, key, value, keep, more) => el("label", { class: "field" }, el("span", null, label), el("input", { type: "date", value, min: "2020-01-01", ...more, "data-key": "day " + key, onchange: e => { if (!e.target.value || e.target.checkValidity()) { keep(e.target.value); act.beside(); } } }));
  return el("section", { class: "yours" }, el("div", { class: "row" },
    el("label", { class: "field" }, el("span", null, "Where it stands"), el("select", { "data-key": "stage", onchange: e => setStage(job, e.target.value) }, Object.entries(STAGES).map(([k, text]) => el("option", { value: k, selected: k === stage }, text)))),
    stage !== "saved" && day("Applied on", "applied", isoDay(new Date(m.at)), v => v && setFacts(job, { at: Math.min(localDay(v).getTime() + DAY / 2, Date.now()) }), { max: today, required: true }),
    stage === "interview" && day("Interview on", "interview", m.day || "", v => setFacts(job, { day: v })),
    stage === "offer" && day("Answer by", "answer", m.answer || "", v => setFacts(job, { answer: v }))),
    el("label", { class: "field" }, el("span", null, "Notes"), el("textarea", { rows: "3", value: m.note || "", placeholder: "Who you talked to, what to mention, what you sent", "data-key": "note", oninput: e => setFacts(job, { note: e.target.value }), onchange: () => act.beside() })),
    el("p", { class: "hint" }, stage === "saved" ? `Saved ${dayText(isoDay(new Date(m.at)))}. ` : "", job.own && [el("button", { type: "button", class: "link", "data-key": "own change", onclick: () => openOwn(job) }, "Change it"), " or "], el("button", { type: "button", class: "link", "data-key": "drop", onclick: () => drop(job) }, job.own ? "remove it" : "Remove from your list")));
}

// ---------- from one posting to the next ----------
// way: { at, of, back, next }, the place of this posting among those that you go through. On a phone the buttons are at the foot, near your thumb.
const turn = (way, by, kind) => el("button", { type: "button", class: kind || "round", "data-key": by > 0 ? "next" : "before", title: by > 0 ? "Next (J)" : "Previous (K)", "aria-label": by > 0 ? "Next opening" : "Previous opening", disabled: !(by > 0 ? way.next : way.back), onclick: () => act.step(by, true) }, kind && "Next", icon(by > 0 ? "right" : "left"));
const KEYS = [["J", "next"], ["K", "back"], ["S", "save"], ["A", "applied"], ["H", "hide"], ["O", "open"]];
const steps = way => el("span", { class: "steps" }, turn(way, -1), el("span", { class: "n" }, `${(way.at + 1).toLocaleString("en-US")} of ${way.of.toLocaleString("en-US")}`), turn(way, 1),
  el("span", { class: "keys", "aria-hidden": "true" }, KEYS.map(([k, what]) => el("span", null, el("kbd", null, k), " " + what))));
function foot(job, way) {
  const mark = (name, glyph, text, yes) => { const on = Boolean(marks[name][job.id]); return el("button", { type: "button", class: "button" + (on ? " on" : ""), "data-key": "foot " + name, "data-mark": name, "aria-pressed": String(on), onclick: () => setMark(name, job) }, icon(glyph), on ? yes : text); };
  return el("div", { class: "foot" }, turn(way, -1), document.body.dataset.view !== "mine" && [mark("hidden", "eye", "Hide", "Hidden"), mark("saved", "save", "Save", "Saved")],
    way.next ? turn(way, 1, "button main") : el("button", { type: "button", class: "button main", "data-key": "next", onclick: act.close }, "Done"));
}

export function drawDetail(job, fresh) {
  const box = $("detail");
  if (!job) { fill(box); return; }
  if (fresh) route = 0;
  const e = employer(job.company), left = job.deadline ? daysFrom(job.deadline) : null, same = db.jobs.filter(j => j.company === job.company && j.id !== job.id && stillOpen(j) && !stale(j) && !marks.hidden[j.id]);
  const places = job.noOffice ? [el("span", { class: "place" }, `The posting names no office. ${job.company} has some in ${list(Object.values(job.near).flat().map(placeName))}.`)] : isRemote(job) ? [el("span", { class: "place" }, bullet("remote"), `Remote, ${officesOf(job) ? "office in " + officesOf(job) : "anywhere in the U.S."}`)] : Object.keys(job.near).map(a => el("span", { class: "place" }, bullet(a), job.near[a].length > 3 ? `${job.near[a].slice(0, 3).map(placeName).join(", ")} and ${job.near[a].length - 3} more` : job.near[a].map(placeName).join(", ")));
  if (job.own && job.where) places.push(el("span", { class: "place" }, job.where));
  const small = at => el("span", { class: "small" },
      left != null && left >= 0 && el("button", { type: "button", class: "round", title: "Add the closing date to a calendar", "aria-label": "Add the closing date to a calendar", "data-key": at + " calendar", onclick: () => saveCalendar([{ title: `Last day to apply: ${job.title}, ${job.company}`, day: job.deadline, url: job.url, warn: 2 }], "closing-date") }, icon("calendar")),
      !job.own && el("button", { type: "button", class: "round", title: "Copy a link to this", "aria-label": "Copy a link to this", "data-key": at + " link", onclick: () => copy(`${location.origin}${location.pathname}#job=${shortId(job.id)}`, "Link copied.") }, icon("link")), !job.own && markButton("hidden", job));
  const run = runOf(job), days = () => {                                                  // when it runs: by the posting, by another page of the employer, or as it was in an earlier year
    if (rightAway(job)) return null;
    const says = r => ["according to ", el("a", away(r.from), r.by)], before = run && run.season !== job.seasons[0] && !/\d/.test(job.dates);
    const said = job.datesFrom ? [`${job.dates}, `, run && run.from === job.datesFrom ? says(run) : el("a", away(job.datesFrom), "as another page says")]
      : [job.dates && before ? `${job.dates}. ` : job.dates, before && [`In ${run.season.slice(-4)} it was ${run.dates.replace(/^(Early|Mid|Late|From)\b/, w => w.toLowerCase())}, `, says(run)]];
    return said.some(Boolean) ? [...said, run && run.note && `. ${run.note}`] : null;
  };
  // Whether it can start on a day that suits you is worth asking when the posting leaves it open, or starts before your own first day.
  const starts = startsFrom(job, pick.start), suits = pick.start ? starts.some(([first]) => first >= pick.start) : starts.some(dayKnown);
  const askDay = !job.own && !job.gone && !rightAway(job) && !suits && el("button", { type: "button", class: "link", "data-key": "ask day", onclick: () => compose({ job, firm: job.company, kind: "start" }) }, pick.start && job.starts.length && !starts.length ? "Ask for a later start" : "Ask for the first day");
  const when = [job.seasons.length > 0 && days(), askDay].filter(Boolean);
  const given = (text, none) => text || !job.own && none;                                  // of your own entries, only what you filled in
  const sentIt = !["", "saved"].includes(stageOf(job.id)), auto = !sentIt && !job.own && !job.gone && !opensLater(job) && fills(job);
  const kids = [
    el("div", { class: "head" },
      el("div", { class: "title" }, logo(job.company, "big"), el("div", null, el("h2", { id: "detail-title", tabindex: "-1" }, job.title), el("p", null, isLink(e.site) ? el("a", away(e.site), job.company) : el("b", null, job.company), e.about && el("span", { class: "about" }, e.about)))),
      el("p", { class: "where" }, places, tagsOf(job))),
    el("div", { class: "actions" }, auto && openAndFill(job), openLink(job, true, auto), !job.own && markButton("saved", job, true), !job.own && markButton("applied", job, true), small("top")),
    job.gone && el("p", { class: "notice" }, "This posting has left the employer's list. What you see is a copy from before.", e.opens && ` ${job.company}: ${opensText(e.opens).replace(/^[A-Z]/, c => c.toLowerCase())}.`),
    !job.gone && !job.own && stale(job) && el("p", { class: "notice" }, `It has been up for ${upText(upFor(job))} and names no closing date and no season. Ask whether it's still meant before you spend time on it.`),
    opensLater(job) && el("p", { class: "notice" }, `You can apply from ${weekday(job.opens)}. Save it, and My list reminds you.`),
    job.note && el("p", { class: "notice" }, job.note),
    minePart(job), sentIt && afterPart(job),
    el("section", null, pairs([
      ["Pay", given(job.pay, "Not given"), [anHour(job), inAll(job)].filter(Boolean).join(". ")], ["Starts", given(job.seasons.join(", ") || job.dates, "Not given"), when.length > 0 && when.map(x => el("span", null, x))], ["Closes", given(job.deadline && weekday(job.deadline), "No date given"), left == null ? "" : left < 0 ? "Closed" : capital(leftText(left))],
      ["Length", job.length], ["Hours", job.hours], ["Setting", job.setting], ["Graduating", job.graduation], ["Class", job.graduation ? "" : job.standing], ["GPA", job.gpa], ["Visa", job.visa === "No visa sponsorship" ? "No sponsorship" : job.visa],
      ["Who can apply", job.only], ["You need", job.needs.length > 0 && capital(list(job.needs.map(s => s.charAt(0).toLowerCase() + s.slice(1))))],
      ["Work", !job.own && job.fields.join(", ")], [job.posted ? "Posted" : "First seen", !job.own && capital(dayText(postedOn(job)))]])),
    part("What you'd do", job.does.length > 0 && el("ul", { class: "bullets" }, job.does.map(t => el("li", null, t))), (job.tools.length > 0 || job.topics.length > 0) && !me.resume && el("div", { class: "words" }, [...job.tools, ...job.topics].map(w => el("span", { class: "word" }, w)))),
    !job.own && matchPart(job), !sentIt && part("Apply", applyPart(job)),
    part("Getting there", gettingThere(job)),
    part("Who to write to", whoToWrite(job.company, job)),
    part("Good to know", job.perks.length > 0 && el("ul", { class: "bullets" }, job.perks.map(t => el("li", null, t)))),
    !sentIt && afterPart(job), prepPart(job),
    part("How the pay compares", payAmong(job)),
    same.length > 0 && part(`${job.own ? "On the list" : "More"} from ${job.company}`, el("ul", { class: "same" }, same.slice(0, 6).map(j => el("li", null, el("a", { href: "#job=" + shortId(j.id), "data-key": "same " + j.id, onclick: ev => act.open(j, ev) }, j.title), el("span", null, [...new Set(Object.values(j.near).flat().slice(0, 2).map(placeName))].join(", "), j.deadline ? ", " + closesText(j).toLowerCase() : ""))))),
    !job.own && el("p", { class: "fine" }, job.unsure ? `Someone noted this down on ${shortDate(job.seen)} without seeing the employer's own posting. ` : job.by === "hand" ? `Someone wrote this up by hand from the posting on ${shortDate(job.seen)}. ` : "The facts above are picked out of the posting automatically. ", "Check them on the posting before you apply. ",
      el("a", { ...away(form("something-is-wrong", { title: `Wrong: ${job.title}, ${job.company}`.slice(0, 200), posting: `${job.title}, ${job.company}`, link: job.url })), "data-key": "wrong" }, "Something wrong?")),
  ];
  const at = box.scrollTop, way = act.way();
  fill(box, el("div", { class: "bar" + (way ? " going" : "") }, el("button", { type: "button", class: "back", "data-key": "close detail", onclick: act.close }, icon("left"), document.body.dataset.view === "mine" ? "My list" : "All openings"), way && steps(way), small("bar"), el("button", { type: "button", class: "round x", "aria-label": "Close", "data-key": "x detail", onclick: act.close }, icon("hide"))),
    el("div", { class: "inside" }, kids.filter(Boolean)), way && foot(job, way));
  box.scrollTop = fresh ? 0 : at;
}
