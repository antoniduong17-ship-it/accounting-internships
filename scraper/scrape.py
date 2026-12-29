#!/usr/bin/env python3
"""Checks employers' job boards and updates the list the site shows.

    python3 scraper/scrape.py            check whatever is due
    python3 scraper/scrape.py --all      check every board, however recent
    python3 scraper/scrape.py --only PwC check one employer

Writes site/data/jobs.json (the postings; only touched when they change) and
site/data/status.json (when each board was last checked; changes every run).
"""
import argparse
import json
import os
import sys
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

import boards
import parse

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "site", "data")
JOBS, STATUS = os.path.join(DATA, "jobs.json"), os.path.join(DATA, "status.json")

DETAIL_AGAIN = timedelta(days=3)      # how often to re-read a posting for changes
MISSING_AGAIN = timedelta(hours=6)    # the same, for one that a cut-off list no longer shows
DETAILS_PER_BOARD = 60
CATCH_UP = 12                         # unread postings to finish before checking more boards


def now():
    return datetime.now(timezone.utc).replace(microsecond=0)


def stamp(t):
    return t.isoformat().replace("+00:00", "Z")


def when(text):
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return datetime(2000, 1, 1, tzinfo=timezone.utc)


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save(path, value):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write("\n")
    os.replace(path + ".tmp", path)


# ---------- one posting ----------

def set_places(job, places, cities=None):
    found = [parse.place(p, cities) for p in places if p]
    found = [f for f in found if f[0]]
    if not found:
        return
    home = [f for f in found if f[1] != "XX"]
    job["abroad"] = not home
    job["places"] = list(dict.fromkeys(f[0] for f in home))
    job["states"] = sorted({f[1] for f in home if f[1]})
    job["remote"] = any(p.startswith("Remote") for p in job["places"])


def place_from_title(job, cities=None):
    """Some boards leave the place blank and put it in the title instead."""
    if not job["places"]:
        city, state = parse.city_in_title(job["title"], cities)
        if city:
            job.update(places=[city], states=[state])


def set_deadline(job, value):
    """Keep real closing dates only. Many boards fill in 'one year from now'."""
    posted = job.get("posted")
    if value and posted and date.fromisoformat(value) - date.fromisoformat(posted) > timedelta(days=300):
        value = ""
    job["deadline"] = value or ""


def read_text(job, text):
    text = parse.clean(text)
    if not text:
        return
    job["pay"] = parse.pay(text)
    job["graduation"] = parse.graduation(text)
    job["seasons"] = parse.seasons(job["title"], text)
    if not job.get("deadline"):
        set_deadline(job, parse.deadline(text))


def build(raw, board, old):
    """Our record for a posting, keeping what an earlier check learned."""
    title = parse.clean(raw["title"])
    if raw.get("guess") and old and old.get("read"):
        title = old["title"]           # the sitemap only has the title from the link
    job = dict(old or {})
    job.update(id="%s:%s" % (board["key"], raw["id"]), title=title, company=board["name"], kind=board["kind"],
               url=raw["url"], fields=parse.fields(title), board=board["key"])
    if not job.get("seasons") or parse.seasons(title):
        job["seasons"] = parse.seasons(title)
    job.setdefault("firstSeen", stamp(now()))
    for key in ("places", "states"):
        job.setdefault(key, [])
    for key in ("pay", "graduation", "posted", "deadline"):
        job.setdefault(key, "")
    # A list may only say "3 Locations"; never let that wipe out the real names.
    if not (old and old.get("places") and "more" in raw):
        set_places(job, raw.get("places") or [], board.get("cities"))
    # Once we have the exact date from the posting itself, a rounded one can't replace it.
    if raw.get("posted") and not (job["posted"] and board["ats"] == "workday"):
        job["posted"] = raw["posted"]
    if raw.get("deadline"):
        set_deadline(job, raw["deadline"])
    if raw.get("abroad") or (parse.ABROAD.search(title) and not job["states"]):     # "Aprio Colombia - Tax Intern"
        job["abroad"] = True
    if raw.get("text"):
        read_text(job, raw["text"])
    if raw.get("more"):
        job["more"] = raw["more"]
    return job


def add_detail(job, board):
    """Fill in dates, places and pay from the posting's own page. Raises Gone."""
    d = boards.DETAILS[board["ats"]](board, job["more"])
    if d.get("title"):
        job["title"] = parse.clean(d["title"])
        job["fields"] = parse.fields(job["title"])
        if not parse.is_match(job["title"], board["kind"]):
            raise boards.Gone("Not an accounting internship after all")
    if d.get("places") and not (d.get("one_place") and len(job["places"]) > 1):
        set_places(job, d["places"], board.get("cities"))
    job["posted"] = d.get("posted") or job["posted"]
    set_deadline(job, d.get("deadline"))
    if d.get("abroad"):
        job["abroad"] = True
    place_from_title(job, board.get("cities"))
    read_text(job, d.get("text"))
    job["read"] = True


def read_postings(jobs, board, seen_detail):
    """Read each posting's own page. Returns the ids of the ones that are gone."""
    gone = set()
    for job in jobs:
        try:
            add_detail(job, board)
            seen_detail[job["id"]] = stamp(now())
        except boards.Gone:
            gone.add(job["id"])
        except boards.Paused:
            break
        except boards.RateLimited:
            break
        except Exception as e:
            print("  %s: could not read %s (%s)" % (board["name"], job["id"], e))
    return gone


def unsure(job):
    """A list may say only "Subang", or nothing. Such a posting waits, unseen,
    until its own page has been read and its country is known."""
    return "more" in job and not (job.get("states") or job.get("remote") or job.get("read"))


def wanted(job, today=None):
    today = (today or date.today()).isoformat()
    return (not job.get("abroad") and str(job.get("url", "")).startswith("https://")
            and not (job.get("deadline") and job["deadline"] < today)
            and not parse.season_over(job.get("seasons"), date.fromisoformat(today)))


# ---------- one board ----------

def check(board, known, seen_detail):
    """(jobs, error) for one board. An error keeps the postings we already had."""
    mine = {j["id"]: j for j in known if j["board"] == board["key"]}
    try:
        raws = [r for r in boards.READERS[board["ats"]](board) if parse.is_match(r["title"], board["kind"])]
    except boards.Paused:
        raise
    except boards.Gone:
        return list(mine.values()), "The board's address has changed"
    except Exception as e:                                     # one broken board must not stop the rest
        return list(mine.values()), str(e) or type(e).__name__

    jobs = {}
    for raw in raws:
        job = build(raw, board, mine.get("%s:%s" % (board["key"], raw["id"])))
        jobs[job["id"]] = job
    # Workday lists can be cut off, so a posting missing from one may still be
    # open. Only its own page can say it has closed.
    if board["ats"] == "workday":
        for job_id, job in mine.items():
            if job_id not in jobs:
                if not board.get("cut_off") or now() - when(seen_detail.get(job_id)) > MISSING_AGAIN:
                    seen_detail.pop(job_id, None)
                jobs[job_id] = job

    if board["ats"] in boards.DETAILS:
        due = [j for j in jobs.values() if now() - when(seen_detail.get(j["id"])) > DETAIL_AGAIN and not j.get("abroad")]
        due.sort(key=lambda j: seen_detail.get(j["id"], ""))
        for job_id in read_postings(due[:DETAILS_PER_BOARD], board, seen_detail):
            del jobs[job_id]
    return list(jobs.values()), ""


# ---------- everything ----------

def turn(row):
    """Sort key: the board read longest ago goes first, but one that has just
    refused waits half an hour so it can't hold up the rest."""
    return now() - when(row.get("tried")) < timedelta(minutes=30), when(row.get("ok"))


def tidy(jobs):
    """Drop unwanted postings and repeats, newest first."""
    out, seen = [], set()
    for job in jobs:
        if not job["states"] and parse.state_in_title(job["title"]):
            job["states"] = [parse.state_in_title(job["title"])]
    for job in sorted(jobs, key=lambda j: (j["firstSeen"], j["id"])):
        same = (job["company"], job["title"].lower(), tuple(job["places"]))
        if same in seen or not wanted(job):
            continue
        seen.add(same)
        out.append(job)
    return sorted(out, key=lambda j: (j.get("posted") or j["firstSeen"][:10], j["id"]), reverse=True)


def run(args):
    all_boards = load(os.path.join(HERE, "boards.json"), None)
    if not all_boards:
        sys.exit("scraper/boards.json is missing or not valid JSON")
    for b in all_boards:
        b["key"] = b.get("key") or "%s/%s" % (b["ats"], b["board"])
    status = load(STATUS, {})
    old_jobs = load(JOBS, {}).get("jobs", []) + status.get("waiting", [])
    rows, seen_detail = status.get("boards", {}), status.get("details", {})
    keys = {b["key"] for b in all_boards}
    kinds = {b["key"]: b["kind"] for b in all_boards}
    # Forget boards we stopped following and postings the rules no longer accept.
    old_jobs = [j for j in old_jobs if j["board"] in keys and parse.is_match(j["title"], kinds[j["board"]])]

    # Apply today's place rules to postings stored under older ones.
    cities = {b["key"]: b.get("cities") for b in all_boards}
    for j in old_jobs:
        set_places(j, j["places"], cities[j["board"]])
        if j.get("read"):
            place_from_title(j, cities[j["board"]])
    # If the cache was lost, spread the re-reading of known postings over three days.
    for j in old_jobs:
        if j.get("read") and j["id"] not in seen_detail:
            seen_detail[j["id"]] = stamp(now() - timedelta(hours=zlib.crc32(j["id"].encode()) % 72))

    due = [b for b in all_boards if not args.only or args.only.lower() in b["name"].lower()]
    fast = [b for b in due if b["ats"] != "workday"]
    slow = sorted((b for b in due if b["ats"] == "workday"), key=lambda b: turn(rows.get(b["key"], {})))
    if args.all:
        boards.workday_queue.left = 10 ** 6
    results, gone = {}, set()

    def one(board):
        t = time.monotonic()
        row = dict(rows.get(board["key"], {}), name=board["name"], kind=board["kind"])
        jobs, error = check(board, old_jobs, seen_detail)
        row.update(error=error, tried=stamp(now()))
        if not error:
            row["ok"] = row["tried"]
        results[board["key"]], rows[board["key"]] = jobs, row
        print("%-32s %3d %s %.1fs" % (board["name"][:32], len(jobs), error, time.monotonic() - t), flush=True)

    def all_slow():
        # First finish postings an earlier run found but had no calls left to read.
        unread = [j for j in old_jobs if j["id"] not in seen_detail and j["board"] in {b["key"] for b in slow}][:CATCH_UP]
        for board in slow:
            mine = [j for j in unread if j["board"] == board["key"]]
            gone.update(read_postings(mine, board, seen_detail))
        if unread:
            print("Read %d earlier postings" % sum(j["id"] in seen_detail for j in unread))
        for n, board in enumerate(slow):
            try:
                one(board)
            except boards.Paused:
                print("Workday: %d boards checked, %d wait for the next run" % (n, len(slow) - n))
                break

    with ThreadPoolExecutor(9) as pool:
        waiting = [pool.submit(all_slow)] + [pool.submit(one, b) for b in fast]
        for w in waiting:
            w.result()

    jobs = [j for b in all_boards for j in results.get(b["key"], [x for x in old_jobs if x["board"] == b["key"]])]
    jobs = tidy([j for j in jobs if j["id"] not in gone])
    waiting = [j for j in jobs if unsure(j)]
    jobs = [j for j in jobs if not unsure(j)]
    ids = {j["id"] for j in jobs}
    for b in all_boards:
        row = rows.setdefault(b["key"], {"name": b["name"], "kind": b["kind"], "error": "", "tried": "", "ok": ""})
        row["open"] = sum(j["board"] == b["key"] for j in jobs)
    fresh = {"jobs": jobs}
    changed = fresh != load(JOBS, None)
    if changed:
        save(JOBS, fresh)
    save(STATUS, {"checked": stamp(now()), "boards": {k: v for k, v in rows.items() if k in keys},
                  "details": {k: v for k, v in seen_detail.items() if k in ids}, "waiting": waiting})
    old_ids = {j["id"] for j in old_jobs if not unsure(j)}
    print("\n%d open postings, %d new, %d gone, %d waiting to be read. %s" % (
        len(jobs), len(ids - old_ids), len(old_ids - ids), len(waiting), "List changed." if changed else "No change."))
    if boards.workday_queue.search_refused:
        print("Workday's search feed turned us away; used sitemaps and job pages.")
    if results and all(rows[k]["error"] for k in results):
        sys.exit("Every board failed; keeping the last good list.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--all", action="store_true", help="ignore the Workday limit (slow; may be refused)")
    p.add_argument("--only", metavar="NAME", help="check employers whose name contains NAME")
    run(p.parse_args())
