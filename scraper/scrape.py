#!/usr/bin/env python3
"""Checks employers' job boards and updates the list the site shows.

    python3 scraper/scrape.py              check the quick boards, then rewrite the site's list
    python3 scraper/scrape.py --workday    check some Workday employers, slowly
    python3 scraper/scrape.py --all        check every employer, however long it takes
    python3 scraper/scrape.py --only PwC   check one employer

Workday hosts many of the employers and has to be read slowly, so it gets runs
of its own. Each kind of run keeps what it learned in scraper/state/, and the
site's files are put together from both:

  site/data/jobs.json      postings in the site's areas; only touched when they change
  site/data/status.json    when the lists were last checked, and employers to ask; changes every run
  site/data/sources.json   when each employer was last checked
  site/data/new-*.xml      a feed of new postings, and closing-*.ics a calendar of closing dates (see feeds.py)

site/data/links.json comes from the weekly check (see selfcheck.py): links that are gone.
"""
import argparse
import json
import os
import re
import sys
import time
import traceback
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

import boards
import details
import feeds
import near
import parse

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "site", "data")
EMPLOYERS = os.path.join(HERE, "..", "site", "employers.json")
JOBS, STATUS, SOURCES, LINKS = (os.path.join(DATA, name + ".json") for name in ("jobs", "status", "sources", "links"))
STATE = os.path.join(HERE, "state")

BOARD_AGAIN = timedelta(minutes=50)   # employers with nothing nearby, or on Workday, are checked about once an hour
OWN_SITES = ("kpmg", "avature", "talnet", "taleo", "radancy", "smartrecruiters", "successfactors", "eightfold", "nystate", "jobsnyc",
             "usajobs", "jobquery", "sitemap", "cornerstone", "myjobs", "zoho")      # and so are employers' own websites
SMALL_AGAIN = timedelta(hours=3)      # small firms' own pages are left alone for longer
DETAIL_AGAIN = timedelta(days=3)      # how often to re-read a posting for changes
ELSEWHERE_AGAIN = timedelta(days=14)  # the same, for one outside the site's areas
OFFICES_AGAIN = timedelta(hours=4)    # the same, for one whose other offices we couldn't see
MISSING_AGAIN = timedelta(hours=6)    # the same, for one that a cut-off list no longer shows
FAILED_AGAIN = timedelta(hours=6)     # the same, for one whose page couldn't be read
EMPTY_FOR = timedelta(hours=2)        # an employer's list that suddenly has nothing at all is only believed after this long
STALE = timedelta(days=14)            # when an employer's list has been failing for this long, its postings go
BACK_WITHIN = timedelta(days=7)       # a posting that is gone for less than this isn't new when it returns
QUICK_MINUTES = 6                     # GitHub stops the whole update after 9
DETAILS_PER_BOARD = 60
PARSER = 12                           # raise this when parse.py or details.py learns to read more: stored postings nearby are then read again
CATCH_UP = 16                         # unread postings to finish before checking more Workday employers


def now():
    return datetime.now(timezone.utc).replace(microsecond=0)


def today():
    """The date where it changes last, so that nothing leaves the list before its closing day is over. GitHub's clock is hours ahead."""
    return (now() - timedelta(hours=10)).date()


def stamp(t):
    return t.isoformat().replace("+00:00", "Z")


def when(text):
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return datetime(2000, 1, 1, tzinfo=timezone.utc)


def days_between(first, second):
    return (date.fromisoformat(second) - date.fromisoformat(first)).days


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save(path, value):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8", errors="ignore") as f:          # half an emoji must not stop the update
        json.dump(value, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")
    os.replace(path + ".tmp", path)


# ---------- one posting ----------

def set_places(job, places, cities=None):
    found = [parse.place(p, cities) for text in places if text for p in ([text] if text in (cities or {}) else parse.places_in(text))]
    found = [f for f in found if f[0]]
    if not found:
        return
    # "This position is based out of our New Jersey office" is truer than the head office that the job system gives.
    stated = parse.place(job.get("office"))
    if stated[1] and stated[1] not in {f[1] for f in found} and len({f[0] for f in found}) == 1 and found[0][1]:
        found = [stated]
    home = [f for f in found if f[1] != "XX"]
    names = dict.fromkeys(near.settle(f[0]) for f in home)
    job["abroad"] = not home
    job["places"] = sorted(names, key=lambda p: near.AREAS.index(near.area(p)) if near.area(p) else len(near.AREAS))
    job["states"] = sorted({f[1] for f in home if f[1]})
    whole = [text for text in places if text and parse.nationwide(text)]
    keep(job, "nationwide", whole and ("remote" if any(parse.REMOTE.search(text) for text in whole) else "country"))


def place_from_title(job, cities=None):
    """Some boards leave the place blank and put it in the title instead."""
    if not job["places"]:
        city, state = parse.city_in_title(job["title"], cities)
        if city:
            job.update(places=[near.settle(city)], states=[state])


def names_a_place(title, cities=None, places=()):
    """'Tax Intern (Dallas)' is for Dallas only, whatever other offices the firm has.
    places is where the posting says it is, for towns we don't know by name."""
    own = [w for p in places for w in p.split(", ")]
    return bool(parse.state_in_title(title) or parse.city_in_title(title, cities)[0]
                or any(re.search(r"\b%s\b" % re.escape(w), title) for w in own))


def says_less(job, places, cities=None):
    """Whether "Massachusetts" or "United States" in a list leaves out the town that the posting's own page gave."""
    found = [parse.place(p, cities) for text in places if text for p in parse.places_in(text)]
    return bool(job["places"]) and all("," not in name and (state in job["states"] or name == "United States") for name, state in found)


def settled(job):
    """Where a posting belongs: 'near' goes on the page and 'elsewhere' is only
    remembered. 'unsure' waits for a better look, because a list may say just
    "Subang" or "3 Locations", and a job page may name only the main office."""
    nearby, places = near.spots(job["places"]), job["places"]
    vague = places == ["United States"] or places == ["Remote"] and "more" in job and not job.get("read")
    if job["topic"] in ("finance", "plain") and not job.get("suits"):
        return "elsewhere" if "suits" in job or (job["places"] and not nearby and not vague) else "unsure"
    if not job["topic"]:
        return "elsewhere"
    if nearby or job.get("anywhere") and places in (["United States"], ["Remote"]):        # from home, wherever that is
        return "near"
    return "unsure" if vague or job.get("partial") or (not job["places"] and "more" in job and not job.get("read")) else "elsewhere"


def employer(board, job):
    """'City of New York, Department of Finance'."""
    return ", ".join(x for x in (board["name"], job.get("agency")) if x)


def any_title(board, title):
    """Whether the text decides, and not the title: for an employer that wants accounting students under other titles too, and for its general program."""
    return bool(board.get("wide") or parse.only_names(title, board["name"]))


def set_title(job, title, kind):
    fields = parse.fields(title, kind, job.get("work", ()), job.get("wide"))
    if fields == ["Audit"] and "Taxation" in job.get("agency", ""):
        fields = ["Tax", "Audit"]                          # New York State's tax auditors
    job.update(title=title, fields=fields, topic="accounting" if job.get("picked") else parse.topic(title, kind, job.get("wide")))
    keep(job, "short", parse.is_short(title))


def set_deadline(job, value):
    """Keep real closing dates only. Many boards fill in 'one year from now', or the year 1.
    "says" is the date in the posting's own text, which may be sooner than the day its page goes away."""
    posted = job.get("posted")

    def real(day):
        return day if day and day >= (posted or "2020") and not (posted and days_between(posted, day) > 300) else ""
    value, says = real(value), real(job.get("says"))
    job["deadline"] = says if says and (not value or today().isoformat() <= says < value) else value


def keep(job, name, value):
    """Some facts are only there when there is something to say."""
    job.pop(name, None)
    if value:
        job[name] = value


def day_posted(day):
    """The day a posting went up. ADP's clock is half a day ahead, so in the evening its new postings say tomorrow."""
    return today().isoformat() if day == (today() + timedelta(days=1)).isoformat() else day


def read_text(job, page, pay=""):
    """pay is what the job system itself says about it, if it has a place for that."""
    page = parse.bounded(page)
    text = parse.clean(page)
    if not text:
        return
    here = {near.STATE[a] for a in near.spots(job["places"])}
    job["pay"] = pay and parse.pay("Pay: %s." % pay) or parse.pay(text, here or job["states"])        # what it pays here, when it says so
    job["graduation"] = parse.graduation(text)
    job["gpa"] = parse.gpa(page)
    job["seasons"] = parse.seasons(job["title"], text, job.get("posted"))
    if job.get("season") and job["season"].split()[1:] == job["seasons"]:
        job["seasons"] = [job["season"]]
    described, title, wide = parse.work(page, job["topic"]), (job["title"], job["kind"]), job.get("wide")
    keep(job, "work", parse.fields(*title, described, wide) != parse.fields(*title, (), wide) and described)      # when it says more than the title
    set_title(job, *title)
    if job["topic"] in ("finance", "plain"):
        job["suits"] = parse.wants_accounting(page)
    for name in ("setting", "hours", "visa", "standing", "office"):
        keep(job, name, getattr(parse, name)(page))
    from_home = job.get("nationwide") == "remote" or job.get("nationwide") and job.get("setting") == "Remote"           # the list says "Remote - United States"
    keep(job, "anywhere", not near.spots(job["places"]) and job.get("setting") in (None, "Remote") and (parse.anywhere(page) or from_home and not parse.tied(page)))
    if job.get("anywhere"):
        job["setting"] = "Remote"
    if job.get("office") and not job.get("abroad"):
        set_places(job, job["places"])
    job["also"] = [p for p in (near.settle(parse.place(o)[0]) for o in parse.offices(text)) if near.area(p)]
    keep(job, "says", parse.deadline(text))
    said = details.details(page) if settled(job) != "elsewhere" else {}          # it takes a while, so only for postings that can show up
    for name in details.KEYS:                      # what the job is like; a fact that the page no longer gives goes
        keep(job, name, said.get(name))


def build(raw, board, old):
    """Our record for a posting, keeping what an earlier check learned."""
    title = parse.clean(raw["title"])
    if raw.get("guess") and old and old.get("read"):
        title = old["title"]           # the sitemap only has the title from the link
    job = dict(old or {})
    if raw.get("agency"):
        job["agency"] = raw["agency"]
    job.update(id="%s:%s" % (board["key"], raw["id"]), company=employer(board, job), kind=board["kind"], url=re.sub(r"^http:", "https:", raw["url"] or ""), board=board["key"])
    keep(job, "wide", any_title(board, title))
    keep(job, "picked", raw.get("picked"))
    set_title(job, title, board["kind"])
    keep(job, "season", raw.get("season"))         # from the heading above it
    # "2027 Tax Intern" says less than its page, which may say summer. That stays until the title says something new.
    if not job.get("read") or parse.seasons(title) and parse.seasons(title) != parse.seasons(old["title"]):
        job["seasons"] = [raw["season"]] if raw.get("season") else parse.seasons(title)
    job.setdefault("firstSeen", stamp(now()))
    for key in ("places", "states"):
        job.setdefault(key, [])
    for key in ("pay", "graduation", "gpa", "posted", "deadline"):
        job.setdefault(key, "")
    # A list may only say "3 Locations"; never let that wipe out the real names, but look again when it turns into "4 Locations".
    partial = raw.get("partial") and not names_a_place(title, board.get("cities"))
    label = " ".join(raw.get("places") or []) if board["ats"] == "workday" else ""
    if not (old and old.get("states") and raw.get("partial")) and not says_less(job, raw.get("places") or [], board.get("cities")):
        set_places(job, raw.get("places") or [], board.get("cities"))
    if not partial:
        job.pop("partial", None)
    elif not (old and old.get("read")) or job.get("label", label) != label:
        job["partial"] = True
    keep(job, "label", label)
    # The posting's own page has the exact date. A list may round it (Workday) or be a day off (time zones).
    posted = day_posted(raw.get("posted"))
    if posted and not (job["posted"] and (board["ats"] == "workday" or job.get("read") and abs(days_between(posted, job["posted"])) < 2)):
        job["posted"] = posted
    keep(job, "listed", raw.get("deadline"))      # the posting's own page may not repeat it
    if raw.get("abroad") or (parse.ABROAD.search(title) and not job["states"]):     # "Aprio Colombia - Tax Intern"
        job["abroad"] = True
    read_text(job, raw.get("text"), raw.get("pay"))
    if raw.get("text") or raw.get("deadline"):
        set_deadline(job, raw.get("deadline"))
    if raw.get("more"):
        job["more"] = raw["more"]
    return job


def add_detail(job, d, board):
    """Fill in what the posting's own page says."""
    cities = board.get("cities")
    if d.get("title"):
        set_title(job, parse.clean(d["title"]), board["kind"])
    if d.get("agency"):
        job["agency"] = d["agency"]
        job["company"] = employer(board, job)
    if not d.get("one_place"):
        set_places(job, d.get("places") or [], cities)
        job.pop("partial", None)
    elif job.get("partial") or not job.get("read"):         # we don't have the full list of offices from before
        # "Boston" from the list says more than "5000 - Fan Pier" on the page.
        if len(job["places"]) < 2 and (not job["states"] or any(parse.place(p, cities)[1] for p in d.get("places") or [])):
            set_places(job, d.get("places") or [], cities)
        job["partial"] = True
        if names_a_place(job["title"], cities, job["places"]):
            del job["partial"]
    job["posted"] = day_posted(d.get("posted")) or job["posted"]
    if d.get("abroad"):
        job["abroad"] = True
    place_from_title(job, cities)
    if not job["places"]:
        set_places(job, [parse.location(d.get("text"))])
    read_text(job, d.get("text"), d.get("pay"))
    set_deadline(job, d.get("deadline") or job.get("listed"))
    job["read"] = True
    job.pop("missed", None)


def worth_reading(job, board, reads):
    """Whether it is time to open a posting's own page."""
    if "more" not in job or job.get("abroad"):
        return False
    age, where = now() - when(reads.get(job["id"])), settled(job)
    if where == "elsewhere":                                  # its text may still name an office nearby
        return age > ELSEWHERE_AGAIN and bool(job.get("read") if board["ats"] == "workday" else job["topic"] == "accounting")
    return age > (OFFICES_AGAIN if job.get("partial") or where == "unsure" and not job.get("read") else DETAIL_AGAIN)


def read_postings(jobs, board, reads):
    """Read each posting's own page. Returns the ids of the ones that are gone."""
    gone = set()
    for job in jobs:
        try:
            # When only the other offices are unknown, only the feed can help.
            offices_only = job.get("partial") and job.get("read") and now() - when(reads.get(job["id"])) < DETAIL_AGAIN
            detail = (boards.workday_feed if offices_only and board["ats"] == "workday" else boards.DETAILS[board["ats"]])(board, job["more"])
            if detail:
                add_detail(job, detail, board)
                reads[job["id"]] = stamp(now())
        except boards.Gone as e:
            if isinstance(e, boards.NothingShown) and job.get("read") and not job.get("missed"):
                job["missed"] = True                                         # look once more before dropping it
                reads[job["id"]] = stamp(now() - DETAIL_AGAIN + timedelta(hours=1))
            else:
                gone.add(job["id"])
        except (boards.Paused, boards.RateLimited):
            break
        except Exception as e:
            print("  %s: could not read %s (%s)" % (board["name"], job["id"], e))
            reads[job["id"]] = stamp(now() - DETAIL_AGAIN + FAILED_AGAIN)      # and let the others go first
    return gone


def wanted(job, day=None):
    day = day or today()
    return (not job.get("abroad") and str(job.get("url", "")).startswith("https://")
            and not (job.get("deadline") and job["deadline"] < day.isoformat())
            and not parse.season_over(job.get("seasons"), day))


# ---------- one board ----------

def is_at(link, number, url):
    """Whether this link leads to the posting with this number on its employer's list. It may be written in another way."""
    return re.sub(r"^http:", "https:", url or "") == link or bool(re.search(r"\d{3}", number) and re.search(r"(?<!\w)%s(?!\w)" % re.escape(number), link))


def is_theirs(row, name):
    """'City of New York, Office of Payroll Administration' is on the list of the City of New York."""
    return row["employer"].split(", ")[0] == name.split(", ")[0]


def is_same(row, job):
    """Whether someone wrote up this very posting by hand."""
    return is_theirs(row, job["company"]) and is_at(row["url"], job["id"][len(job["board"]) + 1:], job["url"])


def check(board, known, reads):
    """(jobs, error) for one board. An error keeps the postings we already had."""
    mine = {j["id"]: j for j in known}
    try:
        raws = list(boards.READERS[board["ats"]](board))
        board["empty"] = not raws
        # Someone chose these in byhand.json, so they count whatever their titles say.
        picked = {r["id"] for r in raws for row in board.get("hand", ()) if is_at(row["url"], str(r["id"]), r["url"])}
        raws = [dict(r, picked=r["id"] in picked) for r in raws if r["id"] in picked or parse.topic(r["title"], board["kind"], any_title(board, r["title"]))]
    except boards.Paused:
        raise
    except boards.Gone:
        return known, "The board's address has changed"
    except Exception as e:                                     # one broken board must not stop the rest
        return known, str(e) or type(e).__name__

    jobs, places = {}, {}
    for raw in raws:
        places.setdefault(raw["id"], []).extend(raw.get("places") or [])      # a posting can be listed once per city
        job = build(dict(raw, places=places[raw["id"]]), board, mine.get("%s:%s" % (board["key"], raw["id"])))
        jobs[job["id"]] = job
    # Workday lists can be cut off, so a posting missing from one may still be
    # open. Only its own page can say it has closed.
    if board["ats"] == "workday":
        for job_id, job in mine.items():
            if job_id not in jobs and settled(job) == "near":
                if not board.get("cut_off") or now() - when(reads.get(job_id)) > MISSING_AGAIN:
                    reads.pop(job_id, None)
                jobs[job_id] = job

    if board["ats"] in boards.DETAILS:
        due = [j for j in jobs.values() if worth_reading(j, board, reads)]
        due.sort(key=lambda j: (settled(j) != "near", reads.get(j["id"], "")))
        for job_id in read_postings(due[:DETAILS_PER_BOARD], board, reads):
            del jobs[job_id]
    return list(jobs.values()), ""


def update(board, row):
    """Check one board and write what happened into its row."""
    start = time.monotonic()
    board["rules"] = row.get("rules")
    try:
        jobs, error = check(board, row["jobs"], row["reads"])
    except boards.Paused:
        raise
    except Exception:                                          # something unexpected in the board's data
        traceback.print_exc()
        jobs, error = row["jobs"], "Its postings couldn't be read"
    # A page that says "we'll be right back" looks like a list with nothing on it. Workday postings
    # are looked up one by one before they go, so those are fine.
    if not error and board["empty"] and board["ats"] != "workday" and nearby(row):
        if now() - when(row.setdefault("empty", stamp(now()))) < EMPTY_FOR:
            jobs, error = row["jobs"], "Its list came back empty"
    else:
        row.pop("empty", None)
    ids = {j["id"] for j in jobs}
    # A posting that is back within a week, for instance because the employer's site was down, isn't new.
    was = {k: v for k, v in row.get("was", {}).items() if now() - when(v[1]) < BACK_WITHIN}
    was.update({j["id"]: (j["firstSeen"], stamp(now())) for j in row["jobs"] if j["id"] not in ids})
    for j in jobs:
        j["firstSeen"] = min(j["firstSeen"], was.pop(j["id"], [j["firstSeen"]])[0])
    row["was"] = was
    row.update(jobs=jobs, error=error, tried=stamp(now()), fails=row["fails"] + 1 if error else 0,
               reads={k: v for k, v in row["reads"].items() if k in ids})
    row["failing"] = error and (row.get("failing") or row["tried"])          # since when
    if board["rules"]:
        row["rules"] = board["rules"]
    if not error:
        # A posting by hand that was on the employer's list once, and isn't any more, is over.
        there = {r["url"] for r in board.get("hand", ()) for j in jobs if is_same(r, j)}
        row["met"] = {link: link in there for link in sorted({*row.get("met", {}), *there})}
        row["ok"] = row["tried"]
        if board.get("whole"):
            row["whole"] = row["ok"]
        elif board.get("cut_off"):
            error = "newest only"
    print("%-32s %3d nearby of %-3d %s %.1fs" % (board["name"][:32], nearby(row), len(jobs), error, time.monotonic() - start), flush=True)


# ---------- everything ----------

def nearby(row):
    return sum(settled(j) == "near" for j in row["jobs"])


def matters(board, row):
    """Accounting firms, and employers with something nearby, are checked more often."""
    return board["kind"] == "firm" or nearby(row) > 0


def due(board, row):
    if board["ats"] == "page":
        rest = SMALL_AGAIN
    elif board["ats"] in OWN_SITES or not matters(board, row):
        rest = BOARD_AGAIN
    else:
        return True
    return now() - when(row["tried"]) > rest


def quick_pass(todo, state, everything=False):
    todo = [b for b in todo if everything or due(b, state[b["key"]])]
    # The ones that have waited longest go first, in a mixed order, so that no one site gets all its calls at once.
    todo.sort(key=lambda b: (state[b["key"]]["ok"], zlib.crc32(b["key"].encode())))
    with ThreadPoolExecutor(12) as pool:
        list(pool.map(lambda b: time.monotonic() < boards.until and update(b, state[b["key"]]), todo))


def turn(board, row):
    """Sort key for Workday: the most overdue employer goes first, but one that was refused waits half an hour.
    One whose older postings we haven't seen for a day goes sooner, because the search answers mostly early in a run."""
    resting = row["fails"] and now() - when(row["tried"]) < timedelta(minutes=30)
    waited = (now() - when(row["ok"])).total_seconds() * (3 if matters(board, row) else 1)
    if now() - when(row.get("whole")) > timedelta(days=1):
        waited *= 2
    return bool(resting), -waited


def workday_pass(todo, state, everything=False):
    """Read as many Workday employers as this run has time for, the most overdue first.
    While a data center that refused us rests, employers in the others are read."""
    calls, todo = boards.workday_calls, sorted(todo, key=lambda b: turn(b, state[b["key"]]))
    # First finish postings an earlier run found but had no time left to read.
    unread = [(b, j) for b in todo for j in state[b["key"]]["jobs"]
              if j["id"] not in state[b["key"]]["reads"] and worth_reading(j, b, {})]
    unread = sorted(unread, key=lambda pair: settled(pair[1]) != "near")[:CATCH_UP]
    due = [b for b in todo if everything or now() - when(state[b["key"]]["ok"]) > BOARD_AGAIN]
    tasks, checked = unread + [(b, None) for b in due], []
    center = {b["key"]: boards.data_center(b["board"]) for b in todo}
    while tasks:
        # The first one that can be asked right away, or else the first in the data center that has rested longest.
        rests = {name: calls.rest(name) for name in set(center.values())}
        board, job = tasks.pop(min(range(len(tasks)), key=lambda i: rests[center[tasks[i][0]["key"]]]))
        row = state[board["key"]]
        try:
            if job:
                gone = read_postings([job], board, row["reads"])
                row["jobs"] = [j for j in row["jobs"] if j["id"] not in gone]
            else:
                update(board, row)
                checked.append(board)
        except boards.Paused:
            break
    for name in sorted({center[b["key"]] for b in due}, key=lambda name: int(name[2:])):
        here = [b for b in checked if center[b["key"]] == name]
        print("%-6s %3d checked, %d of them without an answer, %d wait for the next run" % (
            name, len(here), sum(state[b["key"]]["fails"] > 0 for b in here), sum(center[b["key"]] == name for b in due) - len(here)))


def tidy(jobs):
    """Drop unwanted postings and repeats, newest first."""
    out, seen = [], set()
    for job in sorted(jobs, key=lambda j: (j["firstSeen"], j["id"])):
        # One of two "Finance Intern" postings may be the only one that asks for accounting students.
        same = (job["company"], job["title"].lower(), tuple(job["places"]), settled(job))
        if same not in seen and wanted(job):
            seen.add(same)
            out.append(job)
    return sorted(out, key=lambda j: (j.get("posted") or j["firstSeen"][:10], j["id"]), reverse=True)


def worth_asking(employers, day=None):
    """Openings someone found by hand, which have an "until" in boards.json, employers known to
    take interns, which include the careers pages with a note, and others whose lists can't be read."""
    day, rows = (day or today()).isoformat(), []
    for b in employers:
        if b.get("until", day) < day:                          # that opening is over: "later" is what to say from now on
            if "later" not in b:
                continue
            b = {k: v for k, v in dict(b, **b["later"]).items() if k != "until"}
        note = b.get("note", "")
        if b.get("down", "") >= day:
            back = date.fromisoformat(b["down"])
            note = ("%s Its job list is down until about %s %d." % (note, back.strftime("%B"), back.day)).strip()
        if b["ats"] == "none" or note:
            rows.append({"name": b["name"], "kind": b["kind"], "places": b["places"], "spots": near.spots(b["places"]), "note": note,
                         "open": "until" in b, "takes": b["ats"] == "page" or b.get("takes", False), "url": b.get("url") or "https://" + b["board"]})
    return rows


def by_hand(rows, kinds, listed=(), day=None, before=()):
    """Postings that someone wrote up in byhand.json, because the employer's job list can't be read here.
    Each leaves on its "until" day at the latest, or once the employer's own list shows it.
    before is the list as it was published last: a posting that someone looks at again isn't new."""
    day, out, first = day or today(), [], {j["id"]: j["firstSeen"] for j in before}
    for r in rows:
        job = {k: v for k, v in r.items() if k not in ("employer", "until")}
        name = " ".join([r["employer"], r["title"]] + r.get("seasons", []) + r["places"][:1])
        job.update(id="hand/" + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"), board="hand", by="hand", topic="accounting",
                   company=r["employer"], kind=kinds.get(r["employer"], "company"), spots=near.spots(r["places"]))
        job["firstSeen"] = first.get(job["id"], r["seen"] + "T12:00:00Z")
        for key in ("pay", "graduation", "gpa", "posted", "deadline"):
            job.setdefault(key, "")
        for key in ("fields", "seasons"):
            job.setdefault(key, [])
        job["graduates"] = r.get("graduates") or parse.graduation_range(job["graduation"])
        if r["until"] >= day.isoformat() and wanted(job, day) and (job["spots"] or r["places"] == ["Remote"]) and not any(
                is_same(r, j) or (j["company"], j["title"].lower()) == (job["company"], job["title"].lower()) for j in listed):
            out.append(job)
    return out


def fill_in(jobs, rows):
    """What someone read in a posting that we can't, such as a PDF, goes to that posting on the employer's own list.
    Only the gaps are filled, so whatever the employer's list says stays."""
    def read(job):
        return next((r for r in rows if is_same(r, job)), {})
    # What kind of work it is, a person sees better than we do.
    return [dict(job, **{k: v for k, v in read(job).items() if k not in ("employer", "title", "url", "places", "seen", "until", "unsure") and (k in ("fields", "topics") or not job.get(k))}) for job in jobs]


def publish(all_boards, state, ask=(), hand=()):
    """Write the site's files from what both kinds of run know."""
    over = {link for row in state.values() for link, there in row.get("met", {}).items() if not there}
    gone = load(LINKS, {}).get("gone", {})                      # what the weekly check found (selfcheck.py)
    hand = [r for r in hand if r["url"] not in over and r["url"] not in gone]
    read = [row for row in (state[b["key"]] for b in all_boards) if not row.get("failing") or now() - when(row["failing"]) < STALE]
    found = [j for j in fill_in(tidy([j for row in read for j in row["jobs"]]), hand) if wanted(j)]
    jobs = [dict(j, spots=near.spots(j["places"]), graduates=parse.graduation_range(j["graduation"])) for j in found if settled(j) == "near"]
    before = load(JOBS, {}).get("jobs", [])
    jobs = sorted(jobs + by_hand(hand, {b["name"]: b["kind"] for b in list(ask) + all_boards}, jobs, before=before), key=lambda j: (j.get("posted") or j["firstSeen"][:10], j["id"]), reverse=True)
    firms = load(EMPLOYERS, {})
    for j in jobs:
        if j["seasons"] and j.get("dates") == details.NOW:        # "to start as soon as possible" is there for every job, this one for the summer too
            j.pop("dates")
        up = j.get("posted") or j["firstSeen"][:10]
        keep(j, "starts", details.starts(j.get("dates"), j["seasons"], up, j["title"]))
        # The posting names no day, but the employer does somewhere else, for all its interns of that season.
        for r in (firms.get(j["company"]) or firms.get(j["company"].split(", ")[0]) or {}).get("runs", []):
            days = details.starts(r["dates"], [r["season"]], up)
            if j["seasons"] == [r["season"]] and not re.search(r"\d", j.get("dates") or "") and details.within(days, j.get("starts")):
                j.update(dates=r["dates"], datesFrom=r["from"], starts=days)
    # Open somewhere else for certain, and maybe here too: the text also names an office nearby,
    # or the employer's site wouldn't list every office. In the second case, an employer that
    # posts the same job once per town has nothing more to say about it.
    towns = {}
    for j in found:
        towns.setdefault((j["company"], j["title"].lower()), set()).update(j["places"][:1])

    def might(j):
        if settled(j) != "unsure":
            return settled(j) == "elsewhere" and j["topic"] == "accounting" and j.get("also")
        looked_at = j.get("read") or "more" not in j
        return looked_at and (j["topic"] == "accounting" or j.get("suits")) and len(towns[j["company"], j["title"].lower()]) < 2
    maybe = [{k: j[k] for k in ("title", "company", "url", "places")} for j in found if might(j)]
    old = {j["id"] for j in before}
    ids = {j["id"] for j in jobs}
    listed = {"parser": PARSER, "jobs": jobs}
    changed = listed != load(JOBS, None)
    if changed:
        save(JOBS, listed)
    rows = {}
    for b in all_boards:
        row = state[b["key"]]
        rows[b["key"]] = {"name": b["name"], "kind": b["kind"], "ok": row["ok"], "error": row["error"], "open": sum(j["board"] == b["key"] for j in jobs)}
    save(STATUS, {"checked": stamp(now()), "employers": len({r["name"] for r in rows.values()}), "maybe": maybe, "ask": list(ask)})
    save(SOURCES, rows)
    feeds.write(DATA, jobs, stamp(now()))
    print("\n%d postings nearby, %d new, %d gone. %d might be. %s" % (
        len(jobs), len(ids - old), len(old - ids), len(maybe), "List changed." if changed else "No change."))


def load_state(all_boards):
    """What earlier runs learned, by board. Postings in the published list that are newer than that count too."""
    kept = dict(load(os.path.join(STATE, "quick.json"), {}), **load(os.path.join(STATE, "workday.json"), {}))
    listed = load(JOBS, {})
    published = listed.get("jobs", [])
    state = {}
    for b in all_boards:
        state[b["key"]] = row = dict({"jobs": [], "ok": "", "tried": "", "error": "", "fails": 0, "reads": {}}, **kept.get(b["key"], {}))
        if row.get("parser") != PARSER and listed.get("parser") == PARSER:
            fuller = {j["id"]: j for j in published if j["board"] == b["key"]}      # someone ran the new reader before pushing it, so the list knows more than the memory
            row["jobs"] = [fuller.get(j["id"], j) for j in row["jobs"]]
        known = {j["id"] for j in row["jobs"]}
        row["jobs"] += [j for j in published if j["board"] == b["key"] and j["id"] not in known and when(j["firstSeen"]) > when(row["ok"])]
        for j in row["jobs"]:                                  # today's rules, for postings stored under older ones
            j.update(company=employer(b, j), kind=b["kind"])
            keep(j, "wide", any_title(b, j["title"]))
            set_title(j, j["title"], b["kind"])
            away = j.get("abroad", False)                      # its own page said so; the town's name alone may not
            set_places(j, j["places"], b.get("cities"))
            j["abroad"] = away or j.get("abroad", False)
            if j.get("read"):
                place_from_title(j, b.get("cities"))
                if names_a_place(j["title"], b.get("cities"), j["places"]):
                    j.pop("partial", None)
                # If the memory was lost, spread the re-reading of known postings over three days.
                row["reads"].setdefault(j["id"], stamp(now() - timedelta(hours=zlib.crc32(j["id"].encode()) % 72)))
            if j.pop("asks", False):                           # what "suits" was called before
                j["suits"] = True
        if row.get("parser") != PARSER:
            for j in row["jobs"]:
                if settled(j) != "elsewhere" and j["id"] in row["reads"]:
                    row["reads"][j["id"]] = ""                 # long ago, so due at its employer's next check
            row["parser"] = PARSER
    return state


def keep_dates(state, published):
    """A posting that an employer moved to another job system isn't new."""
    ids = {j["id"] for row in state.values() for j in row["jobs"]}
    moved = {(j["company"], j["title"].lower()): j["firstSeen"] for j in published if j["id"] not in ids}
    listed = {j["id"] for j in published}
    for row in state.values():
        for j in row["jobs"]:
            if j["id"] not in listed:
                j["firstSeen"] = min(j["firstSeen"], moved.get((j["company"], j["title"].lower()), j["firstSeen"]))


def run(args):
    employers = load(os.path.join(HERE, "boards.json"), None)
    if not employers:
        sys.exit("scraper/boards.json is missing or not valid JSON")
    all_boards, hand = [b for b in employers if b["ats"] != "none"], load(os.path.join(HERE, "byhand.json"), [])
    for b in all_boards:
        b.update(key="%s/%s" % (b["ats"], b["board"]), hand=[r for r in hand if is_theirs(r, b["name"])])
    state = load_state(all_boards)
    chosen = [b for b in all_boards if not args.only or args.only.lower() in b["name"].lower()]
    if args.only and not chosen:
        sys.exit("No employer in boards.json has a name containing %r" % args.only)
    quick, slow = [b for b in chosen if b["ats"] != "workday"], [b for b in chosen if b["ats"] == "workday"]
    whole = bool(args.all or args.only)
    if whole:
        boards.workday_calls.patience = float("inf")
    else:
        boards.workday_calls.until = time.monotonic() + 7.5 * 60
        if not args.workday:
            boards.until = time.monotonic() + QUICK_MINUTES * 60

    if not args.workday:
        quick_pass(quick, state, whole)
    if args.workday or whole:
        workday_pass(slow, state, whole)
    keep_dates(state, load(JOBS, {}).get("jobs", []))
    for part, name in ((slow, "workday"), (quick, "quick")):
        if whole or (name == "workday") == args.workday:
            keep = {b["key"] for b in all_boards if (b["ats"] == "workday") == (name == "workday")}
            save(os.path.join(STATE, name + ".json"), {k: v for k, v in state.items() if k in keep})
    if not args.workday:
        publish(all_boards, state, worth_asking(employers), hand)
        if quick and all(state[b["key"]]["error"] for b in quick):
            sys.exit("Every board failed; keeping the last good list.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--workday", action="store_true", help="check Workday employers for a few minutes; leaves the site's files alone")
    p.add_argument("--all", action="store_true", help="check everyone, resting whenever Workday asks")
    p.add_argument("--only", metavar="NAME", help="check employers whose name contains NAME")
    run(p.parse_args())
