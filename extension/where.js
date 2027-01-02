// Which posting does an address belong to, and is a page still part of the application that was begun? Only the address counts here, since a page can say of itself whatever it likes.
globalThis.aiWhere ??= (() => {
  // The language in an address comes and goes, and where somebody found a link says nothing about the job.
  const parts = url => { const u = new URL(url); return { url: u, name: u.hostname, host: u.host.replace(/^www\./, ""), path: u.pathname.replace(/^\/[a-z]{2}-[A-Z]{2}(?=\/)/, "").replace(/\/+$/, ""), query: u.searchParams }; };
  const NOISE = /^(utm_|rx_|lever-|lang|locale|src|source|ref|gh_src|mobile|width|height|bga|needsredirect|ja?n1offset|in_iframe|iisn?$|trk$|fbclid|gclid)/i;
  const GREENHOUSE = /(^|\.)greenhouse\.io$/;
  // Where many employers share one server, this part of the address names the employer. Everywhere else the name of the server does.
  const SHARED = { "smartrecruiters.com": /^\/(?:oneclick-ui\/company\/)?([^/?]+)/, "ultipro.com": /^\/([^/?]+)/, "dayforcehcm.com": /^\/(?:[a-z]{2}-[A-Z]{2}\/)?([^/]+\/[^/?]+)/, "paycomonline.net": /\/portal\/(\w+)/, "adp.com": /[?&]cid=([\w-]+)|[?&]c=(\d+)|^\/([^/?]+)\/cx\b/, "myworkdaysite.com": /\/recruiting\/([^/?]+)/ };
  const employer = u => { const at = Object.keys(SHARED).find(k => u.hostname.endsWith("." + k)); return at ? ((SHARED[at].exec(u.pathname + u.search) || []).slice(1).find(Boolean) || "").toLowerCase() : u.host; };
  // The part that stands for the job: the last one with a number that isn't only a year, and the word in front of it too when it is short, as in "jobs/1234".
  function jobIn(path) { const all = path.split("/").filter(Boolean), i = all.findLastIndex(w => /\d/.test(w.replace(/\b(19|20)\d\d\b/g, ""))); return i < 0 ? "" : all[i].length < 6 && i ? `${all[i - 1]}/${all[i]}` : all[i]; }
  const has = (path, job) => Boolean(job) && `${path}/`.includes(`/${job}/`);
  const STEP = /^\/(apply|application|form|c\/new)\b/i;

  // Is this the page of that posting, or the form that belongs to it?
  function covers(posting, url) {
    try {
      const a = parts(posting), b = parts(url);
      if (GREENHOUSE.test(b.name)) {                       // also when the form is shown inside of the employer's own page
        const number = a.query.get("gh_jid") || GREENHOUSE.test(a.name) && (/\/jobs\/(\d+)/.exec(a.path) || [])[1];
        return Boolean(number) && (has(b.path, `jobs/${number}`) || b.query.get("token") === number || b.query.get("gh_jid") === number);
      }
      const own = [...a.query].filter(([k]) => !NOISE.test(k));
      if (a.host !== b.host || employer(a.url) !== employer(b.url) || !own.every(([k, v]) => b.query.get(k) === v)) return false;
      if (b.path === a.path) return true;
      return b.path.startsWith(a.path + "/") && (own.length > 0 || Boolean(jobIn(a.path)) || STEP.test(b.path.slice(a.path.length))) || has(b.path, jobIn(a.path));
    } catch { return false; }
  }

  // The next pages of an application often have other addresses. They are on the same server, they are the same employer's, and they name no other job.
  const WHOLE = /(^|\.)(greenhouse\.io|lever\.co|ashbyhq\.com|workable\.com|jobvite\.com|paylocity\.com|successfactors\.(com|eu))$/;      // shared as well, and here the address of the posting stays from the first page to the last
  const ANOTHER = /\/(jobs?|requisitions?|postings?|opp|o|p|j|jobdetail|details)\/[^/]/i;
  function goesOn(start, url) {
    try {
      if (covers(start, url)) return true;
      const a = parts(start), b = parts(url), who = employer(a.url);
      if (a.host !== b.host || WHOLE.test(b.name) || !who || who !== employer(b.url)) return false;
      if (has(b.path, jobIn(a.path))) return true;
      return !ANOTHER.test(b.path) && ![...a.query].some(([k, v]) => /id$|job|req|opp/i.test(k) && b.query.has(k) && b.query.get(k) !== v);
    } catch { return false; }
  }
  return { covers, goesOn };
})();
