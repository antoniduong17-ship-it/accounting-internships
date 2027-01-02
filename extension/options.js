// What is kept, in short, and a button that forgets it.
const $ = id => document.getElementById(id), many = (n, one) => `${n} ${n === 1 ? one : one + "s"}`;
$("home").href = chrome.runtime.getManifest().homepage_url + "#answers";
async function show() {
  const all = await chrome.storage.local.get(null), me = all.me || {}, files = Object.entries(all).filter(([k]) => /^file (resume|transcript)$/.test(k)).map(([, f]) => f.name);
  const answers = Object.entries(me).filter(([k, v]) => typeof v === "string" && v && !/^(year|resume)$/.test(k)).length + (me.answers || []).length, rows = [
    ["Name", [me.first, me.last].filter(Boolean).join(" ")], ["Email", me.email], ["Answers", answers && many(answers, "answer")], ["Resume text", me.resume && many(me.resume.split(/\s+/).length, "word")],
    ["Files", files.join(", ")], ["Cover letters", Object.keys(all.letters || {}).length && many(Object.keys(all.letters).length, "letter")]].filter(([, v]) => v);
  $("kept").replaceChildren(...rows.flatMap(([name, text]) => [["dt", name], ["dd", text]].map(([tag, t]) => { const n = document.createElement(tag); n.textContent = t; return n; })));
  $("kept").hidden = $("forget").hidden = !(me.email || me.first || files.length || me.resume);
  if ($("forget").hidden && !$("said").textContent) $("said").textContent = "Nothing yet.";
}
let sure = false;
$("forget").addEventListener("click", async () => {
  if (!sure) { sure = true; $("forget").textContent = "Yes, forget all of it"; $("said").textContent = "The page of openings keeps its own copy. Clear that one there, under “Answers and files for application forms”. Otherwise it is handed over again the next time you open that page."; return; }
  await chrome.storage.local.clear(); await chrome.storage.session.clear();
  $("said").textContent = "Forgotten."; await show();
});
show();
