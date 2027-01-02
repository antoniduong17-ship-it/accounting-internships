// Reads a resume, a PDF or a Word file, here in the browser: its text, and the facts in it that forms ask for. It is fetched only when someone adds a file.
const latin = bytes => { let s = ""; for (let i = 0; i < bytes.length; i += 32768) s += String.fromCharCode(...bytes.subarray(i, i + 32768)); return s; };
async function inflate(bytes, kind) {
  const reader = new Blob([bytes]).stream().pipeThrough(new DecompressionStream(kind)).getReader(), parts = [];
  try { for (let r; !(r = await reader.read()).done;) parts.push(r.value); } catch { /* something after the end, or a fault. What came before it is good */ }
  return new Uint8Array(await new Blob(parts).arrayBuffer());
}

// ---------- PDF: its values ----------
// A name is a text that begins with a slash, a text is { s }, a reference to another object is { r }.
const SPACE = /[\0\t\n\f\r ]/, END = /[\0\t\n\f\r ()<>[\]{}/%]/, ESCAPED = { n: "\n", r: "\r", t: "\t", b: "\b", f: "\f" };
function value(s, i) {
  for (;;) { while (i < s.length && SPACE.test(s[i])) i++; if (s[i] !== "%") break; while (i < s.length && !/[\r\n]/.test(s[i])) i++; }
  const c = s[i];
  if (c === undefined) return [undefined, i];
  if (c === "<" && s[i + 1] === "<") {
    const out = {};
    for (i += 2; ;) { const [k, a] = value(s, i); if (k === undefined || k.op === ">>") return [out, a]; const [v, b] = value(s, a); if (v === undefined || v && v.op === ">>") return [out, b]; if (typeof k === "string") out[k.slice(1)] = v; i = b; }
  }
  if (c === ">" && s[i + 1] === ">") return [{ op: ">>" }, i + 2];
  if (c === "[") { const out = []; for (i++; ;) { const [v, a] = value(s, i); if (v === undefined || v && v.op === "]") return [out, a]; out.push(v); i = a; } }
  if (c === "(") {
    let out = "", deep = 1;
    for (i++; i < s.length; i++) {
      const x = s[i];
      if (x === "\\") { const n = s[++i], oct = /^[0-7]{1,3}/.exec(s.slice(i, i + 3)); if (oct) { out += String.fromCharCode(parseInt(oct[0], 8) & 255); i += oct[0].length - 1; } else if (n === "\r" && s[i + 1] === "\n") i++; else if (n !== "\n" && n !== "\r") out += ESCAPED[n] || n; }
      else if (x === "(") { deep++; out += x; } else if (x === ")") { if (!--deep) break; out += x; } else out += x;
    }
    return [{ s: out }, i + 1];
  }
  if (c === "<") { const end = s.indexOf(">", i), hex = s.slice(i + 1, end).replace(/[^0-9a-f]/gi, ""); let out = ""; for (let k = 0; k < hex.length; k += 2) out += String.fromCharCode(parseInt(hex.slice(k, k + 2).padEnd(2, "0"), 16)); return [{ s: out }, end < 0 ? s.length : end + 1]; }
  if (/[\]{})>]/.test(c)) return [{ op: c }, i + 1];
  let e = i + 1; while (e < s.length && !END.test(s[e])) e++;
  const word = s.slice(i, e);
  if (c === "/") return [word.replace(/#([0-9a-f]{2})/gi, (_, h) => String.fromCharCode(parseInt(h, 16))), e];
  if (/^[+-]?(\d+\.?\d*|\.\d+)/.test(word)) { const ref = /^\d+$/.test(word) && /^[\0\t\n\f\r ]+\d+[\0\t\n\f\r ]+R(?![\w])/.exec(s.slice(e, e + 24)); return ref ? [{ r: +word }, e + ref[0].length] : [parseFloat(word), e]; }
  return [word === "true" ? true : word === "false" ? false : word === "null" ? null : { op: word }, e];
}

// ---------- PDF: its objects ----------
async function objects(bytes) {
  const s = latin(bytes), all = new Map(), find = /(\d+)[\0\t\n\f\r ]+\d+[\0\t\n\f\r ]+obj\b/g, packed = [];
  for (let m; (m = find.exec(s));) {
    const [v, at] = value(s, find.lastIndex), o = { v, at: m.index };
    const open = /^[\0\t\n\f\r ]*stream(\r\n|\n|\r)/.exec(s.slice(at, at + 40));
    if (open) {
      const from = at + open[0].length, long = typeof v.Length === "number" && /^\s*endstream/.test(s.slice(from + v.Length, from + v.Length + 14)) ? from + v.Length : s.indexOf("endstream", from);
      o.raw = bytes.subarray(from, long < 0 ? bytes.length : long); find.lastIndex = long < 0 ? s.length : long;
      if (v.Type === "/ObjStm") packed.push(o);
    } else find.lastIndex = at;
    all.set(+m[1], o);
  }
  const get = x => { for (let n = 0; x && x.r !== undefined && n < 9; n++) x = (all.get(x.r) || {}).v; return x; };
  const stream = async x => {
    const o = x && x.r !== undefined ? all.get(x.r) : null;
    if (!o || !o.raw) return null;
    const how = [get(o.v.Filter)].flat().filter(Boolean).map(get);
    if (how.some(f => f !== "/FlateDecode" && f !== "/Fl")) return null;             // pictures, mostly
    let out = o.raw; for (const _ of how) out = await inflate(out, "deflate");
    return latin(out);
  };
  for (const o of packed) {
    all.set(-1, o); const t = await stream({ r: -1 }); all.delete(-1); if (!t) continue;
    const head = t.slice(0, o.v.First).trim().split(/\s+/).map(Number);
    for (let i = 0; i + 1 < head.length; i += 2) if (!((all.get(head[i]) || {}).at > o.at)) all.set(head[i], { v: value(t, o.v.First + head[i + 1])[0], at: o.at });
  }
  return { all, get, stream, locked: /\/Encrypt[\0\t\n\f\r ]+\d+[\0\t\n\f\r ]+\d+[\0\t\n\f\r ]+R/.test(s.slice(-4096)) || [...all.values()].some(o => o.v && o.v.Type === "/XRef" && o.v.Encrypt) };
}

// ---------- PDF: its letters ----------
const NAMES = { space: " ", period: ".", comma: ",", colon: ":", semicolon: ";", hyphen: "-", minus: "-", endash: "–", emdash: "—", bullet: "•", periodcentered: "·", slash: "/", backslash: "\\", parenleft: "(", parenright: ")", bracketleft: "[", bracketright: "]", at: "@", ampersand: "&", percent: "%", dollar: "$", numbersign: "#", plus: "+", equal: "=", asterisk: "*", underscore: "_", bar: "|", quotesingle: "'", quoteright: "’", quoteleft: "‘", quotedbl: '"', quotedblleft: "“", quotedblright: "”", exclam: "!", question: "?", tilde: "~", asciitilde: "~", fi: "fi", fl: "fl", ff: "ff", ffi: "ffi", ffl: "ffl", eacute: "é", egrave: "è", aacute: "á", oacute: "ó", iacute: "í", uacute: "ú", ntilde: "ñ", ccedilla: "ç", adieresis: "ä", odieresis: "ö", udieresis: "ü", zero: "0", one: "1", two: "2", three: "3", four: "4", five: "5", six: "6", seven: "7", eight: "8", nine: "9" };
const named = g => NAMES[g] || (/^[A-Za-z]$/.test(g) ? g : /^uni[0-9A-F]{4}$/.test(g) ? String.fromCharCode(parseInt(g.slice(3), 16)) : "");
const wide = s => { let n = 0; for (const c of s) n = n * 256 + c.charCodeAt(0); return n; }, utf16 = s => { let out = ""; for (let i = 0; i + 1 < s.length; i += 2) out += String.fromCharCode(s.charCodeAt(i) * 256 + s.charCodeAt(i + 1)); return s.length === 1 ? s : out; };
async function font(f, { get, stream }) {
  const map = new Map(), wides = new Map(), two = f.Subtype === "/Type0", cmap = f.ToUnicode && await stream(f.ToUnicode);
  let size = two ? 2 : 1, usual = two ? 1 : .5;
  if (two) {
    const d = get((get(f.DescendantFonts) || [])[0]) || {}, w = get(d.W) || []; usual = (get(d.DW) ?? 1000) / 1000;
    for (let i = 0; i < w.length;) { const a = get(w[i]), b = get(w[i + 1]); if (Array.isArray(b)) { b.forEach((x, k) => wides.set(a + k, get(x) / 1000)); i += 2; } else { for (let k = a; k <= b && k - a < 70000; k++) wides.set(k, get(w[i + 2]) / 1000); i += 3; } }
  } else {
    (get(f.Widths) || []).forEach((x, k) => wides.set((get(f.FirstChar) || 0) + k, get(x) / (f.Subtype === "/Type3" ? 1 / (get(f.FontMatrix) || [.001])[0] : 1000)));
    const ansi = new TextDecoder("windows-1252"), mac = new TextDecoder("macintosh"), e = get(f.Encoding), base = e === "/MacRomanEncoding" || e && e.BaseEncoding === "/MacRomanEncoding" ? mac : ansi;
    for (let i = 32; i < 256; i++) map.set(i, base.decode(new Uint8Array([i])));
    let at = 0; for (const x of (e && get(e.Differences)) || []) if (typeof x === "number") at = x; else { const t = named(String(x).slice(1)); if (t) map.set(at, t); at++; }
  }
  if (cmap) {
    const area = /begincodespacerange([\s\S]*?)endcodespacerange/.exec(cmap); if (area && two) size = (/<([0-9a-f\s]+)>/i.exec(area[1]) || ["", "0000"])[1].replace(/\s/g, "").length / 2 || 2;
    for (const [, kind, body] of cmap.matchAll(/beginbf(char|range)([\s\S]*?)endbf/g)) for (let i = 0; ;) {
      const [a, p] = value(body, i); if (a === undefined) break;
      const [b, q] = value(body, p); if (kind === "char") { if (b && b.s !== undefined) map.set(wide(a.s), utf16(b.s)); i = q; continue; }
      const [c, r] = value(body, q); i = r; if (!c) break;
      const from = wide(a.s), to = Math.min(wide(b.s), from + 65535);
      for (let k = from; k <= to; k++) { const t = Array.isArray(c) ? utf16((c[k - from] || { s: "" }).s) : utf16(c.s); map.set(k, Array.isArray(c) ? t : t.slice(0, -1) + String.fromCharCode(t.charCodeAt(t.length - 1) + k - from)); }
    }
  }
  return s => { const out = []; for (let i = 0; i < s.length; i += size) { const code = wide(s.slice(i, i + size)); out.push([map.get(code) ?? "", wides.get(code) ?? usual, size === 1 && code === 32]); } return out; };
}

// ---------- PDF: its pages ----------
const times = (a, b) => [a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3], a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3], a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5]];
async function drawn(code, resources, base, doc, fonts, put, deep = 0) {
  const { get } = doc, mine = get((resources || {}).Font) || {}, things = get((resources || {}).XObject) || {};
  let now = { m: base, tc: 0, tw: 0, tz: 1, tl: 0, size: 1, rise: 0, read: null }, kept = [], tm = [1, 0, 0, 1, 0, 0], line = tm, args = [];
  const show = s => { if (!now.read) return; for (const [t, w, blank] of now.read(s)) { const a = times([now.size * now.tz, 0, 0, now.size, 0, now.rise], times(tm, now.m)), step = (w * now.size + now.tc + (blank ? now.tw : 0)) * now.tz; put(t, a[4], a[5], a[4] + w * a[0], a[5] + w * a[1], Math.hypot(a[2], a[3])); tm = times([1, 0, 0, 1, step, 0], tm); } };
  const next = (x, y) => { line = times([1, 0, 0, 1, x, y], line); tm = line; };
  for (let i = 0; ;) {
    const [v, at] = value(code, i); if (v === undefined) return; i = at;
    if (!v || v.op === undefined) { args.push(v); continue; }
    const [a, b, c] = args, n = args.map(Number);
    switch (v.op) {
      case "q": kept.push({ ...now }); break; case "Q": now = kept.pop() || now; break; case "cm": if (args.length === 6) now.m = times(n, now.m); break;
      case "BT": tm = line = [1, 0, 0, 1, 0, 0]; break; case "Tc": now.tc = a; break; case "Tw": now.tw = a; break; case "Tz": now.tz = a / 100; break; case "TL": now.tl = a; break; case "Ts": now.rise = a; break;
      case "Tf": { const f = mine[String(a).slice(1)], id = f && f.r !== undefined ? f.r : f; if (f && !fonts.has(id)) fonts.set(id, await font(get(f), doc)); now = { ...now, size: b, read: fonts.get(id) || null }; break; }
      case "Td": next(a, b); break; case "TD": now.tl = -b; next(a, b); break; case "Tm": if (args.length === 6) tm = line = n; break; case "T*": next(0, -now.tl); break;
      case "Tj": if (a) show(a.s); break; case "'": next(0, -now.tl); if (a) show(a.s); break; case '"': now.tw = a; now.tc = b; next(0, -now.tl); if (c) show(c.s); break;
      case "TJ": for (const x of a || []) if (typeof x === "number") tm = times([1, 0, 0, 1, -x / 1000 * now.size * now.tz, 0], tm); else if (x && x.s !== undefined) show(x.s); break;
      case "Do": { const ref = things[String(a).slice(1)], x = get(ref); if (x && x.Subtype === "/Form" && deep < 5) { const t = await doc.stream(ref); if (t) await drawn(t, get(x.Resources) || resources, times(get(x.Matrix) || [1, 0, 0, 1, 0, 0], now.m), doc, fonts, put, deep + 1); } break; }
      case "ID": { const end = code.slice(i).search(/\sEI(?=\s)/); i = end < 0 ? code.length : i + end + 3; break; }
    }
    args = [];
  }
}
async function readPdf(bytes) {
  const doc = await objects(bytes), { all, get } = doc, pages = [], links = [], fonts = new Map();
  if (doc.locked) return { text: "", links, locked: true };
  const walk = (ref, inherited, deep) => { const p = get(ref); if (!p || deep > 30) return; const own = { ...inherited, ...(p.Resources ? { Resources: p.Resources } : {}) }; if (p.Kids) for (const k of get(p.Kids) || []) walk(k, own, deep + 1); else if (p.Type === "/Page" || p.Contents) pages.push({ ...own, ...p }); };
  const root = [...all.values()].filter(o => o.v && o.v.Type === "/Catalog").pop(); if (root) walk(root.v.Pages, {}, 0);
  if (!pages.length) for (const o of all.values()) if (o.v && o.v.Type === "/Page") pages.push(o.v);
  let text = "";
  for (const p of pages.slice(0, 12)) {
    let last = null;
    const put = (t, x, y, x2, y2, size) => {
      if (last) { if (Math.abs(y - last.y) > .5 * Math.max(size, last.size) || x < last.x - size * 3) text += "\n"; else if (x - last.x > .115 * size && !/\s$/.test(text) && t !== " ") text += x - last.x > 3 * size ? "  " : " "; }
      text += t; last = { x: x2, y: y2, size };
    };
    const parts = []; const c = get(p.Contents); for (const ref of Array.isArray(c) ? c : [p.Contents]) parts.push(await doc.stream(ref) || "");
    await drawn(parts.join("\n"), get(p.Resources), [1, 0, 0, 1, 0, 0], doc, fonts, put);
    text += "\n";
    for (const a of get(p.Annots) || []) { const u = get((get((get(a) || {}).A) || {}).URI); if (u && u.s) links.push(u.s); }
  }
  return { text, links };
}

// ---------- Word ----------
async function readWord(bytes) {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength), links = []; let end = bytes.length - 22;
  while (end >= 0 && view.getUint32(end, true) !== 0x06054b50) end--;
  if (end < 0) return { text: "", links };
  const parts = new Map();
  for (let n = view.getUint16(end + 10, true), i = view.getUint32(end + 16, true); n > 0 && view.getUint32(i, true) === 0x02014b50; n--) {
    const method = view.getUint16(i + 10, true), size = view.getUint32(i + 20, true), name = latin(bytes.subarray(i + 46, i + 46 + view.getUint16(i + 28, true))), at = view.getUint32(i + 42, true);
    if (/^word\/(document|header\d*)\.xml$|^word\/_rels\/document\.xml\.rels$/.test(name)) { const from = at + 30 + view.getUint16(at + 26, true) + view.getUint16(at + 28, true), raw = bytes.subarray(from, from + size); parts.set(name, new TextDecoder().decode(method === 8 ? await inflate(raw, "deflate-raw") : raw)); }
    i += 46 + view.getUint16(i + 28, true) + view.getUint16(i + 30, true) + view.getUint16(i + 32, true);
  }
  const read = xml => [...new DOMParser().parseFromString(xml, "application/xml").getElementsByTagName("w:p")].map(p => [...p.getElementsByTagName("*")].map(n => n.nodeName === "w:t" ? n.textContent : n.nodeName === "w:tab" && n.parentNode.nodeName === "w:r" ? "  " : n.nodeName === "w:br" ? "\n" : "").join("")).join("\n");
  for (const m of (parts.get("word/_rels/document.xml.rels") || "").matchAll(/Target="(https?:[^"]+|mailto:[^"]+)"/g)) links.push(m[1].replace(/&amp;/g, "&"));
  return { text: [...parts].filter(([n]) => /\/(document|header\d*)\.xml$/.test(n)).sort(([a]) => a.includes("header") ? -1 : 1).map(([, x]) => read(x)).join("\n"), links };
}

export async function readFile(name, buffer) {
  const bytes = new Uint8Array(buffer);
  try {
    const got = latin(bytes.subarray(0, 1024)).includes("%PDF-") ? await readPdf(bytes) : /\.docx$/i.test(name) ? await readWord(bytes) : /\.txt$/i.test(name) ? { text: new TextDecoder().decode(bytes), links: [] } : null;
    return got && { ...got, text: tidy(got.text) };
  } catch (e) { console.warn("The file couldn't be read.", e); return { text: "", links: [] }; }
}
const tidy = t => t.replace(/\u00ad/g, "-").normalize("NFKC").replace(/[\u0000-\u0008\u000b-\u001f\u200b-\u200d\ufeff\ue000-\uf8ff]/g, "").replace(/[^\S\n]{3,}/g, "  ").replace(/ +\n/g, "\n").replace(/\n{3,}/g, "\n\n").trim();

// ---------- what it says ----------
const MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split(" ");
const month = s => { const m = /([a-z]{3})[a-z]*\.?,? ?(20\d\d)/i.exec(s) || null, n = /\b(\d{1,2})\/(20\d\d)\b/.exec(s); const i = m ? MONTHS.indexOf(m[1].toLowerCase()) : n ? n[1] - 1 : -1; return i >= 0 && i < 12 ? `${(m || n)[2]}-${String(i + 1).padStart(2, "0")}` : ""; };
const DATE = "(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\\.?,? ?20\\d\\d|\\b\\d{1,2}/20\\d\\d", PROPER = "[A-Z][\\w.&'’-]*";
// Only what it says clearly. Whatever is missing stays empty, for its owner to fill in.
export function facts(text, links = []) {
  const top = text.split("\n").map(l => l.trim()).filter(Boolean).slice(0, 8), flat = text.replace(/\s+/g, " "), all = `${flat} ${links.join(" ")}`, out = {}, first = (re, from = flat) => (re.exec(from) || [])[1] || "";
  out.email = first(/([\w.+-]+@[\w-]+(?:\.[\w-]+)+)/, all).replace(/\.$/, "");
  const phone = /(?:\+?1[ .-]{0,2})?\(?(\d{3})\)?[ .-]{0,2}(\d{3})[ .-](\d{4})\b/.exec(top.join(" ")) || /(?:\+?1[ .-]{0,2})?\(?(\d{3})\)?[ .-]{0,2}(\d{3})[ .-](\d{4})\b/.exec(flat); out.phone = phone ? `(${phone[1]}) ${phone[2]}-${phone[3]}` : "";
  const linked = first(/linkedin\.com\/in\/([\w%-]+)/i, all); out.linkedin = linked ? `https://www.linkedin.com/in/${linked}` : "";
  const gpa = first(/\bG\.?P\.?A\.?\b[^\d\n]{0,14}([0-4]\.\d{1,2})\b/i) || first(/\b([0-4]\.\d{1,2})(?: ?\/ ?4(?:\.0+)?)? (?:cumulative |overall |major )?G\.?P\.?A/i); out.gpa = Number(gpa) > 1 ? gpa : "";
  const line = text.split("\n").map(l => l.trim()).find(l => /\b(University|College|Institute of)\b/.test(l) && !/high school|secondary|prep(aratory)? /i.test(l)) || "";
  out.school = first(new RegExp(`((?:${PROPER} (?:of |at |and |& )?){0,5}(?:University|College|Institute)(?: (?:of|at) ${PROPER}(?:(?:,? | at | and )${PROPER}){0,3})?)`), line.replace(/  .*/, "")).replace(/,? (Boston|New York|Chicago|[A-Z]{2})$/, (x, c) => /^(New York|Chicago|Boston)$/.test(c) && /(of|at) (New York|Chicago|Boston)$/.test(x) ? x : "").trim();
  out.grad = month(first(new RegExp(`(?:expected|anticipated|graduat\\w*|candidate|class of)[^.•]{0,45}?(${DATE})`, "i"))) || (() => { const near = first(/((?:Bachelor|B\.?S\.?|B\.?A\.?|BBA)\b.{0,200})/); const at = [...near.matchAll(new RegExp(DATE, "gi"))].map(m => month(m[0])).filter(Boolean).sort(); return at.length ? at[at.length - 1] : ""; })();
  const field = first(/Bachelor of [A-Z][\w ]{2,40}? ?\(([^)]{3,60})\)/) + " " + first(/(?:Bachelor of [A-Z]\w+(?: [A-Z]\w+)*|B\.?S\.?(?:B\.?A\.?)?|B\.?A\.?|BBA)(?:,| in| with| -|:| –)+ (?:a )?(?:major(?:ing)? in |concentrations? in |dual major in )?([A-Z][A-Za-z&, ]{3,60})/) + " " + first(/\b(?:major|concentration)s?(?: in|:)? ([A-Z][A-Za-z& ]{3,40})/i);
  out.major = /account/i.test(field) ? "Accounting" : ""; out.degree = /Bachelor of Science|\bB\.?S\.?(?:\b|,| in)/.test(flat) ? "Bachelor of Science" : /Bachelor of Business Administration|\bBBA\b/.test(flat) ? "Bachelor of Business Administration" : /Bachelor of Arts|\bB\.A\./.test(flat) ? "Bachelor of Arts" : /\bAssociate(?:'s)? (?:degree|of|in)/i.test(flat) ? "Associate degree" : "";
  const place = /(?:^|[|•·,] ?|  )((?:[A-Z][A-Za-z.']+ ){0,2}[A-Z][A-Za-z.']+), ?([A-Z]{2})(?:,? (\d{5}))?\b/.exec(top.slice(0, 5).join(" | ")); if (place) Object.assign(out, { city: place[1].trim(), state: place[2], zip: place[3] || "" });
  const who = (top[0] || "").split(/ {2,}|[|•·,]/)[0].trim().split(/\s+/); if (who.length > 1 && who.length < 5 && who.every(w => /^[\p{Lu}][\p{L}.'’-]*$/u.test(w)) && !/resume|curriculum|vitae/i.test(top[0])) { const nice = w => /^[\p{Lu}'’-]{3,}$/u.test(w) ? w[0] + w.slice(1).toLowerCase() : w; out.first = nice(who[0]); out.last = nice(who[who.length - 1]); }
  return Object.fromEntries(Object.entries(out).filter(([, v]) => v));
}
