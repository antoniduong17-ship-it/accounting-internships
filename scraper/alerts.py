#!/usr/bin/env python3
"""Tells a Discord channel what is new for one saved filter, in at most one message a day.

    python3 scraper/alerts.py          when it is time and there is something to tell, write the message down
    python3 scraper/alerts.py --now    the same, whatever the time
    python3 scraper/alerts.py --send   send the message that was written down
    python3 scraper/alerts.py --show   print what it would say today

It is written first and sent afterwards, so that the workflow can note the day in
between: when that note can't be kept, no message goes out, instead of the same
one every ten minutes.

Three settings, all under Settings, Secrets and variables, Actions:

  DISCORD_WEBHOOK   secret     the channel's webhook. Without it nothing happens.
  ALERT_FILTER      secret     a link to the page with your filters chosen. Without it: tax,
                               audit and accounting in all three places.
  ALERT_HOUR        variable   from what hour in New York the message may go out; 17 without it.

Anyone can read the log of a public repository, and a cache isn't quite private either.
So the log says only how many postings there were, and the memory (scraper/state/alerts.json)
holds what was on the whole list, not what fitted your filter.
"""
import argparse
import http.client
import json
import os
import re
import socket
import sys
import time
import urllib.error
import urllib.request
from collections import Counter, OrderedDict
from datetime import date, datetime, timedelta, timezone
from urllib.parse import parse_qs, urlencode
from zoneinfo import ZoneInfo

import feeds
import parse

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(HERE, "..", "site")
JOBS, EMPLOYERS = os.path.join(SITE, "data", "jobs.json"), os.path.join(SITE, "employers.json")
MEMORY, MESSAGE = os.path.join(HERE, "state", "alerts.json"), os.path.join(HERE, "state", "message.json")

WEBHOOK = re.compile(r"https://(?:[a-z]+\.)?discord(?:app)?\.com/api/(?:v\d+/)?webhooks/\d+/[\w-]+")
AGENT = "Mozilla/5.0 (compatible; internship-list/1.0)"
NEW_YORK = ZoneInfo("America/New_York")
USUAL_HOUR, LAST_HOUR = 17, 22                  # nothing goes out after 11 at night
FIRST_MINUTES = 12                              # without a memory, only the first update after the hour may send
LATE = timedelta(days=3)                        # a posting that came in just before the last message still counts as new
CLOSING = 3                                     # days before a closing date is worth a word
ITEMS, ENDING, STARTING = 12, 4, 8              # how many of each go into a message
WHOLE, PART = 6000, 4096                        # letters that Discord takes in a message, and in one of its boxes

# Like AREAS in data.js, with the page's own colors.
AREAS = OrderedDict([("ma", ("Massachusetts", ("boston", "mass"), 0xCF202E)), ("nyc", ("New York City", ("nyc",), 0x0A56C2)), ("chicago", ("Chicago", ("chicago",), 0x00773C))])
CALLED = {"nyc": "NYC", "chicago": "Illinois"}     # what else people type for them
REMOTE, AMBER, GREEN = 0x5B6B73, 0xC98500, 0x0A6638
LISTS = ("area", "stop", "field", "season", "kind")
OLD_AREA = {"boston": "ma", "mass": "ma"}
MONTHS = "January February March April May June July August September October November December".split()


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


def fits(job, pick, employers):
    return (placed(job, pick) and (not pick["field"] or any(f in pick["field"] for f in job.get("fields") or ["Accounting"]))
            and (not pick["season"] or any(s in pick["season"] for s in job.get("seasons") or ["none"]))
            and (not pick["kind"] or job.get("kind") in pick["kind"])
            and (not pick["q"] or all(says(words_of(job, employers), w) for w in pick["q"].lower().split())))


def address(pick, **more):
    """The page with these choices made."""
    chosen = {k: "~".join(more.get(k, pick[k])) for k in LISTS}
    chosen.update(q=pick["q"], sort=more.get("sort", ""))
    text = urlencode({k: v for k, v in chosen.items() if v})
    return feeds.home() + ("#" + text if text else "")


# ---------- what there is to tell ----------

def due(memory, hour, now, asked=False):
    """Whether a message may go out now."""
    here = now.astimezone(NEW_YORK)
    if asked:
        return True
    if memory.get("sent") == here.date().isoformat() or not hour <= here.hour <= LAST_HOUR:
        return False
    return bool(memory) or (here.hour == hour and here.minute < FIRST_MINUTES)


def came_in(jobs, memory, now):
    """Postings that weren't there at the last message."""
    since, seen = when(memory["at"]) - LATE if memory.get("at") else now - timedelta(days=1), set(memory.get("seen", ()))
    return [j for j in jobs if j["id"] not in seen and when(j["firstSeen"]) >= since]


def ending_soon(jobs, today):
    last = (today + timedelta(CLOSING)).isoformat()
    return sorted((j for j in jobs if j.get("deadline") and today.isoformat() <= j["deadline"] <= last), key=lambda j: (j["deadline"], j["id"]))


def just_opened(jobs, today):
    """Postings that gave a first day to apply, which has come."""
    return [j for j in jobs if j.get("opens") and 0 <= (today - date.fromisoformat(j["opens"])).days <= LATE.days]


def opening(employers, today):
    """[(key, name, what)] of the firms that announced a first day or usually start this month."""
    out = []
    for name, e in sorted(employers.items()):
        o = e.get("opens") or {}
        first = o.get("next", "")
        if first >= today.isoformat():
            if (date.fromisoformat(first) - today).days < 2:
                out.append(("%s %s" % (name, first), name, "opens " + day_name(first, today)))
        elif o and first[:7] != today.isoformat()[:7] and today.month in (o["months"] if " and " in o["usual"] else o["months"][:1]) and o["months"] != [1, 12]:      # "September and January" are two rounds
            out.append(("%s %s" % (name, today.strftime("%Y-%m")), name, "may start taking applications this month, as it did last time" if o.get("once") else "usually starts taking applications this month"))
    return out


def firm_fits(name, employers, pick):
    """Whether a firm that opens is in the filter. What it will ask for, and for which season, nobody knows yet."""
    here = set(pick["area"]) | {area_of(s) for s in pick["stop"]} or set(AREAS)
    return (not pick["q"] and not pick["season"] and (not pick["kind"] or "firm" in pick["kind"])
            and bool(here & {area_of(p) for p in employers[name].get("offices", [])}))


# ---------- the message ----------

def day_name(text, today):
    day = date.fromisoformat(text)
    left = (day - today).days
    return {0: "today", 1: "tomorrow", -1: "yesterday"}.get(left) or "%s %d" % (day.strftime("%A, %B") if 0 < left < 7 else day.strftime("%B"), day.day)


def plain(text):
    """Text from a posting, so that Discord shows it as it is."""
    return re.sub(r"([\\*_~`|<>#])", r"\\\1", re.sub(r"\s+", " ", text)).strip()


def link(text, url):
    text = plain(text).replace("[", "(").replace("]", ")")
    url = "".join("%%%02X" % ord(c) if c in " ()<>\"\\" else c for c in url)
    return "[%s](%s)" % (text, url) if re.match(r"https?://", url) else text


def where(job, pick):
    """'Braintree', 'Boston and 2 more' or 'Remote'."""
    if is_remote(job):
        return "Remote"
    areas = areas_of(job, pick)
    towns = [t for a in areas[:1] for t in feeds.cities(job, AREAS[a][1])]
    wished = [re.sub(r", [A-Z]{2}$", "", s) for s in pick["stop"]]
    towns.sort(key=lambda t: (t not in wished, t != "Boston"))
    return towns[0] + (" and %d more" % (len(towns) - 1) if len(towns) > 1 else "") + "".join(", " + AREAS[a][0] for a in areas[1:])


def lines(job, pick, today):
    """A posting in two lines: its title, and what one wants to know first."""
    closes = job.get("deadline") and "closes " + day_name(job["deadline"], today)
    about = [plain(job["company"]), where(job, pick), job.get("pay"), ", ".join(job.get("seasons") or []), job.get("short") and "short program", closes and "**%s**" % closes]
    return "**%s**\n%s · %s" % (link(job["title"], job["url"]), " · ".join(x for x in about if x), link("details", feeds.home() + "#job=" + feeds.short_id(job["id"])))


def group_of(job, pick):
    return "remote" if is_remote(job) else areas_of(job, pick)[0]


def count(n, word):
    return "%d %s%s" % (n, word, "" if n == 1 else "s")


def some(names, most, others):
    """'Withum, RSM and 3 other employers'"""
    rest = len(names) - most
    return ", ".join(names[:most]) + (" and " + count(rest, others) if rest > 0 else "")


def headline(new, ending, starting, pick):
    """The line that a phone shows."""
    if not new and not ending:
        return plain("Applications opening: " + some([name for name, _, _ in starting], 3, "other"))[:300]
    who, order = OrderedDict(), list(AREAS) + ["remote"]
    for j in sorted(new or ending, key=lambda j: order.index(group_of(j, pick))):
        who.setdefault(j["company"].split(", ")[0], re.split(r" and \d|, ", where(j, pick))[0])
    what = "Closing soon" if not new else "A new accounting internship" if len(new) == 1 else "%d new accounting internships" % len(new)
    soon = ". %d %s soon" % (len(ending), "closes" if len(ending) == 1 else "close") if new and ending else ""
    return plain("%s: %s" % (what, some(["%s (%s)" % pair for pair in who.items()], 3, "other employer")))[:300 - len(soon)] + soon


def said(pick):
    """The filter in words, for the foot of the message."""
    kinds = {"firm": "accounting firms", "company": "other employers"}
    places = [re.sub(r", [A-Z]{2}$", "", s) for s in pick["stop"]] + [AREAS[a][0] for a in pick["area"]]
    return ", ".join([f.lower() for f in pick["field"]] or ["every kind of work"]) + " in " + (", ".join(places) or "all three places") + "".join(
        "; " + x for x in (", ".join("no season given" if s == "none" else s for s in pick["season"]), ", ".join(kinds.get(k, k) for k in pick["kind"]), pick["q"] and "with “%s”" % pick["q"]) if x)


def boxes(groups, shown, urgent, other, pick):
    """The message's boxes: what closes soon, then one for each place, in the page's color for it, and then the rest."""
    out = [dict(x) for x in urgent]
    for k, jobs in groups.items():
        if not shown[k]:
            continue
        name, color = ("Remote", REMOTE) if k == "remote" else (AREAS[k][0], AREAS[k][2])
        stops = [s for s in pick["stop"] if area_of(s) == k]
        page = address(pick, sort="new", **({} if k == "remote" else {"stop": stops, "area": [] if stops else [k]}))
        rest = len(jobs) - len(shown[k])
        out.append({"title": "%s, %d new" % (name, len(jobs)), "url": page, "color": color, "description": "\n".join(shown[k] + ([link("and %d more on the page" % rest, page)] if rest else []))})
    out += [dict(x) for x in other]
    if out:
        out[-1]["footer"] = {"text": "Your filter: %s. At most one message a day." % said(pick)}
    return out


def too_long(embeds):
    size = sum(len(e["title"]) + len(e["description"]) + len(e.get("footer", {}).get("text", "")) for e in embeds)
    return size > WHOLE or any(len(e["description"]) > PART for e in embeds)


def compose(new, ending, starting, pick, today):
    groups, nth, urgent, other = OrderedDict((k, []) for k in list(AREAS) + ["remote"]), Counter(), [], []
    for j in new:
        k = group_of(j, pick)
        nth[k, j["company"]] += 1
        groups[k].append((nth[k, j["company"]], j))
    for k, rows in groups.items():                             # every employer once before anyone twice
        groups[k] = [j for _, j in sorted(rows, key=lambda x: x[0])]
    if ending:
        rest = len(ending) - ENDING
        urgent.append({"title": "Closing soon", "color": AMBER, "description": "\n".join([lines(j, pick, today) for j in ending[:ENDING]] + ([link("and %d more on the page" % rest, address(pick, sort="closing"))] if rest > 0 else []))})
    if starting:
        other.append({"title": "Applications opening", "color": GREEN, "description": "\n".join(["**%s** %s" % (link(name, url), what) for name, what, url in starting[:STARTING]] + (["and %d more" % (len(starting) - STARTING)] if len(starting) > STARTING else []))})
    # The places take turns, so that a busy one doesn't take all the room. Massachusetts comes first on the page and gets two.
    shown, turns = {k: [] for k in groups}, [k for k in ("ma", "nyc", "ma", "chicago", "remote")]
    while turns and sum(map(len, shown.values())) < ITEMS:
        k = turns.pop(0)
        if len(shown[k]) == len(groups[k]):
            continue
        shown[k].append(lines(groups[k][len(shown[k])], pick, today))
        if too_long(boxes(groups, shown, urgent, other, pick)):
            shown[k].pop()
            continue
        turns.append(k)
    return {"username": "Accounting internships", "avatar_url": feeds.home() + "icon-192.png", "content": headline(new, ending, starting, pick),
            "embeds": boxes(groups, shown, urgent, other, pick), "allowed_mentions": {"parse": []}}


def prepare(everything, employers, text, memory, now):
    """(message or None, the memory once it is sent, how much there is to tell)."""
    today, pick = now.astimezone(NEW_YORK).date(), chosen(text)
    ours = {j["id"] for j in everything if not j.get("unsure") and not parse.stale(j, today) and not (j.get("deadline") and j["deadline"] < today.isoformat()) and fits(j, pick, employers)}
    came, ending, opened, firms = came_in(everything, memory, now), ending_soon(everything, today), just_opened(everything, today), opening(employers, today)
    told, day = set(memory.get("told", ())), today.isoformat()
    # The accounting firms' postings first, and then the newest.
    new = sorted(sorted((j for j in came if j["id"] in ours), key=lambda j: (j.get("posted") or j["firstSeen"][:10], j["firstSeen"], j["id"]), reverse=True), key=lambda j: j.get("kind") != "firm")
    but = {j["id"] for j in new}
    last = [j for j in ending if j["id"] in ours and "closing " + j["id"] not in told and j["id"] not in but]
    start = [("%s: %s" % (j["company"], j["title"]), "opened " + day_name(j["opens"], today), j["url"]) for j in opened if j["id"] in ours and "opened " + j["id"] not in told and j["id"] not in but]
    # An announced day is always worth a word, a usual month only when the firm has nothing on the list.
    listed = {j["company"].split(", ")[0] for j in everything}
    start += [(name, what, employers[name].get("students") or employers[name].get("site") or "") for key, name, what in firms if key not in told and (what.startswith("opens ") or name not in listed) and firm_fits(name, employers, pick)]
    after = {"sent": day, "at": now.isoformat(), "seen": sorted(j["id"] for j in everything if when(j["firstSeen"]) >= now - LATE - timedelta(days=1)),
             "told": sorted({"closing " + j["id"] for j in ending} | {"opened " + j["id"] for j in opened} | {key for key, _, _ in firms})}
    return compose(new, last, start, pick, today) if new or last or start else None, after, (len(new), len(last), len(start))


# ---------- sending it ----------

def post(url, message, wait=time.sleep):
    """"" once Discord has the message, or in a few words why not. The address is a secret, so no error may repeat it."""
    if not WEBHOOK.fullmatch(url):
        return "The webhook doesn't look like one from Discord"
    data = json.dumps(message).encode()
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url + "?wait=true", data, {"Content-Type": "application/json", "User-Agent": AGENT}), timeout=20) as answer:
                answer.read()
                return ""
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.code >= 500:
                try:
                    rest = float(e.headers.get("Retry-After") or 3)
                except ValueError:
                    rest = 3
                if attempt < 2 and rest <= 20:
                    wait(rest)
                    continue
                return "Discord is busy (%d)" % e.code
            if e.code in (401, 403, 404):
                return "Discord doesn't know this webhook any more (%d)" % e.code
            return "Discord didn't take the message (%d): %s" % (e.code, e.read(300).decode("utf-8", "replace"))
        except socket.timeout:
            return ""                                       # it may well have arrived, and twice is worse than not at all
        except (OSError, http.client.HTTPException) as e:
            return "Discord couldn't be reached (%s)" % type(getattr(e, "reason", e)).__name__
    return ""


def tell(name, value):
    """An answer for the workflow's next steps."""
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write("%s=%s\n" % (name, value))


def main():
    ask = argparse.ArgumentParser(description="Tells a Discord channel what is new for one saved filter.")
    ask.add_argument("--now", action="store_true", help="whatever the time")
    ask.add_argument("--send", action="store_true", help="send the message that was written down")
    ask.add_argument("--show", action="store_true", help="print what it would say")
    asked, webhook = ask.parse_args(), os.environ.get("DISCORD_WEBHOOK", "").strip()
    memory = load(MEMORY, {})
    if asked.send:
        letter = load(MESSAGE, {})
        problem = post(webhook, letter.get("message") or {})
        if problem:
            save(MEMORY, letter.get("before") or {})        # so that the next update tries again
            print("::warning::No message went out. %s." % problem)
            return 1
        print("Sent.")
        return 0
    if not webhook and not asked.show:
        print("No webhook, so nobody to tell.")
        return 0
    try:
        hour = int(os.environ.get("ALERT_HOUR") or USUAL_HOUR)
    except ValueError:
        hour = USUAL_HOUR
    now = datetime.now(timezone.utc).replace(microsecond=0)
    if not due(memory, hour, now, asked.now or asked.show):
        print("Not the time for it.")
        return 0
    message, after, found = prepare(load(JOBS, {}).get("jobs", []), load(EMPLOYERS, {}), os.environ.get("ALERT_FILTER"), memory, now)
    if asked.show:
        print(json.dumps(message, ensure_ascii=False, indent=1))
        return 0
    print("%d new, %d closing soon, %d opening." % found)
    if message:
        save(MESSAGE, {"message": message, "before": memory})
        save(MEMORY, after)
        tell("send", "true")
    return 0


if __name__ == "__main__":
    sys.exit(main())
