// Finds the fields of a form, reads what each one asks for, and fills it in the way a person would.
// It never presses a button that sends, agrees or goes on. It touches only what a person can see and what is still empty.
globalThis.aiFields ??= (() => {
  const K = globalThis.aiKnow, { squeeze, plain } = K, wait = ms => new Promise(done => setTimeout(done, ms));
  const MINE = "internships-form-filler";                   // the element that holds the little window, see form.js

  // ---------- looking around ----------
  // The page, and what its own building blocks keep inside of them ("shadow roots").
  function* roots(root = document) { yield root; for (const n of root.querySelectorAll("*")) if (n.shadowRoot && n.localName !== MINE) yield* roots(n.shadowRoot); }
  const inside = (part, css) => [part, part.shadowRoot].filter(Boolean).flatMap(r => [...roots(r)]).flatMap(r => [...r.querySelectorAll(css)]);
  const find = css => [...roots()].flatMap(r => [...r.querySelectorAll(css)]);
  const up = n => n.parentElement || (n.getRootNode() instanceof ShadowRoot ? n.getRootNode().host : null);
  const holds = (outer, n) => { while (n && n !== outer) n = up(n); return Boolean(n); };
  const outermost = n => { while (n.getRootNode() instanceof ShadowRoot) n = n.getRootNode().host; return n; };

  // What a person can see. Fields that only programs see stay as they are: some are there to catch bots, and some would collect what you never meant to give.
  const clear = s => Number(s.opacity) * (/opacity\(([\d.]+)(%?)/.test(s.filter) ? Number(RegExp.$1) / (RegExp.$2 ? 100 : 1) : 1);
  const cut = s => s.clipPath !== "none" && !/^inset\(0(px|%)?[ )]/.test(s.clipPath) || /^rect\(/.test(s.clip) && (([top, right, bottom, left]) => (right - left) * (bottom - top) < 64)(s.clip.match(/auto|-?[\d.]+/g).map((v, i) => v === "auto" ? [0, 1e4, 1e4, 0][i] : +v));
  function seen(n, least = 4) {
    const r = n.getBoundingClientRect(); if (r.width < least || r.height < least) return false;
    if (!n.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true, opacityProperty: true, visibilityProperty: true })) return false;
    let solid = 1, x = r.left + r.width / 2, y = r.top + r.height / 2, free = false, fixed = false;      // free: laid out over the parts around it, which then don't cut it off
    for (let p = n; p; p = up(p)) {
      const s = getComputedStyle(p); solid *= clear(s);
      if (solid < .2 || cut(s)) return false;
      if (fixed || p === document.body || p === document.documentElement) continue;
      if (p !== n && s.overflow !== "visible" && !/^(inline|contents)$/.test(s.display) && !(free && s.position === "static")) {
        const c = p.getBoundingClientRect(); if (c.width < 4 || c.height < 4) return false;
        if (/auto|scroll/.test(s.overflowX + s.overflowY)) { x = Math.min(Math.max(x, c.left + 1), c.right - 1); y = Math.min(Math.max(y, c.top + 1), c.bottom - 1); }      // one can scroll to it
        else if (x < c.left || x > c.right || y < c.top || y > c.bottom) return false;
      }
      fixed = s.position === "fixed"; if (s.position !== "static") free = s.position === "absolute";
    }
    return fixed ? x > 0 && y > 0 && x < innerWidth && y < innerHeight : x + scrollX > 0 && y + scrollY > 0 && (x < innerWidth || x + scrollX < sideways());
  }
  const drawnAt = n => { const r = n.getBoundingClientRect(); return r.width >= 4 && r.height >= 4 && n.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true }); };      // quick, for the many lines of a list
  // How far to the right one can scroll the page.
  const sideways = () => [document.documentElement, document.body].some(n => n && /hidden|clip/.test(getComputedStyle(n).overflowX)) ? 0 : document.documentElement.scrollWidth;
  const TEXT = "input:not([type]), input[type=''], input[type=text], input[type=email], input[type=tel], input[type=url], input[type=number], input[type=date], input[type=month], textarea";
  const PROMPT = "input[data-automation-id=searchBox], input[data-uxi-widget-type=selectinput]";      // Workday's box: it searches with Enter, and what was chosen stands beside it
  const LIST = `[role=combobox], button[aria-haspopup=listbox], [role=button][aria-haspopup=listbox], .trigger-button[role=button][aria-expanded], [aria-haspopup=listbox] input[aria-autocomplete=list], ${PROMPT}`;
  const CONTROL = `${TEXT}, ${LIST}, input[type=radio], input[type=checkbox], input[type=file], select, [role=radio], [role=checkbox], [role=spinbutton]`;
  const DRAWN = ".select2-container, .chosen-container";      // what Select2 and Chosen draw beside the real field
  const ELSEWHERE = `nav, footer, header:not(main header, form header), [role=navigation], [role=banner], [role=search], [role=contentinfo], [inert], [aria-disabled=true], ${MINE}`;
  // What stands for a field on the screen. Many pages hide the real one and draw their own.
  function box(node) {
    if (seen(node, 8)) return node;
    for (const l of node.labels || []) if (seen(l, 8)) return l;
    const next = node.nextElementSibling;
    if (next && seen(next, 8)) return next;
    for (let p = up(node), i = 0; p && p !== document.body && i < 5; p = up(p), i++) {
      if (seen(p, 16)) return p;
      if (!shows(p) && (node.type !== "file" || p.querySelectorAll(CONTROL).length > 1)) return null;      // all of this part is hidden, and not only the field
    }
    return null;
  }

  // ---------- reading labels ----------
  const QUIET = `select, option, datalist, textarea, input, button, script, style, noscript, template, svg, [role=listbox], [role=option], [role=alert], [role=tooltip], [aria-live], [aria-haspopup=listbox], [hidden], ${DRAWN}`;
  const shows = n => n.checkVisibility() || getComputedStyle(n).display === "contents";      // a slot has no box of its own, what is in it has
  function spoken(node, ok) {
    let out = "";
    (function walk(n) {
      if (n.nodeType === 3) { out += n.data; return; }
      if (n.nodeType !== 1 && n.nodeType !== 11 || n.nodeType === 1 && n !== node && (n.matches(QUIET) && !(ok === readable && n.matches("button, label")) || !ok(n))) return;
      for (const c of n.localName === "slot" && n.assignedNodes().length ? n.assignedNodes() : (n.shadowRoot || n).childNodes) walk(c);
      if (n.nodeType === 1 && !/^(inline|contents)$/.test(getComputedStyle(n).display)) out += " ";
    })(node);
    return squeeze(out);
  }
  const text = node => spoken(node, shows);
  const readable = n => { const s = getComputedStyle(n); return s.display === "contents" || n.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true }) && clear(s) >= .2 && !cut(s); };
  // The real field is often hidden, and something drawn stands for it. Then what it asks for has to be there for a person to read as well.
  function legible(f, kind) {
    if (f.box === f.node) return true;
    const words = plain(f.ask) || (f.kind === "choice" ? plain(choiceName(f.node)) : ""), is = kind && WHICH.find(([k]) => k === kind)[1];
    for (let p = f.box, i = 0; p && i < 8; p = up(p), i++) {
      const t = plain(spoken(p, readable));
      if (kind ? is.test(t) || kind === "resume" && /\b(upload|attach|browse|choose (a )?file|select (a )?file|drop)\b/.test(t) : words && t.includes(words)) return true;
      if (p.matches("form, main, body")) return false;
    }
    return false;
  }
  const byIds = (node, name) => squeeze((node.getAttribute(name) || "").split(/\s+/).map(id => { const n = id && (node.getRootNode().getElementById?.(id) || document.getElementById(id)); return n ? text(n) : ""; }).join(" "));
  // Names that say what to do with the field and not what it asks for.
  const GENERIC = /^(attach|attach(ed)? files?|choose( an?)?( files?| option)?|select( one| an? option| files?| a file)?( required)?|upload( an?| your)?( files?)?|browse( files?)?|drop (your )?files?( here)?|search|enter manually|no file (chosen|selected)|(type )?your answer( here)?|type here|dropdown|answer|input|text|value|open|toggle( flyout)?|clear|yes|no|other|mm ?\/ ?dd ?\/ ?yyyy|mm ?\/ ?yyyy|month|day|year|date|\.{3}|…)?[\s.…*:]*$/i;
  const UPLOAD = /\b(attach(ed|ments?)?|choose|select|upload(ed)?|browse|drag|drop|add|click|tap|an?|the|your|from|to|it|them|here|and|or|for|of|in|on|this|device|computer|desktop|files?|documents?|no|chosen|selected|yet|supported|accepted|allowed|types?|formats?|max(imum)?|size|up|limit|required|pdf|docx?|rtf|txt|odt|pages|[mk]b|jpe?g|png|\d+)\b/gi;
  const vague = (t, node) => GENERIC.test(t) || node.type === "file" && !/[a-z]/i.test(t.replace(UPLOAD, ""));
  // A button that is only drawn, with the real one right beside it.
  const drawn = n => n.localName !== "input" && n.matches("[role=radio], [role=checkbox]") && Boolean(up(n)?.querySelector("input[type=radio]:not([aria-hidden=true]), input[type=checkbox]:not([aria-hidden=true])"));
  const others = (n, own) => [...n.querySelectorAll(CONTROL)].some(c => !own.includes(c) && !drawn(c) && !own.some(o => holds(o, c)) && box(c));
  // The text in front of something, back to the field before it. With all, everything up to there, and otherwise only what stands closest.
  function before(node, own, all) {
    let more = "";
    for (let n = node, i = 0; n && n !== document.body && i < (all ? 14 : 9); n = up(n), i++) {
      let t = "";
      for (let s = n.previousSibling; s && t.length < 400; s = s.previousSibling) {
        if (s.nodeType === 1 && (s.matches(CONTROL) && !drawn(s) || others(s, own))) return squeeze(t + " " + more);
        if (s.nodeType === 3) t = s.data + " " + t; else if (s.nodeType === 1 && s.checkVisibility() && !s.matches(QUIET) && !own.includes(s.control)) t = text(s) + " " + t;
      }
      if (squeeze(t) && !all) return squeeze(t);
      more = t + " " + more;
      if (n.localName === "form") break;
    }
    return squeeze(more);
  }
  // The name of the group that a field sits in, as long as the group holds nothing else.
  function grouped(node, own) {
    for (let g = up(node), i = 0; g && i < 9; g = up(g), i++) {
      if (!g.matches("fieldset, [role=group], [role=radiogroup]")) continue;
      if (others(g, own)) return "";
      const t = byIds(g, "aria-labelledby") || squeeze(g.getAttribute("aria-label")) || (g.querySelector("legend") ? text(g.querySelector("legend")) : "");
      if (t && !GENERIC.test(t)) return t;
    }
    return "";
  }
  const named = node => [...(node.labels || [])].map(text).filter(Boolean).join(" ") || node.localName === "select" && node.closest("label") && text(node.closest("label")) || byIds(node, "aria-labelledby") || squeeze(node.getAttribute("aria-label"));
  // Building blocks of a page often carry the name for what is inside of them.
  function hostName(node) { for (let r = node.getRootNode(); r instanceof ShadowRoot; r = r.host.getRootNode()) { const t = [byIds(r.host, "aria-labelledby"), r.host.getAttribute("aria-label"), r.host.getAttribute("label"), r.host.getAttribute("label-text")].map(squeeze).find(t => t && !GENERIC.test(t)); if (t) return t; } return ""; }
  // "State" as the first line of a list, without a value, is the name of the list and no answer.
  const lead = n => { const o = n.localName === "select" && n.options.length > 2 && n.options[0]; return o && !o.value && !K.isEmpty(o.text) ? squeeze(o.text) : ""; };
  // A table of boxes: what a column asks for stands at its top, and the row may have a name too, such as "College".
  const LEVEL = /^((high|secondary|middle|trade|vocational|technical|business|graduate|law)\b.{0,12}\bschool|college|university|undergraduate|graduate|other)\b.{0,24}$/i;
  function cell(node, own) {
    const at = node.closest("td, th"), row = at && at.closest("tr"), table = row && row.closest("table"); if (!table) return null;
    const has = n => Boolean(n && n.querySelector(CONTROL)), cells = [...row.cells], first = cells[0], name = has(first) ? "" : text(first), inFront = before(own[0], own);
    if (cells.filter(has).length < 2 || cells.some(c => c !== first && !has(c) && text(c)) || inFront && text(at).startsWith(inFront)) return null;      // boxes with their names beside them
    const left = c => { let x = 0; for (let s = c.previousElementSibling; s; s = s.previousElementSibling) x += s.colSpan; return x; }, x = left(at), rows = [...table.rows], here = rows.indexOf(row);
    for (let i = here - 1; i >= 0 && i > here - 12; i--) {
      const tops = [...rows[i].cells];
      if (has(rows[i])) { if (has(tops[0]) !== has(first)) return null; continue; }
      if (tops.filter(c => text(c)).length < 2) continue;      // a title, or an empty line
      const top = tops.find(c => left(c) <= x && x < left(c) + c.colSpan), ask = top ? text(top) : "";
      if (!ask || GENERIC.test(ask)) return null;
      if (tops.some(c => /\brelation|\bknow|occupation/i.test(text(c)))) return { row: "Reference", ask };
      return LEVEL.test(ask) && name && !LEVEL.test(name) ? { row: ask, ask: name } : { row: name, ask };
    }
    return null;
  }
  function labelOf(node, own) {
    const mine = own.length > 1 ? "" : named(node), bare = !mine || vague(mine, node), grid = own.length > 1 ? null : cell(node, own), group = bare ? (own.length > 1 ? "" : hostName(node)) || (grid ? grid.ask : grouped(node, own) || before(own[0], own)) : "";
    return { ask: group || (bare ? "" : mine), row: grid ? grid.row : "", placeholder: squeeze(node.placeholder) || lead(node), title: squeeze(node.title) };
  }
  // "Month" and "Year" side by side: what they are a month and a year of stands above both of them.
  const PIECE = /^(month|day|year|mm|dd|yyyy)$/, pieceOf = f => [f.own.length > 1 ? "" : named(f.node), f.node.placeholder, f.kind === "select" ? f.node.options[0]?.text : ""].map(plain).find(t => PIECE.test(t)) || "";
  const LONG = { mm: "month", dd: "day", yyyy: "year" };
  const common = nodes => { let n = nodes[0]; while (n && !nodes.every(x => holds(n, x))) n = up(n); return n || nodes[0]; };
  // What one of several answers is called.
  function choiceName(node) {
    const ids = (node.getAttribute("aria-labelledby") || "").split(/\s+/).filter(Boolean), its = ids.length > 1 ? (node.closest("[role=radiogroup], [role=group], fieldset")?.getAttribute("aria-labelledby") || "").split(/\s+/) : [], own = ids.filter(id => !its.includes(id));      // "Are you 18? Yes": only the "Yes" is the answer
    if (own.length && own.length < ids.length) { const t = squeeze(own.map(id => node.getRootNode().getElementById?.(id)).filter(Boolean).map(text).join(" ")); if (t) return t; }
    const t = named(node) || (node.localName === "input" ? "" : text(node)); if (t) return t;
    let after = "";
    for (let s = node.nextSibling; s && !(s.nodeType === 1 && (s.matches(CONTROL) || s.querySelector(CONTROL))); s = s.nextSibling) after += " " + (s.nodeType === 3 ? s.data : s.nodeType === 1 ? text(s) : "");
    return squeeze(after) || text(up(node)) || squeeze(node.textContent) || node.value || "";
  }

  // ---------- whose block is it? ----------
  // A name in a block about references or the last employer isn't yours.
  const SOMEONE = /\breferences?\b|emergency|supervisor|guardian|\bparents?\b|spouse|(previous|prior|past|former|current|last|recent|present) ?(employ|experience|position|job|work)|(employment|work|professional|job|volunteer|internship) (experience|history|background)|^(experience|employer|employment)$|^(experience|employer) ?\d|high school|secondary school|certification|licenses|languages/i;
  const SCHOOL = /\beducation|academic|\bschool|universit|college|degree/i, PERSON = new Set("first last full email phone street city state zip where country linkedin site preferred code phonetype position".split(" "));
  const HEADS = "h1, h2, h3, h4, h5, h6, legend, [role=heading], b, strong";
  // Some give such a block a title that is only text. It says so by its words.
  const TITLE = /^(education(al)?|employment|employer|((work|professional|job|previous|prior|relevant|volunteer|educational) )?(experience|history)|(professional |personal )?references?|emergency contacts?)( (history|background|details|information|section))?( ?#? ?\d+)?[\s:*]*$/i;
  const titles = () => find("div, span, p, td, th, dt").filter(n => n.firstChild?.nodeType === 3 && n.firstChild.data.length < 60 && TITLE.test(squeeze(n.firstChild.data)) && seen(n) && !n.querySelector(CONTROL) && !n.closest("label, a, button, li, [role=option], [role=listbox], [class*=value i], [class*=option i]")).map(n => ({ node: n, text: squeeze(n.firstChild.data) }));
  const WHEN = /^((start|end|from|to|begin(ning)?|expected|anticipated|graduation)[\s:*]*)?(date|when)?( \([^)]*\))?[\s:*]*$/i;      // the name of a date that is asked for in two boxes, and not of a block
  // A heading counts for what its own part of the page holds, and not for everything after it.
  function heads() {
    const real = find(HEADS).filter(h => seen(h) && !WHEN.test(text(h)) && !(h.localName === "legend" && up(h).querySelectorAll(`${TEXT}, select, ${LIST}`).length < 2) && (!/^(b|strong)$/.test(h.localName) || text(h).length < 60 && !h.closest("label, a, button, li") && text(up(h)) === text(h) && !up(h).querySelector(CONTROL))).map(h => ({ node: h, text: text(h) }));
    return [...real, ...titles()].map(h => { const at = outermost(h.node); let part = up(h.node); while (part && up(part) && !part.querySelector(CONTROL) && !(part.shadowRoot && part.shadowRoot.querySelector(CONTROL))) part = up(part); return { at, part, text: h.text }; })
      .sort((a, b) => a.at === b.at ? 0 : a.at.compareDocumentPosition(b.at) & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1);
  }
  function section(node, all, label) {
    const out = [];
    for (let g = up(node); g; g = up(g)) if (g.matches("fieldset, [role=group], [role=region], section")) { const t = byIds(g, "aria-labelledby") || squeeze(g.getAttribute("aria-label")) || (g.localName === "fieldset" && g.querySelector("legend") ? text(g.querySelector("legend")) : ""); if (t && t !== label && !WHEN.test(t)) out.push(t); }
    const me = outermost(node), last = all.filter(h => h.at !== me && h.text !== label && me.compareDocumentPosition(h.at) & Node.DOCUMENT_POSITION_PRECEDING && (!h.part || holds(h.part, node))).pop();
    return [...out, last ? last.text : ""];
  }

  // ---------- the fields ----------
  const touched = new WeakSet();                             // where the person has typed or chosen something: hands off
  for (const kind of ["input", "change", "click"]) document.addEventListener(kind, e => { if (e.isTrusted) for (const n of e.composedPath()) if (n.nodeType === 1 && n.matches(kind === "click" ? "input[type=radio]" : CONTROL)) touched.add(n); }, true);
  const pressed = new WeakMap();                             // choices made of plain buttons don't always say which one is on
  // What a list shows as its choice. Lists of this kind are drawn by the page, so there is no value to ask for.
  const CHOSEN = "[class*=single-value i], [class*=singleValue i], [class*=multi-value i], [class*=multiValue i], [class*=selected-item i], [class*=selection-item i]";
  function shown(node) {
    const set = node.matches(PROMPT) && node.closest("[data-automation-id=multiSelectContainer], [data-uxi-widget-type=multiselect]");
    if (set) return [...set.querySelectorAll("[data-automation-id=selectedItem]")].map(text).join(", ");
    const frame = node.closest(DRAWN), says = frame && frame.querySelector(".select2-chosen, .select2-selection__rendered, .chosen-single");
    if (frame) return !says || says.closest(".select2-default, .chosen-default") || says.querySelector(".select2-selection__placeholder") || K.isEmpty(text(says)) ? "" : text(says).replace(/^×\s*/, "");
    if (node.localName === "button" || !("value" in node)) return K.isEmpty(text(node)) ? "" : text(node);
    if (squeeze(node.value)) return squeeze(node.value);
    for (let p = up(node), i = 0; p && i < 5 && !others(p, [node]); p = up(p), i++) { const one = p.querySelector(CHOSEN); if (one && !K.isEmpty(text(one))) return text(one); }
    return "";
  }
  // Some keep the field for a file in a closed menu. What else the menu says tells what it is for, and its button stands for it.
  function opener(node) {
    let all = ""; for (let p = up(node), i = 0; p && p !== document.body && i < 6 && p.querySelectorAll("input[type=file]").length < 2; p = up(p), i++) all = p.textContent;
    const is = WHICH.filter(([, r]) => r.test(all)); if (is.length !== 1) return null;
    return find("button[aria-haspopup], [role=button][aria-haspopup]").find(b => seen(b) && is[0][1].test(`${named(b)} ${text(b)}`)) || null;
  }
  // Some pages start with the first answer ticked. Nobody has given that one, and it may be the wrong one: "Yes, I need a visa".
  const preset = f => { const n = f.own[0]; return n.type === "radio" && n.checked && n.defaultChecked && !touched.has(n) && !pressed.has(f.node); };
  const isOn = n => n.checked === true || n.getAttribute("aria-checked") === "true" || n.getAttribute("aria-pressed") === "true";
  const part = n => Number(n.getAttribute("aria-valuenow") || n.value || 0);      // one piece of a date
  // The widest part of the page that belongs to this field alone. Many forms take a file right away, empty the field again and only list its name.
  function around(f) { let n = f.box; for (let p = up(n), i = 0; p && i < 7 && p !== document.body && !p.matches("form, main, fieldset, section") && !others(p, f.own); p = up(p), i++) n = p; return n; }
  const FILED = {
    text: f => squeeze(f.node.value) !== "" && !(f.key === "phone" && /^\+?[\d ]{0,4}$/.test(f.node.value)),
    select: f => { if (f.node.multiple) return f.node.selectedOptions.length > 0; const o = f.node.selectedOptions[0]; return Boolean(o) && !K.isEmpty(o.text) && !(o.index === 0 && lead(f.node)) && !(o.index === 0 && !o.defaultSelected && !touched.has(f.node) && f.node.options.length > 2); },      // the first of many, chosen by nobody, is no answer
    choice: f => f.own.some(isOn) && !preset(f), tick: f => isOn(f.node), buttons: f => f.own.some(n => n.hasAttribute("aria-pressed") || n.hasAttribute("aria-checked")) ? f.own.some(isOn) : pressed.has(f.node),
    list: f => shown(f.node) !== "", file: f => f.node.files.length > 0 || /[^\s.*,("'“]\.(pdf|docx?|rtf|txt)\b/i.test(text(around(f))), parts: f => f.own.every(n => part(n) > 0),
  };
  // Boxes to tick that answer one question together, and not each something of its own, such as "I agree to …".
  function together(node) {
    for (let p = up(node), i = 0; p && p !== document.body && i < 7; p = up(p), i++) {
      const set = [...p.querySelectorAll("input[type=checkbox], [role=checkbox]")]; if (set.length < 2) continue;
      if (set.length > 40 || others(p, set)) return null;
      const names = set.map(choiceName); return K.isSelf(names) || names.every(n => n && n.length < 60 && !/^(i|we|please|by|yes, i) /i.test(n) && !/[*✱]/.test(n)) ? set : null;
    }
    return null;
  }
  function scan() {
    const out = [], taken = new Set(), all = heads();
    const add = (kind, node, own = [node], from = null) => {
      for (const n of own) taken.add(n);
      const shows = kind === "text" ? seen(node) && node : box(node), at = shows || kind === "file" && opener(node);
      if (!at) return;
      const is = shows ? labelOf(from || node, from ? [from] : own) : { ask: named(at) || text(at), row: "", placeholder: "", title: "" }, label = [is.row, is.ask].filter(Boolean).join(": "), f = { ...is, kind, node, own, box: at, label, in: section(node, all, is.ask) };
      f.need = own.some(n => n.required || n.getAttribute("aria-required") === "true") || /[*✱＊]|\brequired\b/i.test(label) || common(own).closest?.("[aria-required=true]") != null;
      f.filled = () => FILED[kind](f);
      f.key = askedBy(f);
      if (kind !== "file" && f.key && !legible(f)) f.key = "";
      out.push(f);
    };
    for (const root of roots()) {
      for (const node of root.querySelectorAll(CONTROL)) {
        if (taken.has(node) || node.disabled || node.closest(ELSEWHERE) || node.getAttribute("aria-hidden") === "true" && !node.matches("select, [type=file]")) continue;
        if (drawn(node)) continue;
        const near = sel => {
          const part = node.closest("[role=radiogroup], fieldset, [role=group], ul, ol") || up(node), set = [...part.querySelectorAll(sel)]; if (set.length > 1 && set.includes(node)) return set;
          if (node.getRootNode() instanceof ShadowRoot) for (let p = up(node), i = 0; p && p !== document.body && i < 7; p = up(p), i++) { const all = inside(p, sel); if (all.length > 1) return all; }      // each in a building block of its own
          return [node];
        };
        if (node.matches("[role=spinbutton]") && !(node.localName === "input" && !/month|day|year|\bmm\b|\bdd\b|yyyy/i.test(`${node.getAttribute("aria-label")} ${node.placeholder} ${node.id} ${node.getAttribute("data-automation-id")}`))) { const set = [...(up(up(node) || node) || root).querySelectorAll("[role=spinbutton]")]; add("parts", node, set.length > 1 ? set : near("[role=spinbutton]")); }
        else if (node.type === "radio") add("choice", node, node.name ? [...root.querySelectorAll("input[type=radio]")].filter(r => r.name === node.name && r.form === node.form) : near("input[type=radio]"));
        else if (node.matches("[role=radio]")) add("choice", node, near("[role=radio]"));
        else if (node.type === "checkbox" || node.matches("[role=checkbox]")) {
          const set = near("input[type=checkbox], [role=checkbox]"), same = set.length > 1 && !others(common(set), set) ? set : node.name ? [...root.querySelectorAll("input[type=checkbox]")].filter(c => c.name === node.name && c.form === node.form) : [node], more = same.length > 1 ? same : together(node);
          add(more ? "choice" : "tick", node, more || [node]);
        }
        else if (node.type === "file") add("file", node);
        else if (node.localName === "select") {
          // A select that is hidden has a drawn one beside it. Both are the same field.
          const beside = [node.nextElementSibling, node.previousElementSibling].find(n => n && n.matches(DRAWN)) || !seen(node, 8) && node.nextElementSibling, twins = beside ? [beside, ...beside.querySelectorAll("*")].filter(n => n.matches(CONTROL)) : [];
          for (const n of twins) taken.add(n);
          const bare = beside && [...node.options].filter(o => !K.isEmpty(o.text)).length < 2 && twins.find(n => n.matches("[role=combobox], .select2-focusser, .chosen-search-input"));      // it holds only what is chosen, and the answers come once the list is open
          if (bare) add("list", bare, [bare, node], node); else add("select", node);
        }
        else if (node.matches(".select2-focusser")) { const frame = node.closest(DRAWN); if (!(frame && frame.nextElementSibling?.matches("select"))) add("list", node); }
        else if (node.matches(LIST)) { const inner = node.matches("input, button") ? null : node.querySelector("input:not([type=hidden])"); add("list", inner || node, inner ? [inner, node] : [node]); }
        else if (!node.readOnly && !(node.closest("[role=combobox]") || node.closest("[class*=select2], .chosen-container"))) add("text", node);
      }
      // Yes and No as two buttons side by side.
      for (const yes of root.querySelectorAll("button, [role=button]")) {
        if (taken.has(yes) || plain(yes.textContent) !== "yes" || yes.type === "submit" && yes.form || yes.closest(ELSEWHERE)) continue;
        for (let p = up(yes), i = 0; p && i < 3; p = up(p), i++) { const pair = [...p.querySelectorAll("button, [role=button]")]; if (pair.length < 2) continue; if (pair.length === 2 && plain(pair[1].textContent) === "no") { for (const c of p.querySelectorAll("input[type=checkbox]")) { taken.add(c); const at = out.findIndex(f => f.node === c); if (at >= 0) out.splice(at, 1); } add("buttons", yes, pair); } break; }
      }
    }
    out.forEach((f, i) => {
      const own = pieceOf(f); if (!own || /\b(month|day|year)$/i.test(f.label)) return;
      const piece = LONG[own] || own, ahead = out.slice(Math.max(0, i - 2), i).reverse().find(x => x.piece && x.piece !== piece && common([x.node, f.node]).querySelectorAll(CONTROL).length <= 8);
      const stem = f.label && !GENERIC.test(f.label) ? { label: f.label, ask: f.ask } : ahead && ahead.stem; if (!stem) return;
      Object.assign(f, { piece, stem, label: `${stem.label} ${piece}`, ask: `${stem.ask} ${piece}` }); f.key = askedBy(f);
    });
    for (const f of out) f.mates = f.stem ? out.filter(x => x !== f && x.stem === f.stem) : [];
    if (!out.some(f => /^(zip|city|state)$/.test(f.key))) for (const f of out) if (f.key === "street" && f.kind === "text" && !/\bline\b|street/i.test(f.label)) f.key = "address";      // one box for all of it
    // A name by itself, or below what one declares, is a signature. The name that a form asks for stands with an email or a phone.
    const split = out.some(f => /^(first|last)$/.test(f.key)), reach = out.findIndex(f => /^(email|phone|first|last)$/.test(f.key));
    out.forEach((f, i) => { if (f.key === "full" && (!out.some(x => /^(email|phone)$/.test(x.key)) || split && !/\blegal\b|\?/i.test(f.ask) || i > reach && SIGNS.test(`${f.in.join(" ")} ${before(f.node, f.own, true).slice(-400)}`))) f.key = ""; });
    const ofSchool = f => [f.row, f.in[f.in.length - 1]].some(x => /^(your )?(education(al)?( (history|background|information|details))?|(college|university|school)(( (or|and) |\/)(college|university|school))?( (information|details|attended))?)( ?#?\d+)?[\s:*]*$/i.test(x));
    if (out.some(f => /^(first|last|full)$/.test(f.key) && !ofSchool(f))) for (const f of out) if (f.key === "full" && plain(f.ask) === "name" && ofSchool(f)) f.key = "school";
    const mobile = f => f.key === "phone" && /mobile|\bcell/i.test(f.label);
    if (out.some(mobile)) for (const f of out) if (f.key === "phone" && !mobile(f) && /\bhome\b|evening|land ?line/i.test(f.label)) f.key = "";
    return out.map(f => [f, f.box.getBoundingClientRect()]).sort(([, a], [, b]) => Math.abs(a.top - b.top) > 8 ? a.top - b.top : a.left - b.left).map(([f]) => f);
  }
  const OTHER = /^(?!.*(college|universit|post.?secondary|above|higher|beyond)).*\b(high|secondary|trade|vocational|technical|business|graduate|law)\b.{0,12}\bschool/i;      // a school, but not the one you gave
  const SIGNS = /\b(sign(ed|ing|ature|atory)?|certif\w+|attest|affirm|declar\w+|perjury|electronic|acknowledge?\w*|hereby|agree\w*|consent|authori[sz]\w+|terms|statement)\b|true and (complete|correct|accurate)/i;
  const SIGNED = /self.?identif|disabilit|veteran|\bcertif(y|ication)\b|signature|attest/i;      // a name under one of these is a signature
  const LATER = /^(end|to|until|through|last|finish|date to|completed|year completed)\b/, SOONER = /^(start|from|begin|first|date from|attended from|year started)\b/;
  function askedBy(f) {
    const { node } = f, label = f.ask, last = f.in[f.in.length - 1], near = [f.row, f.in[0], last].filter(Boolean), is = r => near.some(x => r.test(x)), where = f.in.join(" | "), texts = [label, label ? "" : f.placeholder, label ? "" : f.title].filter(Boolean);
    if (f.kind === "file") return (WHICH.find(([, r]) => r.test(label)) || [null])[0];
    f.help = [...new Set((node.getAttribute("aria-describedby") || "").split(/\s+/))].map(id => id && node.getRootNode().getElementById?.(id)).filter(Boolean).map(text).join(" ").slice(0, 300);
    if (f.kind === "tick") return /^(i('m| am)? )?(a )?(current|present|still)(ly)?( an?)? ?(attend|enrol|study|student|here|in (school|college))/.test(plain(label)) && SCHOOL.test(where) ? "enrolled" : "";
    let key = null;
    for (const t of texts) { key = K.asks(t); if (key !== null) break; }
    if (key === null) key = K.token(node.getAttribute("autocomplete"));
    if (key === null && node.localName === "textarea" && K.asks(last) === "letter") key = "letter";
    if (key === null && (!label || GENERIC.test(label))) key = K.byName(node.name) || K.byName(node.id) || K.byName(node.getAttribute("data-automation-id")) || (node.type === "email" ? "email" : node.type === "tel" ? "phone" : null);
    if (key === null && f.kind === "choice" && K.isSelf(f.own.map(choiceName))) key = "self";      // "Please check one of the boxes below"
    const t = plain(label), half = /^(start|end) (date )?(month|year)$/.exec(t);
    if (key === null && t === "type" && /phone|contact number|number to (contact|reach)/i.test(last)) return "phonetype";
    if (is(OTHER)) return "";
    if (half) return SOMEONE.test(where) && !SCHOOL.test(where) ? "" : half[1] === "start" ? "began" : "grad";
    if (is(SOMEONE)) return PERSON.has(key) || key === "start" || key === "until" || key === "finished" || !key ? "" : key;
    if (is(SCHOOL)) { if (SOONER.test(t)) return "began"; if (LATER.test(t)) return "grad"; if (/^(first|last) year attended/.test(t)) return t[0] === "f" ? "began" : "grad"; if (/^(city|state|country|where|street|zip|phone)$/.test(key) && /^(city|state|country|location|address|zip|phone)/.test(t) && (f.row || /school|universit|college|education/i.test(last))) return ""; }
    if (key === "full" && SIGNED.test(where)) return "";
    if (key === "phone" && /^(list|select)$/.test(f.kind)) return "code";                            // the list beside a number
    if (key === "where" && /^(select|choice|buttons)$/.test(f.kind) && t === "location") return "";      // which office, and not where you live
    if (key === "street" && f.kind === "text" && /\bcity\b.{0,24}\b(state|region|province|country)\b/i.test(f.help) && !/street/i.test(`${label} ${f.help}`)) return "where";      // "Address", and below it "Include your city, region, and country"
    return key;
  }

  // ---------- filling in ----------
  const native = { input: Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set, textarea: Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set };
  const send = (node, Kind, name, more) => node.dispatchEvent(new Kind(name, { bubbles: true, composed: true, ...more }));
  function type(node, value) {
    const key = value.slice(-1) || "Backspace";
    node.focus({ preventScroll: true });
    send(node, KeyboardEvent, "keydown", { key, cancelable: true });
    native[node.localName].call(node, value);
    send(node, InputEvent, "input", { inputType: "insertText", data: value });
    send(node, KeyboardEvent, "keyup", { key });
  }
  const hit = (node, key, keyCode) => send(node, KeyboardEvent, "keydown", { key, code: key, keyCode, cancelable: true });
  // One key after the other, for fields that listen to the keyboard and not to what stands in them.
  function keys(node, value) {
    node.focus({ preventScroll: true });
    for (const c of value) {
      const key = { key: c, code: "Digit" + c, keyCode: c.charCodeAt(0), cancelable: true }, put = native[node.localName];
      if (send(node, KeyboardEvent, "keydown", key) && send(node, InputEvent, "beforeinput", { inputType: "insertText", data: c, cancelable: true }) && put) { put.call(node, node.value + c); send(node, InputEvent, "input", { inputType: "insertText", data: c }); }
      send(node, KeyboardEvent, "keyup", key);
    }
  }
  function done(node) {
    send(node, Event, "change");
    if (node.getRootNode().activeElement === node) node.blur(); else { node.dispatchEvent(new FocusEvent("blur")); send(node, FocusEvent, "focusout"); }
  }
  function press(node) {
    const r = node.getBoundingClientRect(), at = { cancelable: true, button: 0, clientX: r.left + r.width / 2, clientY: r.top + r.height / 2 };
    send(node, PointerEvent, "pointerdown", { ...at, buttons: 1, pointerId: 1, pointerType: "mouse", isPrimary: true }); send(node, MouseEvent, "mousedown", { ...at, buttons: 1 });
    send(node, PointerEvent, "pointerup", { ...at, pointerId: 1, pointerType: "mouse", isPrimary: true }); send(node, MouseEvent, "mouseup", at);
    node.click();
  }
  // Resolves once the page has stopped changing for a moment, or after the longest time it may take.
  const quiet = (still, most) => new Promise(ready => {
    let soon; const end = () => { eye.disconnect(); clearTimeout(soon); clearTimeout(late); ready(); }, eye = new MutationObserver(() => { clearTimeout(soon); soon = setTimeout(end, still); }), late = setTimeout(end, most);
    eye.observe(document, { childList: true, subtree: true, attributes: true, characterData: true }); soon = setTimeout(end, still);
  });
  const focused = () => { let n = document.activeElement; while (n?.shadowRoot?.activeElement) n = n.shadowRoot.activeElement; return n; };
  const until = async (is, most) => { for (const end = Date.now() + most; ;) { const x = is(); if (x || Date.now() > end) return x; await wait(50); } };

  // ---------- lists that the page draws itself ----------
  const OPTION = "[role=option], [role=gridcell], [role=menuitemradio], [data-automation-id=promptOption], .ant-select-item-option, .select2-result-label, .select2-results__option, .chosen-results .active-result";
  const optionsNow = () => { const all = find(OPTION).filter(o => o.getAttribute("aria-disabled") !== "true" && !o.closest("[data-automation-id=selectedItemList]") && drawnAt(o)); return all.filter(o => !all.some(x => x !== o && o.contains(x))); };
  const frameOf = node => node.closest("[aria-haspopup=listbox]");
  function offered(node, old) {
    const ids = ["aria-controls", "aria-owns"].flatMap(a => [node, up(node), frameOf(node)].flatMap(n => (n?.getAttribute(a) || "").split(/\s+/))).filter(Boolean), lists = ids.map(id => node.getRootNode().getElementById?.(id) || document.getElementById(id)).filter(Boolean), now = optionsNow(), mine = now.filter(o => lists.some(l => holds(l, o)));
    const rows = mine.length ? mine : lists.filter(l => l.matches("[role=list]")).flatMap(l => [...l.querySelectorAll("[role=listitem]")]).filter(drawnAt);      // some call their answers "items"
    return rows.length ? rows : now.filter(o => !old.has(o));
  }
  const spot = node => { const frame = node.closest(DRAWN), face = frame && frame.querySelector(".select2-choice, .select2-selection, .chosen-single"); if (face) return face; if (seen(node, 8)) return node; for (let p = up(node), i = 0; p && i < 6; p = up(p), i++) if (seen(p, 16)) return p; return node; };
  const LOADING = /^(loading|searching|please wait)/i, BUSY = /^(loading|searching|please wait|no (options|results|matches|items|data)|type to search|start typing|please enter|nothing found).*/i;      // what a list says instead of an answer
  const open = node => (node.getAttribute("aria-expanded") ?? frameOf(node)?.getAttribute("aria-expanded")) === "true", nameOf = o => squeeze(o.getAttribute("aria-label")) || text(o) || squeeze(o.textContent);
  const folder = o => Boolean(o.closest("[data-uxi-multiselectlistitem-type=folder], [data-uxi-multiselectlistitem-hassidecharm=true]"));
  // Long lists draw only the rows in view. So read them from top to bottom, before one decides.
  async function readList(again) {
    const now = again(), names = now.map(nameOf); let pane = now[0] && up(now[0]);
    while (pane && pane !== document.body && !(pane.scrollHeight > pane.clientHeight + 8 && getComputedStyle(pane).overflowY !== "visible")) pane = up(pane);
    if (!pane || pane === document.body || now.reduce((sum, o) => sum + o.getBoundingClientRect().height, 0) > pane.scrollHeight * .7) return { names, row: async i => now[i] };
    const at = new Map(), high = pane.scrollHeight, to = async y => { pane.scrollTop = y; pane.dispatchEvent(new Event("scroll")); await wait(30); };
    for (let y = 0, i = 0; i < 90 && y < pane.scrollHeight && pane.scrollHeight < high * 2; i++, y += pane.clientHeight * .8) { await to(y); for (const o of again()) if (!at.has(nameOf(o))) at.set(nameOf(o), y); }
    const all = [...at.keys()];
    return { names: all, row: async i => { await to(at.get(all[i])); return until(() => again().find(o => nameOf(o) === all[i]), 800); } };
  }
  async function choose(f, which, query) {
    const { node } = f, old = new Set(optionsNow()), typed = node.localName === "input" && !node.readOnly, prompt = node.matches(PROMPT), now = () => offered(node, old).filter(o => !K.isEmpty(nameOf(o))), names = () => now().map(nameOf);
    const ready = most => { const end = Date.now() + most; return until(() => { const all = names(); return all.length && !BUSY.test(all[0]) ? "yes" : Date.now() > end && !(all.length && LOADING.test(all[0])) ? "no" : ""; }, 3500).then(x => x === "yes"); };
    // Takes the answer that fits. Workday keeps some in folders, such as "Job board" and in it "Handshake": it looks into the one that fits by its name first, and then into the others.
    async function take(depth = 0, chosen = false) {
      const list = await readList(now), at = which(list.names), best = at < 0 && chosen && list.names.length === 1 && !BUSY.test(list.names[0]) ? 0 : at;
      const go = async i => {
        const o = await list.row(i); if (!o) return false;
        const inner = folder(o), was = names().join(); press(o);
        if (!inner) { await quiet(80, 600); if (prompt) await until(() => shown(node), 1500); if (open(node)) { hit(node, "Escape", 27); await wait(60); } f.chose = list.names[i]; return true; }
        await until(() => names().join() !== was, 1500); await wait(60);
        if (depth < 2 && await take(depth + 1, i === at)) return true;
        const back = find("[data-automation-id=promptTitle] [role=button], [data-automation-widget=wd-popup] [aria-label=Back]")[0], here = names().join();
        if (back) press(back); else hit(node, "Escape", 27);
        await until(() => names().join() !== here, 1000); await wait(60);
        return false;
      };
      if (best >= 0 && await go(best)) return true;
      if (prompt && list.names.length < 20) for (let i = 0; i < list.names.length; i++) { const o = i === best ? null : await list.row(i); if (o && folder(o) && await go(i)) return true; }
      return false;
    }
    const ask = [query].flat().filter(Boolean), searches = prompt && ask.length && f.key !== "heard", were = new Set(find(TEXT).filter(n => seen(n)));      // where one heard of it, it has only folders
    let some = false, to = typed ? node : null;
    node.focus({ preventScroll: true }); await wait(15);      // the page has to notice the focus first, and only then does a press open the list
    // The first press can come too early: some lists are fetched only once the answer before them is known.
    for (let i = 0; i < 3 && !some; i++) { if (i && typed && ask.length) break; if (!open(node)) { if (i === 1) hit(node, "ArrowDown", 40); else press(typed ? spot(node) : node); } some = await ready(searches ? 0 : 500); }
    const cursor = focused(), its = cursor && cursor !== node && cursor.matches(TEXT) && !were.has(cursor);      // some bring a box of their own to search in, and put the cursor there
    if (its) to = cursor;
    if (some && !searches && !(its && ask.length) && (await quiet(60, 300), await take())) return true;
    for (const q of to ? ask : []) {
      const was = names().join();
      type(to, q);
      if (prompt) { await wait(150); hit(node, "Enter", 13); }
      await until(() => { if (prompt && shown(node)) return true; const all = names(); return all.length && all.join() !== was && !BUSY.test(all[0]) && which(all) >= 0; }, 3500);
      if (prompt && shown(node)) { f.chose = shown(node); return true; }      // a single match is taken at once
      if (await take()) return true;
      type(to, "");
    }
    if (its) hit(to, "Escape", 27);
    if (open(node)) { hit(node, "Escape", 27); await wait(60); if (open(node) && !typed) press(node); }
    done(node);
    return false;
  }

  // The states come only once a country is chosen. One that the page wrote in by itself, from a resume, doesn't count for that. So choose it again.
  async function country(f, me) {
    const all = scan().filter(x => x.key === "country"), c = all.find(x => x.in.join() === f.in.join()) || all[0]; if (!c || !f.node.isConnected) return;
    if (c.kind === "list") await choose(c, names => K.choose("country", names, me), "United States");
    else if (c.kind === "select" && c.filled()) { send(c.node, Event, "input"); done(c.node); }
    await quiet(200, 2500);
  }

  // ---------- files ----------
  const WHICH = [["letter", /cover|letter/i], ["transcript", /transcript|grade report|academic record/i], ["resume", /resum|résum|\bcv\b|curriculum/i]];
  function fileFor(f, count, me) {
    const names = s => WHICH.some(([, is]) => is.test(s)), own = [f.label, f.node.name, f.node.id].join(" "), t = names(own) ? own : [own, f.in[f.in.length - 1]].join(" ");
    if (/auto-?(fill|complet)|parse|import|pre-?fill|photo|picture|avatar|image/i.test(t)) return [];
    const asked = WHICH.filter(([, is]) => is.test(f.label) || is.test(`${f.node.name} ${f.node.id}`.replace(/[_-]/g, " ")) || t !== own && is.test(t)).map(([k]) => k);
    if (!asked.length && /additional|other|supporting|attachments?|documents?/i.test(own) && /transcript/i.test(before(f.node, f.own, true))) return ["transcript"];      // "Please add a transcript", and then a field for other files
    if (asked.includes("transcript") && /(?<!recent |new |college )\bgraduate\b|master'?s|law school/i.test(f.label) && !/undergrad/i.test(f.label) && !/^Master/.test(me.degree)) return [];      // "Transcript (graduate, if applicable)"
    return asked.length ? f.node.multiple ? asked : asked.slice(0, 1) : count === 1 && !/other|additional|portfolio|sample|certificat/i.test(t) ? ["resume"] : [];
  }
  const bytes = b64 => Uint8Array.from(atob(b64), c => c.charCodeAt(0));
  function attach(node, files) {
    const all = new DataTransfer(), takes = (node.accept || "").toLowerCase().split(",").map(t => t.trim().replace(/^\./, "")).filter(Boolean);
    for (const x of files) if (!takes.length || takes.some(t => t === "*/*" || t === "*" || t === x.name.split(".").pop().toLowerCase() || t === (x.type || "").toLowerCase() || t.endsWith("/*") && (x.type || "").startsWith(t.slice(0, -1)))) all.items.add(new File([bytes(x.b64)], x.name, { type: x.type }));
    if (!all.files.length) return false;
    node.files = all.files;
    send(node, Event, "input"); send(node, Event, "change");
    return true;
  }

  // ---------- one field ----------
  const phones = p => { const d = p.replace(/\D/g, "").replace(/^1(?=\d{10}$)/, ""); return [p, d, d.replace(/^(...)(...)(....)$/, "$1-$2-$3"), d.replace(/^(...)(...)(....)$/, "($1) $2-$3")]; };
  function suited(node, value, key) {
    const ok = v => (!(node.maxLength > 0) || v.length <= node.maxLength) && (!node.pattern || (() => { try { return new RegExp(`^(?:${node.pattern})$`, "v").test(v); } catch { return true; } })());
    return (key === "phone" ? phones(value) : key === "linkedin" || key === "site" ? [value, value.replace(/^https?:\/\//, "")] : [value]).find(ok) || "";
  }
  const QUESTION = /\?|^(why|what|how|describe|tell|explain|please|share|give|which|briefly|in \d+|list|summari[sz]e)\b/i;
  // An answer from "In your own words". Where it says [employer], the name of this one goes in. A question that names the employer asks the same as one that says "us".
  function words(f, { me, job }, strict) {
    const ask = job ? K.nameless(f.label, job.company).replace(/\[employer\]/g, "us") : f.label;
    const a = K.own(ask, me.answers, strict) || (!strict && /^(self)$/.test(K.meaning(plain(ask))) || !strict && /\b(relevant|previous|prior|work|professional|related|accounting|bookkeeping|tax|audit(ing)?|finance|internship|office) experience/i.test(f.label) && f.node.localName === "textarea" ? me.experience : "");
    return a && /\[employer\]/i.test(a) ? job ? a.replace(/\[employer\]/gi, job.company) : "" : a || "";
  }
  // Date fields that draw a calendar often take only one way of writing, and turn the rest into another day. So look at what has become of it, and try the next way.
  const MONTHLY = /^(start|until|grad|began)$/;
  async function date(node, want, first, state) {
    const [y, m, d] = want.split("-"), iso = [d ? want : `${y}-${m}`, `${y}-${m}-${d || "01"}`], us = [`${m}/${d || "01"}/${y}`, `${m}/${y}`], calendar = /flatpickr/i.test(node.className);
    for (const v of new Set([...(calendar ? iso : []), first, ...us, ...iso].filter(v => suited(node, v)))) {
      type(node, v);
      if (calendar) hit(node, "Enter", 13);      // closes the calendar, which would else read the field once more
      done(node); await wait(60);
      if (!node.isConnected) return [state, v];
      const is = K.monthIn(node.value), digits = s => s.replace(/\D/g, "");      // a box for "MM/YYYY" makes "09/0120" of "09/01/2025"
      if (squeeze(node.value) && (is ? is[0] === +y && is[1] === +m : digits(node.value) === digits(v))) return [state, node.value];
    }
    type(node, ""); done(node);
    return ["left"];
  }
  // Straight above it, or on the same line. In two columns, what comes before a field can belong to the other one.
  const above = (a, b) => { const x = a.box.getBoundingClientRect(), y = b.box.getBoundingClientRect(); return x.left < y.right && y.left < x.right || x.top < y.bottom && y.top < x.bottom; };
  // What a field with choices says now.
  const given = f => squeeze(f.kind === "select" ? f.node.selectedOptions[0]?.text : f.kind === "choice" ? f.own.filter(isOn).map(choiceName).join(", ") : f.kind === "list" ? shown(f.node) : f.kind === "buttons" ? pressed.get(f.node) || f.own.filter(isOn).map(n => n.textContent).join(", ") : "");
  // Each comes back as [what happened, what was put in]: "done", "check" when a person should read it once, "left" when it is theirs.
  async function one(f, data, count) {
    const [state, value] = await answer(f, data, count);
    return [state === "done" && K.LEGAL.has(f.key) ? "check" : state, value];
  }
  async function answer(f, data, count) {
    const { me } = data, { node, key, kind, label } = f, half = f.piece ? [0, 0, f.piece] : /\b(date|graduation|start|end) (year|month)$/.exec(plain(label)), hint = half ? (half[2] === "month" && (node.maxLength === 2 || /^mm?$/i.test(f.placeholder)) ? "mm" : half[2]) : [f.placeholder, label, node.pattern && /\\?\//.test(node.pattern) ? "mm/dd/yyyy" : "", /date|calendar/i.test(`${node.className} ${node.id} ${node.name}`) && node.localName === "input" && !/\bmm? ?[\/.-] ?(dd? ?[\/.-] ?)?yy/i.test(`${f.placeholder} ${label}`) ? "mm/dd/yyyy" : "", f.help].join(" ");
    // A required "If yes, please explain" after a "No" gets "N/A", and so does "If you selected Other" after another answer.
    const on = kind === "text" && f.need && (node.localName === "textarea" || node.type === "text") ? K.depends(label) : "";
    if (on) { const all = scan(), said = all.slice(0, Math.max(0, all.findIndex(x => x.node === node))).reverse().find(x => !K.depends(x.label)); if (said && said.filled() && above(said, f) && K.ruledOut(on, given(said))) { type(node, "N/A"); done(node); await wait(20); return squeeze(node.value) ? ["done", node.value] : ["left"]; } }
    if (key === "" || key === "before" && !K.aboutThem(label, data.job && data.job.company) || key === "office" && !K.there(label, data.job)) return ["left"];
    if (kind === "tick") { if (K.choose(key, ["Yes", "No"], me, label) !== 0) return ["left"]; node.click(); await wait(60); return [!node.isConnected || isOn(node) ? "done" : "left", "Yes"]; }
    if (kind === "file") { const files = fileFor(f, count, me).filter(k => legible(f, k)).map(k => data.files[k]).filter(Boolean); return files.length && attach(node, files) ? ["done", files.map(x => x.name).join(", ")] : ["left"]; }
    const fits = f => names => { const i = f.key ? K.choose(f.key, names, me, f.label) : -1; if (i >= 0) return i; const a = plain(words(f, data, true)); return a ? names.findIndex(n => plain(n) === a) : -1; }, which = fits(f);
    const lines = n => [...n.options].map(o => K.isEmpty(o.text) || o.disabled || o.index === 0 && lead(n) ? "" : o.text);
    if (kind === "select") {
      if (node.multiple || f.mates.some(m => m.kind === "select" && m.piece !== "day" && fits(m)(lines(m.node)) < 0)) return ["left"];      // a month without its year would be wrong: some pages then take this year
      if (key === "state" && [...node.options].every(o => K.isEmpty(o.text) || /\bcountry\b/i.test(o.text))) await country(f, me);
      const at = which(lines(node));
      if (at < 0) return ["left"];
      node.focus({ preventScroll: true }); node.selectedIndex = at; send(node, Event, "input"); done(node); if (node.nextElementSibling?.matches(".chosen-container")) send(node, Event, "chosen:updated");
      return ["done", node.options[at].text];
    }
    if (kind === "choice" || kind === "buttons") {
      const names = f.own.map(kind === "buttons" ? n => n.textContent : choiceName), at = which(names), theirs = kind === "choice" && preset(f);
      if (at < 0) return [theirs ? "check" : "left"];
      const n = f.own[at], real = n.localName === "input" ? null : n.querySelector("input[type=radio], input[type=checkbox]"); kind === "buttons" ? press(n) : (real && real.type === "radio" ? real : n).click(); pressed.set(node, names[at]);
      const on = () => !n.isConnected || isOn(n);
      if (kind === "choice" && !await until(on, 350)) { const l = real || n.labels?.[0] || up(n); if (l) l === real ? l.click() : press(l); if (!await until(on, 350)) return ["left"]; }
      return [theirs && at ? "check" : "done", names[at]];
    }
    if (kind === "list") {
      if (!(key && K.can(key, me)) && !words(f, data, true)) return ["left"];
      if (/^(street|address)$/.test(key) && node.localName === "input" && !node.readOnly) {      // it offers addresses, and most keep what one types
        const own = suited(node, K.write(key, me, hint), key);
        if (own) { type(node, own); await wait(60); done(node); await wait(250); if (squeeze(node.value) === own) return ["done", own]; }
      }
      if (key === "state" && /\bcountry\b/i.test(`${text(node)} ${node.placeholder || ""}`)) await country(f, me);
      const q = key ? K.search(key, me) : "", ok = await choose(f, which, key === "where" ? [[me.city, me.state].filter(Boolean).join(", "), me.city] : key === "city" ? [me.city, [me.city, me.state].filter(Boolean).join(", ")] : q);
      return ok ? ["done", f.chose] : ["left"];
    }
    if (kind === "parts") {
      if (!me[key] || !MONTHLY.test(key)) return ["left"];
      const [y, m, d] = me[key].split("-"), all = f.own.map(n => { const own = plain(n.getAttribute("aria-label")), t = /^(month|day|year)$/.test(own) ? own : `${n.getAttribute("data-automation-id")} ${own} ${n.placeholder} ${n.id}`.toLowerCase(); return /month|\bmm\b/.test(t) ? m : /day|\bdd\b/.test(t) ? d || "01" : /year|yyyy/.test(t) ? y : ""; });
      if (all.includes("")) return ["left"];
      for (const [i, n] of f.own.entries()) { keys(n, all[i]); await wait(20); if (part(n) !== +all[i] && native[n.localName]) type(n, all[i]); done(n); await wait(40); }
      return f.own.every((n, i) => part(n) === +all[i]) ? [!d && f.own.length > 2 ? "check" : "done", me[key]] : ["left"];
    }
    // Text. Whatever isn't known goes to the person, and so does an answer that wouldn't fit.
    let value = key === "letter" ? data.letter : key ? K.write(key, me, hint, node.type) : "", state = "done";
    if (key === "letter" || key === "resume") { if (node.localName !== "textarea") return ["left"]; if (key === "resume") value = me.resume; state = "check"; }
    if (!value && !key && QUESTION.test(label)) { value = words(f, data); state = "check"; }
    if (/^(grad|began)$/.test(key) && /^\d{4}-\d\d-01$|^\d\d[\/-]01[\/-]\d{4}$/.test(value)) state = "check";                // it wants a day, and only the month is known
    if (value && MONTHLY.test(key) && node.type === "text") return await date(node, me[key], value, state);
    if (key === "phone" && /^\s*\+1/.test(node.value)) value = "+1" + phones(value)[1];      // "+1" stands in the field already, and stays in front
    value = value && suited(node, value, key);
    if (!value) return ["left"];
    type(node, value);
    if (key === "where" || key === "city" || key === "school") await suggestion(f, which);
    done(node); await wait(20);
    return squeeze(node.value) ? [state, node.value] : ["left"];
  }
  // Some plain fields offer places as you type, and count only when one of them is taken.
  const SUGGESTED = ".dropdown-results > *, .dropdown-location, .pac-item, .ui-autocomplete li, .autocomplete-suggestion, .tt-suggestion, [class*=autocomplete] li, [class*=typeahead] li, [class*=suggestion] li";
  async function suggestion(f, which) {
    const { node } = f, old = new Set([...optionsNow(), ...find(SUGGESTED).filter(drawnAt)]), offers = node.getAttribute("autocomplete") === "off" || node.hasAttribute("aria-autocomplete") || node.hasAttribute("aria-controls") || /location|autocomplete|typeahead|suggest|lookup|places/i.test(`${node.className} ${node.id}`);
    if (!offers) return;
    const fit = () => { const now = [...optionsNow(), ...find(SUGGESTED).filter(drawnAt)].filter(n => !old.has(n)); return now.length && which(now.map(n => squeeze(n.textContent))) >= 0 ? now : null; };
    const near = around(f), asks = () => [...near.querySelectorAll("*")].some(n => !n.children.length && LOADING.test(squeeze(n.textContent)) && seen(n));
    const all = await until(fit, 1600) || asks() && await until(() => fit() || !asks() && "none", 8000);      // as long as the page says that it is looking
    if (all && all !== "none") { press(all[which(all.map(n => squeeze(n.textContent)))]); await wait(80); }
  }

  // Some forms ask about school only after one has pressed "Add". This presses it once, where no school is entered yet, and saves the entry when it is complete. It presses no other button by itself.
  const ADD = /^[+\s]*add( an?| your| new)?( education| school| degree)?( entry| entries| history| details| information)?[+\s]*$/i, SAVE = /^(save|update|done)( (the|this|your))?( (education|school|degree|entry|record|changes|details|history|information))*( \d+( of \d+)?)?$/i, added = new WeakSet();
  const CANCEL = /^(cancel|discard)( (the|this|your))?( (education|school|degree|entry|record|changes|edit|editing|details|history|information))*$/i;
  let entry = null, waiting = null;                          // the fields that "Add" brought, and the button that still has to be pressed for them
  const buttons = (root = null) => (root ? [...root.querySelectorAll("button, [role=button], input[type=button], input[type=submit]")] : find("button, [role=button], input[type=button]")).filter(b => !b.disabled && seen(b) && !b.closest(ELSEWHERE)), called = b => [squeeze(b.getAttribute("aria-label")), b.localName === "input" ? squeeze(b.value) : text(b)].filter(t => /[a-z]/i.test(t));
  const says = (names, is) => names.length > 0 && names.every(t => is.test(t));      // both what a person reads on it and what it is called
  async function addSchool(me) {
    if (!me.school || scan().some(f => f.key === "school")) return false;
    const all = heads();
    for (const b of buttons()) {
      const name = called(b), at = section(b, all, "");
      if (added.has(b) || !says(name, ADD) || b.type === "submit" && b.form) continue;
      if (!name.some(t => /education|school|degree/i.test(t)) && !/^(your )?(education|school|academic)/i.test(at[at.length - 1])) continue;
      let set = up(b); for (let i = 0; set && i < 6 && !(/education|school/i.test(text(set))); i++) set = up(set);
      if (set && text(set).toLowerCase().includes(me.school.toLowerCase())) return false;      // it is listed already
      const had = new Set(scan().map(f => f.node));
      added.add(b); press(b); await quiet(250, 2500);
      entry = scan().map(f => f.node).filter(n => !had.has(n));
      return true;
    }
    return false;
  }
  async function saveSchool() {
    const mine = (entry || []).filter(n => n.isConnected); entry = null;
    if (mine.length < 2) return;
    const fields = scan().filter(f => mine.includes(f.node)), own = fields.flatMap(f => f.own); if (!own.length) return;
    const whole = fields.some(f => f.key === "school" && f.filled()) && !fields.some(f => f.need && !f.filled());
    for (let p = common(own), i = 0; p && p !== document.body && i < 4 && !others(p, own); p = up(p), i++) {
      const b = [p, ...[...p.querySelectorAll("*")].map(n => n.shadowRoot).filter(Boolean)].flatMap(buttons).find((x, _, all) => says(called(x), SAVE) && (!(x.form && others(x.form, own)) || x.type === "button" && all.some(y => y !== x && says(called(y), CANCEL))));      // in a form with more in it, "Save" could mean all of it. With "Cancel" beside it, it means this entry
      if (b) { if (whole) { press(b); await quiet(250, 2500); } waiting = b; return; }
    }
  }

  // ---------- the whole form ----------
  const tried = new WeakSet(), ONCE = new Set("first last full phone street city state zip where linkedin site".split(" "));
  let busy = false;
  const isBusy = () => busy;
  // While a page reads the resume, it says so: a wheel that turns, "Parsing your resume…". Some empty afterwards whatever was filled in meanwhile.
  const WORKING = "[aria-busy=true], [role=progressbar], [class*=spinner i], [class*=loading i], [class*=pending i], [class*=uploading i], [class*=-working i]";
  const working = () => find(WORKING).filter(n => seen(n) && !(n.hasAttribute("aria-valuenow") && n.getAttribute("aria-valuenow") === (n.getAttribute("aria-valuemax") || "100")));
  const PACED = "[class*=ashby-application-form]";          // Ashby saves every answer by itself, and can lose one of two that come at the same time
  // data: { me, job, letter, files: { resume, transcript, letter: { name, type, b64 } }, was }. tell is called after each field, and with "reading" while the page works on the resume.
  // Some pages load again once they have the resume, and come back with what they read from it. So note hears beforehand what was still empty, and data.was brings that back: such a field isn't yours yet.
  const nameOfField = f => `${f.label || f.placeholder} (${f.kind})`;
  async function fill(data, tell = () => {}, note = () => {}) {
    const unread = new Set(data.was || []), had = new Set(scan().filter(f => f.filled() && !unread.has(nameOfField(f))).map(f => f.node)), me = { ...data.me, position: data.job ? data.job.title : "", employer: data.job ? data.job.company : "" };
    // Some pages write in where they think you are. Where they know nothing else about you, that is a guess and not your address.
    if (!scan().some(f => /^(first|last|full|email)$/.test(f.key) && f.filled())) for (const f of scan()) if (f.kind === "text" && /^(where|address|street|city|state|zip)$/.test(f.key) && !touched.has(f.node)) had.delete(f.node);
    const was = document.activeElement, idle = new Set(working()), twice = new WeakSet(), pace = find(PACED).length ? 600 : 0;
    const start = location.href, moved = () => location.href !== start;      // the address can be another job's now, so form.js has to ask first whose it is
    let out = [], uploads = false, patience = 15000;
    async function ready() {
      if (!uploads) return;
      const from = Date.now(), still = () => working().filter(n => !idle.has(n));
      if (!still().length) return;
      tell(null, "reading");
      await until(() => !still().length, patience);
      for (const n of still()) idle.add(n);                // it goes on turning, so it means something else
      patience -= Date.now() - from; await quiet(300, 2000);
    }
    const mine = f => /^(done|check)$/.test(f.state) && f.value && f.node.isConnected && !f.own.some(n => touched.has(n));
    const changed = f => !f.filled() || f.kind === "text" && f.node.value !== f.value || f.kind === "select" && f.node.selectedOptions[0]?.text !== f.value;
    busy = true;
    try {
      for (let round = 0; round < 7 && !moved(); round++) {
        const now = scan(), todo = now.filter(f => !tried.has(f.node)), count = now.filter(f => f.kind === "file").length, used = new Map(now.filter(f => tried.has(f.node) && f.filled()).map(f => [f.key, f.node]));
        if (!todo.length) { if (round || !await addSchool(me)) break; continue; }
        for (const files of [true, false]) {
          let sent = false;
          for (const f of todo.filter(x => (x.kind === "file") === files)) {
            if (!files) await ready();
            if (moved()) break;
            tried.add(f.node);
            if (!f.node.isConnected) continue;
            let result;
            if (f.filled() && (had.has(f.node) || touched.has(f.node) || f.kind !== "text" && !f.mates.length && !twice.has(f.node))) result = ["kept"];
            else if (ONCE.has(f.key) && used.has(f.key) && !/confirm|verify|re-?(enter|type)|again|repeat|\byour?\b|\blegal\b/i.test(f.label)) result = ["left"];      // a second name or phone in the same form is someone else's, unless it says "your legal first name" or "where are you located"
            else { if (files) await note(now.filter(x => !x.filled()).map(nameOfField)); result = await one(f, { ...data, me }, count); }
            if (result[0] !== "left") used.set(f.key, f.node);
            [f.state, f.value] = result; out.push(f); sent ||= files && f.state === "done"; tell(f);
            if (pace && !files && /^(done|check)$/.test(f.state)) await wait(pace);
          }
          if (sent) { uploads = true; await quiet(700, 4000); await ready(); }      // some read the resume now and write into the form themselves
        }
        await quiet(250, 1500);
        if (moved()) break;
        if (entry) await saveSchool();
        if (!round) await addSchool(me);
        await ready();
        // What the page has emptied or written over since, unless a person did. Once more, and then it is for the person.
        for (const f of out.filter(f => mine(f) && f.kind !== "file" && !twice.has(f.node) && changed(f))) { twice.add(f.node); tried.delete(f.node); out = out.filter(x => x !== f); }
      }
      await wait(60);
      for (const f of out) if (f.state === "done" && f.node.isConnected && !f.filled()) f.state = "left";
    } finally { busy = false; if (was && was !== document.body && was.isConnected) was.focus({ preventScroll: true }); }
    return out;
  }
  const again = () => { for (const f of scan()) if (!f.filled()) tried.delete(f.node); };
  const unsaved = () => Boolean(waiting && waiting.isConnected && seen(waiting));      // an entry for a school that still stands open
  return { MINE, unsaved, scan, fill, again, isBusy, seen, text, shown, choiceName, touched, tried, quiet, roots, find, wait };
})();
