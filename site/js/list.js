// The list of openings, the ones closing next, and the bar above them.
import { $, el, fill, icon, sr, plural, list as words, daysFrom, shortId, weekday, ago, isLink, HOUR } from "./util.js?v=dev";
import { db, me, home, employer, AREAS, FIELDS, KINDS, isNew, closesSoon, hourly, anHour, isRemote, startsFrom, startText, startAlone, rightAway, isLooked } from "./data.js?v=dev";
import { pick, SORTS, NO_SEASON, isDay, sortNow, matching, staleOnes, sorted, groupOf, shownIn, toggle, counts, filterCount, moreCount, seasonsInUse, openNow, hiddenJobs, placeName } from "./filters.js?v=dev";
import { logo, bullet, tag, placesText, tagsOf, closesText, postedText, markButton, openLink, setMark } from "./parts.js?v=dev";
import { verdict, hasDetails, fitText } from "./match.js?v=dev";
import { payChart } from "./pay.js?v=dev";
import { asked, answer, isName, renamed, suggestLink, nextRound } from "./ask.js?v=dev";

const PER_EMPLOYER = 4;
const expanded = new Set();
let act = {};
export const wire = actions => { act = actions; };

// ---------- top of the page ----------
export function drawHero() {
  const open = openNow(), { areas } = counts();
  fill($("count"), el("span", { class: "num" }, open.length.toLocaleString("en-US")), " accounting internships, open now");
  drawChecked();
  fill($("areas"), ...Object.entries(AREAS).map(([a, { name, brief }]) => {
    const on = pick.area.includes(a) || pick.stop.some(s => (/, NY$/.test(s) ? "nyc" : /, IL$/.test(s) ? "chicago" : "ma") === a);
    return el("button", { type: "button", class: "area", "data-area": a, "data-key": "area " + a, "aria-pressed": String(on), onclick: () => act.area(a) },
      bullet(a), el("span", { class: "name" }, brief ? [brief, el("span", { class: "wide-only" }, " City")] : name), el("span", { class: "n" }, String(areas[a])));
  }));
  $("invite").hidden = hasDetails() || Boolean(home());
}
export function drawChecked() {
  const s = db.status, off = db.from === "offline", waiting = db.from === "kept", late = s.checked && Date.now() - new Date(s.checked) > 3 * HOUR;
  $("read").textContent = s.employers ? `Read from ${s.employers.toLocaleString("en-US")} employers' own job boards.` : "Read from employers' own job boards.";
  $("checked").textContent = s.checked ? `Checked ${ago(s.checked)}.${waiting ? " Looking for newer ones…" : ""}` : "";
  $("notice").hidden = !(off || late && !waiting);
  if (off) $("notice").textContent = `There's no connection right now. This is the list from ${s.checked ? ago(s.checked) : "your last visit"}, and it updates itself as soon as it can.`;
  else if (late) $("notice").textContent = `The last check was ${ago(s.checked)}, so some postings may have closed since then.`;
}
export function drawSoon() {
  const show = matching().filter(j => j.deadline && daysFrom(j.deadline) <= 21).sort((a, b) => a.deadline.localeCompare(b.deadline)).slice(0, 12);
  $("soon").hidden = show.length < 2 || Boolean(pick.q) || pick.only === "soon";
  if ($("soon").hidden) return;
  fill($("soon-list"), ...show.map(j => {
    const n = daysFrom(j.deadline);
    return el("li", null, el("a", { class: "due" + (n <= 1 ? " hot" : ""), href: "#job=" + shortId(j.id), "data-key": "due " + j.id, onclick: e => act.open(j, e, show) },
      el("span", { class: "when" }, el("b", null, n === 0 ? "Today" : n === 1 ? "Tomorrow" : `${n} days`), el("span", null, n > 1 && weekday(j.deadline))),
      logo(j.company), el("span", { class: "what" }, el("b", null, j.title), el("span", null, j.company))));
  }));
}
// At the foot of the map on a phone: the openings at the place that was tapped.
export function drawCards(some) {
  const jobs = some ? sorted(matching()).slice(0, 20) : [];
  $("map-cards").hidden = !jobs.length;
  fill($("map-cards"), ...jobs.map(j => el("li", null, el("a", { class: "due", href: "#job=" + shortId(j.id), "data-key": "card " + j.id, onclick: e => act.open(j, e, jobs) },
    logo(j.company), el("span", { class: "what" }, el("b", null, j.title), el("span", null, [j.company, j.pay].filter(Boolean).join(", ")), j.deadline && daysFrom(j.deadline) <= 21 && el("span", null, closesText(j)))))));
}

// ---------- the bar ----------
// The season most postings are for gets a button of its own.
function mainSeason() {
  const n = new Map();
  for (const j of db.jobs) for (const s of j.seasons) if (/^[A-Z]/.test(s)) n.set(s, (n.get(s) || 0) + 1);
  return [...n].sort((a, b) => b[1] - a[1])[0]?.[0];
}
export function drawBar() {
  const found = matching("field"), season = mainSeason();
  fill($("work"), season && el("button", { type: "button", class: "chip", "data-key": "main season", "aria-pressed": String(pick.season.includes(season)), onclick: () => { toggle("season", season); act.draw(); } }, icon("calendar"), season,
    el("span", { class: "n" }, String(matching("season").filter(j => j.seasons.includes(season)).length))), ...FIELDS.map(f => {
    const n = found.filter(j => j.fields.includes(f)).length, on = pick.field.includes(f);
    return el("button", { type: "button", class: "chip", "data-key": "field " + f, "aria-pressed": String(on), onclick: () => { toggle("field", f); act.draw(); } }, icon("w-" + f.toLowerCase()), f, el("span", { class: "n" }, String(n)));
  }), ...[["new", "New", matching("only").filter(isNew).length], ["soon", "Closing soon", $("soon").hidden ? matching("only").filter(closesSoon).length : 0]].filter(([k, , n]) => n || pick.only === k).map(([k, text, n]) =>
    el("button", { type: "button", class: "chip", "data-key": "only " + k, "aria-pressed": String(pick.only === k), onclick: () => { pick.only = pick.only === k ? "" : k; act.draw(); } }, icon(k === "new" ? "dot" : "clock"), text, el("span", { class: "n" }, String(n)))));
  const n = moreCount();
  fill($("more"), icon("filter"), el("span", { class: "label" }, "Filters"), ...(n ? [el("span", { class: "badge" }, String(n))] : []));
  $("more").setAttribute("aria-label", n ? `Filters, ${n} on` : "Filters");
  fill($("sort"), ...Object.entries(SORTS).filter(([k]) => (k !== "best" || hasDetails()) && (k !== "train" || home() && db.trains)).map(([k, text]) => el("option", { value: k, selected: k === sortNow() }, text)));
  $("sort").value = sortNow();
  if ($("q").value.trim() !== pick.q) $("q").value = pick.q;
}

// ---------- the list ----------
function facts(job) {
  const v = hasDetails() ? verdict(job) : null, bits = [];
  bits.push(job.seasons.length ? [job.seasons.map(s => /^\d+$/.test(s) ? "In " + s : s).join(", "), job.seasons.length < 2 && startText(job, pick.start)].filter(Boolean).join(" ") : rightAway(job) ? "Starts right away" : startAlone(job, pick.start));
  if (!v) bits.push(job.graduation ? "Graduating " + job.graduation : job.standing, job.gpa && "GPA " + job.gpa);
  const more = [job.length, !/^(full-time|40 hours a week|3[5-9][\d.]* hours a week)/i.test(job.hours) && job.hours, !isRemote(job) && job.setting, !v && job.visa, !v && job.only];                      // on a phone these wait until the posting is open
  return [...bits.filter(Boolean).map(t => el("span", null, t)), ...more.filter(Boolean).map(t => el("span", { class: "minor" }, t))];
}
// Whom you could write to shows before you open a posting.
function reach(job) {
  const page = employer(job.company).people;
  return act.hasInbox(job) ? el("span", { class: "reach" }, icon("mail"), "Email") : page && isLink(page.url) && !/form/i.test(page.what) ? el("span", { class: "reach" }, icon("people"), el("span", null, "People", el("span", { class: "wide" }, " to write to"))) : null;
}
export function fitTag(job) {
  if (!hasDetails()) return null;
  const v = verdict(job), fits = fitText(v);
  if (v.state === "no") return tag(v.no[0].brief, "", "It asks for something else than what you entered");
  if (v.check.length) return tag("Check: " + v.check[0].brief, "warn", v.check.map(c => c.text).join(". "));
  return fits ? el("span", { class: "tag good" }, icon("done"), fits) : null;
}
let opened = "";
function row(job, area) {
  const key = shortId(job.id);
  return el("li", { class: "job" + (job.id === opened ? " on" : "") + (isLooked(job) ? " opened" : ""), "data-id": job.id, onclick: e => { if (!e.target.closest("a, button, summary")) act.open(job, e); },
    onmouseenter: () => act.hover(job), onmouseleave: () => act.hover(null) },
    logo(job.company),
    el("div", { class: "about" },
      el("h3", null, el("a", { href: "#job=" + key, "data-key": "job " + job.id, onclick: e => act.open(job, e) }, job.title), tagsOf(job), isLooked(job) && sr("Opened before")),
      el("p", { class: "who" }, el("b", null, job.company), placesText(job, area || shownIn(job)[0])),
      job.does && job.does.length > 0 && el("p", { class: "does" }, job.does[0]),
      el("p", { class: "facts" }, fitTag(job), facts(job), reach(job))),
    el("div", { class: "money" }, job.pay ? el("b", null, job.pay) : el("span", { class: "none" }, "Pay not given"), anHour(job) && el("span", null, anHour(job)),
      el("span", { class: job.deadline && daysFrom(job.deadline) <= 7 ? "soon" : "" }, job.deadline ? closesText(job) : postedText(job))),
    el("div", { class: "acts" }, markButton("saved", job), markButton("applied", job), markButton("hidden", job), openLink(job)));
}
let unfolded = false, order = [], oldOrder = [];
// The ids of the openings as they stand in the list, from top to bottom: those that a posting is among. An open one goes on to the next this way.
export const among = id => order.includes(id) ? order : oldOrder.includes(id) ? oldOrder : null;
export const inOrder = () => order;
// Shows a posting's row when it is folded under "Show 3 more".
export function unfold(j) {
  if (!order.includes(j.id) || document.querySelector(`.job[data-id="${CSS.escape(j.id)}"]`)) return;
  expanded.add(groupOf(j) + "|" + j.company); drawList();
}
export function drawList() {
  const found = sorted(matching()), old = sorted(staleOnes()), sort = sortNow(), groups = new Map(), out = [];
  opened = act.current();
  for (const j of found) { const g = groupOf(j); if (!groups.has(g)) groups.set(g, []); groups.get(g).push(j); }
  order = [...groups.values()].flat().map(j => j.id); oldOrder = old.map(j => j.id);
  if (sort === "pay" && found.filter(hourly).length > 5) out.push(el("section", { class: "chart" }, el("h2", null, "What they pay"), payChart(found, act.open)));
  for (const [name, jobs] of groups) {
    const area = Object.entries(AREAS).find(([, a]) => a.name === name)?.[0] || (/Boston area|Massachusetts/.test(name) ? "ma" : name === "Remote" ? "remote" : "");
    // One employer can post a job for every team. Show a few, then offer the rest.
    const all = new Map(), shown = new Map(), ul = el("ul");
    for (const j of jobs) all.set(j.company, (all.get(j.company) || 0) + 1);
    for (const j of jobs) {
      const n = (shown.get(j.company) || 0) + 1, total = all.get(j.company), key = name + "|" + j.company;
      shown.set(j.company, n);
      const fold = sort !== "employer" && !pick.q && total > PER_EMPLOYER + 1 && !expanded.has(key);
      if (fold && n > PER_EMPLOYER) continue;
      ul.append(row(j, area));
      if (fold && n === PER_EMPLOYER) ul.append(el("li", { class: "rest" }, el("button", { type: "button", class: "link", onclick: () => {
        const next = jobs.filter(x => x.company === j.company)[PER_EMPLOYER];
        expanded.add(key); drawList(); document.querySelector(`[data-key="${CSS.escape("job " + next.id)}"]`)?.focus({ preventScroll: true });
      } }, `Show ${total - PER_EMPLOYER} more from ${j.company}`)));
    }
    out.push(el("section", { class: "group" }, el("h2", null, area && bullet(area), name, el("span", { class: "n" }, String(jobs.length))), area === "remote" && el("p", { class: "hint" }, "Done from home, so they show whatever area you choose."), ul));
  }
  const alone = !found.length;                                    // then there is no point in keeping them folded
  if (old.length) out.push(el("details", { class: "group stale", open: alone || unfolded },
    el("summary", { "data-key": "stale", onclick: e => { if (!alone) unfolded = !e.currentTarget.parentNode.open; } }, el("h2", null, "Probably stale", el("span", { class: "n" }, String(old.length)))),
    el("p", { class: "hint" }, "Up for more than six months, with no closing date and no season. Ask whether they're still meant before you spend time on them."), el("ul", null, old.map(j => row(j)))));
  const active = filterCount() > 0 || pick.q, far = found.filter(isRemote).length;
  if (me.visa && found.length) out.unshift(el("p", { class: "notice visa" }, `${plural(found.filter(j => j.visa).length, "of these postings says", "of these postings say")} that ${found.filter(j => j.visa).length === 1 ? "it doesn't" : "they don't"} sponsor a visa. The others don't mention it, so ask before you apply.`));
  drawGo(found);
  fill($("found"), ...(active ? [el("span", { role: "status" }, (pick.area.length && !pick.remote && far < found.length && far ? `${plural(found.length - far, "opening")} and ${far} to do from home` : plural(found.length, "opening")) + (pick.stop.length ? ` in ${words(pick.stop.map(placeName))}` : "") + (pick.q ? ` for “${pick.q}”` : "")), el("button", { type: "button", class: "link", "data-key": "clear", onclick: act.clear }, "Clear all")] : []));
  $("found").hidden = !active;
  // Someone who looks for an employer gets an answer, also when it has nothing here.
  const answers = pick.q ? asked(pick.q, [...found, ...old]) : [], was = pick.q ? renamed(pick.q, [...new Set([...found, ...old].map(j => j.company))]) : [];
  if (was.length) out.unshift(el("p", { class: "hint was" }, was.join(" ")));
  // Postings by others that only mention the name come after the answer.
  const theirs = [...found, ...old].some(j => isName(pick.q, j.company)), cards = answers.length > 0 && el("section", { class: "answers" }, theirs && el("h2", null, "Nothing here right now from"), el("ul", null, answers.map(answer)));
  if (cards) theirs || !found.length ? out.push(cards) : out.unshift(cards);
  const next = theirs && nextRound(pick.q, [...found, ...old]);
  if (next) out.push(next);
  if (!found.length && !old.length && !answers.length) out.push(el("div", { class: "empty" }, el("h2", null, active ? "Nothing matches" : "No open postings right now"), el("p", null, active ? "Try removing a filter or searching for something shorter." : "New ones appear here as employers add them."), active && el("button", { type: "button", class: "button", onclick: act.clear }, "Clear all filters")));
  if (pick.q && !found.length && !old.length && !answers.some(x => x.exact)) out.push(el("p", { class: "hint suggest" }, "Is an employer missing here? ", suggestLink("Suggest it", answers.length ? "" : pick.q), " on GitHub, where anyone can read it."));
  const hidden = hiddenJobs();
  if (hidden.length) out.push(el("details", { class: "hidden-jobs" }, el("summary", null, `${plural(hidden.length, "posting")} you've hidden`), el("ul", null, hidden.map(j => el("li", null, el("span", null, el("b", null, j.title), ", " + j.company), el("button", { type: "button", class: "link", "data-key": "back " + j.id, onclick: () => setMark("hidden", j) }, "Put it back"))))));
  fill($("list"), ...out);
}

// The way through them one by one: all of them at first, later those that you haven't opened yet.
export function drawGo(found = matching()) {
  const at = new Map(order.map((id, i) => [id, i])), jobs = found.filter(j => !isLooked(j)).sort((a, b) => at.get(a.id) - at.get(b.id)), n = found.length > 1 ? jobs.length : 0;
  $("go").hidden = !n;
  fill($("go"), n > 0 && el("button", { type: "button", class: "button", "data-key": "go", onclick: e => { const before = new Set(db.jobs.filter(isLooked).map(j => j.id)); act.open(jobs[0], e, id => !before.has(id)); } }, n === found.length ? "Go through them one by one" : n === 1 ? "Open the one you haven't opened" : `Go through the ${n.toLocaleString("en-US")} you haven't opened`, icon("right")));
}

// ---------- more filters ----------
// While the pay slider moves, only the numbers change: drawing the slider again would end the drag.
let live = [];
const number = (count, owner, on) => {
  const node = el("span", { class: "n" }), set = () => { const n = count(); node.textContent = String(n); owner().classList.toggle("none", !n && !on); };
  live.push(set);
  return node;
};
function check(key, text, count) {
  const input = el("input", { type: "checkbox", checked: Boolean(pick[key]), "data-key": "pick " + key, onchange: e => { pick[key] = e.target.checked; act.draw(); } });
  const row = el("label", { class: "switch" }, input, el("span", { class: "text" }, text), count && number(count, () => row, pick[key]));
  return row;
}
function chip(key, on, text, go, count) {
  const button = el("button", { type: "button", class: "chip", "data-key": key, "aria-pressed": String(on), onclick: go }, text, count && number(count, () => button, on));
  return button;
}
const chips = (name, options, has) => el("div", { class: "chips" }, options.map(([v, text]) =>
  chip(`${name} ${v}`, pick[name].includes(v), text, () => { toggle(name, v); act.draw(); }, () => matching(name).filter(j => has(j, v)).length)));
const amountText = () => pick.pay ? `$${pick.pay} an hour or more` : "Any pay";
export function drawFilters() {
  const box = $("filters-body"), slider = box.querySelector("input[type=range]"), part = (title, ...kids) => el("section", null, el("h3", null, title), kids);
  if (!$("filters").open) return;
  if (slider && slider === document.activeElement && Number(slider.value) === pick.pay) { for (const f of live) f(); return; }
  const amount = el("output", null, amountText()), silent = el("p", { class: "hint" }), early = el("p", { class: "hint" }), town = home() && db.trains, perk = test => j => (j.perks || []).some(x => test.test(x));
  live = [
    () => { $("filters-done").textContent = `Show ${plural(matching().length, "opening")}`; },
    () => {
      const out = matching("start").length - matching().length, open = matching().filter(j => !startsFrom(j, pick.start).some(([first]) => first >= pick.start)).length;
      early.hidden = !pick.start; early.textContent = `Leaves out ${plural(out, "posting")} that ${out === 1 ? "starts" : "start"} earlier.${open ? ` ${plural(open, "other")} may do so too, but ${open === 1 ? "doesn't" : "don't"} say, so ask.` : ""}`;
    },
    () => { const n = matching("pay").filter(j => !j.pay).length; silent.hidden = !pick.pay || !n; silent.textContent = `Leaves out ${plural(n, "posting")} that ${n === 1 ? "doesn't" : "don't"} give the pay.`; },
  ];
  const slide = e => { pick.pay = Number(e.target.value); amount.textContent = amountText(); e.target.setAttribute("aria-valuetext", amountText()); act.soon(); };
  fill(box,
    part("Starts", chips("season", [...seasonsInUse().map(s => [s, /^\d+$/.test(s) ? s + ", season not given" : s]), [NO_SEASON, "Not given"]], (j, v) => v === NO_SEASON ? !j.seasons.length : j.seasons.includes(v)),
      el("label", { class: "field first-day" }, el("span", null, "Not before"), el("input", { type: "date", value: pick.start, min: "2020-01-01", max: "2099-12-31", "data-key": "start", onchange: e => { const v = e.target.value; if (!v || isDay(v)) { pick.start = v; act.draw(); } } })), early),
    part("Employer", chips("kind", Object.entries(KINDS), (j, v) => j.kind === v)),
    part("Pay", el("div", { class: "slider" }, el("input", { type: "range", min: 0, max: 50, step: 1, value: pick.pay, "aria-label": "Lowest pay an hour", "aria-valuetext": amountText(), "data-key": "pay", oninput: slide }), amount), silent),
    part("Getting there", town ? el("div", { class: "chips" }, [[0, "Any distance"], [30, "30 min"], [45, "45 min"], [60, "1 hour"], [90, "1½ hours"]].map(([v, text]) => chip("within " + v, pick.within === v, text, () => { pick.within = v; act.draw(); })))
      : el("p", { class: "hint" }, "Choose your town to filter by train time. ", el("button", { type: "button", class: "link", onclick: act.me }, "Choose it")),
      check("train", "Only towns with a train station"), check("remote", "Only work from home", () => matching("remote").filter(isRemote).length)),
    part("Also", hasDetails() && check("fit", "Hide what doesn't fit my details", () => matching("fit").filter(j => verdict(j).state !== "no").length),
      check("inbox", "Has an email address to write to", () => matching("inbox").filter(act.hasInbox).length),
      check("offer", "Can lead to a full-time offer", () => matching("offer").filter(perk(/^Can lead to a full-time offer$/)).length),
      check("housing", "Helps with housing or moving", () => matching("housing").filter(perk(/Housing|Relocation/)).length)));
  for (const f of live) f();
}
