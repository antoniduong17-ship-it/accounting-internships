// How a posting compares with what you entered about yourself. It only ever says what the posting itself says.
import { db, me } from "./data.js?v=dev";
import { monthYear } from "./util.js?v=dev";

export const hasDetails = () => Boolean(me.grad || me.year || me.gpa || me.visa);

// The class you are in this school year: the one you picked, or worked out from when you graduate. A school year runs from August to July.
export const CLASSES = ["Graduate student", "Senior", "Junior", "Sophomore", "First-year"];
export const schoolYear = (d = new Date()) => d.getFullYear() + (d.getMonth() >= 7 ? 1 : 0);
export function yearFrom(grad, now = new Date()) {
  if (!grad) return "";
  const [y, m] = grad.split("-").map(Number), left = y + (m >= 8 ? 1 : 0) - schoolYear(now);
  return left < 0 ? "" : CLASSES[left + 1] || "";
}
export function classYear(now = new Date()) {
  const at = CLASSES.indexOf(me.year);
  return at < 0 ? yearFrom(me.grad, now) : CLASSES[Math.max(0, at - Math.max(0, schoolYear(now) - (me.yearIn || schoolYear(now))))];
}
// Which classes a phrase such as "Rising junior or senior" lets in, as of this school year.
const NAMED = [/graduate student|master|\bgraduates?\b/, /senior|close to graduating/, /junior/, /sophomore/, /first-year|freshman|freshmen/];
export function classesIn(text) {
  const s = text.toLowerCase().replace(/undergraduate/g, ""), at = NAMED.map((r, i) => r.test(s) ? i : -1).filter(i => i >= 0);
  if (/credit/.test(s) || !at.length) return null;
  const all = /or above|or higher|and above/.test(s) ? at.flatMap(i => CLASSES.map((_, k) => k).filter(k => k <= i)) : at;
  return new Set(all.map(i => CLASSES[i + (/rising/.test(s) ? 1 : 0)]).filter(Boolean));       // a rising senior is a junior today
}
// The month in which a job starts at the earliest, as far as its season tells.
const STARTS = { winter: "01", spring: "01", summer: "06", fall: "09" };
const startOf = season => { const m = /^(?:(\w+) )?(\d{4})$/.exec(season); return m ? `${m[2]}-${STARTS[(m[1] || "").toLowerCase()] || "01"}` : ""; };
// The classes that you'll be in by then: a sophomore of this winter is a junior in the next one. Of a job that names only its year, nobody knows the month.
// A summer lies between two of them, and "after" takes in the later one.
function classesThen(job, after, now = new Date()) {
  const at = CLASSES.indexOf(classYear(now)), starts = job.seasons.flatMap(s => /^\d{4}$/.test(s) ? [s + "-01", s + "-09"] : [startOf(s)]).filter(Boolean);
  const then = starts.flatMap(s => { const i = at + schoolYear(now) - schoolYear(new Date(+s.slice(0, 4), s.slice(5) - 1)); return after && /-06$/.test(s) ? [i, i - 1] : [i]; });
  return at < 1 ? [] : then.filter(i => i > 0).map(i => CLASSES[i]);
}
export function startsAfterYou(job) {
  const starts = job.seasons.map(startOf);
  return Boolean(me.grad && starts.length) && starts.every(s => s && s >= me.grad);
}

const short = gpa => gpa.toFixed(2).replace(/0$/, "");              // 3.5 and 3.25

// { state: "yes" | "no" | "check", text, brief } for each thing that the posting asks for. "what" names the ones that decide whether it fits.
export function compare(job) {
  const out = [], add = (state, text, brief, what) => out.push({ state, text, brief, what });
  const grads = job.graduates || [], inTime = me.grad && grads.length > 0 && (!grads[0] || me.grad >= grads[0]) && (!grads[1] || me.grad <= grads[1]);      // "Jun 2029 or earlier" has no first month
  if (job.graduation) {
    if (!me.grad || !grads.length) add("check", `Wants people graduating ${job.graduation}`, "Graduation date");
    else if (inTime) add("yes", `You graduate in ${monthYear(me.grad)}. It wants ${job.graduation}`, "", "class");
    else add("no", `Wants people graduating ${job.graduation}. You graduate in ${monthYear(me.grad)}`, `Wants ${job.graduation} graduates`);
  }
  if (job.standing && !(job.graduation && me.grad && grads.length)) {
    // "Rising" means when the job starts. Without that word it can mean today or then, so if only the class you'll be in then is right, ask.
    const rises = /rising/i.test(job.standing), then = classesThen(job, !rises), rising = rises && then.length > 0;
    const mine = classYear(), fits = classesIn(job.standing), other = then.find(c => c !== mine && fits && fits.has(c));
    const asks = `Asks for: ${job.standing.toLowerCase()}`, you = `You're a ${mine.toLowerCase()} this year${other ? ` and a ${other.toLowerCase()} by then` : ""}`;
    if (!mine || !fits) add("check", asks, job.standing);
    else if (rising ? then.some(c => fits.has(c)) : fits.has(mine)) add("yes", `${asks}. ${you}`, "", "class");
    else if (other) add("check", `${asks}. ${you}. Ask which it means`, job.standing);
    else add("no", `${asks}. ${you}`, `For: ${job.standing.toLowerCase()}`);
  }
  if (!inTime && startsAfterYou(job) && !/graduate/i.test(job.standing || "")) add("check", `Starts after you graduate in ${monthYear(me.grad)}. Ask whether it takes graduates`, "Starts after you graduate");
  const gpa = parseFloat(job.gpa), mine = parseFloat(me.gpa);
  if (gpa) {
    const wish = /prefer/.test(job.gpa);
    const it = short(gpa), a = /^8/.test(it) ? "an" : "a";
    if (!mine) add("check", wish ? `Prefers ${a} ${it} GPA` : `Asks for ${a} ${it} GPA`, `${it} GPA`);
    else if (mine >= gpa) add("yes", `Your ${short(mine)} GPA meets the ${it} it ${wish ? "prefers" : "asks for"}`, "", "gpa");
    else add(wish ? "check" : "no", wish ? `Prefers ${a} ${it} GPA, a bit above yours. You can still apply` : `Asks for ${a} ${it} GPA, above yours`, wish ? `Prefers ${it} GPA` : `Asks for ${it} GPA`);
  }
  const citizens = /citizen/i.test(job.visa || "");
  if (me.visa) job.visa ? add("no", citizens ? "Only for US citizens and permanent residents" : "Doesn't sponsor a visa", citizens ? "Citizens and residents only" : "No visa sponsorship") : add("check", "Doesn't mention visa sponsorship. Ask before you apply", "", "visa");
  else if (job.visa) citizens ? add("check", "Only for US citizens and permanent residents", "Citizens and residents only") : add("yes", "Doesn't sponsor a visa, and you don't need one");
  if (job.only) add("check", job.only, job.only.length < 34 ? job.only : "Who can apply");
  if (job.cpa) add(me.cpa ? "yes" : "check", me.cpa ? "Wants people on the way to the CPA, and you are" : "Wants people on the way to the CPA", "CPA track");
  if ((job.majors || []).length && me.major) {
    const m = me.major.toLowerCase().replace(/accountancy/g, "accounting"), hit = job.majors.some(x => m.includes(x.toLowerCase()));
    if (hit) add("yes", `Names ${me.major} among its majors`);
    else add("check", `Names other majors: ${job.majors.join(", ")}`, "Major");
  }
  return out;
}
// "yes": your class or graduation date is what it asks for. "gpa": only your GPA is. "no": it rules you out. "": it asks for nothing you could compare.
// A posting that is silent about visas is no reason to doubt the rest, so that stands apart ("open").
export function verdict(job) {
  const all = compare(job), of = s => all.filter(c => c.state === s), no = of("no"), fits = of("yes").map(c => c.what), check = of("check").filter(c => c.what !== "visa");
  return { all, no, yes: of("yes"), check, open: all.length > no.length + of("yes").length + check.length, fits, state: no.length ? "no" : fits.includes("class") ? "yes" : fits.includes("gpa") ? "gpa" : "" };
}
// What a row says about it.
export function fitText(v) {
  if (v.state !== "yes" && v.state !== "gpa") return "";
  return v.state === "yes" && !v.open ? "Fits you" : v.state === "gpa" ? "GPA fits" : v.fits.includes("gpa") ? "Class and GPA fit" : "Class fits";
}

// ---------- what your resume says ----------
const LOOK = {
  "Microsoft Office": /\b(microsoft office|ms office|office suite|office 365|excel|powerpoint)\b/i, "Excel": /\bexcel\b/i, "PowerPoint": /power ?point/i, "Power BI": /power ?bi\b/i, "SQL": /\bsql\b/i,
  "QuickBooks": /quick ?books/i, "NetSuite": /net ?suite/i, "SAP": /\bSAP\b/, "UltraTax": /ultra ?tax/i, "CCH": /\bcch\b|axcess|prosystem/i, "VBA": /\bvba\b|macros?\b/i, "R": /\bR\b(?!&)/,
  "Reconciliations": /reconcil/i, "Journal entries": /journal entr/i, "General ledger": /general ledger|\bG\/L\b|\bGL\b/i, "Month-end close": /month[- ]end|closing process|\bclose process/i, "Financial statements": /financial statement/i,
  "Accounts payable": /accounts? payable|\bA\/P\b|\bAP ?(?:[/&,]|and) ?AR\b|\bAP (?:invoic|process|aging|clerk)/i, "Accounts receivable": /accounts? receivable|\bA\/R\b|\bAP ?(?:[/&,]|and) ?AR\b|\bAR (?:invoic|process|aging|clerk)/i, "Tax returns": /tax return|tax prep|\b1040|\bVITA\b/i, "Tax research": /tax research/i, "Audit testing": /audit/i,
  "Internal controls": /internal control/i, "SOX": /\bSOX\b|sarbanes/i, "GAAP": /\bGAAP\b/i, "Budgeting": /budget/i, "Forecasting": /forecast/i, "Variance analysis": /varianc/i, "Financial modeling": /financial model|\bmodel(?:l)?ing\b/i,
  "Data analysis": /data anal|analy[sz]ed? data|analytics/i, "Payroll": /payroll/i, "Valuation": /valuation/i, "Cost accounting": /cost accounting/i,
};
const words = s => new RegExp("(^|[^a-z0-9])" + s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "([^a-z0-9]|$)", "i");
// Most postings name no skills. Then we take what the others in the same field name most ("others").
function usual(job) {
  const n = new Map();
  for (const j of db.jobs) if (j.id !== job.id && j.fields.some(f => job.fields.includes(f))) for (const s of new Set([...j.tools, ...j.topics])) n.set(s, (n.get(s) || 0) + 1);
  return [...n].filter(([, k]) => k > 2).sort((a, b) => b[1] - a[1]).slice(0, 8).map(([s]) => s);
}
export function skills(job) {
  const named = [...new Set([...(job.tools || []), ...(job.topics || [])])], all = named.length || !me.resume ? named : usual(job);
  if (!me.resume || !all.length) return { all, has: [], lacks: [] };
  const has = all.filter(s => (LOOK[s] || words(s)).test(me.resume));
  return { all, has, lacks: all.filter(s => !has.includes(s)), others: !named.length };
}
