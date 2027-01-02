// Puts the page together: what is shown, what a click does, and when to look for new postings.
import { $, el, fill, plural, toast, shortId, openDialog, closeDialog, ago, isLink, away, cityOf, isoDay, seen, byKey, onUndo } from "./util.js?v=dev";
import { db, me, marks, keepMarks, moveMarks, look, everything, home, saveMe, reread, load, loadMore, readings, forgetReadings, jobBy, inbox, shownAt, areaOf, trip, copyOf } from "./data.js?v=dev";
import { pick, VIEWS, readAddress, writeAddress, matching, counts, clearFilters, toggle, forgetWords } from "./filters.js?v=dev";
import * as list from "./list.js?v=dev";
import * as detail from "./detail.js?v=dev";
import * as mine from "./mine.js?v=dev";
import * as people from "./people.js?v=dev";
import * as you from "./you.js?v=dev";
import * as ask from "./ask.js?v=dev";
import * as contacts from "./known.js?v=dev";
import * as guide from "./guide.js?v=dev";
import * as applying from "./apply.js?v=dev";
import { onMark, setMark } from "./parts.js?v=dev";
import { onWrote } from "./write.js?v=dev";

const TITLE = "Accounting internships", narrow = matchMedia("(max-width: 60rem)");
let map = null, current = "", area = "boston", timer, drawnOn = "";
const flat = view => view === "mine" || view === "guide";            // the views without the map

// Safari allows only so many address changes in a few seconds; missing one does no harm.
// An entry that we add (a posting, the map on a phone) remembers the address under it, so that Back can tell closing it from going elsewhere.
let shownAddress = location.hash, here = history.state;
function setAddress(address, state, push) {
  const hash = address.startsWith("#") ? address : "";
  if (hash === shownAddress && !push && state === undefined) return;
  if (push) state = { ...state, under: location.hash };
  if (state !== undefined) here = state;
  shownAddress = hash;
  try { history[push ? "pushState" : "replaceState"](state === undefined ? history.state : state, "", address); } catch { /* too many at once */ }
}

// ---------- drawing ----------
// The posting that is open. One that leaves the list while you read it stays, marked as gone.
let reading = null;
const job = () => {
  const j = current ? jobBy(current) : null;
  if (j) reading = j;
  return j || (current && reading && !reading.gone && !reading.own && shortId(reading.id) === current ? { ...reading, gone: true } : null);
};
function drawNav() {
  const n = mine.mineCount();
  for (const nav of document.querySelectorAll("[data-nav]")) for (const b of nav.querySelectorAll("[data-view]")) {
    b.setAttribute("aria-current", b.dataset.view === pick.view ? "page" : "false");
    if (b.dataset.view === "mine") b.querySelector(".n").textContent = n || "";
  }
  document.body.dataset.view = pick.view; document.body.dataset.tab = pick.view === "people" ? people.show.tab : "";
}
// Everything is drawn again on each change. The focus then goes back to the same button, or to what has taken its place.
const ROWS = [".job", ".card", ".todo li", ".hidden-jobs li", ".firm"], heading = () => pick.view === "open" ? $("title") : $(pick.view).querySelector("h1");
function spot() {
  const node = document.activeElement;
  if (!node || node === document.body) return null;
  const row = ROWS.find(s => node.closest(s)), key = node.dataset.key;
  return { node, key, at: node.selectionStart, row, index: row ? [...document.querySelectorAll(row)].filter(seen).indexOf(node.closest(row)) : -1, reading: $("detail").contains(node), listed: $("feed").contains(node) };
}
function settle(was) {
  if (!was || document.activeElement === was.node && seen(was.node)) return;
  const same = byKey(was.key), rows = was.row ? [...document.querySelectorAll(was.row)].filter(seen) : [], next = rows[Math.min(was.index, rows.length - 1)];
  const goal = same || next?.querySelector("a, button") || was.reading && current && $("detail-title") || was.listed && [...document.querySelectorAll(".job h3 a")].find(seen) || heading();
  goal?.focus({ preventScroll: true });
  if (same && was.at != null && same.setSelectionRange && /^(text|search|textarea)$/.test(same.type)) same.setSelectionRange(was.at, was.at);
}
// After Undo, the button that was pressed first; or else whatever is there to read.
onUndo(key => { const mine = current && key && key.endsWith(" " + job()?.id), goal = mine && (byKey("foot " + key.split(" ")[0]) || byKey("d " + key) || $("detail-title")) || byKey(key) || current && $("detail-title") || heading(); goal?.focus({ preventScroll: true }); });
function draw(whole = true) {
  const was = spot();
  if (current && !job()) { hide(); setAddress(writeAddress(), null); }         // it was only on your list, and you took it off
  setAddress(writeAddress(current));
  drawNav();
  if (!db.ready && pick.view !== "mine") { if (pick.view !== "open") fill($(pick.view), el("h1", { tabindex: "-1" }, pick.view === "people" ? "Meet people" : "After you apply"), el("p", { class: "empty" }, "This didn't load. Check your connection.")); return; }
  if (pick.view === "open") { list.drawHero(); mine.drawDay(); list.drawSoon(); list.drawBar(); list.drawList(); keepUp(); }
  else if (pick.view === "mine") mine.drawMine();
  else if (pick.view === "guide") guide.drawGuide();
  else people.drawPeople();
  drawnOn = isoDay(new Date());
  list.drawFilters();
  if (whole) detail.drawDetail(job());
  drawMap(); drawFoot();
  settle(was);
}
const later = () => { clearTimeout(timer); timer = setTimeout(() => draw(), 120); };

// ---------- the map ----------
// It is fetched on its own, so that the list doesn't wait for it. On a phone that happens when someone opens it.
let parts = null, making = null;
/** Safari can get here before the stylesheets have arrived, and the map takes its colors from them. */
const styled = link => link.sheet || new Promise((ok, no) => {
  link.addEventListener("load", ok); link.addEventListener("error", no);
  setTimeout(() => link.sheet ? ok() : no(new Error("A stylesheet did not arrive.")), 20000);
});
const mapParts = () => parts = parts || Promise.all([import("./map.js?v=dev"), fetch("geo.json?v=dev").then(r => r.json()), ...[...document.querySelectorAll("link[rel=stylesheet]")].map(styled)]).catch(e => { parts = null; throw e; });
const startMap = () => making = making || mapParts().then(([{ makeMap }, geo]) => {
  fill($("map"));
  map = makeMap($("map"), { geo, trains: db.rawTrains, towns: db.towns, onPlace: choose, onTown: live,
    noun: () => pick.view === "people" ? ["employer", "employers"] : ["opening", "openings"] });
  showArea(area, false); drawMap(); layoutMap();
  if (current) lookAt(job());
}).catch(e => {                                                   // the list does without it
  console.warn("The map did not start.", e); making = null;
  if (!map) fill($("map"), el("p", { class: "no-map" }, "The map didn't load. The list works without it."));
});
function choose(place) {
  if (flat(pick.view)) return;
  people.show.tab = "firms";                                      // that is what the map counts there
  if (narrow.matches) pick.stop = pick.stop.includes(place) ? [] : [place];      // one at a time, as its openings lie at the foot of the map
  else toggle("stop", place);
  pick.area = pick.area.filter(a => a !== areaOf(place) && !narrow.matches);
  draw();
}
function live(town) {
  const was = me.from, set = t => { me.from = t; saveMe(); actions.home(); draw(); };
  set(town); toast(`Measuring from ${town}.`, "Undo", () => set(was || ""));
}
const mapArea = place => areaOf(place) === "ma" ? "boston" : areaOf(place);
function drawMap() {
  if (!map) return;
  const firms = pick.view === "people", places = firms ? people.firmCounts() : counts().places;
  follow(places);
  map.setMarkers([...places].map(([place, n]) => ({ place, area: areaOf(place) === "ma" ? (isMass(place) ? "mass" : "boston") : areaOf(place), n, on: pick.stop.includes(place) })));
  map.setHome(home() || null);
}
// When nothing that you look for lies in the area on the map, it goes to where most of it is, and comes back when there is something again.
let strayed = "", counted = "";
function follow(places) {
  const n = { boston: 0, nyc: 0, chicago: 0 };
  for (const [place, k] of places) n[mapArea(place)] += k;
  const now = Object.values(n).join(), first = !counted;
  if (current || flat(pick.view) || pick.area.length || pick.stop.length || now === counted) return;
  counted = now;
  const from = strayed || area, goal = n[from] ? from : n[area] ? area : Object.keys(n).reduce((a, b) => n[b] > n[a] ? b : a);
  if (n[goal] && goal !== area) { showArea(goal, !first); strayed = goal === from ? "" : from; }
}
const farTowns = new Set();
const isMass = place => farTowns.has(place);
function showArea(a, animate = true) { area = a; strayed = ""; map?.show(a, { animate }); for (const b of $("map-areas").children) b.setAttribute("aria-pressed", String(b.dataset.area === a)); }
function showRoute(place) {
  const t = place && trip(place);
  if (!map) return;
  map.setRoute(t && t.legs.length ? t.legs : null, db.trains);
  if (place) { const a = mapArea(place); if (a !== area) showArea(a); map.focus([place]); }
  else { map.focus(null); }
}
function layoutMap() {
  if (!map) return;
  const small = narrow.matches, covered = small ? (mapping() ? $("map-foot").offsetHeight : 0) : current && !flat(pick.view) ? $("side").clientHeight - 232 : 0;
  map.setPadding({ top: small ? 56 : current ? 0 : 68, right: 0, left: 0, bottom: covered });      // the buttons for the three areas lie over the top
}

// On a phone the map is a view of its own, with what you chose on it at its foot. The phone's Back button leaves it.
const mapping = () => document.body.classList.contains("mapping");
function showMap(on) {
  if (on === mapping()) return;
  document.body.classList.toggle("mapping", on); guard();
  if (on) { drawFoot(); startMap().then(layoutMap); layoutMap(); $("map-done").focus({ preventScroll: true }); }
  else $("map-open").focus({ preventScroll: true });
}
function drawFoot() {
  if (!narrow.matches) return;
  const firms = pick.view === "people", n = firms ? people.firmsFound() : matching().length;
  list.drawCards(!firms && pick.stop.length > 0);
  $("map-done").textContent = `Show ${plural(n, firms ? "employer" : "opening")}`;
  if (mapping()) layoutMap();
}
// What lies under something else can't be reached with the keyboard or a screen reader.
function guard() {
  const reading = narrow.matches && Boolean(current), covered = reading || narrow.matches && mapping();
  for (const n of [document.querySelector(".top-bar"), document.querySelector(".tab-bar"), $("map"), $("map-areas"), $("map-foot"), $("map-open")]) n.inert = reading;
  for (const n of [$("hero"), $("feed"), $("mine"), $("people"), $("guide")]) n.inert = covered;
}

// ---------- from one posting to the next ----------
// The ids that "next" and "previous" lead through. They follow the list, also when you filter or sort it while you read: all of it,
// or those that "which" takes. Where you started from a list of its own (a column of My list, what closes next), they stay what they were.
let trail = [], which = null;
function setTrail(j, e, from) {
  const inside = e && $("detail").contains(e.currentTarget), listed = pick.view === "open" && !inside && list.among(j.id);
  if (typeof from === "function") { which = from; trail = list.inOrder().filter(from); }
  else if (from) { which = null; trail = from.map(x => x.id); }
  else if (listed) { which = () => true; trail = listed; }
  else if (!current) { which = null; trail = [j.id]; }
  else if (!trail.includes(j.id)) { which = null; trail = [...trail]; trail.splice(trail.indexOf(job()?.id) + 1, 0, j.id); }      // another one of the same employer comes right after this one
}
// The list was drawn again. What you read may have left it, by a filter or because you hid it: then it stays in front of the one that came after it.
function keepUp() {
  const id = current && job()?.id;
  if (!id || !which) return;
  const now = (list.among(id) || list.inOrder()).filter(x => x === id || which(x));
  if (!now.includes(id)) { const after = trail.slice(trail.indexOf(id) + 1).find(x => now.includes(x)); now.splice(after ? now.indexOf(after) : now.length, 0, id); }
  trail = now;
}
function way() {
  const here = job();
  if (!here) return null;
  const all = new Map(everything().map(j => [j.id, j])), ids = trail.filter(id => id === here.id || all.has(id) && !(pick.view === "open" && marks.hidden[id])), at = ids.indexOf(here.id);
  return ids.length > 1 && at >= 0 ? { at, of: ids.length, back: all.get(ids[at - 1]), next: all.get(ids[at + 1]) } : null;
}
function step(by, stay) {
  const w = way(), j = w && (by > 0 ? w.next : w.back);
  if (j) go(j, stay && document.activeElement?.dataset.key);
  else if (w) toast(by > 0 ? "That was the last one." : "That's the first one.");
}
// stay: the button that keeps the focus, so that it can be pressed again. What has opened is then said instead.
function go(j, stay) {
  current = shortId(j.id);
  setAddress(writeAddress(current), history.state);
  if (pick.view === "open") list.unfold(j);
  reveal(j, stay);
  const row = rowOf(j), w = way();
  row?.scrollIntoView({ block: "nearest" });
  backTo = [`${(backTo || "").split(" ")[0]} ${j.id}`, "job " + j.id].find(k => document.querySelector(`[data-key="${CSS.escape(k)}"]`)) || backTo;
  if (w) $("said").textContent = stay ? `${w.at + 1} of ${w.of}: ${j.title}, ${j.company}` : "";
}
const rowOf = j => document.querySelector(`${pick.view === "mine" ? ".card" : ".job"}[data-id="${CSS.escape(j.id)}"]`);
// Hiding the one you read goes on to the next. Undo leads back to it.
let passed = "";
function marked(name, j, on) {
  if (name === "hidden" && current && pick.view === "open") {
    const id = shortId(j.id);
    if (on && id === current) { const next = way()?.next; passed = id; if (next) go(next); else close(); }
    else if (!on && id === passed) { passed = ""; go(j); }
  }
  draw();
}

// ---------- opening and closing a posting ----------
let backTo = null;
function open(j, e, from) {
  if (e && (e.metaKey || e.ctrlKey || e.shiftKey)) return;                     // a new tab, as asked
  e?.preventDefault();
  const id = shortId(j.id), was = current;
  if (was === id) return close();
  setTrail(j, e, from);
  const pressed = e?.currentTarget?.dataset || {};
  if (!was) {
    backTo = pressed.key === "go" ? "job " + j.id : pressed.key || pressed.id && "job " + pressed.id || document.activeElement?.dataset?.key || null;
    history.scrollRestoration = "manual";                                       // closing it leads back in the history, and the list should stay where you are by then
  }
  current = id;
  setAddress(writeAddress(id), was ? history.state : { job: true, map: mapping() }, !was);
  reveal(j);
}
function reveal(j, stay) {
  document.body.classList.add("reading");
  for (const n of document.querySelectorAll(".job.on")) n.classList.remove("on");
  look(j); rowOf(j)?.classList.add("on", "opened");
  if (pick.view === "open") list.drawGo();
  $("detail").hidden = false;
  detail.drawDetail(j, true);
  guard();
  document.title = `${j.title}, ${j.company}`;
  layoutMap(); lookAt(j);
  const button = stay && byKey(stay);
  (button && !button.disabled ? button : $("detail-title"))?.focus({ preventScroll: true });
}
function lookAt(j) {
  if (!map || narrow.matches) return;
  const near = detail.routeOf(j), place = near || j.places.find(x => /, (NY|IL)$/.test(x));
  if (home() && near && trip(near)) return showRoute(near);
  map.setRoute(null);
  if (!place) return;
  if (mapArea(place) !== area) showArea(mapArea(place));
  map.focus([place]);
}
function hide() {
  if (!current) return;
  current = "";
  document.body.classList.remove("reading");
  $("detail").hidden = true; detail.drawDetail(null);
  guard();
  for (const n of document.querySelectorAll(".job.on")) n.classList.remove("on");
  document.title = TITLE;
  layoutMap(); if (!narrow.matches) showRoute(null);
  (byKey(backTo) || heading())?.focus({ preventScroll: true });
  setTimeout(() => { if (!current) history.scrollRestoration = "auto"; }, 500);      // for reloading the page
}
function close() {
  if (!current) return;
  if (history.state && history.state.job) history.back();                      // the address goes back too, and popstate hides it
  else { hide(); setAddress(writeAddress(), null); }
}

// ---------- what a click does ----------
const actions = {
  draw: () => draw(), beside: () => draw(false), soon: later, open, close, way, step, current: () => job()?.id, hasInbox: j => inbox(j).length > 0 || shownAt(j.company).length > 0,
  me: () => you.openMe(), kit: goal => applying.openKit(goal), firstDay: day => { pick.start = day; draw(); }, home: () => { people.forget(); map?.setHome(home() || null); if (current) showRoute(detail.routeOf(job())); },
  hover: j => { if (!current && !narrow.matches) map?.point?.(j ? Object.values(j.near).flat() : null); },
  route: place => showRoute(place),
  clear: () => { clearFilters(); $("q").value = ""; draw(); },
  area: a => {
    const had = pick.area.includes(a) || pick.stop.some(s => areaOf(s) === a);
    pick.stop = pick.stop.filter(s => areaOf(s) !== a); pick.area = pick.area.filter(x => x !== a);
    if (!had) { pick.area.push(a); showArea(a === "ma" ? "boston" : a); }
    draw();
  },
  view: v => { if (current) hide(); if (mapping() && flat(v)) { showMap(false); setAddress(writeAddress(), null); } pick.view = v; if (v !== "open") clearTimeout(timer); draw(); scrollTo(0, 0); layoutMap(); (v === "open" ? $("title") : $(v).querySelector("h1"))?.focus({ preventScroll: true }); },
  top: () => { scrollTo(0, 0); $("firm-card-title")?.focus({ preventScroll: true }); },
  // To the guide, for an employer or at one of its parts. Back leads to where you were, also to an open posting.
  guide: (firm, part) => {
    if (current) hide();
    if (mapping()) showMap(false);
    pick.view = "guide"; pick.part = part || ""; if (firm) pick.about = firm;
    clearTimeout(timer); history.scrollRestoration = "auto"; setAddress(writeAddress(), {}, true); draw();
    if (!part) { scrollTo(0, 0); ($("firm-card-title") || heading())?.focus({ preventScroll: true }); }
  },
  people: (tab, more) => { people.show.tab = tab; Object.assign(people.show, more); actions.view("people"); },
  search: text => { pick.view = "open"; clearFilters(); pick.q = text; draw(); scrollTo(0, 0); layoutMap(); heading().focus({ preventScroll: true }); },
};
for (const part of [list, detail, mine, people, you, ask, contacts, guide, applying]) part.wire(actions);
onMark(marked); onWrote(() => draw());

for (const b of document.querySelectorAll("[data-nav] [data-view]")) b.addEventListener("click", () => actions.view(b.dataset.view));
$("me-open").addEventListener("click", actions.me);
$("invite-open").addEventListener("click", actions.me);
$("me-forget").addEventListener("click", you.forget);
$("kit-forget").addEventListener("click", applying.forgetAnswers);
$("updates-open").addEventListener("click", you.openUpdates);
$("more").addEventListener("click", () => { openDialog($("filters")); list.drawFilters(); });
$("filters-clear").addEventListener("click", () => { const { q, area, stop } = pick; clearFilters(); Object.assign(pick, { q, area, stop }); draw(); });
$("q").addEventListener("input", e => { pick.q = e.target.value.trim(); later(); });
$("sort").addEventListener("change", e => { pick.sort = e.target.value; draw(); });
$("map-open").addEventListener("click", () => { setAddress(writeAddress(), { map: true }, true); showMap(true); });
$("map-done").addEventListener("click", () => { if (history.state?.map) history.back(); else showMap(false); });
$("skip").addEventListener("click", () => { (pick.view === "open" && [...document.querySelectorAll(".job h3 a")].find(seen) || heading())?.focus(); });
$("sources").addEventListener("toggle", drawSources);
addEventListener("keydown", e => {
  const typing = /^(INPUT|SELECT|TEXTAREA)$/.test(document.activeElement.tagName);
  if (e.key === "Escape" && !document.querySelector("dialog[open]")) { if (current) { e.preventDefault(); close(); } else if (narrow.matches && mapping()) $("map-done").click(); }
  if (e.key === "/" && !typing && !e.metaKey && !e.ctrlKey) { e.preventDefault(); if (pick.view !== "open") actions.view("open"); $("q").focus(); }
  const plain = !typing && !e.metaKey && !e.ctrlKey && !e.altKey && !e.shiftKey && !document.querySelector("dialog[open]");
  // While you read a posting: to the next one, back, and what to do with this one.
  if (plain && current && (document.activeElement === document.body || $("detail").contains(document.activeElement))) {
    const pressed = e.key.length === 1 ? e.key.toLowerCase() : e.key, by = { j: 1, ArrowRight: 1, k: -1, ArrowLeft: -1 }[pressed], name = { s: "saved", a: "applied", h: "hidden" }[pressed], j = job();
    if (by) { e.preventDefault(); step(by); }
    else if (name && !j.own) setMark(name, j);
    else if (pressed === "o") $("detail").querySelector(".actions .main")?.click();
  } else if ((e.key === "j" || e.key === "k") && plain && pick.view === "open") {      // in the list: to the next or previous row
    const rows = [...document.querySelectorAll(".job h3 a")].filter(seen), at = rows.indexOf(document.activeElement.closest?.(".job")?.querySelector("h3 a")), next = rows[at + (e.key === "j" ? 1 : -1)];
    if (next) { next.focus(); next.scrollIntoView({ block: "nearest" }); }
  }
});
// The address changed: by Back or Forward, or because someone typed or pasted one here.
function arrived() {
  // With a window open, Back closes only that, and the address stays what it was.
  const over = document.querySelector("dialog[open]"), wasMapping = mapping();
  if (over) { closeDialog(over); setAddress(writeAddress(current), current ? { job: true, map: wasMapping } : wasMapping ? { map: true } : null, true); return; }
  // Leaving a posting or the map keeps what you chose while it was open. Only a real change of address brings its own filters.
  const inside = Boolean(here && (here.job || here.map)) && location.hash === here.under, id = new URLSearchParams(location.hash.slice(1)).get("job");
  shownAddress = location.hash; here = history.state;
  if (!inside && !id) { const { keep } = readAddress(); if (keep) { mine.carry(keep); pick.view = "mine"; } }
  else if (id && pick.view === "guide") { const under = new URLSearchParams((history.state?.under || "").slice(1)).get("view"); pick.view = VIEWS.includes(under) && under !== "guide" ? under : "open"; }      // back from the guide to the posting that led there
  $("q").value = pick.q;
  showMap(Boolean(history.state?.map) && !flat(pick.view));
  if (id && jobBy(id)) { const j = jobBy(id); if (!trail.includes(j.id)) setTrail(j); current = id; reveal(j); } else hide();
  draw();
}
// Browsers tell of one change twice. Safari can be late with the second, and that must not undo what you clicked in between.
let told = "";
addEventListener("popstate", () => { told = location.href; arrived(); });
addEventListener("hashchange", e => { if (e.newURL !== told && location.hash !== shownAddress) arrived(); });
// Another tab saved, applied or changed your details.
addEventListener("storage", e => { if (/^ai:(my\.(saved|applied|hidden)|written|people|me|kit|letters)$/.test(e.key || "")) { reread(); people.forget(); if (db.ready) draw(document.activeElement?.tagName !== "TEXTAREA"); } });

const resized = () => { guard(); if (!narrow.matches && db.ready) startMap(); layoutMap(); };
narrow.addEventListener ? narrow.addEventListener("change", resized) : narrow.addListener(resized);
addEventListener("resize", layoutMap);

// The bar over the list shows the area as a small bullet once the big buttons have scrolled away.
if ("IntersectionObserver" in window) new IntersectionObserver(([x]) => { $("bar").classList.toggle("stuck", !x.isIntersecting && x.boundingClientRect.top < 0); }, { rootMargin: "-64px 0px 0px" }).observe($("bar-top"));

// ---------- where postings come from ----------
async function drawSources() {
  const box = $("sources");
  if (!box.open || box.dataset.done) return;
  box.dataset.done = "1";
  const rows = await readings();
  fill(box.querySelector("ul"), ...[...rows.values()].sort((a, b) => b.open - a.open || a.name.localeCompare(b.name)).map(b => el("li", null, el("span", null, b.name), el("span", null, b.error ? (b.ok ? `Couldn't read it. Last read ${ago(b.ok)}` : "Couldn't read it yet") : b.ok ? `${b.open} open, ${ago(b.ok)}` : "Waiting for its first check"))));
}
function drawMaybe() {
  const maybe = (db.status.maybe || []).filter(m => isLink(m.url));
  $("maybe").hidden = !maybe.length;
  fill($("maybe").querySelector("ul"), ...maybe.map(m => el("li", null, el("span", null, el("a", away(m.url), m.title), ", " + m.company), el("span", null, m.places.map(cityOf).join(", ")))));
}

// ---------- your place on the page ----------
// After a reload the browser goes back to where you were before the list has come, so the page does it once the list is there.
const notePlace = () => { try { sessionStorage.setItem("ai:at", String(Math.round(scrollY))); } catch { /* some browsers let it remember nothing */ } };
addEventListener("pagehide", notePlace);
document.addEventListener("visibilitychange", () => { if (document.hidden) notePlace(); });
function findPlace() {
  let at = 0;
  try { at = Number(sessionStorage.getItem("ai:at")) || 0; } catch { /* the same */ }
  if (at > 0 && /^(reload|back_forward)$/.test(performance.getEntriesByType("navigation")[0]?.type)) scrollTo(0, at);
}

// ---------- data ----------
let lastLoad = 0, known = new Set(), unseen = 0, again;
async function refresh() {
  lastLoad = Date.now();
  const kept = db.from === "kept";
  let changed;
  try { changed = await load(); }
  catch {
    if (!db.ready) { $("count").textContent = "The postings didn't load"; fill($("list"), el("div", { class: "empty" }, el("p", null, "Check your connection. This page keeps trying."), el("button", { type: "button", class: "button", onclick: refresh }, "Try again now"))); clearTimeout(again); again = setTimeout(refresh, 15e3); }
    return;
  }
  if (begun && !Object.keys(db.employers).length) { await loadMore(); forgetWords(); changed = true; }      // these didn't come the first time
  forgetReadings();
  if (begun && !map && !narrow.matches) startMap();
  applying.share();
  if (!changed) { if (drawnOn !== isoDay(new Date())) draw(); else list.drawChecked(); return; }
  reread(); moveMarks();
  for (const j of db.jobs) for (const p of j.spots.mass || []) farTowns.add(p);
  for (const f of db.status.ask || []) for (const p of (f.spots || {}).mass || []) farTowns.add(p);
  // Keep the copies of saved and applied postings up to date while the postings are still listed.
  for (const name of ["saved", "applied"]) { for (const j of db.jobs) if (marks[name][j.id]) marks[name][j.id].job = copyOf(j); keepMarks(name); }
  const fresh = known.size ? db.jobs.filter(j => !known.has(j.id) && !marks.hidden[j.id]).length : 0;
  known = new Set(db.jobs.map(j => j.id));
  people.forget(); draw(); drawMaybe();
  if (fresh) { toast(`${plural(fresh, "new posting")} ${kept ? "since your last visit" : "just came in"}.`); if (document.hidden) countNew(unseen + fresh); }
  if (!begun) await begin();
}
// How many came in while you were away: in the tab's title, and on the icon if you have this as an app.
function countNew(n) {
  unseen = n;
  if (n || !current) document.title = n ? `(${n}) ${TITLE}` : TITLE;
  const told = n ? navigator.setAppBadge?.(n) : navigator.clearAppBadge?.();
  if (told) told.catch(() => {});
}
let begun = false, asked = {};
async function start() {
  const goal = (/^#(answers|mine)$/.exec(location.hash) || [])[1];      // where the form filler sends you. It leaves your filters as they are.
  if (goal) history.replaceState(history.state, "", location.pathname + location.search);
  asked = readAddress();
  const { keep } = asked;
  if (goal === "mine") pick.view = "mine";
  saveMe();                                                      // what the older page knew about you is kept from now on
  if (keep) { mine.carry(keep); pick.view = "mine"; }
  $("q").value = pick.q;
  fill($("map-areas"), ...[["boston", "Boston"], ["nyc", "New York"], ["chicago", "Chicago"]].map(([a, name]) => el("button", { type: "button", "data-area": a, "aria-pressed": String(a === area), onclick: () => showArea(a) }, name)));
  if (!narrow.matches) mapParts().catch(() => {});
  await refresh();
  if (goal === "answers") applying.openKit();
}
// What needs the postings, once they are here. After a failed start that can be a minute later.
async function begin() {
  begun = true;
  const id = asked.job;
  document.body.classList.add("ready");
  const only = pick.area.length === 1 && !pick.stop.length ? pick.area[0] : pick.stop.length ? areaOf(pick.stop[0]) : "ma";
  area = only === "ma" ? "boston" : only;
  if (history.state?.map && !narrow.matches) setAddress(writeAddress(id), null);
  if (!narrow.matches) startMap(); else if (history.state?.map && !flat(pick.view)) showMap(true);
  if (id && jobBy(id)) { if (pick.view === "guide") pick.view = "open"; setTrail(jobBy(id)); current = id; reveal(jobBy(id)); draw(); }
  const late = pick.view !== "open";                             // the other views need what comes next
  if (!late) findPlace();
  await loadMore();
  people.forget(); forgetWords(); draw();
  if (late) findPlace();
}
start();
// sw.js keeps the page and the lists, so that both are there at once and without a connection. It stays off while someone works on the page.
if ("serviceWorker" in navigator && !/=dev$/.test(import.meta.url)) {
  const own = navigator.serviceWorker, had = own.controller;
  let soon, looked = Date.now();
  const keep = () => { looked = Date.now(); own.register("sw.js").then(r => r.active && r.update()).catch(() => {}); };
  setTimeout(keep, 4000);                                        // the page itself comes first
  const newer = () => { if (begun) refresh(); else soon = setTimeout(newer, 300); };
  own.addEventListener("message", e => {
    const { path, news } = e.data || {};
    if (news === "new" && /^data\/(jobs|status)\.json$/.test(path)) { clearTimeout(soon); soon = setTimeout(newer, 150); }
    else if (path === "data/jobs.json") { db.from = news === "offline" ? news : ""; if (begun) list.drawChecked(); }
  });
  own.addEventListener("controllerchange", () => { if (had) toast("There is a newer version of this page.", "Load it", () => location.reload()); });
  addEventListener("online", newer);
  setInterval(() => { if (Date.now() - looked > 36e5) keep(); }, 6e4);
}
// A page that comes back from the browser's memory missed what other tabs did.
addEventListener("pageshow", e => { if (e.persisted && db.ready) { reread(); draw(); refresh(); } });
// Pick up new postings while the page is open, and count them in the tab's title while you're away.
document.addEventListener("visibilitychange", () => {
  if (document.hidden) return;
  if (unseen) countNew(0);
  if (db.ready && drawnOn !== isoDay(new Date())) draw();
  if (Date.now() - lastLoad > 5 * 6e4) refresh();
});
setInterval(() => {
  if (db.ready) { if (drawnOn !== isoDay(new Date())) draw(); else list.drawChecked(); }
  if (!db.ready || Date.now() - lastLoad > 10 * 6e4) refresh();
}, 6e4);
