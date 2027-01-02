// The small window on an application page. It starts the filling, shows what went in and what is left for you, and notes that you applied.
(() => {
  if (globalThis.aiForm) return;                            // it is here already, and hears about a click on the toolbar button by itself
  globalThis.aiForm = true;
  const F = globalThis.aiFields, K = globalThis.aiKnow, { plain, squeeze } = K, inner = window !== top;
  const ask = async (what, more) => { try { return await chrome.runtime.sendMessage({ what, ...more }); } catch { return null; } };
  const h = (tag, more, ...kids) => { const n = document.createElement(tag); for (const [k, v] of Object.entries(more || {})) if (k === "onclick") n.addEventListener("click", e => { if (e.isTrusted) v(e); }); else if (v != null && v !== false) n.setAttribute(k, v === true ? "" : v); n.append(...kids.flat().filter(x => x != null && x !== false)); return n; };      // only a real click counts, not one that the page makes up
  const many = (n, one, more) => `${n} ${n === 1 ? one : more || one + "s"}`, short = (s, n = 90) => s.length > n ? s.slice(0, n - 1).trimEnd() + "…" : s;

  let who = null, where = "", job = null;                   // what is known about this address, and the posting that the page is about
  let all = new Map(), on = false, view = "", small = false, next = null, more = 0, filled = 0, reading = false, hint = "";      // view: what the window shows. all: each field with what became of it
  let closed = "";                                          // the address where you closed the window. There it comes back only with the button in the toolbar
  const answers = new Map(), wide = new Set();              // what you answered yourself, for the next form, and the lists that you opened

  // ---------- the window ----------
  const LOOK = `:host { all: initial !important; display: block !important; } * { box-sizing: border-box; margin: 0; } .box { position: fixed; right: 16px; bottom: 16px; z-index: 2147483647; width: 340px; max-width: calc(100vw - 32px); max-height: min(72vh, 600px); display: flex; flex-direction: column; background: var(--paper); color: var(--ink); border: 1px solid var(--line); border-radius: 16px; box-shadow: 0 12px 40px rgb(0 0 0 / .22); font: 15px/1.45 system-ui, -apple-system, "Segoe UI", sans-serif; text-align: left; letter-spacing: 0; --paper: #fff; --ink: #12161a; --soft: #56616b; --line: #d9dee2; --deep: #f1f3f4; --good: #0a6b3d; --warn: #8a5300; --go: #12161a; --on: #fff; }
.box.flow { position: relative; right: auto; bottom: auto; margin: 12px; max-height: none; width: auto; max-width: 560px; }
header { display: flex; align-items: center; gap: 10px; padding: 12px 8px 12px 16px; border-bottom: 1px solid var(--line); } header div { flex: 1; min-width: 0; } header b { display: block; font-size: 15px; font-weight: 650; } header span { display: block; color: var(--soft); font-size: 13px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.body { padding: 14px 16px 16px; overflow: auto; display: grid; gap: 12px; } .big { font-size: 17px; font-weight: 650; } .soft { color: var(--soft); font-size: 14px; } h3 { font-size: 14px; font-weight: 650; margin-bottom: 4px; } ul { list-style: none; padding: 0; } p, li { overflow-wrap: anywhere; }
button { font: inherit; color: inherit; cursor: pointer; } button:focus-visible { outline: 2px solid var(--ink); outline-offset: 2px; } .row { display: flex; flex-wrap: wrap; gap: 8px; } .main, .plain { min-height: 40px; padding: 0 16px; border-radius: 20px; border: 1px solid var(--line); background: var(--paper); font-weight: 600; } .main { background: var(--go); border-color: var(--go); color: var(--on); } .link { padding: 4px 0; border: 0; background: none; text-align: left; text-decoration: underline; text-underline-offset: 3px; font-size: 14px; color: var(--soft); }
.icon { flex: none; width: 36px; height: 36px; display: grid; place-items: center; border: 0; border-radius: 50%; background: none; color: var(--soft); } .icon:hover, .todo:hover { background: var(--deep); } svg { flex: none; width: 18px; height: 18px; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
.todo { display: flex; gap: 8px; align-items: baseline; padding: 7px 8px; margin: 0 -8px; width: calc(100% + 16px); border: 0; border-radius: 8px; background: none; text-align: left; overflow-wrap: anywhere; } .todo span { min-width: 0; } .todo b { display: block; font-weight: 600; } .todo::before { content: ""; flex: none; width: 8px; height: 8px; border-radius: 50%; background: var(--warn); transform: translateY(-1px); } .todo.maybe::before { background: none; box-shadow: inset 0 0 0 1.5px var(--soft); } .todo.in::before { background: var(--good); } .good { color: var(--good); } .note { padding: 8px 12px; border-radius: 8px; background: var(--deep); font-size: 14px; }
.pill { position: fixed; right: 16px; bottom: 16px; z-index: 2147483647; display: flex; align-items: center; max-width: min(360px, calc(100vw - 32px)); border-radius: 24px; background: var(--go); color: var(--on); font: 600 15px/1.25 system-ui, -apple-system, "Segoe UI", sans-serif; box-shadow: 0 6px 24px rgb(0 0 0 / .28); --go: #12161a; --on: #fff; --ink: #8ab4f8; } .pill.flow { position: relative; right: auto; bottom: auto; margin: 12px; width: fit-content; } .pill button { border: 0; background: none; border-radius: 24px; } .pill button:first-child { display: flex; align-items: center; gap: 10px; min-width: 0; min-height: 48px; padding: 8px 4px 8px 16px; text-align: left; } .pill .icon { margin-right: 6px; color: inherit; opacity: 1; } .pill .icon:hover { background: rgb(128 128 128 / .3); } .pill span { min-width: 0; } .pill small { display: block; font-weight: 400; font-size: 13px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
@media (prefers-color-scheme: dark) { .box { --paper: #14181c; --ink: #edf0f2; --soft: #a3adb5; --line: #2d343a; --deep: #20262b; --good: #6fd6a0; --warn: #f0b35a; --go: #edf0f2; --on: #12161a; } .pill { --go: #edf0f2; --on: #12161a; } }`;
  const ICONS = { close: "M6 6l12 12M18 6L6 18", less: "M6 12h12", form: "M7 3h10a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2zM9 8h6M9 12h6M9 16h3" };
  const icon = name => { const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"), p = document.createElementNS("http://www.w3.org/2000/svg", "path"); s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("aria-hidden", "true"); p.setAttribute("d", ICONS[name]); s.append(p); return s; };
  let host, shade, said, shown = "";
  function place() {
    if (host?.isConnected) return;
    if (!host) {
      host = document.createElement(F.MINE); shade = host.attachShadow({ mode: "closed" });
      const sheet = new CSSStyleSheet(); sheet.replaceSync(LOOK); shade.adoptedStyleSheets = [sheet];
      said = h("p", { role: "status", style: "position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)" });
      shade.addEventListener("pointerover", e => { const key = e.target.closest?.("[data-key]")?.dataset.key || ""; if (key !== over.key) over = { key, since: performance.now() }; });
      host.addEventListener("pointerleave", () => { over = { key: "", since: 0 }; });
    }
    // Inside of a tall frame there is no lower right corner to be in. There it stands above the form.
    if (inner) document.body.prepend(host); else document.documentElement.append(host);
  }
  const flow = () => inner && innerHeight > screen.height * .9 ? " flow" : "";
  const gone = () => { view = shown = hint = ""; eye.disconnect(); sight.clear(); host?.remove(); };
  function draw() {
    if (!view) { gone(); return; }
    place();
    const left = todo(), held = shade.activeElement?.dataset.key, at = shade.querySelector(".body")?.scrollTop || 0, offer = view === "offer";
    const tree = small || offer ? h("div", { class: "pill" + flow(), role: "region", "aria-label": "Form filler" }, h("button", { "data-key": offer ? "open" : "more", onclick: offer ? meant("open", start) : () => { small = false; draw(); } }, icon("form"), h("span", null, hint || (offer ? "Fill in this form" : left.length ? `${left.length} left for you` : "Form filler"), offer && job && h("small", null, `${job.company}: ${job.title}`))), close())
      : h("section", { class: "box" + flow(), "aria-label": "Form filler" }, h("header", null, icon("form"), h("div", null, h("b", null, "Form filler"), job && h("span", null, `${job.company}: ${job.title}`)), h("button", { class: "icon", "aria-label": "Make small", title: "Make small", "data-key": "less", onclick: () => { small = true; draw(); } }, icon("less")), close()), h("div", { class: "body" }, VIEWS[view](left)));
    if (tree.outerHTML === shown) return;                   // nothing is new, so the button under the pointer stays the one it is
    shown = tree.outerHTML; eye.disconnect(); shade.replaceChildren(said, tree);
    const now = [...shade.querySelectorAll("[data-key]")];
    for (const key of sight.keys()) if (!now.some(b => b.dataset.key === key)) sight.delete(key);
    for (const b of now) if (GUARDED.has(b.dataset.key)) eye.observe(b);
    if (!small && !offer) shade.querySelector(".body").scrollTop = at;
    if (held) shade.querySelector(`[data-key="${CSS.escape(held)}"]`)?.focus();
  }
  const tell = t => { if (said) said.textContent = t; }, close = () => h("button", { class: "icon", "aria-label": "Close", title: "Close", "data-key": "close", onclick: () => { on = false; closed = location.href; gone(); } }, icon("close"));

  // ---------- only a click that is meant ----------
  // A page can lay this window under something else or make it see-through, so that a click meant for the page lands here. Chrome itself knows what is in plain sight, also through the frames around. What fills in or keeps something counts only after its button has been that for a moment, with the pointer on it.
  const GUARDED = new Set(["open", "again", "keep"]), sight = new Map(); let over = { key: "", since: 0 };
  const eye = new IntersectionObserver(list => { for (const e of list) { const key = e.target.dataset.key; if (!e.isVisible || e.intersectionRatio < .9) sight.delete(key); else if (!sight.has(key)) sight.set(key, performance.now()); } }, { trackVisibility: true, delay: 100, threshold: [0, .5, .91, 1] });
  const meant = (key, then) => e => {
    const now = performance.now(), since = sight.get(key);
    if (since && now - since > 400 && (e.pointerType !== "mouse" || over.key === key && now - over.since > 200)) { hint = ""; then(); return; }
    if (since || key !== "open") hint = since ? "Click once more" : "Something on this page lies over this window, so that click didn't count."; else { view = "covered"; small = false; }
    draw(); tell(hint || "That click didn't count.");
  };
  // Is this frame in plain sight? A click in the toolbar means the page that you look at, and a page can hold frames that nobody sees.
  const plainly = fields => new Promise(done => {
    const some = fields.map(f => F.seen(f.node) ? f.node : f.box).slice(0, 60), good = new Set();
    const look = new IntersectionObserver(list => { for (const e of list) if (e.isVisible && e.intersectionRatio > .9) good.add(e.target); else good.delete(e.target); if (good.size >= Math.min(2, some.length)) end(true); }, { trackVisibility: true, delay: 100, threshold: [0, .91, 1] });
    const end = x => { look.disconnect(); clearTimeout(late); done(x); }, late = setTimeout(() => end(false), 900);
    some.forEach(n => look.observe(n));
  });

  // ---------- what it shows ----------
  const here = f => f.node.isConnected && !f.node.disabled && (F.seen(f.node) || f.box.isConnected && F.seen(f.box));
  const named = f => squeeze(f.label || f.placeholder || f.title).replace(/[\s*✱:]+$/, "") || { file: "A file", tick: "A box to tick" }[f.kind] || "A field without a name";
  const ticked = f => f.own.filter(n => n.checked).map(F.choiceName).join(", ");
  const has = f => /done|check/.test(f.state) && Boolean(f.value), inOf = f => squeeze(f.value || (f.kind === "choice" ? ticked(f) : ""));
  const todo = () => [...all.values()].filter(f => f.state === "left" && f.need && here(f) && !f.filled()), check = () => [...all.values()].filter(f => f.state === "check" && here(f)), open = () => [...all.values()].filter(f => f.state === "left" && !f.need && here(f) && !f.filled() && f.kind !== "tick" && named(f) !== "A field without a name");
  const lists = {};                                         // what each list shows at the moment
  const rows = (title, key, list, look = "", most = 12) => { lists[key] = list; return list.length > 0 && h("section", null, h("h3", null, title), h("ul", null, list.slice(0, most).map((f, i) => h("li", null, h("button", { class: `todo ${look}`, "data-key": key + i, onclick: () => lists[key][i] && go(lists[key][i]) }, h("span", null, short(named(f)), /left|rest/.test(key) ? null : h("b", null, short(inOf(f), 120))))))), list.length > most && h("p", { class: "soft" }, `And ${list.length - most} more.`)); };
  const fold = (key, text, inside) => wide.has(key) ? inside() : h("div", null, h("button", { class: "link", "data-key": key, onclick: () => { wide.add(key); draw(); } }, text));
  function go(f) {
    const n = f.node, at = F.seen(n) ? n : f.box;
    at.scrollIntoView({ block: "center", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
    n.focus({ preventScroll: true });
    at.animate([{ boxShadow: "0 0 0 4px rgb(240 179 90 / .9)" }, { boxShadow: "0 0 0 4px rgb(240 179 90 / 0)" }], 1600);
  }
  const main = (key, text, onclick) => h("button", { class: "main", "data-key": key, onclick }, text), side = (key, text, onclick) => h("button", { class: "plain", "data-key": key, onclick }, text);
  const VIEWS = {
    busy: () => h("p", { class: "big" }, reading ? "The page is reading your resume…" : `Filling in… ${filled || ""}`),
    empty: () => [h("p", { class: "big" }, "It has nothing to fill in yet"), h("p", { class: "soft" }, "Enter at least your name and email on the page of openings. Then come back and click again."), h("div", { class: "row" }, main("answers", "Enter my answers", () => ask("home", { goal: "answers" })))],
    stale: () => [h("p", { class: "big" }, "The form filler was updated"), h("p", { class: "soft" }, "Load this page again, and then click again.")],
    none: () => { const n = part(); return [h("p", { class: "big" }, "No form here yet"), h("p", { class: "soft" }, n ? `A part of this page comes from ${new URL(n.src).hostname}. If that is the form, open it in a tab of its own and click the button in the toolbar there.` : "Go on to the application form of this page. Then click the button in the toolbar again if nothing happens by itself."), n && h("div", { class: "row" }, main("alone", "Open that part in its own tab", () => ask("alone", { url: n.src })))]; },
    below: () => [h("p", { class: "big" }, "The form isn't in view"), h("p", { class: "soft" }, "It is in a part of this page that comes from another site. Scroll to it, and click “Fill in this form” there.")],
    covered: () => [h("p", { class: "big" }, "That click didn't count"), h("p", { class: "soft" }, "Something on this page lies over the button or makes it see-through, and some pages do that to catch clicks. " + (inner ? "In a tab of its own the form can be filled in." : "Use the form filler's button in the toolbar instead.")), inner && h("div", { class: "row" }, main("alone", "Open the form in its own tab", () => ask("alone")))],
    account: () => [h("p", { class: "big" }, "This site wants an account"), h("p", { class: "soft" }, "Create it or sign in yourself, with a password of your own. The form filler goes on by itself once the application starts.")],
    form: left => {
      const went = [...all.values()].filter(has), files = went.filter(f => f.kind === "file"), rest = open();
      return [h("div", null, h("p", { class: "big" }, went.length ? `${went.length} filled in` : "Nothing to fill in here"), h("p", { class: left.length ? "soft" : "good" }, left.length ? `${left.length} left for you` : rest.length ? "Everything that is required has an answer" : "Every field has an answer")),
        files.length > 0 && h("p", null, `Attached: ${files.map(f => f.value).join(", ")}`),
        rows("Left for you", "left", left), rows("Read these once", "read", check(), "maybe"),
        went.length > 0 && fold("went", "Show all that it filled in", () => rows("Filled in", "went", [...files, ...went.filter(f => f.kind !== "file")], "in", 200)),
        rest.length > 0 && fold("rest", `${many(rest.length, "field is", "fields are")} empty but not required`, () => rows("Empty, but not required", "rest", rest, "maybe")),
        F.unsaved() && h("p", null, "Your school stands in an entry of its own. Complete it and save it there, or the form won't keep it."),
        answers.size > 0 && keep(),
        h("p", { class: "soft" }, `It never presses Submit. Read it through and send it yourself.${files.length ? " Some forms take a file as soon as it is attached." : ""}`),
        h("div", { class: "row" }, job && side("sent", "I've sent it", sent), side("again", "Fill in again", meant("again", start))), hint && h("p", { class: "note" }, hint)];
    },
    through: () => [h("p", { class: "big" }, "Did it go through?"), h("p", { class: "soft" }, "This page looks like the thank-you after an application."), answers.size > 0 && keep(), h("div", { class: "row" }, main("sent", "Yes, note it", sent), side("no", "Not yet", () => { view = "form"; asked = true; draw(); })), hint && h("p", { class: "note" }, hint)],
    noted: () => [h("p", { class: "big good" }, "Noted as applied"), h("p", { class: "soft" }, "It's under Applied in My list, with a reminder to follow up."), answers.size > 0 && keep(), hint && h("p", { class: "note" }, hint), next ? h("section", null, h("h3", null, `Next of your ${many(more, "saved opening")}`), h("p", null, next.title), h("p", { class: "soft" }, next.company + (next.closes ? `, ${next.closes}` : ""))) : h("p", { class: "soft" }, "That was the last one you had saved."),
      h("div", { class: "row" }, next && main("next", "Open and fill in", () => ask("next", { id: next.id })), side("list", "My list", () => ask("home", { goal: "mine" })))],
  };
  // Answers that you typed here yourself can go onto your list of answers, so that the next form has them. This employer's name stays out of them, and the next one's goes in there.
  const kept = () => [...answers].map(([q, a]) => job ? { q: K.nameless(q, job.company), a: K.nameless(a, job.company) } : { q, a });
  const keep = () => h("section", null, h("h3", null, "Keep for the next form?"), h("ul", null, kept().slice(0, 6).map(({ q, a }) => h("li", { class: "soft" }, `${short(q, 60)} `, h("b", null, short(a, 160))))), kept().some(x => /\[employer\]/.test(x.q + x.a)) && h("p", { class: "soft" }, "Where it says [employer], the next form gets the name of its own."), h("div", { class: "row", style: "margin-top:8px" }, side("keep", `Keep ${many(answers.size, "answer")}`, meant("keep", () => { ask("learned", { answers: kept() }); answers.clear(); tell("Kept."); draw(); })), side("drop", "No", () => { answers.clear(); draw(); })));
  async function sent() {
    const back = job && await ask("sent", { id: job.id });
    if (!back) return;
    next = back.next; more = back.more; on = false; view = "noted"; draw(); tell("Noted as applied.");
  }

  // ---------- which page is this? ----------
  // The posting that the tab was opened for counts only where the address is its own, or where the page names the employer. A letter to one employer must never go into the form of another.
  const speaks = p => { const told = { text: document.body.innerText.slice(0, 2500), title: [document.title, ...F.find("h1, h2, img[alt]").slice(0, 12).map(n => n.alt || n.textContent)].join(" ") }; return [location.href, inner ? document.referrer : ""].some(url => K.speaksOf(p.company, { ...told, url })); };
  const about = x => x && x.job && (x.sure || speaks(x.job)) ? x.job : null;
  async function meet() {
    const url = location.href, x = await ask("hello", { url });
    if (!x) return;
    if (url !== location.href) { await meet(); return; }
    if (on && !x.go) { on = false; all = new Map(); answers.clear(); if (view !== "noted") gone(); }      // the address is another application's now
    who = x; where = url; job = about(x);
  }

  // ---------- filling in ----------
  const locked = () => F.find("input[type=password]").some(n => F.seen(n)), start = () => { small = false; F.again(); run(); };
  async function run() {
    if (F.isBusy()) return;
    const url = location.href, data = await ask("data", { url });
    if (!data && !chrome.runtime?.id) { view = "stale"; draw(); return; }
    if (!data || !data.me || !(data.me.email && (data.me.first || data.me.last))) { view = "empty"; draw(); return; }
    job = about(data);
    if (!job) { data.job = null; data.letter = ""; data.files.letter = null; }
    on = true; view = "busy"; hint = ""; filled = [...all.values()].filter(has).length; draw();
    let last = 0;
    const out = await F.fill(data, (f, what) => {
      const was = reading; reading = what === "reading"; if (f && has(f)) filled++;
      if (was !== reading || Date.now() - last > 200) { last = Date.now(); draw(); }
    }, empty => ask("attached", { empty }));
    reading = false;
    for (const f of out) all.set(f.node, f);
    for (const [n] of all) if (!n.isConnected) all.delete(n);
    view = locked() ? "account" : "form"; draw();
    if (url !== location.href) later();
    const left = todo().length; tell(`${out.filter(has).length} fields filled in. ${left ? `${left} left for you.` : "Nothing required is left."}`);
  }
  // A click on the button in the toolbar.
  async function begin() {
    if (F.isBusy()) return;
    elsewhere = closed = ""; small = false; await meet();
    if (!who) { if (!inner) { view = "stale"; draw(); } return; }
    if (!who.ready) { if (!inner) { view = "empty"; draw(); } return; }
    const fields = F.scan();
    if (inner) {
      if (!isForm(fields) && fields.length < 3) return;
      const clear = await plainly(fields); ask("found", { clear });
      if (clear) start(); else if (!on) { view = "offer"; draw(); }
      return;
    }
    if (isForm(fields)) { start(); return; }
    setTimeout(() => { if (elsewhere || on) return; if (fields.some(f => f.key)) start(); else { view = "none"; draw(); } }, 1200);      // first see whether a frame has the real form
  }
  let elsewhere = "";                                       // a frame inside of this page has the form, and a window of its own: in plain "sight", or "below"
  chrome.runtime.onMessage.addListener(m => {
    if (m.what === "begin") begin();
    if (m.what !== "elsewhere" || on) return;
    elsewhere = m.clear || elsewhere === "sight" ? "sight" : "below";
    if (elsewhere === "below") { view = "below"; small = false; draw(); } else if (/^(none|below)$/.test(view)) gone();
  });
  // The form of another site inside of this page, which this can't read there.
  const part = () => F.find("iframe").filter(n => /^https?:/.test(n.src) && new URL(n.src).origin !== location.origin && F.seen(n, 240)).sort((a, b) => b.clientHeight - a.clientHeight)[0];

  // ---------- keeping up with the page ----------
  const ASKS = new Set("work sponsor free adult before self start grad school degree major gpa enrolled within above".split(" "));
  function isForm(fields) {
    const keys = new Set(fields.map(f => f.key));
    return (keys.has("first") || keys.has("full") || keys.has("last")) && (keys.has("email") || keys.has("phone")) || fields.some(f => f.kind === "file" && f.key === "resume") || [...keys].filter(k => ASKS.has(k)).length > 1;
  }
  const THANKS = /thank(s| you)[^.!]{0,30} (for )?(applying|your (application|interest in|submission))|application (has been |was |is )?(successfully )?(submitted|received|complete)|(we('ve| have)|have been) (successfully )?(received|submitted) your application|successfully (applied|submitted)|you('ve| have) (already )?applied/i;
  let asked = false, looking = false;
  async function look() {
    if (!chrome.runtime?.id) { gone(); watch.disconnect(); return; }      // the form filler was updated or removed, and its new self takes over
    if (looking || F.isBusy() || document.hidden || closed === location.href) return;
    looking = true;
    try { if (!who || location.href !== where) await meet(); } finally { looking = false; }
    if (!who || F.isBusy()) return;
    const fields = document.querySelector("input, select, textarea, [role=combobox]") || [...F.roots()].length > 1 ? F.scan() : [], fresh = fields.filter(f => !F.tried.has(f.node) && !f.filled());
    if (job && !asked && view !== "noted" && (who.begun || on) && !fresh.length && !todo().length && !isForm(fields) && THANKS.test(document.body.innerText.slice(0, 20000))) { view = "through"; small = false; draw(); return; }
    if (on) { if (fresh.some(f => f.key || f.need)) run(); else if (view === "form") draw(); return; }
    if (view === "offer" && !isForm(fields)) gone();
    if (view) return;
    // By itself it starts only where you asked for it: on the posting that you opened with "Open and fill in", and on the later pages of an application that has begun. Some want an account first.
    if (!isForm(fields)) { if (who.go && (who.begun && fields.some(f => f.key && !f.filled()) || locked())) run(); return; }
    if (who.go) { small = false; run(); }
    else if (who.ready) { job ||= about(who); view = "offer"; draw(); }
  }
  // A moment after the last change, and at the latest two seconds after the first. Never while you type.
  let soon, since = 0, typing = 0;
  const later = () => { const now = Date.now(); if (soon && now - since > 2000) return; if (!soon) since = now; clearTimeout(soon); soon = setTimeout(() => { soon = 0; if (Date.now() - typing < 1500) later(); else look(); }, 700); };
  addEventListener("keydown", e => { if (e.isTrusted) typing = Date.now(); }, true);
  addEventListener("visibilitychange", later);
  const watch = new MutationObserver(list => { if (list.some(m => m.target !== host && ![...m.addedNodes].every(n => n === host))) later(); });
  watch.observe(document, { childList: true, subtree: true, attributes: true, attributeFilter: ["class", "style", "hidden", "aria-hidden"] });

  // What you answer yourself is offered for the next form. Never anything that is for you alone, such as a signature, a date of birth or a box to agree to.
  addEventListener("change", e => {
    if (!e.isTrusted || !on) return;
    const f = [...all.values()].find(x => e.composedPath().some(n => x.own.includes(n)));
    if (f && f.state === "left" && f.key !== "" && !/^(file|tick|parts)$/.test(f.kind) && plain(f.label).split(" ").length > 2) setTimeout(() => {
      const q = squeeze(f.label).replace(/[\s*✱]+$/, ""), a = squeeze(f.kind === "select" ? f.node.selectedOptions[0]?.text : f.kind === "choice" ? ticked(f) : f.kind === "list" ? F.shown(f.node) : f.node.value);
      if (f.filled() && a && a.length <= 3000) answers.set(q, a); else answers.delete(q);
      draw();
    }, 250);
    else later();
  }, true);

  later();
})();
