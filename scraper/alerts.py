#!/usr/bin/env python3
"""Tells a Discord channel about every new posting that fits one saved filter: each in a message
of its own, right after the update that found it. In the evening come reminders, one for each
posting that closes within three days and for each firm that opens the next day. Once a posting
has closed, the messages about it are taken down again, and so are those about one that turns
out to start before the first day in the filter.

    python3 scraper/alerts.py           write down what is due
    python3 scraper/alerts.py --again   the same, and without anything new the newest postings once more
    python3 scraper/alerts.py --send    send what was written down, and take down what has closed
    python3 scraper/alerts.py --check   post a message and take it down again, to see that both work
    python3 scraper/alerts.py --show    print what --again would write down

They are written first and sent afterwards, so that the workflow can note in between what has
been told: when that note can't be kept, nothing goes out, instead of the same messages every
ten minutes.

Three settings, all under Settings, Secrets and variables, Actions:

  DISCORD_WEBHOOK   secret     the channel's webhook. Without it nothing happens.
  ALERT_FILTER      secret     a link to the page with your filters chosen. Without it: tax,
                               audit and accounting in all three places. Three things can be added
                               to it, and then postings that rule you out stay away: when you
                               graduate, your GPA, and that you need a visa: &grad=2028-12&gpa=3.2&visa=1
  ALERT_HOUR        variable   from what hour in New York the reminders go out; 17 without it, and 24 for none.

Anyone can read the log of a public repository, and a cache isn't quite private either. So the
log gives no numbers, and the memory (scraper/state/alerts.json) holds what was on the whole
list. What it has to know about the messages themselves is locked with the webhook's address.
"""
import argparse
import base64
import calendar
import hmac
import http.client
import json
import os
import re
import socket
import sys
import time
import urllib.error
import urllib.request
from collections import OrderedDict
from datetime import date, datetime, timedelta, timezone
from urllib.parse import parse_qs, urlencode
from zoneinfo import ZoneInfo

import feeds
import parse

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(HERE, "..", "site")
JOBS, EMPLOYERS, LOGOS = os.path.join(SITE, "data", "jobs.json"), os.path.join(SITE, "employers.json"), os.path.join(SITE, "logos", "logos.json")
MEMORY, MESSAGES = os.path.join(HERE, "state", "alerts.json"), os.path.join(HERE, "state", "messages.json")

WEBHOOK = re.compile(r"https://(?:[a-z]+\.)?discord(?:app)?\.com/api/(?:v\d+/)?webhooks/\d+/[\w-]+")
AGENT = "Mozilla/5.0 (compatible; internship-list/1.0)"
NEW_YORK = ZoneInfo("America/New_York")
MOST, SAMPLES = 10, 3                           # postings after one update, the rest follow after the next one; and how many --again shows
PAUSE = 1.2                                     # seconds between two messages
NIGHT, MORNING = 23, 7                          # in between, messages arrive without a sound
SILENT = 1 << 12                                # Discord's flag for that
USUAL_HOUR = 17
JUST_NOW = timedelta(minutes=20)                # without a memory, only what came in since then is new
REST = timedelta(hours=1)                       # after Discord said that there is no such webhook: it asks not to be tried over and over
REMEMBER = timedelta(days=90)                   # how long a posting that has left the list is remembered
UNREAD = timedelta(hours=12)                    # how long a new posting waits for its text: some job sites turn us away for a while
GONE = timedelta(hours=2)                       # how long it has to be off the list before its messages go: now and then an employer's list loses one for an hour
SWEEP = 25                                      # messages taken down after one update, the rest follow after the next one
A_WHILE = 14                                    # days after which a posting is found rather than new
CLOSING = 3                                     # days before a closing date is worth a word
OPENED = 3                                      # days after the first day to apply in which that is still news
OUTDATED = 7                                    # days after a firm's first day in which the message about it stays
TITLE, BUTTON, NOTE = 256, 512, 300             # letters in a card's title and in a button's link, which are Discord's limits, and in a note

# Like AREAS in data.js, with the page's own colors.
AREAS = OrderedDict([("ma", ("Massachusetts", ("boston", "mass"), 0xCF202E)), ("nyc", ("New York City", ("nyc",), 0x0A56C2)), ("chicago", ("Chicago", ("chicago",), 0x00773C))])
CALLED = {"nyc": "NYC", "chicago": "Illinois"}     # what else people type for them
REMOTE, AMBER, GREEN = 0x5B6B73, 0xC98500, 0x0A6638
LISTS = ("area", "stop", "field", "season", "kind")
OLD_AREA = {"boston": "ma", "mass": "ma"}


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save(path, value):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False)


def when(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


# ---------- the filter ----------

def chosen(text):
    """The choices in a link to the page (readAddress in filters.js)."""
    text = (text or "").strip() or "field=Tax~Audit~Accounting"
    asked = parse_qs(text.split("#", 1)[-1])
    pick = {k: [v for v in asked.get(k, [""])[0].split("~") if v] for k in LISTS}
    pick["area"] = [a for a in AREAS if a in {OLD_AREA.get(x, x) for x in pick["area"]}]
    pick["stop"] = [re.sub(r"^[a-z]+/", "", s) for s in pick["stop"]]
    pick["q"] = asked.get("q", [""])[0].strip()
    pick["start"] = "".join(re.findall(r"^20\d\d-[01]\d-[0-3]\d$", asked.get("start", [""])[0]))
    about = {k: asked.get(k, [""])[0].strip().replace(",", ".") for k in ("grad", "gpa", "visa")}
    pick["me"] = {k: v for k, v in about.items() if re.fullmatch({"grad": r"20\d\d-(0[1-9]|1[0-2])", "gpa": r"[0-4](\.\d+)?", "visa": "1|yes"}[k], v)}
    return pick


def area_of(place):
    return "nyc" if place.endswith(", NY") else "chicago" if place.endswith(", IL") else "ma"


def areas_of(job, pick):
    """The areas in which the page would show this posting with these choices (shownIn in filters.js)."""
    out = []
    for area, (_, keys, _) in AREAS.items():
        here = [p for k in keys for p in job["spots"].get(k, [])]
        stops = [s for s in pick["stop"] if area_of(s) == area]        # choosing a town narrows its area to that town
        if here and (not pick["area"] and not pick["stop"] or (any(s in here for s in stops) if stops else area in pick["area"])):
            out.append(area)
    return out


def is_remote(job):
    return job.get("setting") == "Remote"


def placed(job, pick):
    """Whether it is in a place that was chosen. Work from home can be done from any of the areas, but it isn't "in Braintree"."""
    return (not pick["stop"] or bool(pick["area"])) if is_remote(job) else bool(areas_of(job, pick))


def words_of(job, employers):
    """What the page's search looks through (textOf in filters.js)."""
    e = employers.get(job["company"]) or employers.get(job["company"].split(", ")[0]) or {}
    near = [x for area, (name, keys, _) in AREAS.items() if any(job["spots"].get(k) for k in keys) for x in (name, CALLED.get(area, ""))]
    parts = [job["title"], job["company"]] + e.get("also", []) + e.get("was", []) + job.get("places", []) + near
    for key in ("fields", "seasons"):
        parts += job.get(key) or []
    parts += [job.get(k) or "" for k in ("setting", "hours", "standing", "visa")] + ["CPA" if job.get("cpa") else ""]
    for key in ("does", "tools", "topics", "majors", "perks"):
        parts += job.get(key) or []
    return re.sub(r"\bco-op\b", "co-op coop", " ".join(parts).lower())


def says(text, word):
    """A short word has to start one: "ey" is the firm, not a part of "survey". And "MA" isn't the start of "manage"."""
    return word in text if len(word) > 3 else bool(re.search(r"(?:^|[^a-z0-9])" + re.escape(word) + ("(?![a-z0-9])" if word in ("ma", "ny", "il") else ""), text))


# Whether a posting rules someone out, by the same rules as compare() in match.js: only what it says itself counts, and what is unclear doesn't.
CLASSES = ("graduate student", "senior", "junior", "sophomore", "first-year")
NAMED = (r"graduate student|master|\bgraduates?\b", r"senior|close to graduating", r"junior", r"sophomore", r"first-year|freshman|freshmen")
STARTS = {"winter": (1,), "spring": (1,), "summer": (6,), "fall": (9,), "": (1, 9)}


def school_year(year, month):
    """It runs from August to July, and goes by the year in which it ends."""
    return year + (month > 7)


def classes_in(text):
    """The classes that a phrase such as "Rising junior or senior" lets in, by their place in CLASSES, or None when it names none."""
    text = text.lower().replace("undergraduate", "")
    named = {i for i, name in enumerate(NAMED) if re.search(name, text)}
    if not named or "credit" in text:
        return None
    if re.search("or above|or higher|and above", text):
        named = set(range(max(named) + 1))
    return {i + ("rising" in text) for i in named} & set(range(len(CLASSES)))       # a rising senior is a junior today


def classes_then(job, last, after):
    """The classes that someone whose last school year this is will be in when the job starts, as far as its seasons tell. A summer lies between two of them, and "after" takes in the later one."""
    out = set()
    for season in job.get("seasons") or []:
        m = re.fullmatch(r"(?:(\w+) )?(\d{4})", season)
        for month in STARTS.get((m[1] or "").lower(), ()) if m else ():
            then = last - school_year(int(m[2]), month) + 1
            out |= {then, then - 1} if after and month == 6 else {then}
    return out & set(range(1, len(CLASSES)))


def rules_out(job, me, today):
    grad, window = me.get("grad"), job.get("graduates")
    if grad and job.get("graduation") and window:
        if window[0] and grad < window[0] or window[1] and grad > window[1]:
            return True
    elif grad and job.get("standing"):
        last, rising = school_year(*map(int, grad.split("-"))), "rising" in job["standing"].lower()
        now, then, wanted = last - school_year(today.year, today.month) + 1, classes_then(job, last, not rising), classes_in(job["standing"])
        if 0 < now < len(CLASSES) and wanted is not None and not wanted & (then if then and rising else then | {now}):
            return True
    gpa = re.match(r"\d(\.\d+)?", job.get("gpa") or "")
    return bool(gpa and me.get("gpa") and "prefer" not in job["gpa"] and float(me["gpa"]) < float(gpa[0]) or me.get("visa") and job.get("visa"))


def too_early(job, day):
    """Whether it surely starts before that day, with every group that it takes in (tests.start in filters.js)."""
    return bool(job.get("starts")) and all(s[-10:] < day for s in job["starts"])


def fits(job, pick, employers, today):
    return (placed(job, pick) and not rules_out(job, pick["me"], today) and not too_early(job, pick["start"]) and (not pick["field"] or any(f in pick["field"] for f in job.get("fields") or ["Accounting"]))
            and (not pick["season"] or any(s in pick["season"] for s in job.get("seasons") or ["none"]))
            and (not pick["kind"] or job.get("kind") in pick["kind"])
            and (not pick["q"] or all(says(words_of(job, employers), w) for w in pick["q"].lower().split())))


# ---------- what there is to tell ----------

def marks(job):
    """What a posting is remembered by: its id, and what it looks like."""
    look = [job["company"], job["title"].lower()] + job["places"] + (job.get("seasons") or [])
    return feeds.short_id(job["id"]), feeds.short_id("|".join(look))


def came_in(jobs, seen, now):
    """Postings that weren't on the list before. One that looks like another that was there until lately isn't new: employers put the same one up again under another id."""
    if not seen:
        return [j for j in jobs if when(j["firstSeen"]) >= now - JUST_NOW]
    lately = (now.astimezone(NEW_YORK).date() - timedelta(A_WHILE)).isoformat()
    return [j for j in jobs if marks(j)[0] not in seen and seen.get(marks(j)[1], "") < lately]


def unread(job, now):
    """Whether its text is still to come. Only that says when it starts and who can apply."""
    return "more" in job and not job.get("read") and now - when(job["firstSeen"]) < UNREAD


def newest(jobs):
    return sorted(jobs, key=lambda j: (j.get("posted") or j["firstSeen"][:10], j["firstSeen"], j["id"]), reverse=True)


def is_over(job, today):
    return parse.stale(job, today) or bool(job.get("deadline")) and job["deadline"] < today.isoformat()


def look_through(sent, everything, now, first=""):
    """(the messages to take down, all of them with the time since when their posting is missing). A firm's go once their day has passed.
    first is the first day in the filter. Messages can be older than that choice, or than the text that says when it starts."""
    today = now.astimezone(NEW_YORK).date()
    there, over, kept = {feeds.short_id(j["id"]) for j in everything if not is_over(j, today)}, [], []
    early = {feeds.short_id(j["id"]) for j in everything if too_early(j, first)}
    for m in sent:
        if "until" in m or m["job"] in there:
            m = {k: v for k, v in m.items() if k != "gone"}
        elif everything:                                    # a list without anything on it is a mistake
            m = dict(m, gone=m.get("gone") or now.isoformat())
        if m["until"] < today.isoformat() if "until" in m else m["job"] in early or "gone" in m and now - when(m["gone"]) >= GONE:
            over.append(m)
        kept.append(m)
    return over[:SWEEP], kept


def ending_soon(jobs, today):
    last = (today + timedelta(CLOSING)).isoformat()
    return sorted((j for j in jobs if j.get("deadline") and today.isoformat() <= j["deadline"] <= last), key=lambda j: (j["deadline"], j["id"]))


def just_opened(jobs, today):
    """Postings that gave a first day to apply, which has come."""
    return [j for j in jobs if j.get("opens") and 0 <= (today - date.fromisoformat(j["opens"])).days <= OPENED]


def opening(employers, today):
    """[(key, name, day)] of the firms that announced to open "today" or "tomorrow", and with "" for a day those that usually open this month."""
    out = []
    for name, e in sorted(employers.items()):
        o = e.get("opens") or {}
        first = o.get("next", "")
        if first >= today.isoformat():
            if (date.fromisoformat(first) - today).days < 2:
                out.append(("%s %s" % (name, first), name, day_name(first, today)))
        elif o and first[:7] != today.isoformat()[:7] and today.month in (o["months"] if " and " in o["usual"] else o["months"][:1]) and o["months"] != [1, 12]:      # "September and January" are two rounds
            out.append(("%s %s" % (name, today.strftime("%Y-%m")), name, ""))
    return out


def firm_fits(name, employers, pick):
    """Whether a firm that opens is in the filter. What it will ask for, and for which season, nobody knows yet."""
    here = set(pick["area"]) | {area_of(s) for s in pick["stop"]} or set(AREAS)
    return (not pick["q"] and not pick["season"] and (not pick["kind"] or "firm" in pick["kind"])
            and bool(here & {area_of(p) for p in employers[name].get("offices", [])}))


# ---------- words ----------

def day_name(text, today, brief=False):
    """'tomorrow', 'Friday, January 1' or, in brief, 'Friday', 'January 15', and 'November 14, 2025' where leaving the year out would mislead."""
    day = date.fromisoformat(text)
    left = (day - today).days
    return {0: "today", 1: "tomorrow", -1: "yesterday"}.get(left) or (
        day.strftime("%A") if brief and 0 < left < 7 else "%s %d%s" % (day.strftime("%A, %B" if 0 < left < 7 else "%B"), day.day, ", %d" % day.year if abs(left) > 300 else ""))


def plain(text):
    """Text from a posting, so that Discord shows it as it is."""
    return re.sub(r"([\\*_~`|<>#])", r"\\\1", re.sub(r"\s+", " ", text)).strip()


def cut(text, most):
    return text if len(text) <= most else (re.sub(r"[\s,;:(\\-]*\S*$", "", text[:most - 1]) or text[:most - 1]) + "…"


def safe(url):
    return "".join("%%%02X" % ord(c) if c in " ()<>\"\\" else c for c in url)


def link(text, url):
    text = plain(text).replace("[", "(").replace("]", ")")
    return "[%s](%s)" % (text, safe(url)) if re.match(r"https?://", url) else text


def series(items, last="and"):
    return (" %s " % last).join([x for x in (", ".join(items[:-1]), items[-1]) if x]) if items else ""


def dots(*facts):
    return " · ".join(x for x in facts if x)


def towns(job, pick):
    """The towns that count for this filter, with the chosen ones and Boston first."""
    wished = [re.sub(r", [A-Z]{2}$", "", s) for s in pick["stop"]]
    return sorted((t for a in areas_of(job, pick) for t in feeds.cities(job, AREAS[a][1])), key=lambda t: (t not in wished, t != "Boston"))


def where(job, pick):
    """'Braintree', 'Boston, New York City and Chicago', 'Boston, Quincy and 4 more' or 'remote'."""
    if is_remote(job) or job.get("noOffice"):
        return "remote" if is_remote(job) else "office not named"
    names = towns(job, pick)
    return series(names if len(names) < 4 else names[:2] + ["%d more" % (len(names) - 2)])


# ---------- the messages ----------

def letter(words, boxes, silent=False, buttons=()):
    """A message the way Discord wants it. The words are what a phone shows."""
    out = {"username": "Accounting internships", "avatar_url": feeds.home() + "icon-192.png", "content": cut(words, 500), "embeds": boxes, "allowed_mentions": {"parse": []}}
    links = [{"type": 2, "style": 5, "label": name, "url": url} for name, url in buttons if len(url) <= BUTTON]
    if links:
        out["components"] = [{"type": 1, "components": links}]
    if silent:
        out["flags"] = SILENT
    return out


def first_days(job):
    """'June 7 or 21' or 'early June', as far as the posting tells more than the season (startText in data.js)."""
    said, before = [], ""
    for s in job.get("starts") or []:
        first, last = date.fromisoformat(s[:10]), date.fromisoformat(s[-10:])
        if first.month != last.month:
            return ""
        about = {1: "early " if last.day < 10 else "", 10: "mid ", 21: "late "}.get(first.day, "")
        said.append(about + first.strftime("%B") if first != last else str(first.day) if before == s[:7] else "%s %d" % (first.strftime("%B"), first.day))
        before = s[:7] if first == last else ""
    return series(said, "or")


def headline(job, pick, today, why="new"):
    """'New at Withum (Braintree): tax, Winter 2028 from January 3, $30/hr'"""
    up = (today - date.fromisoformat(job["posted"])).days if job.get("posted") else 0
    lead = {"new": "New at" if up <= A_WHILE else "Found at", "opened": "Open now at", "again": "Open again at"}.get(why) or "Closes %s at" % day_name(job["deadline"], today, brief=True)
    closes = why != "closing" and job.get("deadline") and (date.fromisoformat(job["deadline"]) - today).days < 7 and "closes " + day_name(job["deadline"], today, brief=True)
    opens = job.get("opens", "") > today.isoformat() and "opens " + day_name(job["opens"], today, brief=True)
    facts = [series([f.lower() for f in job.get("fields") or ["Accounting"]]), job.get("short") and "short program", " from ".join(x for x in (series(job.get("seasons") or [], "or"), len(job.get("seasons") or []) == 1 and first_days(job)) if x), re.sub("^Up", "up", job.get("pay") or ""), opens, closes]
    return plain("%s %s (%s): %s" % (lead, job["company"], where(job, pick), ", ".join(x for x in facts if x)))


def about(job, pick, today):
    """What the headline has no room for: all the towns, the dates, whom it is for and how one works there. Where a posting says little of that, what one would do."""
    names = [] if is_remote(job) or job.get("noOffice") else towns(job, pick)
    rows = [x for x in (
        len(names) > 3 and plain(", ".join(names)),
        job.get("opens", "") > today.isoformat() and "**You can apply from %s**" % day_name(job["opens"], today),
        job.get("deadline") and "**Closes %s**" % day_name(job["deadline"], today),
        plain(dots(job.get("graduation") and "Graduating " + job["graduation"] or job.get("standing"), job.get("gpa") and "GPA " + job["gpa"], job.get("visa"), job.get("only"))),
        plain(dots(re.sub("^Right away$", "Starts right away", job.get("dates") or ""), job.get("length"), job.get("hours"), not is_remote(job) and job.get("setting"))),
        plain(cut(job.get("note") or "", NOTE))) if x]
    return "\n".join(rows + ["• " + plain(x) for x in (job.get("does") or [])[:2] if len(rows) < 2])


def picture(name, logos):
    """An employer's logo, for the corner of its card."""
    logo = logos.get(name) or logos.get(name.split(", ")[0])
    return {"thumbnail": {"url": feeds.home() + "logos/" + logo["file"]}} if logo else {}


def card(job, pick, logos, today, why="new", silent=False):
    """The message about one posting: it is "new", it can be applied to from today ("opened"), it is "closing", or it is back on the list ("again")."""
    color = AMBER if why == "closing" else REMOTE if is_remote(job) else AREAS[areas_of(job, pick)[0]][2]
    box = dict(picture(job["company"], logos), title=cut(plain(job["title"]), TITLE), url=safe(job["url"]), color=color, description=about(job, pick, today))
    if job.get("posted"):
        box["footer"] = {"text": "Posted " + day_name(min(job["posted"], today.isoformat()), today)}
    return letter(headline(job, pick, today, why), [{k: v for k, v in box.items() if v}], silent, [("Open the posting", box["url"]), ("Details", feeds.home() + "#job=" + feeds.short_id(job["id"]))])


def firm_card(name, employer, logos, day):
    """The message about a firm that opens tomorrow."""
    page = employer.get("students") or employer.get("site") or feeds.home()
    box = dict(picture(name, logos), title=plain(name), url=safe(page), color=GREEN, description=plain((employer["opens"].get("note") or employer["about"]).rstrip(".") + "."))
    return letter(plain("%s opens its internship applications %s" % (name, day)), [box], buttons=[("Its student page" if employer.get("students") else "Its website", box["url"]), ("Details", feeds.home() + "#" + urlencode({"q": name}))])


def month_card(names, employers, today):
    """The message about the firms that usually open this month. Nobody knows the day, so they share one."""
    rows = [link(n, employers[n].get("students") or employers[n].get("site") or "") + (", going by one earlier round" if employers[n]["opens"].get("once") else "") for n in names]
    return letter(plain("Usually open their applications in %s: %s" % (today.strftime("%B"), series(names if len(names) < 6 else names[:4] + ["%d more" % (len(names) - 4)]))), [{"color": GREEN, "description": "\n".join(rows)[:4000]}])


def prepare(everything, employers, logos, text, memory, hour, now, again=False):
    """(the letters in the order to send them, the messages to take down, what is known once that is done).
    A letter is {message, keys: what is told with it, about: what decides how long it stays}."""
    here, pick, seen = now.astimezone(NEW_YORK), chosen(text), memory.get("seen", {})
    today, day, awake, evening = here.date(), here.date().isoformat(), MORNING <= here.hour < NIGHT, hour <= here.hour < NIGHT
    # What nobody has seen on the employer's own page waits until someone has, and a new posting until its text is there.
    sure = newest(j for j in everything if not j.get("unsure") and not unread(j, now))
    ours = [j for j in sure if not is_over(j, today) and fits(j, pick, employers, today)]
    mine, soon, opened = {j["id"] for j in ours}, ending_soon(sure, today), just_opened(sure, today)
    recent = lambda days: {k: d for k, d in days.items() if d >= (today - REMEMBER).isoformat()}
    letters, known, removed, waiting = [], recent(seen), recent(memory.get("removed", {})), set()
    over, sent = look_through(memory.get("sent", []), everything, now, pick["start"])

    def reminder(job, why):
        return "%s %s" % (why, feeds.short_id(job["id"]))

    def letter_about(job, keys, why="new", silent=False):
        return {"keys": keys, "about": dict(zip(("job", "look"), marks(job))), "message": card(job, pick, logos, today, why, silent)}

    fresh = came_in(sure, seen, now)
    # Its message was taken down, and now it is here again, or another one that looks like it still is.
    shown = {m.get("job") for m in sent}
    back = [j for j in ours if j not in fresh and marks(j)[0] not in shown and any(k in removed for k in marks(j))]
    for j in fresh + back:
        keys = [*marks(j)] + [reminder(j, why) for why, jobs in (("opened", opened), ("closing", soon)) if j in jobs]      # the card says so too
        if j["id"] in mine:
            if len(letters) == MOST:
                waiting.add(j["id"])
                continue
            letters.insert(0, letter_about(j, keys, "again", True) if j in back else letter_about(j, keys, silent=not awake))      # the newest comes last, where one looks first
            for k in marks(j):
                removed.pop(k, None)
        known.update((k, day) for k in keys)
    if again and not letters:
        letters = [letter_about(j, [], silent=not awake) for j in reversed(ours[:SAMPLES])]

    for why, jobs in (("opened", opened if awake else ()), ("closing", soon if evening else ())):
        for j in jobs:
            if j["id"] in waiting:
                continue
            if j["id"] in mine and reminder(j, why) not in known:
                letters.append(letter_about(j, [reminder(j, why)], why))
            known[reminder(j, why)] = day
    listed, usual = {j["company"].split(", ")[0] for j in everything}, []
    for key, name, first in opening(employers, today) if evening else ():
        if key not in known and firm_fits(name, employers, pick):
            if first:
                letters.append({"keys": [key], "about": {"until": (date.fromisoformat(employers[name]["opens"]["next"]) + timedelta(OUTDATED)).isoformat()}, "message": firm_card(name, employers[name], logos, first)})
            elif name not in listed:                        # no word about a firm that has something on the list already
                usual.append((key, name))
        known[key] = day
    if usual:
        letters.append({"keys": [key for key, _ in usual], "about": {"until": today.replace(day=calendar.monthrange(today.year, today.month)[1]).isoformat()}, "message": month_card([name for _, name in usual], employers, today)})
    known.update((k, day) for j in sure if j["id"] not in waiting for k in marks(j))
    return letters, over, {"seen": known, "sent": sent, "removed": removed}


# ---------- the memory ----------

def mixed(data, secret, salt):
    """The bytes mixed with a stream that only someone with the secret can work out. Mixed once more, they are what they were."""
    stream = b"".join(hmac.new(secret.encode(), salt + n.to_bytes(4, "big"), "sha256").digest() for n in range(len(data) // 32 + 1))
    return bytes(a ^ b for a, b in zip(data, stream))


def recall(webhook):
    """What earlier updates told. What was locked with another webhook is lost, but so are its messages: this one can't take them down."""
    memory, own = load(MEMORY, {}), {}
    try:
        locked = base64.b64decode(memory.pop("own", ""))
        own = json.loads(mixed(locked[16:], webhook, locked[:16]))
    except (AttributeError, TypeError, ValueError):
        pass
    memory = memory if isinstance(memory, dict) and isinstance(memory.get("seen"), dict) else {}
    return dict({"seen": {}, "sent": [], "removed": {}}, **memory, **(own if isinstance(own, dict) else {}))


def remember(memory, webhook):
    salt, own = os.urandom(16), {k: memory[k] for k in ("sent", "removed")}
    save(MEMORY, dict({k: v for k, v in memory.items() if k not in own}, own=base64.b64encode(salt + mixed(json.dumps(own).encode(), webhook, salt)).decode()))


# ---------- sending them ----------

REFUSED, UNKNOWN = "Discord didn't take the message", "Discord doesn't know this webhook any more"


def seconds(text, otherwise):
    try:
        return float(text)
    except (TypeError, ValueError):
        return otherwise


def call(webhook, method, rest, message=None, wait=time.sleep):
    """(what Discord answers, "") or ({}, in a few words why not). The address is a secret, so no error may repeat it."""
    if not WEBHOOK.fullmatch(webhook):
        return {}, "The webhook doesn't look like one from Discord"
    request = urllib.request.Request(webhook + rest, message and json.dumps(message).encode(), dict({"User-Agent": AGENT}, **({"Content-Type": "application/json"} if message else {})), method=method)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=20) as answer:
                said = answer.read()
                if answer.headers.get("X-RateLimit-Remaining") == "0":
                    wait(min(seconds(answer.headers.get("X-RateLimit-Reset-After"), 2), 20))
                return json.loads(said or b"{}"), ""
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.code >= 500:
                rest = seconds(e.headers.get("Retry-After"), 3)
                if attempt < 2 and rest <= 20:
                    wait(rest)
                    continue
                return {}, "Discord is busy (%d)" % e.code
            said = e.read(2000).decode("utf-8", "replace")
            if method == "DELETE" and re.search(r'"code": ?10008\b', said):
                return {}, ""                                   # someone took it down already
            if e.code in (401, 403, 404):
                return {}, "%s (%d)" % (UNKNOWN, e.code)
            return {}, "%s (%d): %s" % (REFUSED, e.code, said[:300])
        except socket.timeout:
            return {}, "" if method == "POST" else "Discord didn't answer"       # a message may well have arrived, and twice is worse than not at all
        except ValueError:
            return {}, ""                                       # it was taken, whatever the answer says
        except (OSError, http.client.HTTPException) as e:
            return {}, "Discord couldn't be reached (%s)" % type(getattr(e, "reason", e)).__name__


def post(webhook, message, wait=time.sleep):
    """(the number Discord gives the message, or "" when it doesn't say, and what went wrong, if anything)"""
    taken, problem = call(webhook, "POST", "?wait=true&with_components=true", message, wait)
    if taken and "components" in message and not taken.get("components"):
        print("::notice::Discord took the message without its buttons.")
    return str(taken.get("id") or ""), problem


def send(webhook, letters, wait=time.sleep):
    """(the numbers of the messages that went out, what stopped the rest)"""
    numbers = []
    for one in letters:
        if numbers:
            wait(PAUSE)
        message = one["message"]
        number, problem = post(webhook, message, wait)
        if problem.startswith(REFUSED):                     # something in the card, so without it: one odd posting mustn't hold up the others
            print("::warning::%s." % problem)
            number, problem = post(webhook, dict({k: v for k, v in message.items() if k not in ("embeds", "components")}, content="\n".join([message["content"]] + [b["url"] for b in message["embeds"] if "url" in b])), wait)
        if problem and not problem.startswith(REFUSED):
            return numbers, problem
        numbers.append(number)
    return numbers, ""


def take_down(webhook, numbers, wait=time.sleep):
    """(the ones that are gone, what stopped the rest)"""
    down = []
    for number in numbers:
        wait(PAUSE)
        problem = call(webhook, "DELETE", "/messages/" + number, wait=wait)[1]
        if problem and not problem.startswith(REFUSED):     # one that Discord won't hear of mustn't hold up the others
            return down, problem
        down.append(number)
    return down, ""


def tell(name, value):
    """An answer for the workflow's next steps."""
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write("%s=%s\n" % (name, value))


def main():
    ask = argparse.ArgumentParser(description="Tells a Discord channel about new postings for one saved filter.")
    ask.add_argument("--again", action="store_true", help="without anything new, the newest postings once more")
    ask.add_argument("--send", action="store_true", help="send what was written down, and take down what has closed")
    ask.add_argument("--check", action="store_true", help="post a message and take it down again")
    ask.add_argument("--show", action="store_true", help="print what --again would write down")
    asked, webhook = ask.parse_args(), os.environ.get("DISCORD_WEBHOOK", "").strip()
    if not webhook and not asked.show:
        print("No webhook, so nobody to tell.")
        return 0
    memory, now = recall(webhook), datetime.now(timezone.utc).replace(microsecond=0)
    if asked.check:
        number, problem = post(webhook, letter("A test, to see that messages can be taken down again. This one goes in a moment.", [], silent=True))
        problem = problem or not number and "Discord gave the message no number" or take_down(webhook, [number])[1]
        print("::warning::%s." % problem if problem else "Posted a message and took it down again.")
        return 1 if problem else 0
    if asked.send:
        plan, day = load(MESSAGES, {"letters": [], "over": []}), now.astimezone(NEW_YORK).date().isoformat()
        letters, over = plan["letters"], {m["id"]: m for m in plan["over"]}
        numbers, problem = send(webhook, letters)
        down, problem = ([], problem) if problem else take_down(webhook, list(over))
        untold = {k for one in letters[len(numbers):] for k in one["keys"]}             # so the next update tries again
        memory["seen"] = {k: d for k, d in memory["seen"].items() if k not in untold}
        memory["sent"] = [m for m in memory["sent"] if m["id"] not in down] + [dict(one["about"], id=n) for one, n in zip(letters, numbers) if n]
        memory["removed"].update((over[n][k], day) for n in down for k in ("job", "look") if k in over[n])
        if problem.startswith(UNKNOWN):
            memory["unknown"] = now.isoformat()
        remember(memory, webhook)
        print("::warning::Not everything went through, so the next update tries again. %s." % problem if problem else "The channel is up to date.")
        return 1 if problem else 0
    if memory.get("unknown") and now - when(memory["unknown"]) < REST and not (asked.again or asked.show):
        print("Discord didn't know the webhook, so the next try is an hour after the last one.")
        return 0
    try:
        hour = int(os.environ.get("ALERT_HOUR") or USUAL_HOUR)
    except ValueError:
        hour = USUAL_HOUR
    letters, over, known = prepare(load(JOBS, {}).get("jobs", []), load(EMPLOYERS, {}), load(LOGOS, {}), os.environ.get("ALERT_FILTER"), memory, hour, now, asked.again or asked.show)
    if asked.show:
        print(json.dumps([one["message"] for one in letters], ensure_ascii=False, indent=1))
        return 0
    if letters or over or known != memory:                  # something came in or left, or it's another day
        remember(known, webhook)
        save(MESSAGES, {"letters": letters, "over": over})
        tell("note", "true")
    print("Looked through the list.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
