// A map of Greater Boston, New York City and Chicago, drawn on one canvas, with real buttons for the places.
// It needs map.css and geo.json. No libraries.
//
//   import {makeMap} from "./map.js";
//   const map = makeMap(box, {geo, trains, towns, onPlace, onTown, noun, describe, gestures});
//
//   geo        geo.json, parsed            trains   trains.json, parsed (may be left out: the map then has no Boston lines)
//   towns      towns.json, parsed          onPlace  (place, marker) when a marker is chosen
//   onTown     (town) when someone picks a town on the map as their own
//   noun       () => ["employer", "employers"]: what the numbers count, asked each time they are written out.
//              Left out, they count openings. Call setMarkers after a change, so that the markers' names follow.
//   describe   (place, marker) => a line more for the marker's tooltip
//   gestures   "map": one finger or the wheel moves the map. "page": those scroll the page, and the map takes
//              two fingers, or the wheel with Ctrl held (which is also what a trackpad's pinch sends).
//
//   map.show(area, {animate})      "boston", "mass", "nyc" or "chicago"
//   map.setMarkers(list)           [{place: "Boston, MA", area: "boston", n: 23, on: false, zip: "02110"}]
//                                  Returns the ones it has no position for ("Massachusetts"), so the page can say so.
//   map.setHome(town or null)      map.setRoute(legs or null, trains)      trains.track(leg) gives [[lat, lon], ...]
//   map.focus(places or null, {padding, animate})      map.setPadding({top, right, bottom, left})
//   map.point(places or null)      makes these places' markers stand out for a moment, without moving anything
//   map.setGestures("page" or "map")      map.restyle() after changing colors by hand      map.destroy()
//   map.names() lists what is written on the map right now
//   map.view() tells what is on screen: {area, lat, lon, scale} with scale in pixels per kilometre. map.view({lat, lon, scale}) goes there.

const RAD = Math.PI / 180, EARTH = 6371.0088, MILE = 1.609344, SVG = "http://www.w3.org/2000/svg";
// The flat map is a Mercator map whose unit is one kilometre at the latitude of the three cities.
const GRIP = EARTH * Math.cos(41.9 * RAD);
const flatX = lon => lon * RAD * GRIP;
const flatY = lat => -Math.log(Math.tan(Math.PI / 4 + lat * RAD / 2)) * GRIP;
const lonOf = x => x / GRIP / RAD;
const latOf = y => (2 * Math.atan(Math.exp(-y / GRIP)) - Math.PI / 2) / RAD;
const unitsPerKm = lat => Math.cos(41.9 * RAD) / Math.cos(lat * RAD);
const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
const ease = t => t < .5 ? 4 * t * t * t : 1 - (2 - 2 * t) ** 3 / 2;

/** Miles in a straight line between two [lat, lon] points. */
function miles(a, b) {
  const h = Math.sin((b[0] - a[0]) * RAD / 2) ** 2 + Math.cos(a[0] * RAD) * Math.cos(b[0] * RAD) * Math.sin((b[1] - a[1]) * RAD / 2) ** 2;
  return 2 * EARTH / MILE * Math.asin(Math.sqrt(h));
}

// What each area shows when nothing else is asked for, and how far one can go: west, south, east, north.
const AREAS = {
  boston: {sheet: "boston", box: [-71.47, 42.055, -70.74, 42.715]},
  mass: {sheet: "boston", box: [-73.53, 41.22, -69.9, 42.9]},
  nyc: {sheet: "nyc", box: [-74.262, 40.492, -73.696, 40.92]},
  chicago: {sheet: "chicago", box: [-87.945, 41.64, -87.515, 42.028]},
};
const EDGES = {boston: [-73.6, 41.1, -69.7, 43.05], nyc: [-74.5, 40.3, -73.45, 41.1], chicago: [-88.2, 41.4, -87.1, 42.3]};
const NEAREST = 150;                                   // the closest zoom, in pixels per kilometre

/* ---------- geography ---------- */

// geo.json keeps coordinates as steps on a grid, written with 91 characters that need no escaping. ~ ends a line, } closes it.
const CODE = new Uint8Array(128);
for (let c = 32, n = 0; c < 125; c++) if (c !== 34 && c !== 92) CODE[c] = n++;

/** Calls each(numbers, closed) for every line in the text. */
function unpack(text, each) {
  let i = 0, list = [];
  const digit = () => CODE[text.charCodeAt(i++)];
  while (i < text.length) {
    const c = text.charCodeAt(i);
    if (c === 126 || c === 125) { each(list, c === 125); list = []; i++; continue; }
    let v = digit();
    if (v === 90) v = 33210 + ((digit() * 91 + digit()) * 91 + digit()) * 91 + digit();
    else if (v > 85) v = 86 + ((v - 86) * 91 + digit()) * 91 + digit();
    list.push(v & 1 ? -(v + 1) / 2 : v / 2);
  }
}

// Finer lines than the screen can show are thinned: at each level, points closer together than this are left out (kilometres).
const LEVELS = [0, .03, .07, .15, .35, .9, 2.5, 7, 18];
const levelFor = k => { let i = LEVELS.length - 1; while (i && LEVELS[i] * k > .55) i--; return i; };

class Arc {
  constructor(points, start, end) {
    this.points = points; this.start = start; this.end = end; this.thin = [];
    let w = Infinity, n = Infinity, e = -Infinity, s = -Infinity;
    for (let i = 0; i < points.length; i += 2) {
      if (points[i] < w) w = points[i]; if (points[i] > e) e = points[i];
      if (points[i + 1] < n) n = points[i + 1]; if (points[i + 1] > s) s = points[i + 1];
    }
    this.box = [w, n, e, s]; this.size = Math.max(e - w, s - n);
  }
  at(level) {
    if (!level) return this.points;
    if (this.thin[level]) return this.thin[level];
    const p = this.points, d2 = LEVELS[level] ** 2, out = [p[0], p[1]], last = p.length - 2;
    for (let i = 2, x = p[0], y = p[1]; i < last; i += 2) {
      if ((p[i] - x) ** 2 + (p[i + 1] - y) ** 2 >= d2) { x = p[i]; y = p[i + 1]; out.push(x, y); }
    }
    out.push(p[last], p[last + 1]);
    return this.thin[level] = out;
  }
}

/** Joins arcs end to end into closed outlines. parts: [arc, backwards]. */
function outlines(parts) {
  const from = new Map(), used = new Set(), rings = [];
  for (const p of parts) { const k = p[1] ? p[0].end : p[0].start; if (from.has(k)) from.get(k).push(p); else from.set(k, [p]); }
  for (const first of parts) {
    const ring = [];
    for (let p = first; p && !used.has(p);) { used.add(p); ring.push(p); p = (from.get(p[1] ? p[0].start : p[0].end) || []).find(q => !used.has(q)); }
    if (ring.length) rings.push(ring);
  }
  return rings;
}

function addOutlines(path, rings, level) {
  for (const ring of rings) {
    if (ring.length === 1 && ring[0][0].size < LEVELS[level] * 1.6) continue;
    let first = true;
    for (const [arc, back] of ring) {
      const p = arc.at(level), n = p.length;
      if (first) { path.moveTo(p[back ? n - 2 : 0], p[back ? n - 1 : 1]); first = false; }
      if (back) for (let i = n - 4; i >= 0; i -= 2) path.lineTo(p[i], p[i + 1]);
      else for (let i = 2; i < n; i += 2) path.lineTo(p[i], p[i + 1]);
    }
    path.closePath();
  }
}

function addLines(path, arcs, level) {
  for (const arc of arcs) {
    if (arc.start === arc.end && arc.size < LEVELS[level] * 1.6) continue;
    const p = arc.at(level); path.moveTo(p[0], p[1]);
    for (let i = 2; i < p.length; i += 2) path.lineTo(p[i], p[i + 1]);
  }
}

/** One map's shapes. Everything is measured from its own middle, so the numbers stay small and exact. */
function openSheet(raw) {
  const [lon, lat] = raw.o, [ulon, ulat] = raw.u, x0 = flatX(lon), y0 = flatY(lat), arcs = [];
  let gx = 0, gy = 0;
  unpack(raw.arcs, (list, closed) => {
    const n = list.length, points = new Float32Array(n + (closed ? 2 : 0)); let start, end;
    for (let i = 0; i < n; i += 2) {
      gx += list[i]; gy += list[i + 1]; end = (gx + 4194304) * 8388608 + gy + 4194304; if (!i) start = end;
      points[i] = flatX(lon + gx * ulon) - x0; points[i + 1] = flatY(lat + gy * ulat) - y0;
    }
    if (closed) { points[n] = points[0]; points[n + 1] = points[1]; end = start; }
    arcs.push(new Arc(points, start, end));
  });
  const [nb, nc, no = 0, ns = 0] = raw.kinds, sheet = {x: x0, y: y0, cache: new Map(), names: raw.names || [""]};
  sheet.borders = arcs.slice(0, nb); sheet.coast = arcs.slice(nb, nb + nc); sheet.outer = arcs.slice(nb + nc, nb + nc + no);
  const offshore = arcs.slice(nb + nc + no, nb + nc + no + ns);
  if (!raw.sides) { sheet.rings = {land: outlines(sheet.coast.map(a => [a, false]))}; return sheet; }

  // Which piece of land lies on each side: two for a border, one for a shore. Land is on the left.
  const side = i => CODE[raw.sides.charCodeAt(2 * i)] * 91 + CODE[raw.sides.charCodeAt(2 * i + 1)];
  const lands = sheet.names.map(name => ({name, parts: []})), main = [], rest = [];
  const give = (i, arc, back) => { lands[i].parts.push([arc, back]); };
  sheet.borders.forEach((a, i) => {
    const l = side(2 * i), r = side(2 * i + 1); give(l, a, false); give(r, a, true);
    if (!sheet.names[l] !== !sheet.names[r]) { (sheet.names[l] ? main : rest).push([a, false]); (sheet.names[l] ? rest : main).push([a, true]); }
  });
  [...sheet.coast, ...sheet.outer].forEach((a, i) => { const l = side(2 * nb + i); give(l, a, false); (sheet.names[l] ? main : rest).push([a, false]); });
  for (const land of lands) {
    land.box = [Infinity, Infinity, -Infinity, -Infinity];
    for (const [a] of land.parts) for (let i = 0; i < 4; i++) land.box[i] = (i < 2 ? Math.min : Math.max)(land.box[i], a.box[i]);
  }
  sheet.lands = lands.filter(l => l.name);
  sheet.rings = {land: outlines(main), other: outlines(rest), region: outlines([...sheet.outer, ...offshore].map(a => [a, false]))};
  return sheet;
}

/** The town at a point of the flat map, or null on water and outside. */
function landAt(sheet, x, y) {
  x -= sheet.x; y -= sheet.y;
  for (const land of sheet.lands) {
    const b = land.box; if (x < b[0] || x > b[2] || y < b[1] || y > b[3]) continue;
    let inside = false;
    for (const [{points: p, box}] of land.parts) {
      if (y < box[1] || y > box[3] || x > box[2]) continue;
      for (let i = 2; i < p.length; i += 2) {
        const ay = p[i - 1], by = p[i + 1];
        if ((ay > y) !== (by > y) && x < (p[i] - p[i - 2]) * (y - ay) / (by - ay) + p[i - 2]) inside = !inside;
      }
    }
    if (inside) return land;
  }
  return null;
}

/* ---------- train lines ---------- */

/** Google's encoded polyline with five decimals, as [lat, lon] pairs. */
function polyline(text) {
  const out = []; let i = 0, lat = 0, lon = 0;
  const step = () => { let r = 0, s = 0, b; do { b = text.charCodeAt(i++) - 63; r |= (b & 31) << s; s += 5; } while (b > 31); return r & 1 ? ~(r >> 1) : r >> 1; };
  while (i < text.length) { lat += step(); lon += step(); out.push([lat / 1e5, lon / 1e5]); }
  return out;
}

/** Boston's lines from trains.json: one path for each color, commuter rail first so that the subway lies on top. */
function bostonLines(trains, sheet) {
  const groups = new Map(), stations = new Map();
  for (const line of trains && trains.lines || []) {
    const key = line.kind + line.color;
    if (!groups.has(key)) groups.set(key, {color: line.color, rail: line.kind === "rail", tracks: []});
    for (const b of line.branches) {
      groups.get(key).tracks.push({p: Float32Array.from(polyline(b.path).flatMap(([lat, lon]) => [flatX(lon) - sheet.x, flatY(lat) - sheet.y]))});
      for (const s of b.stops) {
        const at = trains.stations[s]; if (!at) continue;
        if (!stations.has(s)) stations.set(s, {name: at[0], x: flatX(at[2]), y: flatY(at[1]), color: line.color, rail: true});
        const st = stations.get(s); if (line.kind !== "rail" && st.rail) { st.rail = false; st.color = line.color; }
      }
    }
  }
  return {lines: [...groups.values()].sort((a, b) => b.rail - a.rail), stations: [...stations.values()]};
}

/** New York's and Chicago's lines from geo.json. The third number of each point is the lane, in quarters: colors that share a route run side by side. */
function cityLines(raw, sheet) {
  const X = gx => flatX(raw.o[0] + gx * raw.u[0]), Y = gy => flatY(raw.o[1] + gy * raw.u[1]), stations = [];
  const lines = (raw.lines || []).map(([, color, text]) => {
    const tracks = []; let gx = 0, gy = 0;
    unpack(text, list => {
      const n = list.length / 3, p = new Float32Array(2 * n), lane = new Float32Array(n);
      for (let i = 0; i < n; i++) { gx += list[3 * i]; gy += list[3 * i + 1]; p[2 * i] = X(gx) - sheet.x; p[2 * i + 1] = Y(gy) - sheet.y; lane[i] = list[3 * i + 2] / 4; }
      tracks.push({p, side: lane.some(v => v) ? sideways(p, lane) : null});
    });
    return {color, rail: false, tracks};
  });
  let gx = 0, gy = 0;
  unpack(raw.stops || "", list => { for (let i = 0; i < list.length; i += 2) stations.push({x: X(gx += list[i]), y: Y(gy += list[i + 1])}); });
  return {lines, stations};
}

/** For each point, the way to step aside for its lane. */
function sideways(p, lane) {
  const n = lane.length, out = new Float32Array(2 * n);
  const unit = (i, j) => { const dx = p[2 * j] - p[2 * i], dy = p[2 * j + 1] - p[2 * i + 1], d = Math.hypot(dx, dy) || 1; return [dx / d, dy / d]; };
  for (let i = 0; i < n; i++) {
    const a = unit(Math.max(0, i - 1), i || 1), b = i < n - 1 ? unit(i, i + 1) : a;
    let x = a[0] + b[0], y = a[1] + b[1]; const d = Math.hypot(x, y) || 1; x /= d; y /= d;
    const stretch = Math.min(1.6, 1 / Math.max(.3, x * a[0] + y * a[1]));      // keeps the distance even around a bend
    out[2 * i] = y * lane[i] * stretch; out[2 * i + 1] = -x * lane[i] * stretch;
  }
  return out;
}

/** Adds a track to a path with its corners rounded. round: how round, step: points closer together are left out (both in kilometres).
    side and aside: where lines share a route, which way and how far this one steps aside. */
function trace(path, p, round, step, side, aside) {
  const last = p.length - 2, X = i => side ? p[i] + side[i] * aside : p[i], Y = i => side ? p[i + 1] + side[i + 1] * aside : p[i + 1];
  let ax = X(0), ay = Y(0), bx = ax, by = ay, corner = false; path.moveTo(ax, ay);
  for (let i = 2; i <= last; i += 2) {                 // a: the corner before, b: this corner, c: the one ahead
    const cx = X(i), cy = Y(i); if (i < last && Math.abs(cx - bx) + Math.abs(cy - by) < step) continue;
    if (corner) {
      const ux = bx - ax, uy = by - ay, vx = cx - bx, vy = cy - by, u = Math.hypot(ux, uy) || 1, v = Math.hypot(vx, vy) || 1;
      if (Math.abs(ux * vy - uy * vx) < .03 * u * v && ux * vx + uy * vy > 0) path.lineTo(bx, by);
      else {
        const s = Math.min(round / u, .5), t = Math.min(round / v, .5);
        path.lineTo(bx - ux * s, by - uy * s); path.quadraticCurveTo(bx, by, bx + vx * t, by + vy * t);
      }
      ax = bx; ay = by;
    }
    bx = cx; by = cy; corner = true;
  }
  path.lineTo(bx, by);
}

/* ---------- colors ---------- */

const hex = c => [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16));
const css = c => `rgb(${c.map(v => Math.round(v)).join(" ")})`;
const mix = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t);
const light = c => { const [r, g, b] = c.map(v => (v /= 255) <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4); return .2126 * r + .7152 * g + .0722 * b; };
const contrast = (a, b) => { const x = light(a), y = light(b); return (Math.max(x, y) + .05) / (Math.min(x, y) + .05); };

/* ---------- the map ---------- */

function el(tag, name, parent, text) {
  const e = document.createElement(tag); if (name) e.className = name; if (text !== undefined) e.textContent = text;
  if (tag === "button") e.type = "button"; if (parent) parent.append(e); return e;
}
function icon(d, box = "0 0 20 20") {
  const s = document.createElementNS(SVG, "svg"), p = document.createElementNS(SVG, "path");
  s.setAttribute("viewBox", box); s.setAttribute("aria-hidden", "true"); p.setAttribute("d", d); s.append(p); return s;
}
const capital = s => s[0].toUpperCase() + s.slice(1);
const bare = place => place.replace(/, [A-Z]{2}$/, "");
const entries = v => Array.isArray(v) ? v : [];
const five = zip => String(zip || "").slice(0, 5);

export function makeMap(box, options) {
  const {geo, trains, towns = {}, onPlace, onTown, noun, describe} = options;
  let gestures = "map";
  /** "1 opening", "3 employers", "no openings": the page says what is being counted. */
  const count = n => { const [one, many] = (typeof noun === "function" ? noun() : noun) || ["opening", "openings"]; return `${n || "no"} ${n === 1 ? one : many}`; };

  /* ----- the page elements ----- */
  box.classList.add("tm");
  const canvas = el("canvas", "tm-canvas", box); canvas.setAttribute("aria-hidden", "true");
  const marks = el("div", "tm-marks", box); marks.setAttribute("role", "group"); marks.setAttribute("aria-label", "Places on the map");
  const tip = el("div", "tm-tip", box); tip.id = "tm-tip-" + Math.random().toString(36).slice(2, 8); tip.setAttribute("role", "tooltip"); tip.hidden = true;
  const hint = el("div", "tm-hint", box); el("p", "", hint, "Use two fingers to move the map"); hint.setAttribute("aria-hidden", "true");
  const scale = el("div", "tm-scale", box), scaleText = el("span", "", scale), scaleBar = el("i", "", scale); scale.setAttribute("aria-hidden", "true");
  const tools = el("div", "tm-tools", box);
  const tool = (label, d, act) => { const b = el("button", "", tools); b.setAttribute("aria-label", label); b.title = label; b.append(icon(d)); b.addEventListener("click", act); };
  tool("Zoom in", "M10 4v12M4 10h12", () => zoomBy(2)); tool("Zoom out", "M4 10h12", () => zoomBy(.5));
  tool("Show the whole area", "M4 8V4h4M12 4h4v4M16 12v4h-4M8 16H4v-4", () => { closeCard(); goal = {type: "area"}; frameGoal(true); });
  let card = null;

  /* ----- what is drawn ----- */
  const g = canvas.getContext("2d"), base = document.createElement("canvas"), bg = base.getContext("2d");
  let W = 0, H = 0, dpr = 1, small = false, C = {}, dark = false, family = "sans-serif", dead = false;
  const sheets = {}, networks = {}, view = {x: 0, y: 0, k: 10}, padding = {top: 0, right: 0, bottom: 0, left: 0};
  let ground = null, area = "boston", home = null, route = null, hover = null, dim = 0, dimTo = 0;
  let goal = {type: "area"};                           // what the view was last asked to show; null once the reader has moved the map
  let markers = [], labels = [], kept = [], pin = null, size = 1, pointed = null, fixtures = [], toolBox = null;
  const still = matchMedia("(prefers-reduced-motion: reduce)"), night = matchMedia("(prefers-color-scheme: dark)"), coarse = matchMedia("(pointer: coarse)");

  const sheetOf = name => sheets[name] || (sheets[name] = openSheet(geo.maps[name]));
  const networkOf = name => networks[name] || (networks[name] = name === "boston" ? bostonLines(trains, sheetOf(name)) : cityLines(geo.maps[name], sheetOf(name)));
  const here = () => AREAS[area].sheet;
  const toScreen = (x, y) => [(x - view.x) * view.k + W / 2, (y - view.y) * view.k + H / 2];
  const toFlat = (sx, sy) => [(sx - W / 2) / view.k + view.x, (sy - H / 2) / view.k + view.y];
  const sharp = v => Math.round(v * dpr) / dpr;        // whole device pixels keep pictures sharp

  /** Where a place is: [x, y] on the flat map, or null. */
  function locate(place, zip) {
    const p = zip && geo.zips[five(zip)] || geo.places[place] || (place.endsWith(", MA") ? towns[place.slice(0, -4)] : null) || towns[place];
    return p ? [flatX(p[1]), flatY(p[0])] : null;
  }

  /** Where the buttons and the scale are, so that no name hides behind them. */
  function measure() {
    const rect = (n, more) => [n.offsetLeft - more, n.offsetTop - more, n.offsetLeft + n.offsetWidth + more, n.offsetTop + n.offsetHeight + more], s = rect(scale, 5);
    s[2] = Math.max(s[2], s[0] + 104); toolBox = tools.offsetWidth ? rect(tools, 6) : null; fixtures = toolBox ? [toolBox, s] : [s]; stale = true;
  }

  /* ----- colors and type ----- */
  const NAMES = ["sea", "shore", "shallow", "coast", "land", "other", "border", "state", "ink", "soft", "faint", "water", "casing", "boston", "mass", "nyc", "chicago"];
  function restyle() {
    const s = getComputedStyle(box); family = s.fontFamily; C = {};
    for (const n of NAMES) { g.fillStyle = "#888888"; g.fillStyle = s.getPropertyValue("--map-" + n).trim(); C[n] = g.fillStyle; }
    dark = light(hex(C.land)) < .2;
    sprites.clear(); baseKey = ""; stale = true; wake();
  }
  /** A line's own color, moved only as far as it takes to be seen on this land. quiet mixes it into the land a little. */
  function lineColor(color, quiet) {
    const land = hex(C.land); let c = hex(color.length === 7 ? color : "#888888");
    for (let i = 0; i < 20 && contrast(c, land) < (dark ? 3.6 : 1.65); i++) c = mix(c, dark ? [255, 255, 255] : [0, 0, 0], .07);
    return css(mix(c, land, quiet));
  }

  /* ----- the ground: everything that only changes with the zoom. Kept as a picture, so moving the map costs almost nothing. ----- */
  let baseKey = "", baseView = null, baseCost = 0, baseTime = 0, margin = 0, slow = false;

  function pathFor(sheet, kind, level) {
    const key = kind + level; let p = sheet.cache.get(key);
    if (!p) {
      p = new Path2D(); if (sheet.rings[kind]) addOutlines(p, sheet.rings[kind], level); else addLines(p, sheet[kind], level);
      sheet.cache.set(key, p);
    }
    return p;
  }

  function paint(c, v, w, h) {
    const k = v.k, level = levelFor(k), px = 1 / k;
    const on = s => c.setTransform(k * dpr, 0, 0, k * dpr, ((s.x - v.x) * k + w / 2) * dpr, ((s.y - v.y) * k + h / 2) * dpr);
    const stroke = (s, kind, color, width) => { c.strokeStyle = color; c.lineWidth = width * px; c.stroke(pathFor(s, kind, level)); };
    const fill = (s, kind, color) => { c.fillStyle = color; c.fill(pathFor(s, kind, level)); };
    c.setTransform(1, 0, 0, 1, 0, 0); c.lineJoin = c.lineCap = "round"; c.fillStyle = C.sea; c.fillRect(0, 0, c.canvas.width, c.canvas.height);

    ground = ground || openSheet(geo.base); on(ground);
    stroke(ground, "coast", C.shallow, 9); stroke(ground, "coast", C.shore, 4); fill(ground, "land", C.other); stroke(ground, "coast", C.coast, .7);
    stroke(ground, "borders", C.state, .8);

    const wide = w * px / 2, tall = h * px / 2;
    for (const name in geo.maps) {
      const near = geo.maps[name].o, reach = name === "boston" ? 260 : 130;
      if (Math.abs(flatX(near[0]) - v.x) > wide + reach || Math.abs(flatY(near[1]) - v.y) > tall + reach) continue;
      const s = sheetOf(name); on(s);
      fill(s, "region", C.sea);
      stroke(s, "coast", C.shallow, 9); stroke(s, "coast", C.shore, 4);
      if (s.rings.other.length) { fill(s, "other", C.other); stroke(s, "outer", C.other, 1.6); }
      fill(s, "land", C.land); stroke(s, "coast", C.coast, .7);
      const strong = clamp((k - 2) / 5, .35, 1);
      c.globalAlpha = strong; stroke(s, "borders", name === "boston" ? C.border : C.state, name === "boston" ? .9 : 1); c.globalAlpha = 1;
      if (!s.rings.other.length) stroke(s, "outer", C.state, 1.2);
      if (k > 1.6) drawLines(c, s, networkOf(name), v, wide, tall);
    }
    c.setTransform(1, 0, 0, 1, 0, 0);
  }

  const quiet = () => 1 - .6 * Math.round(dim * 6) / 6;     // everything else steps back while a trip is shown
  function drawLines(c, s, net, v, wide, tall) {
    const k = v.k, grow = clamp((k / 10) ** .3, .62, 1.7), px = 1 / k, near = clamp((k - 1.6) / 2, 0, 1) * quiet();
    c.globalAlpha = near;
    for (const line of net.lines) {
      const w = (line.rail ? 1.9 : 2.9) * grow, path = new Path2D(); for (const {p, side} of line.tracks) trace(path, p, 12 * px, .5 * px, side, w * px);
      c.strokeStyle = lineColor(line.color, line.rail ? .3 : .12); c.lineWidth = w * px; c.stroke(path);
    }
    const named = s === sheets.boston, from = named ? 13 : 15;
    if (k > from) {
      const zoom = clamp(k / 26, .8, 1.7); c.globalAlpha = clamp((k - from) / 5, 0, 1) * quiet();
      for (const st of net.stations) {
        if (Math.abs(st.x - v.x) > wide || Math.abs(st.y - v.y) > tall) continue;
        c.beginPath(); c.arc(st.x - s.x, st.y - s.y, (named ? st.rail ? 1.9 : 2.1 : 1.7) * zoom * px, 0, 7); c.fillStyle = C.land; c.fill();
        c.strokeStyle = named ? lineColor(st.color, st.rail ? .2 : 0) : C.soft; c.lineWidth = (named ? 1.3 : 1.1) * Math.min(zoom, 1.5) * px; c.stroke();
      }
    }
    c.globalAlpha = 1;
  }

  function drawGround(now, go) {
    const key = [W, H, dpr, quiet()].join();
    const dx = baseView ? (view.x - baseView.x) * view.k : 0, dy = baseView ? (view.y - baseView.y) * view.k : 0, zoomed = !baseView || baseView.k !== view.k;
    if (key !== baseKey || zoomed || Math.abs(dx) > margin || Math.abs(dy) > margin) {
      // On a slow phone the picture is stretched while the map zooms, and drawn anew a few times a second.
      const r = baseView ? view.k / baseView.k : 0, fits = key === baseKey && r > .75 && r < 2.4 && Math.abs(dx) < margin * r + W * (r - 1) / 2 && Math.abs(dy) < margin * r + H * (r - 1) / 2;
      if (!(go && fits && slow && now - baseTime < 130)) {
        margin = go && zoomed ? 32 : Math.round(clamp(Math.min(W, H) * .3, 64, 220)); while (margin > 32 && (W + 2 * margin) * (H + 2 * margin) * dpr * dpr > 16e6) margin -= 16;
        const w = W + 2 * margin, h = H + 2 * margin, t = performance.now();
        if (base.width !== Math.round(w * dpr) || base.height !== Math.round(h * dpr)) { base.width = Math.round(w * dpr); base.height = Math.round(h * dpr); }
        baseView = {x: view.x, y: view.y, k: view.k}; paint(bg, baseView, w, h); baseKey = key; baseTime = now; baseCost = performance.now() - t; paints++;
        if (go && baseCost > 12) slow = true;
      }
    }
    const r = view.k / baseView.k, w = (W + 2 * margin) * r, h = (H + 2 * margin) * r;
    let x = (baseView.x - view.x) * view.k + W / 2 - w / 2, y = (baseView.y - view.y) * view.k + H / 2 - h / 2; if (r === 1) { x = sharp(x); y = sharp(y); }
    g.setTransform(dpr, 0, 0, dpr, 0, 0); g.drawImage(base, x, y, w, h);
  }

  /* ----- names ----- */
  // weight, size, color, spacing in ems, italic, capitals
  const STYLES = {
    home: [750, 13.5, "ink", 0], mark: [650, 13, "ink", 0], on: [760, 13.5, "ink", 0], city: [560, 12, "soft", 0], town: [470, 11.5, "soft", 0],
    borough: [640, 11.5, "soft", .14, false, true], hood: [470, 11, "soft", 0], station: [520, 10.5, "faint", 0], stop: [680, 12, "ink", 0], ring: [560, 10.5, "soft", .02],
    sea: [480, 12.5, "water", .1, true], bigsea: [480, 15, "water", .18, true],
  };
  const sprites = new Map(); let drawn = 0;

  /** A name as a small picture, so that drawing it again is quick. */
  function sprite(text, style, turn = 0) {
    const key = style + "|" + turn + "|" + text; let s = sprites.get(key); if (s) return s; drawn++;
    if (sprites.size > 600) for (const old of [...sprites.keys()].slice(0, 200)) sprites.delete(old);
    const [weight, plain, color, space, slanted, caps] = STYLES[style], size = plain * (small ? .95 : 1), c = document.createElement("canvas"), x = c.getContext("2d"), halo = style.endsWith("sea") ? 0 : 3.2;
    const font = `${slanted ? "italic " : ""}${weight} ${size}px ${family}`, rows = (caps ? text.toUpperCase() : text).split("\n"), gap = space * size, line = size * (gap ? 1.35 : 1.22);
    x.font = font;
    const wide = rows.map(r => gap ? [...r].reduce((n, ch) => n + x.measureText(ch).width + gap, -gap) : x.measureText(r).width);
    const w = Math.max(...wide), h = line * rows.length, a = turn * RAD, cos = Math.abs(Math.cos(a)), sin = Math.abs(Math.sin(a)), bw = w * cos + h * sin, bh = w * sin + h * cos, pad = 3;
    c.width = Math.ceil((bw + 2 * pad) * dpr); c.height = Math.ceil((bh + 2 * pad) * dpr);
    x.scale(dpr, dpr); x.translate((bw + 2 * pad) / 2, (bh + 2 * pad) / 2); x.rotate(a); x.font = font; x.textBaseline = "alphabetic"; x.lineJoin = "round";
    x.strokeStyle = C.casing; x.lineWidth = halo; x.fillStyle = C[color];
    for (const how of halo ? ["strokeText", "fillText"] : ["fillText"]) rows.forEach((r, i) => {
      const y = -h / 2 + line * i + size * .95; let at = -wide[i] / 2;
      if (gap) for (const ch of r) { x[how](ch, at, y); at += x.measureText(ch).width + gap; } else x[how](r, at, y);
    });
    s = {image: c, w: bw, h: bh, long: w, pad, dw: c.width / dpr, dh: c.height / dpr}; sprites.set(key, s); return s;
  }

  const label = (text, style, x, y, more) => Object.assign({text, style, x, y, min: 0, max: Infinity, now: null, old: null}, more);
  const people = new Map(geo.maps.boston.names.map((n, i) => [n, CODE[geo.maps.boston.size.charCodeAt(i)]]));      // on a log scale: 62 is about 50,000

  /** Every name that could be shown, the most important first. */
  function listLabels() {
    const before = new Map(labels.map(l => [l.id, l])), out = [], sheet = here(), raw = geo.maps[sheet], used = new Set(), local = home && sheet === "boston";
    const add = (id, l) => { const was = before.get(id); if (was && was.style === l.style && was.text === l.text) { l.now = was.now; l.old = was.old; } l.id = id; out.push(l); };
    const mine = markers.filter(m => m.sheet === sheet && !m.gone && (m.n || m.on)), times = {};
    for (const m of mine) times[m.place] = (times[m.place] || 0) + 1;
    // First the names that have to be there: where the trip goes, the home town, what is chosen, and where one changes trains.
    const name = m => { if (used.has(m.place) || (times[m.place] > 1 && !m.end)) return; used.add(m.place); add(m.place, label(bare(m.place), m.on || m.end ? "on" : "mark", 0, 0, {marker: m, must: m.on || m.end})); };
    mine.sort((a, b) => b.end - a.end || b.on - a.on || b.n - a.n);
    if (local) used.add(home.town + ", MA"); mine.filter(m => m.end).forEach(name);
    if (local) add("home", label(home.town, "home", home.x, home.y, {pin: true, must: true}));
    mine.filter(m => m.on).forEach(name);
    if (route && sheet === "boston") {
      const said = new Set(mine.filter(m => m.end).map(m => bare(m.place))); if (home) said.add(home.town);      // the marker or the pin already says it
      for (const s of route.stops) if (s.name && !said.has(s.name)) add("stop" + s.name, label(s.name, "stop", s.x, s.y, {around: 7, must: true}));
    }
    mine.forEach(name);
    if (local) for (const n of [10, 20, 30]) add("ring" + n, label(n + " mi", "ring", home.x, home.y, {ring: n}));
    const rest = [];
    for (const w of entries(raw.waters)) {
      if (!w || !w.name || !(w.boxes || w.at)) continue;             // an entry this file doesn't know is left out, never a reason to stop
      rest.push([w.big ? 60 : 5, "sea" + w.name, w.boxes ? label(w.name, w.big ? "bigsea" : "sea", 0, 0, {water: w.boxes.map(b => [flatX(b[0]), flatY(b[3]), flatX(b[2]), flatY(b[1])])})
        : label(w.name, "sea", flatX(w.at[1]), flatY(w.at[0]), {turn: w.turn || 0, room: w.km || 1})]);
    }
    if (sheet === "boston") Object.keys(towns).forEach(t => {
      if (used.has(t + ", MA")) return;
      const n = people.get(t) || 0, min = n > 68 ? 0 : n > 62 ? 2.4 : n > 57 ? 5 : n > 52 ? 9 : n > 45 ? 12.5 : n > 38 ? 17 : 22;
      rest.push([n + (towns[t][2] ? 3 : 0), "town" + t, label(t, n > 60 ? "city" : "town", flatX(towns[t][1]), flatY(towns[t][0]), {min})]);
    });
    for (const entry of entries(raw.labels)) {
      if (!Array.isArray(entry) || !(entry[1] && entry[2])) continue;
      const [name, lat, lon, rank = 3] = entry, borough = sheet === "nyc" && rank === 1; if (used.has(name.replace("The ", "") + ", NY")) continue;
      rest.push([[0, 70, 50, 30, 20, 10][rank], "name" + name, label(name, borough ? "borough" : rank === 1 ? "city" : "hood", flatX(lon), flatY(lat), {min: sheet === "boston" ? [0, 1.6, 4, 9][rank] : [0, 0, 11, 17, 27, 42][rank], max: borough ? 46 : Infinity})]);
    }
    if (!route) for (const s of networkOf(sheet).stations) if (s.name) rest.push([s.rail ? 0 : 1, "station" + s.name + s.x, label(s.name, "station", s.x, s.y, {min: s.rail ? 20 : 34, around: 4})]);
    for (const [, id, l] of rest.sort((a, b) => b[0] - a[0])) add(id, l);
    const ids = new Set(out.map(l => l.id));
    for (const l of before.values()) if ((l.now || l.old) && !ids.has(l.id)) { l.old = l.now || l.old; l.now = null; l.dead = true; if (!l.id.startsWith("dead")) l.id = "dead" + l.id; out.push(l); }
    labels = out; kept = kept.filter(n => out.some(l => l.must && !l.dead && l.marker === n.m && l.now)); stale = true;
  }

  const AROUND = [[1, 0], [-1, 0], [0, 1], [0, -1], [.86, -.78], [.86, .78], [-.86, -.78], [-.86, .78]];
  /** Where a name may stand, the best spot first, as steps from its own point. */
  function spots(l, s) {
    if (l.ring) { const r = l.ring * MILE * unitsPerKm(latOf(l.y)) * view.k; return [-90, -60, -120, -30, -150, 90, 60, 120, 0, 180, 30, 150].map(a => [Math.cos(a * RAD) * r - s.w / 2, Math.sin(a * RAD) * r - s.h / 2]); }
    if (l.pin) { const y = home.ty - home.lift - 21; return [[19, y - s.h / 2], [-19 - s.w, y - s.h / 2], [-s.w / 2, y - 18 - s.h]].map(([a, b]) => [a + home.tx, b]); }
    if (l.marker || l.around) {
      const r = l.marker ? l.marker.d / 2 + rim(l.marker) + 5 : l.around + 3;
      return AROUND.map(([a, b]) => [a > 0 ? a * r : a < 0 ? a * r - s.w : -s.w / 2, a ? b * r - s.h / 2 : b > 0 ? r - 2 : 2 - r - s.h]);
    }
    return l.turn ? [[-s.w / 2, -s.h / 2]] : [[-s.w / 2, -s.h / 2], [-s.w / 2, -s.h * 1.15], [-s.w / 2, s.h * .15]];
  }

  /** Decides which names fit, going from the most important to the least, without letting any two touch. */
  function arrange(instant) {
    stale = false; arranged = {k: view.k, x: view.x, y: view.y};
    const k = view.k, ox = view.x * k - W / 2, oy = view.y * k - H / 2, sheet = here(), L = 4 + padding.left, T = 4 + padding.top, R = W - 4 - padding.right, B = H - 4 - padding.bottom;
    const boxes = [...fixtures], rounds = [], track = [], movable = [];
    const round = m => [m.x * k - ox + m.tx, m.y * k - oy + m.ty, edge(m)], fixed = m => m.end || m.on || (home && home.on === m), mine = markers.filter(m => m.sheet === sheet && !m.gone);
    for (const m of mine) (fixed(m) ? rounds : movable).push(round(m));
    if (home && sheet === "boston") { const x = home.x * k - ox + home.tx, y = home.y * k - oy + home.ty - home.lift; rounds.push([x, y - 21, 14], [x, y - 6, 6]); }
    if (route && sheet === "boston") {
      for (const s of route.stops) rounds.push([s.x * k - ox, s.y * k - oy, 7]);
      for (const [x, y] of beads()) track.push([x - ox, y - oy, 4]);
    }
    const hits = (list, l, t, r, b) => { let n = 0; for (const [x, y, q] of list) { const dx = Math.max(l - x, 0, x - r), dy = Math.max(t - y, 0, y - b); if (dx * dx + dy * dy < q * q) n++; } return n; };
    const free = (l, t, r, b) => { for (const q of boxes) if (l < q[2] && r > q[0] && t < q[3] && b > q[1]) return false; return !hits(rounds, l, t, r, b); };

    /** A water's name goes inside its open water, as near the middle of what can be seen as it can. It stays where it is while that works. */
    function afloat(l) {
      const tries = []; for (const style of l.style === "bigsea" ? ["bigsea", "sea"] : [l.style]) { tries.push([l.text, style]); if (l.text.includes(" ")) tries.push([l.text.replace(" ", "\n"), style]); }      // on one line, on two, then smaller
      for (const [text, style] of tries) {
        const s = sprite(text, style), w = s.w / 2 + 6, h = s.h / 2 + 3, was = l.now && l.now.text === text && l.now.style === style ? l.now : null, at = (x, y) => ({x: (x + ox) / k, y: (y + oy) / k, dx: -s.w / 2, dy: -s.h / 2, text, style});
        for (const b of l.water) {
          const x0 = Math.max(L, b[0] * k - ox) + w, x1 = Math.min(R, b[2] * k - ox) - w, y0 = Math.max(T, b[1] * k - oy) + h, y1 = Math.min(B, b[3] * k - oy) - h; if (x0 > x1 || y0 > y1) continue;
          if (was) { const x = was.x * k - ox, y = was.y * k - oy; if (x >= x0 && x <= x1 && y >= y0 && y <= y1 && free(x - w, y - h, x + w, y + h)) return at(x, y); }
          for (const v of [.5, .3, .7, .1, .9]) for (const u of [.5, .3, .7, .1, .9]) { const x = x0 + (x1 - x0) * u, y = y0 + (y1 - y0) * v; if (free(x - w, y - h, x + w, y + h)) return at(x, y); }
        }
      }
      return null;
    }
    function beside(l) {
      const m = l.marker, px = m ? m.x * k - ox + m.tx : l.x * k - ox, py = m ? m.y * k - oy + m.ty : l.y * k - oy, slack = l.turn ? .16 : 0;
      if (!l.ring && (px < -160 || py < -80 || px > W + 160 || py > H + 80)) return null;
      const s = sprite(l.text, l.style, l.turn); if (l.room && l.room * k < s.long * 1.1) return null;
      const list = spots(l, s), order = list.map((_, i) => i), was = l.now && l.now.i || 0; if (was) order.unshift(was);      // it stays on the side where it is
      let best = null, least = Infinity;
      for (const i of order) {
        const [dx, dy] = list[i], x = px + dx, y = py + dy, a = [x - 3 + s.w * slack, y - 1 + s.h * slack, x + s.w * (1 - slack) + 3, y + s.h * (1 - slack) + 1];
        // Half a name at the edge looks broken: a name is either all in view or all out of it.
        const cut = (a[0] < L && a[2] > L) || (a[2] > R && a[0] < R) || (a[1] < T && a[3] > T) || (a[3] > B && a[1] < B), out = a[2] < L || a[0] > R || a[3] < T || a[1] > B;
        if (cut || (l.ring && out) || !free(...a)) continue;
        // A name that has to be there may take the place of other markers, which then make way, or cross the line if nothing else is left.
        const cost = l.must ? 3 * hits(movable, ...a) + 2 * Math.min(4, hits(track, ...a)) + (i === was ? 0 : 1 + i / 8) : hits(track, ...a) ? Infinity : 0;
        if (cost < least) { least = cost; best = {x: l.x, y: l.y, dx: Math.round(dx), dy: Math.round(dy), text: l.text, i}; if (!cost) break; }
      }
      return best;
    }
    function place(l) {
      const put = k < l.min || k > l.max ? null : l.water ? afloat(l) : beside(l), was = l.now, m = l.marker;
      if (put) {
        const s = sprite(put.text, put.style || l.style, l.turn), slack = l.turn ? .16 : 0, x = (m ? m.x * k + m.tx : put.x * k) - ox + put.dx, y = (m ? m.y * k + m.ty : put.y * k) - oy + put.dy;
        boxes.push([x - 3 + s.w * slack, y - 1 + s.h * slack, x + s.w * (1 - slack) + 3, y + s.h * (1 - slack) + 1]); put.a = instant ? 1 : 0;
        if (l.must) kept.push({m, x: put.x, y: put.y, l: put.dx - 2, t: put.dy, r: put.dx + s.w + 2, b: put.dy + s.h});
        if (was && was.text === put.text && was.style === put.style && Math.abs(was.dx - put.dx) + Math.abs(was.dy - put.dy) + (Math.abs(was.x - put.x) + Math.abs(was.y - put.y)) * k < 1) { was.i = put.i; return; }
      }
      if (was && !instant) l.old = was;
      l.now = put;
    }
    kept = []; for (const l of labels) if (l.must && !l.dead) place(l);
    spread(); for (const m of mine) if (!fixed(m)) rounds.push(round(m));
    // Drawing a name for the first time takes a moment, so only some are new in one frame. The rest follow in the next.
    drawn = 0; for (const l of labels) { if (!instant && drawn > 9) { stale = true; break; } if (!l.must && !l.dead) place(l); }
    if (instant) labels = labels.filter(l => !l.dead);
  }

  function drawLabels(dt) {
    let busy = false; const step = still.matches ? 1 : dt / 160, soft = 1 - .25 * dim;
    for (const l of labels) {
      if (l.now && l.now.a < 1) { l.now.a = Math.min(1, l.now.a + step); busy = true; }
      if (l.old) { l.old.a -= step; if (l.old.a <= 0) l.old = null; busy = true; }
      const m = l.marker, bright = l.must ? 1 : soft;
      for (const p of [l.old, l.now]) {
        if (!p || !fadeAll) continue;
        const x = ((m ? m.x : p.x) - view.x) * view.k + W / 2 + (m ? m.ox : 0) + p.dx, y = ((m ? m.y : p.y) - view.y) * view.k + H / 2 + (m ? m.oy : 0) + p.dy;
        const s = sprite(p.text, p.style || l.style, l.turn); if (x > W + 4 || y > H + 4 || x + s.w < -4 || y + s.h < -4) continue;
        g.globalAlpha = p.a * bright * fadeAll; g.drawImage(s.image, sharp(x - s.pad), sharp(y - s.pad), s.dw, s.dh);
      }
    }
    g.globalAlpha = 1; if (labels.some(l => l.dead && !l.old)) labels = labels.filter(l => !l.dead || l.old);
    return busy;
  }

  /* ----- markers ----- */
  const sizeAt = k => Math.round((small ? .9 : 1) * clamp(.72 + (k - 2) * .1, .72, 1) * 20) / 20;      // a little smaller when many crowd together
  const widthOf = (m, by = size) => (m.n || m.on ? 26 + 20 * Math.min(1, Math.sqrt(Math.max(0, m.n - 1) / 50)) : 13) * (m.on ? 1.14 : 1) * by;
  const rim = m => m.end ? 5 : m.on ? 3 : 2;                                                  // the ring around a marker, as in map.css
  const edge = m => m.d / 2 * (m.n || m.on ? 1 : .62) + rim(m);

  function setMarkers(list) {
    const before = new Map(markers.map(m => [m.key, m])), lost = [], seen = new Set(), first = !markers.length;
    for (const item of list) {
      const zip = geo.zips[five(item.zip)] ? five(item.zip) : "", key = item.place + "|" + zip, at = locate(item.place, zip);
      if (!at) { lost.push(item); continue; }
      let m = before.get(key);
      if (!m || m.gone) {
        if (m) m.node.remove();
        m = newMarker(key); markers.push(m); before.set(key, m);
      }
      seen.add(m);
      Object.assign(m, {item, place: item.place, area: item.area, n: item.n || 0, on: !!item.on, zip, x: at[0], y: at[1], sheet: (AREAS[item.area] || AREAS.boston).sheet});
      m.name = bare(m.place) + (zip && list.some(o => o !== item && o.place === m.place) ? " " + zip : ""); m.d = widthOf(m);
      m.node.setAttribute("aria-label", `${m.name}, ${count(m.n)}`); m.node.setAttribute("aria-pressed", m.on);
      m.node.dataset.area = m.area; m.node.classList.toggle("tm-none", !m.n && !m.on); m.face.textContent = m.n || (m.on ? "0" : "");
      m.node.style.setProperty("--d", m.d.toFixed(1) + "px"); m.node.style.zIndex = m.on ? 400 : 10 + Math.min(300, m.n);
    }
    for (const m of markers) if (!seen.has(m) && !m.gone) {
      m.gone = true; m.node.classList.add("tm-out"); m.node.tabIndex = -1; setTimeout(() => { m.node.remove(); markers = markers.filter(o => o !== m); }, still.matches ? 0 : 260);
    }
    // Reading order: the most openings first. Left alone while one of them has the focus, so that it is never lost.
    const wanted = markers.filter(m => !m.gone).sort((a, b) => b.n - a.n || (a.name < b.name ? -1 : 1)).map(m => m.node);
    if (!wanted.includes(document.activeElement)) wanted.forEach((n, i) => { if (marks.children[i] !== n) marks.insertBefore(n, marks.children[i] || null); });
    relate(); spread();
    for (const m of markers) if (m.fresh) { m.ox = m.tx; m.oy = m.ty; m.fresh = false; if (!first && !still.matches) { m.node.classList.add("tm-out"); void m.node.offsetWidth; m.node.classList.remove("tm-out"); } }
    whichMarkers(); listLabels(); if (pointed) point(pointed); if (first && goal) frameGoal(false); if (card) fillCard(); if (tipFor) { if (tipFor.gone) hideTip(); else fillTip(); } wake(); return lost;
  }

  function newMarker(key) {
    const m = {key, node: el("button", "tm-mark"), ox: 0, oy: 0, tx: 0, ty: 0, fresh: true}; m.face = el("span", "", m.node); marks.append(m.node);
    m.node.addEventListener("click", e => {
      e.stopPropagation(); if (dragged || !onPlace) return;
      const pick = e.detail && coarse.matches ? nearest(...spot(e)) || m : m; hideTip(); closeCard(); onPlace(pick.place, pick.item);
    });
    m.node.addEventListener("pointerenter", e => { if (e.pointerType === "mouse") showTip(m); });
    m.node.addEventListener("pointerleave", hideTip);
    m.node.addEventListener("focus", () => { if (m.node.matches(":focus-visible")) { bringIn(m); showTip(m); } });
    m.node.addEventListener("blur", hideTip);
    return m;
  }
  /** A finger is wider than a marker, so it means the marker whose edge is closest. */
  function nearest(x, y) {
    let best = null, least = Infinity;
    for (const m of markers) if (m.sheet === here() && !m.gone) { const d = Math.hypot(m.sx - x, m.sy - y) - m.d / 2; if (d < least) { least = d; best = m; } }
    return best;
  }

  /** Finds the marker in the home town, which carries the pin, and the one at the end of the trip. */
  function relate() {
    let own = null, last = null, a = Infinity, b = Infinity;
    for (const m of markers) {
      if (m.gone || m.sheet !== "boston") continue;
      if (home && m.place === home.town + ", MA") { const d = Math.hypot(m.x - home.x, m.y - home.y); if (d < a) { a = d; own = m; } }
      if (route && (m.on || m.place === route.town + ", MA")) { const d = Math.hypot(m.x - route.last.x, m.y - route.last.y) + (m.place === route.town + ", MA" ? 0 : 1000); if (d < b) { b = d; last = m; } }
    }
    if (home) home.mark = own;
    for (const m of markers) { m.end = m === last; m.node.classList.toggle("tm-home", m === own); m.node.classList.toggle("tm-end", m.end); }
    if (pin) marks.append(pin);                          // last, so that map.css can move it along with its marker
  }

  /** The trip's line as a row of dots a few pixels apart, so that names and markers can keep off it. */
  function beads() {
    const out = [], k = view.k; if (!route || here() !== "boston") return out;
    for (let i = 0, n = 2 * Math.max(1, Math.round(7 / (.12 * k))); i < route.dots.length; i += n) out.push([route.dots[i] * k, route.dots[i + 1] * k]);
    return out;
  }

  /** Markers that would lie on top of each other move apart, just far enough. The bigger one gives way less, the end of the trip hardly,
      and the home town's not at all. They also keep off the pin, the trip and the names that have to be there. */
  function spread() {
    const k = view.k, sheet = here(), local = sheet === "boston", c = [], of = new Map(), line = beads();
    if (home) {
      // The pin stands on the marker of its own town, or on its own spot when there is none, or when zooming in has parted the two.
      const m = home.mark, on = m && Math.hypot(m.x - home.x, m.y - home.y) * k < m.d / 2 + 12 ? m : null;
      home.on = on; home.tx = on ? (on.x - home.x) * k : 0; home.ty = on ? (on.y - home.y) * k : 0; home.lift = on ? edge(on) : 0; liftPin();
    }
    const fixed = (x, y, r) => c.push({x, y, hx: x, hy: y, r, w: Infinity, stays: true});
    for (const m of markers) if (m.sheet === sheet && !m.gone) {
      const own = home && m === home.on, o = {m, x: m.x * k, y: m.y * k, hx: m.x * k, hy: m.y * k, r: edge(m) + .2, w: own ? Infinity : m.d ** 2 * (m.end ? 1e4 : 1), stays: own || m.end}; c.push(o); of.set(m, o);
    }
    if (home && local) { const x = home.x * k + home.tx, y = home.y * k + home.ty - home.lift; fixed(x, y - 21, 14); fixed(x, y - 6, 5); }
    if (route && local) for (const s of route.stops) if (!s.end) fixed(s.x * k, s.y * k, 7.5);      // the first and the last lie under the pin and the marker
    const names = kept.map(n => { const o = n.m && of.get(n.m), x = o ? o.hx : n.x * k, y = o ? o.hy : n.y * k; return [x + n.l, y + n.t, x + n.r, y + n.b, o]; });
    for (let round = 0; round < 40; round++) {
      let any = false;
      if (round < 30) for (const a of c) { a.x += (a.hx - a.x) * .08; a.y += (a.hy - a.y) * .08; }
      for (let i = 0; i < c.length; i++) for (let j = i + 1; j < c.length; j++) {
        const a = c[i], b = c[j]; if (a.w === Infinity && b.w === Infinity) continue;
        let dx = b.x - a.x, dy = b.y - a.y, d = Math.hypot(dx, dy); const need = a.r + b.r; if (d >= need) continue;
        if (d < .01) { const t = i * 2.4 + 1.6; dx = Math.cos(t); dy = Math.sin(t); d = 1; }
        const push = (need - Math.min(d, need)) / d, share = a.w === Infinity ? 0 : b.w === Infinity ? 1 : b.w / (a.w + b.w); any = true;
        a.x -= dx * push * share; a.y -= dy * push * share; b.x += dx * push * (1 - share); b.y += dy * push * (1 - share);
      }
      if (names.length || line.length) for (const a of c) {
        if (a.stays) continue;
        for (const [l, t, r, b, own] of names) {
          const dx = a.x - clamp(a.x, l, r), dy = a.y - clamp(a.y, t, b), d = Math.hypot(dx, dy); if (own === a || d >= a.r) continue; any = true;
          if (d > .01) { a.x += dx / d * (a.r - d); a.y += dy / d * (a.r - d); } else a.y = a.y < (t + b) / 2 ? t - a.r : b + a.r;
        }
        let near = Infinity, sx = 0, sy = 0; for (const [x, y] of line) { const dx = a.x - x, dy = a.y - y, d = Math.hypot(dx, dy); if (d < a.r + 3) { near = Math.min(near, d); sx += dx; sy += dy; } }
        if (near < Infinity) { const d = Math.hypot(sx, sy) || 1; a.x += sx / d * (a.r + 3 - near); a.y += sy / d * (a.r + 3 - near); any = true; }
      }
      if (!any) break;
    }
    // Whoever is still in the way goes to the nearest free spot.
    const box = toolBox && [toolBox[0] - W / 2 + view.x * k, toolBox[1] - H / 2 + view.y * k, toolBox[2] - W / 2 + view.x * k, toolBox[3] - H / 2 + view.y * k];
    const clear = (a, x, y, slack) => {
      const r = a.r - slack; for (const b of c) if (b !== a && Math.hypot(b.x - x, b.y - y) < r + b.r - slack) return false;
      for (const n of box && !slack ? [...names, box] : names) if (n[4] !== a && Math.hypot(x - clamp(x, n[0], n[2]), y - clamp(y, n[1], n[3])) < r) return false;
      for (const [bx, by] of line) if (Math.hypot(bx - x, by - y) < r + 3) return false; return true;
    };
    for (const a of c.filter(a => !a.stays && a.w < Infinity).sort((a, b) => b.w - a.w)) {
      if (clear(a, a.x, a.y, 1.5)) continue;
      search: for (let d = 6; d < 130; d += 6) for (let i = 0, n = 8 + (d >> 2); i < n; i++) { const t = (i % 2 ? i + 1 : -i) / n * Math.PI, x = a.hx + Math.cos(t) * d, y = a.hy + Math.sin(t) * d; if (clear(a, x, y, 0)) { a.x = x; a.y = y; break search; } }
    }
    for (const a of c) if (a.m) { a.m.tx = a.x - a.hx; a.m.ty = a.y - a.hy; }
  }

  /** Keeps the tip of the pin on the upper edge of its marker, also when that wears a wider ring. */
  function liftPin() {
    const m = home && home.on, up = (m ? home.lift + (m.lit ? 4 - rim(m) : 0) : 0).toFixed(1) + "px";
    if (home && home.up !== up) pin.style.setProperty("--lift", home.up = up);
  }

  function whichMarkers() {
    const sheet = here();
    for (const m of markers) m.node.classList.toggle("tm-away", m.sheet !== sheet || far);
    if (pin) pin.classList.toggle("tm-away", sheet !== "boston" || far);
  }

  function placeMarkers(dt) {
    let busy = false; const pull = still.matches ? 1 : 1 - Math.exp(-dt / 70);
    const glideTo = o => { const dx = o.tx - o.ox, dy = o.ty - o.oy; if (Math.abs(dx) + Math.abs(dy) > .3) { o.ox += dx * pull; o.oy += dy * pull; busy = true; } else { o.ox = o.tx; o.oy = o.ty; } };
    const put = (o, node) => { const at = `translate(${sharp(o.sx)}px,${sharp(o.sy)}px)`; if (o.at !== at) node.style.transform = o.at = at; };
    for (const m of markers) { glideTo(m); const [x, y] = toScreen(m.x, m.y); m.sx = x + m.ox; m.sy = y + m.oy; put(m, m.node); }
    if (pin && home) { glideTo(home); const [x, y] = toScreen(home.x, home.y); home.sx = x + home.ox; home.sy = y + home.oy; put(home, pin); }
    return busy;
  }

  /** A thin line back to the true spot, for markers that had to move. */
  function drawAnchors() {
    const sheet = here(); g.lineWidth = 1.5; g.lineCap = "round";
    for (const m of markers) {
      if (m.sheet !== sheet || m.gone || far || Math.hypot(m.ox, m.oy) < 5) continue;
      const [x, y] = toScreen(m.x, m.y); g.strokeStyle = g.fillStyle = C[m.area] || C.ink; g.globalAlpha = m.end ? 1 : 1 - .55 * dim;
      g.beginPath(); g.moveTo(x, y); g.lineTo(x + m.ox, y + m.oy); g.stroke(); g.beginPath(); g.arc(x, y, 2.4, 0, 7); g.fill();
    }
    g.globalAlpha = 1;
  }

  /** Makes the markers of some places stand out. Only class names change, so it can be called as often as the pointer moves. */
  function point(places) {
    const want = places ? [].concat(places) : [], hit = new Set();
    for (const p of want) for (const m of markers) if (!m.gone && m.place === (p.place || p) && (!p.zip || !m.zip || m.zip === five(p.zip))) hit.add(m);
    pointed = hit.size ? want : null;
    for (const m of markers) if (m.lit !== hit.has(m)) { m.lit = hit.has(m); m.node.classList.toggle("tm-point", m.lit); }
    if (marks.classList.contains("tm-pointing") !== !!hit.size) marks.classList.toggle("tm-pointing"); liftPin();
  }

  /* ----- tooltip and card ----- */
  let tipFor = null;
  function showTip(m) { if (moving() || card) return; tipFor = m; fillTip(); }
  function fillTip() {
    const m = tipFor, more = describe && describe(m.place, m.item);
    tip.textContent = ""; el("strong", "", tip, m.name); el("span", "", tip, count(m.n)); if (more) el("p", "", tip, more);
    tip.hidden = false; m.node.setAttribute("aria-describedby", tip.id); placeTip();
  }
  function hideTip() { if (tipFor) tipFor.node.removeAttribute("aria-describedby"); tipFor = null; tip.hidden = true; }

  /** Hangs a box at a point: above it, or below, or beside it, wherever there is room in the part of the map that can be seen. */
  function hang(node, x, y, up, down = up) {
    const w = node.offsetWidth, h = node.offsetHeight, l = 8 + padding.left, t = 8 + padding.top, r = W - 8 - padding.right, b = H - 8 - padding.bottom;
    const way = y - up - h >= t ? "above" : y + down + h <= b ? "below" : x + down + w <= r ? "right" : x - down - w >= l ? "left" : "none";
    const left = way === "right" ? x + down : way === "left" ? x - down - w : clamp(x - w / 2, l, Math.max(l, r - w)), top = way === "above" ? y - up - h : way === "below" ? y + down : clamp(y - h / 2, t, Math.max(t, b - h));
    if (node.dataset.way !== way) node.dataset.way = way; node.style.transform = `translate(${Math.round(left)}px,${Math.round(top)}px)`;
    node.style.setProperty("--tail", (way === "right" || way === "left" ? clamp(y - top, 16, h - 16) : clamp(x - left, 16, w - 16)).toFixed(0) + "px");
  }
  const above = m => (home && home.on === m ? home.lift + 38 : edge(m) + 7);        // clear of the marker, and of the pin on it
  function placeTip() { if (tipFor) hang(tip, tipFor.sx, tipFor.sy, above(tipFor), edge(tipFor) + 8); }

  function openCard(town) {
    hideTip(); if (!card) { card = {node: el("div", "tm-card", box)}; card.node.setAttribute("role", "dialog"); }
    card.town = town; card.back = document.activeElement; fillCard(); wake();
  }
  function fillCard() {
    const {node, town} = card, info = towns[town] || [], all = markers.filter(o => o.place === town + ", MA" && !o.gone), n = all.reduce((s, m) => s + m.n, 0); node.textContent = ""; node.setAttribute("aria-label", town);
    el("strong", "", node, town);
    const x = el("button", "tm-x", node); x.setAttribute("aria-label", "Close"); x.append(icon("m5 5 10 10M15 5 5 15")); x.addEventListener("click", closeCard);
    el("p", n ? "tm-n" : "", node, capital(count(n))); el("p", "", node, capital(info[2] || "No train station"));
    if (home && home.town === town) el("p", "", node, "Miles are measured from here");
    else {
      if (home) { const d = Math.round(miles(info, towns[home.town])); el("p", "", node, `${d < 1 ? "Less than a mile" : d === 1 ? "1 mile" : d + " miles"} from ${home.town}`); }
      el("button", "tm-go", node, "Measure from here").addEventListener("click", () => { closeCard(); if (onTown) onTown(town); });
    }
    card.x = flatX(info[1]); card.y = flatY(info[0]); card.m = all.length === 1 ? all[0] : null;
  }
  function closeCard() {
    if (!card) return; const held = card.node.contains(document.activeElement), back = card.back; card.node.remove(); card = null;
    if (held && back && back.isConnected && back !== document.body) back.focus({preventScroll: true}); wake();
  }
  function placeCard() {
    if (!card) return; const [x, y] = toScreen(card.x, card.y), m = card.m, own = home && home.town === card.town;
    if (m) hang(card.node, m.sx, m.sy, above(m), edge(m) + 8); else hang(card.node, x, y, own ? 40 : 12, 12);
  }

  /* ----- home, rings and the route ----- */
  function setHome(town) {
    const name = town && String(town).replace(/, MA$/, ""), at = name && towns[name]; closeCard();
    if (pin) { pin.remove(); pin = null; }
    home = at ? {town: name, x: flatX(at[1]), y: flatY(at[0]), ox: 0, oy: 0, tx: 0, ty: 0, lift: 0} : null;
    if (home) {
      pin = el("div", "tm-pin", marks); pin.setAttribute("role", "img"); pin.setAttribute("aria-label", "Your town, " + name); pin.append(icon("M14 35C12.400 28 3 22.800 3 13.500a11 11 0 0 1 22 0C25 22.800 15.600 28 14 35Z", "0 0 28 36"));
      const house = document.createElementNS(SVG, "path"); house.setAttribute("d", "M8.600 13.300 14 8.600l5.400 4.700M10.200 12.200v5.600h7.600v-5.600"); pin.firstChild.append(house);
    }
    relate(); spread(); if (home) { home.ox = home.tx; home.oy = home.ty; } whichMarkers(); listLabels(); wake();
  }

  function drawRings() {
    if (!home || here() !== "boston" || far) return;
    const [x, y] = toScreen(home.x, home.y), one = MILE * unitsPerKm(latOf(home.y)) * view.k; g.strokeStyle = C.ink; g.lineWidth = 1.1; g.lineCap = "butt"; g.setLineDash([4, 5]);
    g.globalAlpha = (dark ? .34 : .3) * (1 - .5 * dim); for (const n of [10, 20, 30]) if (n * one < 6000) { g.beginPath(); g.arc(x, y, n * one, 0, 7); g.stroke(); }
    g.setLineDash([]); g.globalAlpha = 1;
  }

  function setRoute(legs, how) {
    const byId = new Map((trains && trains.lines || []).map(l => [l.id, l])), out = [], stops = []; let total = 0, town = "";
    const add = (points, color, walk) => {
      const [x, y] = points[0], p = Float32Array.from(points.flatMap(q => [q[0] - x, q[1] - y])); let length = 0;
      for (let i = 2; i < p.length; i += 2) length += Math.hypot(p[i] - p[i - 2], p[i + 1] - p[i - 1]);
      out.push({p, x, y, length, from: total, color, walk, points, k: 0}); total += length;
    };
    for (const leg of legs || []) {
      const points = ((how && how.track ? how.track(leg) : leg.points) || []).map(([lat, lon]) => [flatX(lon), flatY(lat)]); if (points.length < 2) continue;
      const line = byId.get(leg.line) || {}, before = out[out.length - 1], q = before && before.points[before.points.length - 1];
      if (q && Math.hypot(points[0][0] - q[0], points[0][1] - q[1]) > .12) add([q, points[0]], "", true);       // changing trains means walking to another station
      const from = total; add(points, leg.color || line.color || "#666666", leg.kind === "walk");
      const name = s => typeof s === "number" ? (trains.stations[s] || [])[0] : s && s.name || s, end = points[points.length - 1], branch = line.branches && line.branches[leg.branch], last = branch && trains.stations[branch.stops[leg.end]];
      stops.push({x: points[0][0], y: points[0][1], name: name(leg.from), at: from}, {x: end[0], y: end[1], name: name(leg.to), at: total}); town = last ? last[3] : "";
    }
    const same = (a, b) => a.name && a.name === b.name && Math.hypot(a.x - b.x, a.y - b.y) < .3 || Math.hypot(a.x - b.x, a.y - b.y) < .05;
    route = out.length ? {legs: out, total, town, last: stops[stops.length - 1], stops: stops.filter((s, i) => !i || !same(s, stops[i - 1])), from: performance.now(), done: still.matches ? 1 : 0} : null;
    if (route) {
      route.stops[0].end = route.stops[route.stops.length - 1].end = true; route.dots = []; let left = 0;      // a dot every 120 metres
      for (const l of out) for (let i = 2; i < l.p.length; i += 2) {
        const dx = l.p[i] - l.p[i - 2], dy = l.p[i + 1] - l.p[i - 1], d = Math.hypot(dx, dy);
        for (; left < d; left += .12) route.dots.push(l.x + l.p[i - 2] + dx * left / d, l.y + l.p[i - 1] + dy * left / d); left -= d;
      }
    }
    dimTo = route ? 1 : 0; box.classList.toggle("tm-routed", !!route); relate(); listLabels(); spread(); wake();
  }

  function drawRoute(now) {
    if (!route || far || here() !== "boston") return false;
    if (route.done < 1) route.done = clamp((now - route.from) / 560, 0, 1);
    const k = view.k, px = 1 / k, drawn = route.total * ease(route.done), w = clamp(5.2 * (k / 10) ** .16, 4.6, 7.5); g.lineJoin = g.lineCap = "round";
    for (const over of [false, true]) for (const l of route.legs) {
      const length = clamp(drawn - l.from, 0, l.length), whole = route.done === 1 || length === l.length; if (!length || (l.walk && !whole)) continue;
      if (l.k !== k) { l.k = k; l.path = new Path2D(); trace(l.path, l.p, 12 * px, .5 * px); }
      const [x, y] = toScreen(l.x, l.y); g.setTransform(k * dpr, 0, 0, k * dpr, x * dpr, y * dpr);
      g.setLineDash(l.walk && over ? [.01 * px, 7 * px] : whole ? [] : [length, l.length + 1]);
      g.strokeStyle = !over ? C.casing : l.walk ? C.ink : lineColor(l.color, 0); g.lineWidth = (l.walk ? over ? 3.4 : 7 : over ? w : w + 5) * px; g.stroke(l.path);
    }
    g.setTransform(dpr, 0, 0, dpr, 0, 0); g.setLineDash([]); g.fillStyle = C.casing; g.strokeStyle = C.ink; g.lineWidth = 2.4;
    const covers = markers.filter(m => !m.gone && (m.end || (home && m === home.on))).map(m => [m.sx, m.sy, edge(m) + 3]);
    for (const s of route.stops) {
      const [x, y] = toScreen(s.x, s.y); if (drawn < s.at - .01 || covers.some(c => (s.end || c[2] < 9) && Math.hypot(c[0] - x, c[1] - y) < c[2])) continue;      // no half dots at a marker's edge or under each other
      covers.push([x, y, 8]);
      g.beginPath(); g.arc(x, y, 4.6, 0, 7); g.fill(); g.stroke();
    }
    return route.done < 1;
  }

  function drawTown(land, tone) {
    const s = sheets.boston; if (!land || !s) return;
    if (!land.path) addOutlines(land.path = new Path2D(), outlines(land.parts), 0);
    const [x, y] = toScreen(s.x, s.y); g.setTransform(view.k * dpr, 0, 0, view.k * dpr, x * dpr, y * dpr);
    g.fillStyle = g.strokeStyle = C.ink; g.globalAlpha = tone * .07; g.fill(land.path); g.globalAlpha = tone * .55; g.lineWidth = 1.3 / view.k; g.lineJoin = "round"; g.stroke(land.path); g.globalAlpha = 1; g.setTransform(dpr, 0, 0, dpr, 0, 0);
  }
  const landOf = town => sheetOf("boston").lands.find(l => l.name === town);

  /* ----- drawing ----- */
  let frame = 0, last = 0, stale = true, arranged = null, arrangedAt = 0, settled = false, fadeAll = 1, far = false, paints = 0, frames = 0, lag = 16, steady = 0;
  const wake = () => { if (!frame && W && !dead) { last = performance.now(); frame = requestAnimationFrame(tick); } };
  const moving = () => !!(flight || glide || roll || held && dragged || pinch);

  function tick(now) {
    frame = 0; if (dead) return; frames++;
    const gap = now - last, dt = clamp(gap, 1, 50); last = now; let busy = false;
    if (flight) busy = fly(now) || busy;
    if (glide) busy = drift(dt) || busy;
    if (roll) busy = rollOn(dt) || busy;
    const go = moving();
    if (!go) { steady = 0; lag = 16; } else if (++steady > 1) { lag += (Math.min(gap, 90) - lag) * .12; if (steady > 14 && lag > 26) slow = true; }
    if (dim !== dimTo) { dim = still.matches ? dimTo : dim + clamp(dimTo - dim, -dt / 220, dt / 220); if (Math.abs(dim - dimTo) < .01) dim = dimTo; busy = true; }
    const shift = arranged ? Math.abs(arranged.k / view.k - 1) : 1, moved = arranged ? (Math.abs(arranged.x - view.x) + Math.abs(arranged.y - view.y)) * view.k : 0;
    if (shift > 1e-6) {
      const s = sizeAt(view.k); if (s !== size) { size = s; for (const m of markers) { m.d = widthOf(m); m.node.style.setProperty("--d", m.d.toFixed(1) + "px"); } }
      spread();
    }
    // Names are placed anew a few times a second while the map moves, and once more when it comes to rest.
    const due = go ? (shift > .05 || moved > 60) && now - arrangedAt > 100 : shift > 1e-6 || moved > 1;
    if (stale || !arranged || due) { arrange(!settled || still.matches); arrangedAt = now; settled = true; busy = busy || stale; }
    const want = far ? 0 : 1; if (fadeAll !== want) { fadeAll = still.matches ? want : clamp(fadeAll + (want ? dt : -dt) / 180, 0, 1); busy = busy || fadeAll !== want; }

    drawGround(now, go);
    const open = card && landOf(card.town), over = hover && (!card || hover.name !== card.town) ? hover : null;
    if (here() === "boston" && !far) { drawTown(over, .75); drawTown(open, 1); }
    drawRings(); busy = drawRoute(now) || busy; busy = placeMarkers(dt) || busy; drawAnchors(); busy = drawLabels(dt) || busy;
    drawScale(); placeTip(); placeCard();
    if (baseView.k !== view.k) busy = true;              // it was stretched: draw it properly once the map rests
    if (busy || moving()) frame = requestAnimationFrame(tick);
  }

  let scaleWas = "";
  function drawScale() {
    const px = view.k * MILE * unitsPerKm(latOf(view.y)); let n = 50; for (const v of [50, 20, 10, 5, 2, 1, .5, .25, .1]) { n = v; if (v * px <= 92) break; }
    const text = n === 1 ? "1 mile" : n < 1 ? {.5: "½ mile", .25: "¼ mile", .1: "0.1 mile"}[n] : n + " miles", w = Math.round(n * px) + "px"; if (text + w === scaleWas) return;
    scaleWas = text + w; scaleText.textContent = text; scaleBar.style.width = w;
  }

  /* ----- moving about ----- */
  let flight = null, glide = null, roll = null, held = null, pinch = null, dragged = false;
  const seen = pad => Math.max(60, Math.min(W - pad.left - pad.right, H - pad.top - pad.bottom));      // the shorter side of what is not covered
  const lowest = () => {
    const [w, s, e, n] = (here() === "boston" ? AREAS.mass : AREAS[area]).box;
    return fit([[flatX(w), flatY(n), 0, 0, 0, 0], [flatX(e), flatY(s), 0, 0, 0, 0]], padding, 8).k * (here() === "boston" ? .9 : .55);
  };

  /** The closest view in which every point fits, with the pixels it needs around it: [x, y, left, top, right, bottom]. */
  function fit(pts, pad, room, most = NEAREST) {
    const pw = Math.max(40, W - pad.left - pad.right - 2 * room), ph = Math.max(40, H - pad.top - pad.bottom - 2 * room);
    const around = k => {
      const b = [Infinity, Infinity, -Infinity, -Infinity];
      for (const p of pts) { b[0] = Math.min(b[0], p[0] * k - p[2]); b[1] = Math.min(b[1], p[1] * k - p[3]); b[2] = Math.max(b[2], p[0] * k + p[4]); b[3] = Math.max(b[3], p[1] * k + p[5]); }
      return b;
    };
    const ok = k => { const b = around(k); return b[2] - b[0] <= pw && b[3] - b[1] <= ph; };
    let lo = .2, hi = most; if (ok(hi)) lo = hi; else for (let i = 0; i < 26; i++) { const k = Math.sqrt(lo * hi); if (ok(k)) lo = k; else hi = k; }
    const b = around(lo); return {k: lo, x: ((b[0] + b[2]) / 2 - (pad.left - pad.right) / 2) / lo, y: ((b[1] + b[3]) / 2 - (pad.top - pad.bottom) / 2) / lo};
  }
  /** The same, but nothing may lie under the buttons. */
  function fitClear(pts, pad, room, most) {
    const v = fit(pts, pad, room, most), t = toolBox; if (!t) return v;
    const under = v => pts.some(p => { const [x, y] = [(p[0] - v.x) * v.k + W / 2, (p[1] - v.y) * v.k + H / 2]; return p[2] + p[4] && x + p[4] > t[0] && x - p[2] < t[2] && y + p[5] > t[1] && y - p[3] < t[3]; });
    if (!under(v)) return v;
    const side = (t[0] + t[2]) / 2 > (pad.left + W - pad.right) / 2 ? {...pad, right: Math.max(pad.right, W - t[0] - room)} : {...pad, left: Math.max(pad.left, t[2] - room)};
    const end = (t[1] + t[3]) / 2 > (pad.top + H - pad.bottom) / 2 ? {...pad, bottom: Math.max(pad.bottom, H - t[1] - room)} : {...pad, top: Math.max(pad.top, t[3] - room)};
    const a = fit(pts, side, room, most), b = fit(pts, end, room, most); return a.k >= b.k ? a : b;
  }

  const byMarker = m => { const r = widthOf(m, small ? .9 : 1) / 2 + rim(m) + 2; return [m.x, m.y, r, r, r, r]; };
  const byHome = () => { const own = home.mark, r = own ? widthOf(own, small ? .9 : 1) / 2 + 3 : 0; return [home.x, home.y, Math.max(18, r), r + 40, Math.max(18, r), Math.max(6, r)]; };

  function wholeArea(pad) {
    const [w, s, e, n] = AREAS[area].box, pts = [[flatX(w), flatY(n), 0, 0, 0, 0], [flatX(e), flatY(s), 0, 0, 0, 0]];
    for (const m of markers) if (m.area === area && !m.gone && (m.n || m.on)) pts.push(byMarker(m));
    if (home && area === "boston") { const lon = lonOf(home.x), lat = latOf(home.y); if (lon > -72.05 && lon < -70.4 && lat > 41.7 && lat < 42.95) pts.push(byHome()); }
    return fitClear(pts, pad, clamp(seen(pad) * .035, 6, 22));
  }

  const goalRoom = 30;                                   // from a chosen place to the edge, so that its name fits beside or under it
  /** Goes to what the map was last asked to show. Also after a change of size, so that it stays in view. */
  function frameGoal(animate) {
    if (!goal || !W) return;
    const pad = goal.padding ? {...padding, ...goal.padding} : padding, pts = [];
    if (goal.type === "places") {
      for (const p of goal.places) {
        const place = p.place || p, zip = five(p.zip), some = markers.filter(m => !m.gone && m.place === place && (!zip || !m.zip || m.zip === zip)), at = some.length ? null : locate(place, zip);
        if (at) pts.push([...at, 16, 16, 16, 16]); else pts.push(...some.map(byMarker).map(p => [p[0], p[1], ...p.slice(2).map(r => Math.max(r, goalRoom))]));
      }
      if (home && here() === "boston") pts.push(byHome());
      if (route && here() === "boston") {
        for (const l of route.legs) for (const [x, y] of l.points) pts.push([x, y, 6, 6, 6, 6]);
        for (const s of route.stops) { const half = s.name ? sprite(s.name, "stop").w / 2 + 6 : 8; pts.push([s.x, s.y, half, 24, half, 24]); }      // room for the station's name
      }
    }
    travel(pts.length ? fitClear(pts, pad, clamp(seen(pad) * .055, 8, 30), 34) : wholeArea(pad), animate);
  }

  /** Keeps the middle of what can be seen within reach. */
  function hold(v) {
    v.k = clamp(v.k, lowest(), NEAREST); const [w, s, e, n] = EDGES[here()], dx = (padding.left - padding.right) / 2 / v.k, dy = (padding.top - padding.bottom) / 2 / v.k;
    v.x = clamp(v.x + dx, flatX(w), flatX(e)) - dx; v.y = clamp(v.y + dy, flatY(n), flatY(s)) - dy; return v;
  }

  /** Van Wijk and Nuij's path: out, across and in again, always at the speed that looks even. */
  function travel(to, animate, quick) {
    glide = roll = null; const from = {...view};
    if (!animate || still.matches || !settled) { Object.assign(view, to); flight = null; far = false; stale = true; whichMarkers(); wake(); return; }
    const rho = 1.25, w0 = Math.max(W, H) / from.k, w1 = Math.max(W, H) / to.k, dx = to.x - from.x, dy = to.y - from.y, d = Math.hypot(dx, dy); let path, length;
    if (d < 1e-4 * w0) { length = Math.abs(Math.log(w1 / w0)) / rho; const s = w1 < w0 ? -1 : 1; path = t => [0, w0 * Math.exp(s * rho * t * length)]; }
    else {
      const b = i => (w1 * w1 - w0 * w0 + (i ? -1 : 1) * rho ** 4 * d * d) / (2 * (i ? w1 : w0) * rho * rho * d), r = i => Math.log(Math.sqrt(b(i) ** 2 + 1) - b(i)), r0 = r(0); length = (r(1) - r0) / rho;
      path = t => { const s = t * length; return [w0 / (rho * rho) * (Math.cosh(r0) * Math.tanh(rho * s + r0) - Math.sinh(r0)) / d, w0 * Math.cosh(r0) / Math.cosh(rho * s + r0)]; };
    }
    if (!(length > .001)) { Object.assign(view, to); flight = null; far = false; stale = true; whichMarkers(); wake(); return; }
    flight = {from, to, dx, dy, path, start: 0, ms: quick || clamp(length * 420, 260, 1500), long: d > 200}; if (flight.long !== far) { far = flight.long; whichMarkers(); } hideTip(); wake();
  }
  function fly(now) {
    const f = flight; f.start = f.start || now; const t = clamp((now - f.start) / f.ms, 0, 1);
    if (t === 1) { Object.assign(view, f.to); flight = null; if (far) { far = false; whichMarkers(); } stale = true; return true; }
    const [u, w] = f.path(ease(t)); view.k = Math.max(W, H) / w; view.x = f.from.x + f.dx * u; view.y = f.from.y + f.dy * u;
    if (far && t > .82) { far = false; stale = true; whichMarkers(); }
    return true;
  }
  function drift(dt) {
    const v = glide, slower = Math.exp(-dt / 260); view.x -= v.x * dt / view.k; view.y -= v.y * dt / view.k; hold(view); v.x *= slower; v.y *= slower;
    if (Math.hypot(v.x, v.y) < .02) glide = null; return true;
  }
  function rollOn(dt) {
    const step = still.matches ? 1 : 1 - Math.exp(-dt / 55), k = view.k * (roll.k / view.k) ** step; zoomAt(k, roll.x, roll.y);
    if (Math.abs(view.k / roll.k - 1) < .002) { zoomAt(roll.k, roll.x, roll.y); roll = null; } return true;
  }
  function zoomAt(k, sx, sy) { k = clamp(k, lowest(), NEAREST); const [x, y] = toFlat(sx, sy); view.k = k; view.x = x - (sx - W / 2) / k; view.y = y - (sy - H / 2) / k; hold(view); }
  function zoomBy(times, sx = (W + padding.left - padding.right) / 2, sy = (H + padding.top - padding.bottom) / 2) {
    goal = null; const k = clamp((flight ? flight.to.k : view.k) * times, lowest(), NEAREST), [x, y] = toFlat(sx, sy);
    travel(hold({x: x - (sx - W / 2) / k, y: y - (sy - H / 2) / k, k}), true, 280);
  }
  function bringIn(m) {
    const [x, y] = toScreen(m.x, m.y), e = m.d / 2 + 14, l = padding.left + e, r = W - padding.right - e, t = padding.top + e, b = H - padding.bottom - e;
    if (x >= l && x <= r && y >= t && y <= b) return; goal = null;
    travel({x: view.x + (x < l || x > r ? (x - (l + r) / 2) / view.k : 0), y: view.y + (y < t || y > b ? (y - (t + b) / 2) / view.k : 0), k: view.k}, true);
  }

  /* ----- mouse, fingers and keys ----- */
  const stop = new AbortController(), on = (node, type, act, more) => node.addEventListener(type, act, {signal: stop.signal, ...more});
  const spot = e => { const r = box.getBoundingClientRect(); return [e.clientX - r.left - box.clientLeft, e.clientY - r.top - box.clientTop]; };
  const ours = t => t === canvas || marks.contains(t);       // not the card, the buttons or the tooltip
  const grab = () => { flight = glide = roll = null; if (far) { far = false; whichMarkers(); } hideTip(); };

  on(box, "pointerdown", e => {
    if (e.pointerType === "touch" || e.button || !ours(e.target)) return;
    dragged = false; const [x, y] = spot(e); held = {x, y, x0: x, y0: y, id: e.pointerId, trail: []};
  });
  on(window, "pointermove", e => {
    if (e.pointerType === "touch") return;
    if (!held || held.id !== e.pointerId) { if (e.pointerType === "mouse" && box.contains(e.target)) pointAt(e.target === canvas ? spot(e) : null); return; }
    const [x, y] = spot(e); if (!dragged && Math.hypot(x - held.x0, y - held.y0) < 4) return;
    if (!dragged) { dragged = true; grab(); goal = null; box.classList.add("tm-drag"); pointAt(null); }
    pull(x, y, e.timeStamp);
  });
  function pull(x, y, t) { view.x -= (x - held.x) / view.k; view.y -= (y - held.y) / view.k; hold(view); held.x = x; held.y = y; held.trail.push([t, x, y]); if (held.trail.length > 8) held.trail.shift(); wake(); }
  function letGo(t) {
    const h = held; held = null; box.classList.remove("tm-drag"); if (!h) return;
    const a = h.trail.find(p => t - p[0] < 90), b = h.trail[h.trail.length - 1];
    if (dragged && a && b && b[0] > a[0] && !still.matches) { const vx = (b[1] - a[1]) / (b[0] - a[0]), vy = (b[2] - a[2]) / (b[0] - a[0]); if (Math.hypot(vx, vy) > .12) glide = {x: clamp(vx, -3, 3), y: clamp(vy, -3, 3)}; }
    wake();
  }
  for (const type of ["pointerup", "pointercancel"]) on(window, type, e => { if (held && held.id === e.pointerId) letGo(e.timeStamp); });
  on(box, "pointerleave", e => { if (e.pointerType === "mouse") pointAt(null); });
  // A drag that began on a marker is not a click on it.
  on(box, "click", e => { if (dragged) { e.stopPropagation(); e.preventDefault(); setTimeout(() => { dragged = false; }); } }, {capture: true});

  let tapped = null, wait = 0;
  on(canvas, "click", e => {
    const [x, y] = spot(e), t = performance.now(); clearTimeout(wait);
    if (tapped && t - tapped.t < 320 && Math.hypot(x - tapped.x, y - tapped.y) < 32) { tapped = null; hover = null; closeCard(); zoomBy(2, x, y); return; }
    tapped = {x, y, t}; const land = here() === "boston" && landAt(sheetOf("boston"), ...toFlat(x, y)), town = land && towns[land.name] ? land.name : "";
    hover = town ? land : null; wake();
    // Wait a moment: a second tap means zoom.
    wait = setTimeout(() => { if (town && !(card && card.town === town)) openCard(town); else closeCard(); if (e.pointerType !== "mouse") hover = null; wake(); }, 210);
  });

  let seek = 0;
  function pointAt(p) {
    cancelAnimationFrame(seek); seek = requestAnimationFrame(() => {
      const land = p && here() === "boston" && view.k > 3 ? landAt(sheetOf("boston"), ...toFlat(...p)) : null;
      if (land !== hover) { hover = land; box.classList.toggle("tm-over", !!land); wake(); }
    });
  }

  on(box, "wheel", e => {
    if (gestures === "page" && !e.ctrlKey && !e.metaKey) return;
    e.preventDefault(); if (card && card.node.contains(e.target)) return;
    const [x, y] = spot(e), unit = e.deltaMode === 1 ? 18 : e.deltaMode === 2 ? 300 : 1, k = roll ? roll.k : view.k; flight = glide = null; if (far) { far = false; whichMarkers(); } goal = null; hideTip();
    roll = {k: clamp(k * Math.exp(-clamp(e.deltaY * unit, -240, 240) * (e.ctrlKey ? .0095 : .0021)), lowest(), NEAREST), x, y}; wake();
  }, {passive: false});
  // Safari on a Mac sends a trackpad's pinch as events of its own.
  let turned = 0;
  on(box, "gesturestart", e => { e.preventDefault(); if (!pinch) { grab(); goal = null; turned = view.k; } }, {passive: false});
  on(box, "gesturechange", e => { e.preventDefault(); if (!pinch && turned) { zoomAt(turned * e.scale, ...spot(e)); wake(); } }, {passive: false});
  on(box, "gestureend", e => { e.preventDefault(); turned = 0; }, {passive: false});

  // Fingers. With "page", one finger is left to the browser, so the page scrolls; two always move the map.
  let hinted = 0, from = [0, 0];
  const two = e => { const [a, b] = e.touches, p = spot(a), q = spot(b); return {x: (p[0] + q[0]) / 2, y: (p[1] + q[1]) / 2, d: Math.max(20, Math.hypot(p[0] - q[0], p[1] - q[1]))}; };
  on(box, "touchstart", e => {
    if (!ours(e.target)) return;
    if (e.touches.length === 2) { grab(); held = null; dragged = true; pinch = two(e); goal = null; if (e.cancelable) e.preventDefault(); }
    else if (e.touches.length === 1) {
      dragged = false; from = spot(e.touches[0]); const [x, y] = from; if (glide || flight) grab();
      held = gestures === "map" ? {x, y, x0: x, y0: y, trail: [], touch: true} : null; pinch = null;
    }
  }, {passive: false});
  on(box, "touchmove", e => {
    if (pinch && e.touches.length === 2) {
      if (e.cancelable) e.preventDefault(); const p = two(e); view.x -= (p.x - pinch.x) / view.k; view.y -= (p.y - pinch.y) / view.k; zoomAt(view.k * p.d / pinch.d, p.x, p.y); pinch = p; wake(); return;
    }
    if (!ours(e.target) || e.touches.length !== 1) return;
    const [x, y] = spot(e.touches[0]);
    if (gestures === "page") {                         // someone who drags sideways means the map, so tell them how
      const dx = Math.abs(x - from[0]), dy = Math.abs(y - from[1]); if (dx > 24 && dx > 1.6 * dy) { dragged = true; if (!hinted) { box.classList.add("tm-hinting"); hinted = setTimeout(() => { box.classList.remove("tm-hinting"); hinted = 0; }, 1500); } }
      return;
    }
    if (e.cancelable) e.preventDefault(); if (!held) return;
    if (!dragged && Math.hypot(x - held.x0, y - held.y0) < 6) return;
    if (!dragged) { dragged = true; grab(); goal = null; held.x = x; held.y = y; }
    pull(x, y, e.timeStamp);
  }, {passive: false});
  on(box, "touchend", e => {
    if (pinch) { if (e.touches.length < 2) { pinch = null; const t = e.touches[0]; if (t && gestures === "map") { const [x, y] = spot(t); held = {x, y, x0: x, y0: y, trail: [], touch: true}; } stale = true; wake(); } }
    else if (held && held.touch) letGo(e.timeStamp);
    if (!e.touches.length) setTimeout(() => { dragged = false; }, 60);
  });
  on(box, "touchcancel", () => { pinch = null; if (held && held.touch) letGo(0); dragged = false; stale = true; wake(); });

  on(box, "keydown", e => {
    if (e.key === "Escape") { if (card || tipFor) { closeCard(); hideTip(); e.stopPropagation(); } return; }
    if (e.ctrlKey || e.metaKey || e.altKey || (card && card.node.contains(e.target))) return;
    const go = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]}[e.key];
    if (go) { goal = null; const v = flight ? flight.to : view; travel(hold({x: v.x + go[0] * W * .22 / v.k, y: v.y + go[1] * H * .22 / v.k, k: v.k}), true, 240); }
    else if (e.key === "+" || e.key === "=") zoomBy(2); else if (e.key === "-" || e.key === "_") zoomBy(.5); else if (e.key === "0") { goal = {type: "area"}; frameGoal(true); } else return;
    e.preventDefault();
  });
  on(box, "scroll", () => { box.scrollLeft = box.scrollTop = 0; });      // the browser may try to scroll a focused marker into view

  /* ----- size, theme and start ----- */
  function resize() {
    const w = box.clientWidth, h = box.clientHeight, r = Math.min(3, window.devicePixelRatio || 1); if (!w || !h || (w === W && h === H && r === dpr)) return;
    const first = !W, was = small, sharper = r !== dpr; W = w; H = h; dpr = r; small = Math.min(w, h) < 480; canvas.width = Math.round(w * r); canvas.height = Math.round(h * r);
    if (sharper || was !== small) sprites.clear(); baseView = arranged = null; box.classList.toggle("tm-small", small); measure();
    if (goal) frameGoal(false); else { hold(view); stale = true; }
    if (first) { listLabels(); wake(); } else { cancelAnimationFrame(frame); frame = 0; last = performance.now(); tick(last); }      // at once, or the map would blink
  }
  const sized = new ResizeObserver(resize); sized.observe(box);
  // Moving the window to a sharper or coarser screen doesn't change the size of the box.
  (function screen() { on(matchMedia(`(resolution: ${window.devicePixelRatio}dppx)`), "change", () => { if (!dead) { resize(); screen(); } }, {once: true}); })();
  on(night, "change", restyle); on(still, "change", wake);
  const lettered = () => { if (!dead) { sprites.clear(); stale = true; wake(); } }; if (document.fonts) { on(document.fonts, "loadingdone", lettered); document.fonts.ready.then(lettered); }

  function setGestures(how) { gestures = how === "page" ? "page" : "map"; box.classList.toggle("tm-page", gestures === "page"); }
  function setPadding(p) {
    const was = JSON.stringify(padding); Object.assign(padding, {top: 0, right: 0, bottom: 0, left: 0}, p); if (JSON.stringify(padding) === was) return;
    for (const s in padding) box.style.setProperty("--map-" + s, padding[s] + "px"); if (W) measure(); if (goal) frameGoal(true); wake();
  }
  function go(name) {
    const other = AREAS[name].sheet !== here(); area = name; closeCard(); hideTip(); hover = null; sheetOf(here());
    if (other) for (const l of labels) l.now = l.old = null; whichMarkers(); listLabels();
  }
  function show(name, {animate = true} = {}) { if (!AREAS[name]) return; go(name); goal = {type: "area"}; frameGoal(animate); wake(); }
  function focus(places, {padding: pad, animate = true} = {}) {
    const list = places ? [].concat(places) : null, first = list && markers.find(m => !m.gone && m.place === (list[0].place || list[0])); if (first && first.sheet !== here()) go(first.area);
    goal = list ? {type: "places", places: list, padding: pad} : {type: "area", padding: pad}; frameGoal(animate);
  }

  setGestures(options.gestures); restyle(); resize(); sheetOf("boston");
  // The other two cities are read once the page has settled, so that flying there does not stutter.
  const later = window.requestIdleCallback || (f => setTimeout(f, 600)); for (const n of ["nyc", "chicago"]) later(() => { if (!dead) networkOf(n); });

  return {
    show, setMarkers, setHome, setRoute, focus, point, setPadding, setGestures, restyle,
    view(to) {
      if (to) { goal = flight = glide = roll = null; Object.assign(view, hold({x: flatX(to.lon), y: flatY(to.lat), k: to.scale || view.k})); stale = true; settled = false; wake(); }
      return {area, lat: latOf(view.y), lon: lonOf(view.x), scale: view.k, moving: moving() || !!frame, frames, paints, cost: baseCost, slow, pictures: sprites.size};
    },
    /** What is written on the map right now, with its place on the screen: [{text, x, y, w, h}]. For tests. */
    names: () => labels.filter(l => l.now).map(l => {
      const m = l.marker, p = l.now, s = sprite(p.text, p.style || l.style, l.turn), [x, y] = m ? [m.sx, m.sy] : toScreen(p.x, p.y); return {text: p.text, turned: !!l.turn, x: x + p.dx, y: y + p.dy, w: s.w, h: s.h};
    }),
    destroy() {
      dead = true; cancelAnimationFrame(frame); cancelAnimationFrame(seek); clearTimeout(wait); clearTimeout(hinted); stop.abort(); sized.disconnect(); box.textContent = "";
      box.classList.remove("tm", "tm-page", "tm-small", "tm-drag", "tm-over", "tm-routed", "tm-hinting"); for (const s in padding) box.style.removeProperty("--map-" + s);
    },
  };
}
