#!/usr/bin/env python3
"""Once a week, looks after everything that people wrote down by hand. The rest of the list
looks after itself, but nobody would notice a link here that has died.

    python3 scraper/selfcheck.py             check, then write site/data/links.json and print the report
    python3 scraper/selfcheck.py --issue     and keep one GitHub issue up to date with it (needs gh)

It opens every link in byhand.json, boards.json (employers without a list), employers.json,
events.json and guide.json, where the site's robots.txt allows that. It looks whether each email
address still stands on the page it was taken from, and whether each employer's stock symbol still
trades. It says what runs out within a month: train times, notes with a last day, dated events,
opening dates.

site/data/links.json names the links that are gone. The page then leaves them out, and a
posting by hand that is gone leaves the list, until someone corrects the file it is in.
"""
import argparse
import html
import http.client
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlsplit

import alerts
import boards
import feeds

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(HERE, "..", "site")
LINKS = os.path.join(SITE, "data", "links.json")
LABEL = "weekly-check"
SOON = 30                                # days of warning
BEGUN = 45                               # days after which a round that a firm had announced is no news any more (JUST in site/js/data.js)
LOOKED_UP = {"when firms usually open (opens in employers.json)": ("2026-12-30", 240), "addresses and contact pages (employers.json)": ("2026-12-31", 300), "what comes after applying (guide.json)": ("2026-12-31", 300)}      # when someone last went through these, and after how many days it's time again
TRAINS_UNTIL = "2027-04-03"              # the last day of the timetable in trains.json
SYMBOLS = "https://www.nasdaqtrader.com/dynamic/SymDir/%slisted.txt"           # what trades in the United States: one list for Nasdaq, one for the other exchanges
FEW_EVENTS = 8                           # in the next two months
FAILING = timedelta(days=3)
GIVE_UP = 3                              # a site that doesn't answer this often is left alone
MINUTES = 12                             # and after this long, so is everything that is left
MANY = 150                               # of the links that nobody could open, this many are named
CLOSED = re.compile(r"(?:no longer (?:available|accepting|active|open)|(?:position|posting|job|opportunity|role) (?:has been|is|was) (?:filled|closed|removed|expired)|applications (?:are|is|have) (?:now )?closed"
                    r"|(?:job|posting|position) (?:not found|you (?:are|were) looking for)|has expired)", re.I)
NOT_YET = re.compile(r"\b(?:until|once|when|if|after|unless|before)\s+(?:[\w'’-]+\s+){0,3}$", re.I)      # "until the opportunity is filled" says that it's open
MISSING = re.compile(r"\b404\b|not found|page (?:can ?not|can't) be found|page (?:does ?n.t|does not|no longer) exist", re.I)
SKIP = re.compile(r"(?:^|\.)(?:linkedin\.com|joinhandshake\.com|indeed\.com|myworkdayjobs\.com|myworkdaysite\.com)$")      # closed to programs, or read by the scraper at its own pace


def read(*path):
    with open(os.path.join(*path), encoding="utf-8") as f:
        return json.load(f)


# ---------- the links ----------

def links(byhand, lists, employers, events, today, guide={}):
    """{link: [where it is written]} for all that people wrote down. A posting comes first, because it needs a closer look."""
    out = OrderedDict()

    def add(url, where):
        if url and re.match(r"https?://", url) and where not in out.setdefault(url, []):
            out[url].append(where)
    for r in byhand:
        if r["until"] >= today.isoformat():
            add(r["url"], "byhand.json: %s, %s" % (r["employer"], r["title"]))
    for b in lists:
        if b["ats"] == "none" or b.get("url"):
            add(b.get("url"), "boards.json: %s" % b["name"])
    for name, e in employers.items():
        for key, url in [("site", e.get("site")), ("students", e.get("students")), ("page", e.get("page")), ("people", e.get("people", {}).get("url")), ("opens", e.get("opens", {}).get("from"))] + [
                ("email", m["from"]) for m in e.get("email", [])] + [("ask", m["url"]) for m in e.get("ask", [])] + [("runs", r["from"]) for r in e.get("runs", [])]:
            add(url, "employers.json: %s, %s" % (name, key))
        add(e.get("form", {}).get("from"), "employers.json: %s, form" % name)
    for name, g in guide.get("firms", {}).items():
        for x in g["steps"] + g.get("tips", []):
            add(x.get("from"), "guide.json: %s" % name)
    for p in guide.get("parts", []):
        for b in p["blocks"]:
            for url in [x.get("from") for x in b.get("points", [])] + [x["url"] for x in b.get("links", [])]:
                add(url, "guide.json: %s" % p["title"])
    for x in events:
        if (x.get("ends") or x.get("date") or "9999") >= today.isoformat():
            add(x["url"], "events.json: %s" % x["name"])
    return out


def addresses(employers):
    """{page: [address]} for the email addresses that a program can see on their page. "script" marks the others, which only a browser shows."""
    out = defaultdict(list)
    for e in employers.values():
        for m in e.get("email", []):
            if not m.get("script"):
                out[m["from"]].append(m["to"])
    return out


def missing(text, wanted):
    """The addresses that aren't on a page. Some are broken up with <wbr>, some are written the way links write them."""
    shown = urllib.parse.unquote(html.unescape(re.sub(r"</?wbr\s*/?>|\u200b|&#8203;", "", text))).lower()
    return [a for a in wanted if a.lower() not in shown]


def visit(url, whole=False):
    """(status, final address, the page's text) of a link."""
    boards.take_turn(urlsplit(url).netloc)
    ask = urllib.request.Request(url, headers={"User-Agent": boards.HEADERS["User-Agent"], "Accept": "text/html,application/xhtml+xml,application/pdf,*/*"})
    try:
        with urllib.request.urlopen(ask, timeout=25) as r:
            text = r.read(4000000 if whole else 400000).decode("utf-8", "replace") if "html" in (r.headers.get("Content-Type") or "") else ""
            return r.status, r.geturl(), text
    except urllib.error.HTTPError as e:
        return e.code, url, ""


def title_of(text):
    found = re.search(r"<title[^>]*>(.*?)</title>", text, re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(found.group(1))).strip() if found else ""


def verdict(url, status, final, text, posting=False):
    """("ok" | "gone" | "closed" | "unclear", why). "closed" is for a person to look at: the words may be about another job."""
    if status in (404, 410):
        return "gone", "answers %d" % status
    if status >= 400 or status == 202:
        return "unclear", "answers %d" % status
    if MISSING.search(title_of(text)):
        return "gone", "says that the page isn't there"
    deep, landed = urlsplit(url).path.strip("/"), urlsplit(final)
    if deep and not landed.path.strip("/") and not landed.fragment and not landed.query and not urlsplit(url).query:
        return "gone", "leads to the front page"
    shown = re.split(r"<script\b", boards.page_text(text), flags=re.I)[0] if posting and text else ""       # without the texts that a script keeps ready, also when a long page was cut off inside one
    said = boards.squash(shown)[:20000]
    if any(not NOT_YET.search(said[max(0, m.start() - 60):m.start()]) for m in CLOSED.finditer(said)):
        return "closed", "seems to say that it has closed"
    return "ok", ""


def look(url, posting=False, wanted=()):
    if SKIP.search(urlsplit(url).netloc):
        return "skipped", ""
    try:
        if not boards.allowed(url):
            return "skipped", ""
        status, final, text = visit(url, bool(wanted))
        state, why = verdict(url, status, final, text, posting=posting)
        lost = missing(text, wanted) if state == "ok" and text else []
        return ("moved", "no longer shows " + ", ".join(lost)) if lost else (state, why)
    except boards.RateLimited as e:
        return "unclear", "no time left for it" if "time" in str(e) else "asked us to slow down"
    except (OSError, http.client.HTTPException, RuntimeError, ValueError) as e:
        reason = getattr(e, "reason", e)
        return "unclear", re.sub(r"\s+", " ", str(reason) or type(reason).__name__)[:80]


def check_links(found, again=20, wanted={}):
    """{link: (state, why)}. The links of one site are opened one after another, with a rest between them. wanted: {page: [addresses that should be on it]}"""
    out = {}

    def look_at(urls, minutes):
        sites, end = defaultdict(list), time.monotonic() + minutes * 60
        for url in urls:
            sites[urlsplit(url).netloc].append(url)
        boards.until = end                       # a few sites want ten minutes between two pages: a wait that can't end in time doesn't start

        def one_site(urls):
            misses = 0
            for i, url in enumerate(urls):
                if misses == GIVE_UP or time.monotonic() > end:
                    out[url] = "unclear", "its site doesn't answer" if misses == GIVE_UP else "no time left for it"
                    continue
                if i:
                    time.sleep(1)
                out[url] = look(url, found[url][0].startswith("byhand"), wanted.get(url, ()))
                misses = misses + 1 if "timed out" in out[url][1] else 0
        with ThreadPoolExecutor(24) as pool:
            list(pool.map(one_site, sorted(sites.values(), key=len, reverse=True)))
    look_at(found, MINUTES)
    # Nothing is called gone after one look.
    doubtful = [u for u, (state, _) in out.items() if state in ("gone", "moved")]
    if doubtful:
        time.sleep(again)
        look_at(doubtful, MINUTES / 4)
    boards.until = float("inf")
    return out


# ---------- what runs out ----------

def day_text(text):
    day = date.fromisoformat(text)
    return "%s %d" % (day.strftime("%B"), day.day)


def running_out(byhand, lists, events, today, trains=TRAINS_UNTIL, looked_up=LOOKED_UP, employers={}):
    soon, out = (today + timedelta(SOON)).isoformat(), []
    if trains <= soon:
        out.append("The train times end on %s. The MBTA's next timetable goes into `site/trains.json` with `tools/trains.py`, and its last day into `TRAINS_UNTIL` in `scraper/selfcheck.py`." % day_text(trains))
    days = defaultdict(list)
    for r in byhand:
        if today.isoformat() <= r["until"] <= soon and not r.get("deadline"):
            days[r["until"]].append(r["employer"])
    for day, names in sorted(days.items()):
        names = sorted(set(names))
        out.append("On %s these postings leave the list unless someone looks at them again: %s." % (day_text(day), ", ".join(names)))
    days = defaultdict(list)
    for b in lists:
        if today.isoformat() <= b.get("until", "") <= soon and not any(r["employer"] == b["name"] for r in byhand):
            days[b["until"]].append(b["name"])
    for day, names in sorted(days.items()):
        out.append("On %s what we say about these employers ends: %s." % (day_text(day), ", ".join(sorted(set(names)))))
    back = sorted({b["name"] for b in lists if b.get("down", "9999") < today.isoformat()})
    if back:
        out.append("These job lists should be back, so `down` can go from `scraper/boards.json`: %s." % ", ".join(back))
    ahead = [x for x in events if x["kind"] == "event" and today.isoformat() <= x["date"] <= (today + timedelta(60)).isoformat()]
    if len(ahead) < FEW_EVENTS:
        out.append("Only %d events are left for the next two months in `site/events.json`." % len(ahead))
    past = sorted(name for name, e in employers.items() if e.get("opens", {}).get("next", "9999") <= (today - timedelta(BEGUN)).isoformat())
    if past:
        out.append("The first day that these firms had announced is long past, so `opens` in `site/employers.json` needs a new look: %s." % ", ".join(past))
    for what, (day, days) in looked_up.items():
        if today >= date.fromisoformat(day) + timedelta(days):
            out.append("It's time to look up %s again. Someone last did on %s." % (what, "%s, %s" % (day_text(day), day[:4])))
    return out


def failing(states, lists, now):
    """Employers whose lists have been unreadable for days, with the reason."""
    names, out = {"%s/%s" % (b["ats"], b.get("board")): b["name"] for b in lists}, []
    for key, row in states.items():
        if row.get("failing") and key in names and now - alerts.when(row["failing"]) > FAILING:
            out.append((names[key], row.get("error", ""), row["failing"][:10]))
    return sorted(out)


# ---------- the report ----------

def safe(text):
    return re.sub(r"([\\`*_\[\]<>|])", r"\\\1", text).replace("@", "&#64;")


def report(found, results, ending, broken, other, today):
    """The issue's text, or "" when everything is fine."""
    gone, closed, moved = ([(u, why) for u, (state, why) in results.items() if state == wanted] for wanted in ("gone", "closed", "moved"))
    unclear = [(u, why) for u, (state, why) in results.items() if state == "unclear"]
    if not (gone or closed or moved or ending or broken or other):
        return ""
    row = lambda u, why: "- %s: <%s> %s" % ("; ".join(safe(w) for w in found[u]), u, why)
    out = ["Checked on %s %d, %d: %d links that people wrote down." % (today.strftime("%B"), today.day, today.year, len(found)), ""]
    if other:
        out += ["## Needs a look", *("- " + x for x in other), ""]
    if gone:
        out += ["## Links that are gone", "The page leaves these out until someone corrects them.", "", *(row(u, why) for u, why in sorted(gone, key=lambda x: found[x[0]])), ""]
    if moved:
        out += ["## Email addresses that are no longer on their page", "The list still shows them. Look for the new one, or take it out of `site/employers.json`.", "", *(row(u, safe(why)) for u, why in sorted(moved, key=lambda x: found[x[0]])), ""]
    if closed:
        out += ["## Postings that may have closed", "They stay on the page. If one has closed, take it out of `scraper/byhand.json`.", "", *(row(u, why) for u, why in sorted(closed, key=lambda x: found[x[0]])), ""]
    if ending:
        out += ["## Runs out soon", *("- " + x for x in ending), ""]
    if broken:
        out += ["## Job lists that couldn't be read for days", *("- %s, since %s: %s" % (safe(name), day_text(since), safe(why or "no reason given")) for name, why, since in broken), ""]
    if unclear:
        out += ["<details><summary>%d more links that didn't let a program in, so nobody knows</summary>" % len(unclear), "", *(row(u, why) for u, why in sorted(unclear, key=lambda x: found[x[0]])[:MANY]), *(["- and %d more" % (len(unclear) - MANY)] if len(unclear) > MANY else []), "", "</details>", ""]
    return "\n".join(out)[:60000]                              # GitHub takes 65,536 letters


def gh(*words, text=None):
    return subprocess.run(("gh",) + words, input=text, capture_output=True, text=True, check=True).stdout


def keep_issue(body, gone, run=gh):
    """One open issue at most. It is rewritten each week, gets a comment when something new broke, and is closed when all is well."""
    open_ones = json.loads(run("issue", "list", "--label", LABEL, "--state", "open", "--json", "number,body", "--limit", "5"))
    if not body:
        for x in open_ones:
            run("issue", "close", str(x["number"]), "--comment", "Everything opens again, and nothing runs out in the next month.")
        return "closed" if open_ones else "nothing to say"
    if not open_ones:
        run("label", "create", LABEL, "--color", "784700", "--description", "Links and dates that need a person", "--force")
        run("issue", "create", "--title", "Weekly check: what needs a look", "--label", LABEL, "--body-file", "-", text=body)
        return "opened"
    issue = open_ones[0]
    run("issue", "edit", str(issue["number"]), "--body-file", "-", text=body)
    fresh = [u for u in gone if u not in issue["body"]]
    if fresh:
        run("issue", "comment", str(issue["number"]), "--body-file", "-", text="New since last week:\n\n" + "\n".join("- <%s>" % u for u in fresh))
    return "updated"


def webhook_problem(url):
    """Whether Discord still knows the webhook. Its address is a secret, so nothing here repeats it."""
    if not url:
        return ""
    if not alerts.WEBHOOK.fullmatch(url):
        return "`DISCORD_WEBHOOK` doesn't look like a webhook from Discord."
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": alerts.AGENT}), timeout=20):
            return ""
    except urllib.error.HTTPError as e:
        return "Discord doesn't know the webhook any more, so no alerts go out. A new one goes into the secret `DISCORD_WEBHOOK`." if e.code in (401, 403, 404) else ""
    except OSError:
        return ""


def page_problem(now):
    """Whether the page itself is up to date."""
    try:
        checked = json.loads(boards.fetch(feeds.home() + "data/status.json", raw=True))["checked"]
    except (OSError, RuntimeError, ValueError, KeyError, boards.Gone, boards.RateLimited) as e:
        return "The page's `status.json` didn't load (%s)." % type(e).__name__
    hours = (now - alerts.when(checked)).total_seconds() / 3600
    return "The page was last updated %d hours ago. Look at the runs under Actions." % hours if hours > 3 else ""


def symbol_problem(refs):
    """The employers whose stock symbol doesn't trade any more. Someone bought them, or they have a new name, and what the site says about them may be out of date."""
    symbols = {name: x["stock"] for name, x in refs.items() if x.get("stock")}
    if not symbols:
        return ""
    try:
        lists = [boards.fetch(SYMBOLS % which, raw=True).splitlines() for which in ("nasdaq", "other") if boards.allowed(SYMBOLS % which)]
    except (OSError, http.client.HTTPException, RuntimeError, ValueError, boards.Gone, boards.RateLimited):
        return ""                            # it's there again next week
    if len(lists) < 2 or min(map(len, lists)) < 1000:
        return ""
    trading = {line.partition("|")[0] for rows in lists for line in rows}
    lost = sorted("%s (%s)" % (name, symbol) for name, symbol in symbols.items() if symbol not in trading)
    return "These employers' stock symbols in `site/guide.json` no longer trade. Someone may have bought them, or they have a new name: %s." % ", ".join(lost) if lost else ""


def main():
    ask = argparse.ArgumentParser(description="Looks after everything that people wrote down by hand.")
    ask.add_argument("--issue", action="store_true", help="keep one GitHub issue up to date with what it finds")
    asked = ask.parse_args()
    now = datetime.now(timezone.utc).replace(microsecond=0)
    today = now.astimezone(alerts.NEW_YORK).date()
    byhand, lists, employers, events, guide = read(HERE, "byhand.json"), read(HERE, "boards.json"), read(SITE, "employers.json"), read(SITE, "events.json"), read(SITE, "guide.json")
    found = links(byhand, lists, employers, events, today, guide)
    results = check_links(found, wanted=addresses(employers))
    gone = {u: why for u, (state, why) in results.items() if state == "gone"}
    before = alerts.load(LINKS, {}).get("gone", {})
    # A link that was gone and didn't answer clearly this time is still gone.
    gone.update({u: x["why"] for u, x in before.items() if u in results and results[u][0] == "unclear"})
    results.update({u: ("gone", why) for u, why in gone.items()})
    kept = {"gone": {u: {"why": why, "since": before.get(u, {}).get("since", today.isoformat())} for u, why in sorted(gone.items())}}
    if kept != alerts.load(LINKS, {}):
        alerts.save(LINKS, kept)
    states = dict(alerts.load(os.path.join(HERE, "state", "quick.json"), {}), **alerts.load(os.path.join(HERE, "state", "workday.json"), {}))
    other = [x for x in (page_problem(now), webhook_problem(os.environ.get("DISCORD_WEBHOOK", "").strip()), symbol_problem(guide.get("refs", {}))) if x]
    body = report(found, results, running_out(byhand, lists, events, today, employers=employers), failing(states, lists, now), other, today)
    count = lambda state: sum(s == state for s, _ in results.values())
    print("%d links: %d open, %d gone, %d maybe closed, %d without the address, %d unclear, %d not looked at" % (len(found), *map(count, ("ok", "gone", "closed", "moved", "unclear", "skipped"))))
    if asked.issue:
        print("The issue: " + keep_issue(body, gone))
    else:
        print("\n" + (body or "All is well."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
