// Two small charts of what postings pay: every posting as a dot, and one posting among the others.
import { el, fill, styled, plural } from "./util.js?v=dev";
import { db, hourly } from "./data.js?v=dev";

const money = n => "$" + (n % 1 ? n.toFixed(n < 100 ? 2 : 0) : n), middle = r => (r[0] + r[1]) / 2, round = n => Math.round(n * 2) / 2;
const median = list => { const s = [...list].sort((a, b) => a - b), m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };
const LOW = 14, HIGH = 60, STEP = 2;

// One dot for each posting, stacked by the middle of its pay range. The list under it says the same in words.
export function payChart(jobs, open) {
  const paid = jobs.map(j => [j, hourly(j)]).filter(([, r]) => r), columns = new Map(), tip = el("div", { class: "tip", hidden: true });
  for (const [j, r] of paid.sort((a, b) => middle(a[1]) - middle(b[1]))) {
    const at = Math.min(HIGH - STEP, Math.max(LOW, Math.floor(middle(r) / STEP) * STEP));
    if (!columns.has(at)) columns.set(at, []);
    columns.get(at).push(j);
  }
  if (!paid.length) return null;
  const across = matchMedia("(max-width: 45rem)").matches ? 1 : 2;                  // on a phone there's no room for two dots side by side
  const tall = Math.max(...[...columns.values()].map(c => Math.ceil(c.length / across))), half = median(paid.map(([, r]) => middle(r))), x = v => (v - LOW) / (HIGH - LOW) * 100 + "%";
  const plot = el("div", { class: "plot" + (across > 1 ? "" : " single"), role: "img", "aria-label": `${plural(paid.length, "posting")} by pay. Half of them pay ${money(round(half))} an hour or more. The list below gives each one's pay.` });
  styled(plot, { "--tall": tall });
  plot.append(styled(el("div", { class: "half" }, el("span", null, `Half pay ${money(round(half))} or more`)), { left: x(half) }));
  for (const [at, list] of columns) {
    const col = styled(el("div", { class: "col", "aria-hidden": "true" }), { left: x(at), width: STEP / (HIGH - LOW) * 100 + "%" });
    list.forEach((j, i) => {
      const dot = el("span", { class: "dot", onclick: e => open(j, e) });            // for the mouse only: the list below has the same postings
      const show = () => {
        fill(tip, el("b", null, j.pay), el("span", null, j.title), el("span", null, j.company)); tip.hidden = false;
        const p = plot.getBoundingClientRect(), d = dot.getBoundingClientRect();
        styled(tip, { left: Math.min(Math.max(0, d.left - p.left - tip.offsetWidth / 2 + d.width / 2), p.width - tip.offsetWidth) + "px", bottom: p.bottom - d.top + 8 + "px" });
      };
      dot.addEventListener("mouseenter", show); dot.addEventListener("mouseleave", () => { tip.hidden = true; });
      if (i % across === 0) col.append(el("div"));
      col.lastChild.append(dot);
    });
    plot.append(col);
  }
  const axis = el("div", { class: "axis", "aria-hidden": "true" }, [20, 30, 40, 50].map(v => styled(el("span", null, "$" + v), { left: x(v) })));
  plot.append(tip);
  return el("div", { class: "pays" }, plot, axis, el("p", { class: "hint" }, "Each dot is a posting, placed at the middle of its pay an hour. Yearly, monthly and weekly pay is turned into an hourly rate for a 40-hour week."));
}

// What it comes to over the whole internship, when the posting tells how long it lasts.
const MONTH = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
function weeksOf(job) {
  const said = /^(\d+)(?:–(\d+))? weeks$/.exec(job.length || ""), days = /^([A-Z][a-z]{2}) (\d+) – ([A-Z][a-z]{2}) (\d+)$/.exec(job.dates || "");
  if (said) return [+said[1], +(said[2] || said[1])];
  if (!days) return null;
  const [a, b] = [Date.UTC(2027, MONTH.indexOf(days[1]), days[2]), Date.UTC(2027, MONTH.indexOf(days[3]), days[4])], n = Math.ceil(((b - a) / 864e5 + (b < a ? 365 : 0) + 1) / 7);
  return [n, n];
}
export function inAll(job) {
  const rate = hourly(job), weeks = weeksOf(job), some = /^(\d+(?:\.\d+)?)(?:–(\d+(?:\.\d+)?))? hours a week$/.exec(job.hours || "");
  if (!rate || !weeks || /^up to/i.test(job.pay) || job.hours && !some && !/^full-time$/i.test(job.hours)) return "";
  const hours = some ? [+some[1], +(some[2] || some[1])] : [40, 40], at = i => "$" + (Math.round(rate[i] * hours[i] * weeks[i] / 100) * 100).toLocaleString("en-US"), [low, high] = [at(0), at(1)];
  return `About ${low === high ? low : `${low} to ${high}`} over ${weeks[0] === weeks[1] ? weeks[0] : weeks.join("–")} weeks${some ? "" : " of 40 hours"}, before tax`;
}

// Where this posting's pay sits among all the others that give it.
export function payAmong(job) {
  const mine = hourly(job), others = db.jobs.filter(j => j.id !== job.id).map(j => [j, hourly(j)]).filter(([, r]) => r);
  if (!mine || others.length < 10) return null;
  const same = others.filter(([j]) => j.fields.some(f => job.fields.includes(f)) && !(j.fields.length > 2)), kin = same.length >= 8 ? median(same.map(([, r]) => middle(r))) : null;
  const less = others.filter(([, r]) => middle(r) < middle(mine) - .01).length, x = v => Math.min(100, Math.max(0, (v - LOW) / (HIGH - LOW) * 100));
  const strip = el("div", { class: "strip", "aria-hidden": "true" }, others.map(([, r]) => styled(el("i"), { left: x(middle(r)) + "%" })),
    styled(el("b"), { left: x(mine[0]) + "%", width: Math.max(1.2, x(mine[1]) - x(mine[0])) + "%" }), el("div", { class: "axis" }, [20, 30, 40, 50].map(v => styled(el("span", null, "$" + v), { left: x(v) + "%" }))));
  const text = less === 0 ? `Lower than the other ${others.length} postings that give their pay.` : `Higher than ${less} of the ${others.length} other postings that give their pay.`;
  return [el("p", null, text, kin && ` The middle for ${job.fields[0].toLowerCase()} internships here is ${money(round(kin))} an hour.`), strip];
}
