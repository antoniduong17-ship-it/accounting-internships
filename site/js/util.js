// Small helpers that every part of the page uses.
export const $ = id => document.getElementById(id);

// Everything that comes from an employer goes in as text, never as HTML.
export function el(tag, props, ...kids) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === false || v == null) continue;
    if (k === "class") node.className = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (k === "value" || k === "checked" || k === "disabled" || k === "selected") node[k] = v;
    else node.setAttribute(k, v === true ? "" : v);
  }
  node.append(...kids.flat(9).filter(k => k != null && k !== false && k !== ""));
  return node;
}
// Swaps what is inside a node, leaving out what isn't there.
export const fill = (node, ...kids) => { node.replaceChildren(...kids.flat(9).filter(k => k != null && k !== false && k !== "")); return node; };
export function icon(name, cls) {
  const ns = "http://www.w3.org/2000/svg", svg = document.createElementNS(ns, "svg"), use = document.createElementNS(ns, "use");
  svg.setAttribute("class", "icon" + (cls ? " " + cls : "")); svg.setAttribute("aria-hidden", "true");
  use.setAttribute("href", "#i-" + name); svg.append(use);
  return svg;
}
// Colors and sizes that depend on the data are set from here, because the page allows no inline styles.
export const styled = (node, vars) => { for (const [k, v] of Object.entries(vars)) k.startsWith("--") ? node.style.setProperty(k, v) : node.style[k] = v; return node; };
export const sr = text => el("span", { class: "sr" }, text);
export const REPO = "https://github.com/antoniduong17-ship-it/accounting-internships";
export const isLink = url => /^https?:\/\//.test(url || "");           // a few small firms have no https
export const away = href => ({ href, target: "_blank", rel: "noopener noreferrer" });
export const plural = (n, word, many) => `${n.toLocaleString("en-US")} ${n === 1 ? word : many || word + "s"}`;
export const list = (items, last = "and") => items.length < 2 ? items.join("") : `${items.slice(0, -1).join(", ")}${items.length > 2 ? "," : ""} ${last} ${items[items.length - 1]}`;
export const cityOf = place => place.replace(/, [A-Z]{2}$/, "");
export const capital = s => s.charAt(0).toUpperCase() + s.slice(1);

// ---------- days ----------
export const HOUR = 36e5, DAY = 24 * HOUR;
export const localDay = s => { const [y, m, d] = s.split("-").map(Number); return new Date(y, m - 1, d || 1); };
export const today = () => { const d = new Date(); d.setHours(0, 0, 0, 0); return d; };
export const daysFrom = s => Math.round((localDay(s) - today()) / DAY);
export const isoDay = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
export function shortDate(s) {
  const d = localDay(s);
  // The year only when leaving it out could mislead.
  return d.toLocaleDateString("en-US", Math.abs(d - today()) > 300 * DAY ? { month: "short", year: "numeric" } : { month: "short", day: "numeric" });
}
export const monthYear = s => localDay(s).toLocaleDateString("en-US", { month: "long", year: "numeric" });
export const weekday = s => localDay(s).toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" });
export function dayText(s) {
  const d = -daysFrom(s);
  return d <= 0 ? "today" : d === 1 ? "yesterday" : d < 7 ? `${d} days ago` : shortDate(s);
}
export const leftText = n => n < 0 ? "closed" : n === 0 ? "today" : n === 1 ? "tomorrow" : `in ${n} days`;
export function ago(iso) {
  const min = Math.round((Date.now() - new Date(iso)) / 6e4);
  if (min < 1) return "just now";
  if (min < 60) return plural(min, "minute") + " ago";
  if (min < 48 * 60) return plural(Math.round(min / 60), "hour") + " ago";
  return plural(Math.round(min / 1440), "day") + " ago";
}

// A short stand-in for a posting's long id, for links.
export function shortId(id) {
  let h = 2166136261;
  for (let i = 0; i < id.length; i++) h = Math.imul(h ^ id.charCodeAt(i), 16777619);
  return (h >>> 0).toString(36);
}

// ---------- what this browser remembers ----------
// set() says whether it worked: some browsers let a page remember nothing.
export const store = {
  get(key, fallback) { try { return JSON.parse(localStorage.getItem("ai:" + key)) ?? fallback; } catch { return fallback; } },
  set(key, value) { try { localStorage.setItem("ai:" + key, JSON.stringify(value)); return true; } catch { return false; } },
};

// ---------- where the keyboard is ----------
export const seen = n => Boolean(n) && n.getClientRects().length > 0 && getComputedStyle(n).visibility === "visible" && !n.closest("[inert]") && !folded(n);
// Some browsers still give a size to what a closed <details> holds.
const folded = n => { const box = n.closest("details:not([open])"); return Boolean(box) && !n.closest("summary"); };
export const byKey = key => key ? [...document.querySelectorAll(`[data-key="${CSS.escape(key)}"]`)].find(seen) || null : null;
let settle = () => {};
export const onUndo = f => { settle = f; };          // called with the key of the button that the focus should go back to

// ---------- messages at the bottom of the screen ----------
let timer;
export function toast(text, label, action, back) {
  clearTimeout(timer);
  const box = $("toast");
  (document.querySelector("dialog[open]") || document.body).append(box);           // an open window covers what lies outside it
  box.hidden = false;
  fill(box, el("span", null, text), label && el("button", { type: "button", onclick: () => { box.hidden = true; action(); settle(back); } }, label));
  timer = setTimeout(() => { const held = box.contains(document.activeElement); box.hidden = true; if (held) settle(back); }, 7000);
}
export async function copy(text, done) {
  try { await navigator.clipboard.writeText(text); toast(done); return true; }
  catch { prompt("Copy this:", text); return false; }
}

// ---------- files ----------
export function saveFile(text, name, type) {
  const url = URL.createObjectURL(new Blob([text], { type })), a = el("a", { href: url, download: name });
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1e4);
}
export function saveCalendar(events, name) {
  const safe = s => String(s).replace(/[\\;,]/g, "\\$&").replace(/\s*\n\s*/g, "\\n"), stamp = new Date().toISOString().replace(/[-:]|\.\d+/g, "");
  const lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Accounting internships//EN", ...events.flatMap(e => [
    "BEGIN:VEVENT", `UID:${shortId(e.title + e.day)}@accounting-internships`, "DTSTAMP:" + stamp, "DTSTART;VALUE=DATE:" + e.day.replace(/-/g, ""),
    "SUMMARY:" + safe(e.title), ...(e.url ? ["URL:" + e.url] : []), "DESCRIPTION:" + safe([e.text, e.url].filter(Boolean).join("\n")), "TRANSP:TRANSPARENT",
    ...(e.warn ? ["BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:" + safe(e.title), `TRIGGER:-P${e.warn}D`, "END:VALARM"] : []), "END:VEVENT"]), "END:VCALENDAR"];
  saveFile(lines.map(l => l.replace(/(.{70})(?=.)/gu, "$1\r\n ")).join("\r\n") + "\r\n", name + ".ics", "text/calendar");
}

// ---------- windows ----------
export function openDialog(node) {
  if (node.open) return;
  node.showModal ? node.showModal() : node.setAttribute("open", "");
  document.body.classList.add("behind");
}
export function closeDialog(node) { node.close ? node.close() : node.removeAttribute("open"); }
for (const d of document.querySelectorAll("dialog")) {
  d.addEventListener("close", () => { if (!document.querySelector("dialog[open]")) document.body.classList.remove("behind"); if (d.contains($("toast"))) document.body.append($("toast")); });
  // A click outside it, or on a close button. Marking text and letting go outside isn't such a click.
  let from = null;
  d.addEventListener("pointerdown", e => { from = e.target; });
  d.addEventListener("click", e => { if (e.target === d && from === d || e.target.closest("[data-close]")) closeDialog(d); from = null; });
}
