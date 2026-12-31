#!/usr/bin/env python3
"""Tells a Discord channel about every new posting that fits one saved filter: each in a message
of its own, right after the update that found it. In the evening come reminders, one for each
posting that closes within three days and for each firm that opens the next day.

    python3 scraper/alerts.py           write down the messages that are due
    python3 scraper/alerts.py --again   the same, and without anything new the newest postings once more
    python3 scraper/alerts.py --send    send what was written down
    python3 scraper/alerts.py --show    print what --again would write down

They are written first and sent afterwards, so that the workflow can note in between what has
been told: when that note can't be kept, nothing goes out, instead of the same messages every
ten minutes.

Three settings, all under Settings, Secrets and variables, Actions:

  DISCORD_WEBHOOK   secret     the channel's webhook. Without it nothing happens.
  ALERT_FILTER      secret     a link to the page with your filters chosen. Without it: tax,
                               audit and accounting in all three places.
  ALERT_HOUR        variable   from what hour in New York the reminders go out; 17 without it, and 24 for none.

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
A_WHILE = 14                                    # days after which a posting is found rather than new
CLOSING = 3                                     # days before a closing date is worth a word
OPENED = 3                                      # days after the first day to apply in which that is still news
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


def newest(jobs):
    return sorted(jobs, key=lambda j: (j.get("posted") or j["firstSeen"][:10], j["firstSeen"], j["id"]), reverse=True)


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


def headline(job, pick, today, why="new"):
    """'New at Withum (Braintree): tax, Winter 2028, $30/hr'"""
    up = (today - date.fromisoformat(job["posted"])).days if job.get("posted") else 0
    lead = {"new": "New at" if up <= A_WHILE else "Found at", "opened": "Open now at"}.get(why) or "Closes %s at" % day_name(job["deadline"], today, brief=True)
    closes = why != "closing" and job.get("deadline") and (date.fromisoformat(job["deadline"]) - today).days < 7 and "closes " + day_name(job["deadline"], today, brief=True)
    opens = job.get("opens", "") > today.isoformat() and "opens " + day_name(job["opens"], today, brief=True)
    facts = [series([f.lower() for f in job.get("fields") or ["Accounting"]]), job.get("short") and "short program", series(job.get("seasons") or [], "or"), re.sub("^Up", "up", job.get("pay") or ""), opens, closes]
    return plain("%s %s (%s): %s" % (lead, job["company"], where(job, pick), ", ".join(x for x in facts if x)))


def about(job, pick, today):
    """What the headline has no room for: all the towns, the dates, whom it is for and how one works there. Where a posting says little of that, what one would do."""
    names = [] if is_remote(job) or job.get("noOffice") else towns(job, pick)
    rows = [x for x in (
        len(names) > 3 and plain(", ".join(names)),
        job.get("opens", "") > today.isoformat() and "**You can apply from %s**" % day_name(job["opens"], today),
        job.get("deadline") and "**Closes %s**" % day_name(job["deadline"], today),
        plain(dots(job.get("graduation") and "Graduating " + job["graduation"] or job.get("standing"), job.get("gpa") and "GPA " + job["gpa"], job.get("visa"), job.get("only"))),
        plain(dots(job.get("dates"), job.get("length"), job.get("hours"), not is_remote(job) and job.get("setting"))),
        plain(cut(job.get("note") or "", NOTE))) if x]
    return "\n".join(rows + ["• " + plain(x) for x in (job.get("does") or [])[:2] if len(rows) < 2])


def picture(name, logos):
    """An employer's logo, for the corner of its card."""
    logo = logos.get(name) or logos.get(name.split(", ")[0])
    return {"thumbnail": {"url": feeds.home() + "logos/" + logo["file"]}} if logo else {}


def card(job, pick, logos, today, why="new", silent=False):
    """The message about one posting: it is "new", it can be applied to from today ("opened"), or it is "closing"."""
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


def prepare(everything, employers, logos, text, seen, hour, now, again=False):
    """([{message, keys}] in the order to send them, what is known once they are sent, how many of them are new postings, how many of those wait)."""
    here, pick = now.astimezone(NEW_YORK), chosen(text)
    today, day, awake, evening = here.date(), here.date().isoformat(), MORNING <= here.hour < NIGHT, hour <= here.hour < NIGHT
    # What nobody has seen on the employer's own page waits until someone has.
    sure = newest(j for j in everything if not j.get("unsure"))
    ours = [j for j in sure if not parse.stale(j, today) and not (j.get("deadline") and j["deadline"] < day) and fits(j, pick, employers)]
    mine, soon, opened = {j["id"] for j in ours}, ending_soon(sure, today), just_opened(sure, today)
    letters, known, waiting = [], {k: d for k, d in seen.items() if d >= (today - REMEMBER).isoformat()}, set()

    def reminder(job, why):
        return "%s %s" % (why, feeds.short_id(job["id"]))

    for j in came_in(sure, seen, now):
        keys = [*marks(j)] + [reminder(j, why) for why, jobs in (("opened", opened), ("closing", soon)) if j in jobs]      # the card says so too
        if j["id"] in mine:
            if len(letters) == MOST:
                waiting.add(j["id"])
                continue
            letters.insert(0, {"keys": keys, "message": card(j, pick, logos, today, silent=not awake)})      # the newest comes last, where one looks first
        known.update((k, day) for k in keys)
    if again and not letters:
        letters = [{"keys": [], "message": card(j, pick, logos, today, silent=not awake)} for j in reversed(ours[:SAMPLES])]
    new = len(letters)

    for why, jobs in (("opened", opened if awake else ()), ("closing", soon if evening else ())):
        for j in jobs:
            if j["id"] in waiting:
                continue
            if j["id"] in mine and reminder(j, why) not in known:
                letters.append({"keys": [reminder(j, why)], "message": card(j, pick, logos, today, why)})
            known[reminder(j, why)] = day
    listed, usual = {j["company"].split(", ")[0] for j in everything}, []
    for key, name, first in opening(employers, today) if evening else ():
        if key not in known and firm_fits(name, employers, pick):
            if first:
                letters.append({"keys": [key], "message": firm_card(name, employers[name], logos, first)})
            elif name not in listed:                        # no word about a firm that has something on the list already
                usual.append((key, name))
        known[key] = day
    if usual:
        letters.append({"keys": [key for key, _ in usual], "message": month_card([name for _, name in usual], employers, today)})
    known.update((k, day) for j in sure if j["id"] not in waiting for k in marks(j))
    return letters, known, new, len(waiting)


# ---------- sending them ----------

REFUSED, UNKNOWN = "Discord didn't take the message", "Discord doesn't know this webhook any more"


def seconds(text, otherwise):
    try:
        return float(text)
    except (TypeError, ValueError):
        return otherwise


def post(url, message, wait=time.sleep):
    """"" once Discord has the message, or in a few words why not. The address is a secret, so no error may repeat it."""
    if not WEBHOOK.fullmatch(url):
        return "The webhook doesn't look like one from Discord"
    data = json.dumps(message).encode()
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url + "?wait=true&with_components=true", data, {"Content-Type": "application/json", "User-Agent": AGENT}), timeout=20) as answer:
                taken = json.loads(answer.read() or b"{}")
                if "components" in message and not taken.get("components"):
                    print("::notice::Discord took the message without its buttons.")
                if answer.headers.get("X-RateLimit-Remaining") == "0":
                    wait(min(seconds(answer.headers.get("X-RateLimit-Reset-After"), 2), 20))
                return ""
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.code >= 500:
                rest = seconds(e.headers.get("Retry-After"), 3)
                if attempt < 2 and rest <= 20:
                    wait(rest)
                    continue
                return "Discord is busy (%d)" % e.code
            if e.code in (401, 403, 404):
                return "%s (%d)" % (UNKNOWN, e.code)
            return "%s (%d): %s" % (REFUSED, e.code, e.read(300).decode("utf-8", "replace"))
        except socket.timeout:
            return ""                                       # it may well have arrived, and twice is worse than not at all
        except ValueError:
            return ""                                       # it was taken, whatever the answer says
        except (OSError, http.client.HTTPException) as e:
            return "Discord couldn't be reached (%s)" % type(getattr(e, "reason", e)).__name__
    return ""


def send(url, letters, wait=time.sleep):
    """(how many went out, what stopped the rest)"""
    for n, one in enumerate(letters):
        if n:
            wait(PAUSE)
        message = one["message"]
        problem = post(url, message, wait)
        if problem.startswith(REFUSED):                     # something in the card, so without it: one odd posting mustn't hold up the others
            print("::warning::%s." % problem)
            problem = post(url, dict({k: v for k, v in message.items() if k not in ("embeds", "components")}, content="\n".join([message["content"]] + [b["url"] for b in message["embeds"] if "url" in b])), wait)
        if problem and not problem.startswith(REFUSED):
            return n, problem
    return len(letters), ""


def tell(name, value):
    """An answer for the workflow's next steps."""
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write("%s=%s\n" % (name, value))


def main():
    ask = argparse.ArgumentParser(description="Tells a Discord channel about new postings for one saved filter.")
    ask.add_argument("--again", action="store_true", help="without anything new, the newest postings once more")
    ask.add_argument("--send", action="store_true", help="send what was written down")
    ask.add_argument("--show", action="store_true", help="print what --again would write down")
    asked, webhook = ask.parse_args(), os.environ.get("DISCORD_WEBHOOK", "").strip()
    memory, now = load(MEMORY, {}), datetime.now(timezone.utc).replace(microsecond=0)
    seen = memory["seen"] if isinstance(memory.get("seen"), dict) else {}
    if asked.send:
        letters = load(MESSAGES, [])
        done, problem = send(webhook, letters)
        if problem:                                         # the rest counts as not told, so that the next update tries again
            left = {k for one in letters[done:] for k in one["keys"]}
            save(MEMORY, dict({"seen": {k: d for k, d in seen.items() if k not in left}}, **({"unknown": now.isoformat()} if problem.startswith(UNKNOWN) else {})))
            print("::warning::%d of %d messages went out. %s." % (done, len(letters), problem))
            return 1
        print("%d sent." % done)
        return 0
    if not webhook and not asked.show:
        print("No webhook, so nobody to tell.")
        return 0
    if memory.get("unknown") and now - when(memory["unknown"]) < REST and not (asked.again or asked.show):
        print("Discord didn't know the webhook, so the next try is an hour after the last one.")
        return 0
    try:
        hour = int(os.environ.get("ALERT_HOUR") or USUAL_HOUR)
    except ValueError:
        hour = USUAL_HOUR
    letters, known, new, left = prepare(load(JOBS, {}).get("jobs", []), load(EMPLOYERS, {}), load(LOGOS, {}), os.environ.get("ALERT_FILTER"), seen, hour, now, asked.again or asked.show)
    if asked.show:
        print(json.dumps([one["message"] for one in letters], ensure_ascii=False, indent=1))
        return 0
    print("%d new, %d reminders.%s" % (new, len(letters) - new, " %d more after the next update." % left if left else ""))
    if letters or set(known) - set(seen) or max(known.values(), default="") > max(seen.values(), default=""):      # something came in, or it's another day
        save(MEMORY, {"seen": known})
        tell("note", "true")
    if letters:
        save(MESSAGES, letters)
        tell("send", "true")
    return 0


if __name__ == "__main__":
    sys.exit(main())
