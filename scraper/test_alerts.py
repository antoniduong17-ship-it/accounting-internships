import json
import os
import tempfile
import threading
import unittest
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

import alerts
import parse

NOW = datetime(2026, 12, 30, 22, 5, tzinfo=timezone.utc)                    # five past five in New York
TODAY = date(2026, 12, 30)
EVERY = alerts.chosen("https://example.com/#sort=new")


def job(n=1, **more):
    return dict({"id": "x:%d" % n, "title": "Tax Intern", "company": "Firm %d" % n, "kind": "firm", "url": "https://jobs.example.com/%d" % n, "firstSeen": "2026-12-30T10:00:00Z",
                 "posted": "2026-12-30", "deadline": "", "pay": "", "seasons": [], "fields": ["Tax"], "places": ["Boston, MA"], "spots": {"boston": ["Boston, MA"]}}, **more)


def text_of(message):
    return "\n".join([message["content"]] + [x for e in message["embeds"] for x in (e.get("title", ""), e.get("description", ""), e.get("footer", {}).get("text", ""))])


def look(jobs, memory=None, text="sort=new", employers=None, now=NOW, hour=17, **more):
    """What comes of one look at the list: (messages, memory, what is to be taken down)."""
    letters, over, memory = alerts.prepare(jobs, employers or {}, {}, text, memory or {}, hour, now, **more)
    return [x["message"] for x in letters], memory, over


def up(*jobs):
    """The memory of a channel with one message about each of these, numbered like the postings."""
    return dict(look(list(jobs))[1], sent=[dict(zip(("job", "look"), alerts.marks(j)), id=j["id"][2:]) for j in jobs])


class Filter(unittest.TestCase):
    def test_reads_a_link_to_the_page(self):
        pick = alerts.chosen("https://someone.github.io/accounting-internships/#stop=Braintree%2C+MA~Quincy%2C+MA&area=nyc&field=Tax%7EAudit&season=none&kind=firm&q=excel&sort=pay&job=abc")
        self.assertEqual(pick, {"area": ["nyc"], "stop": ["Braintree, MA", "Quincy, MA"], "field": ["Tax", "Audit"], "season": ["none"], "kind": ["firm"], "q": "excel", "start": "", "me": {}})
        self.assertEqual(alerts.chosen("area=boston~mass")["area"], ["ma"])                                # as older links have it
        self.assertEqual(alerts.chosen(" ")["field"], ["Tax", "Audit", "Accounting"])                    # nothing saved
        self.assertFalse(any(alerts.chosen("https://someone.github.io/accounting-internships/").values()))  # everything, as asked

    def test_leaves_what_the_page_would_leave(self):
        def left(text, **more):
            return alerts.fits(job(**more), alerts.chosen(text), {"Firm 1": {"also": ["Old Name"]}}, TODAY)
        both = {"spots": {"boston": ["Boston, MA"], "nyc": ["New York City, NY"]}}
        self.assertTrue(left("area=ma"))
        self.assertFalse(left("area=chicago"))
        self.assertFalse(left("stop=Braintree, MA&area=ma"))                      # a town narrows its area to that town
        self.assertTrue(left("stop=Braintree, MA&area=nyc", **both))
        self.assertEqual(alerts.areas_of(job(**both), alerts.chosen("stop=Braintree, MA&area=nyc")), ["nyc"])
        self.assertFalse(left("field=Audit"))
        self.assertTrue(left("season=none"))
        self.assertFalse(left("season=none", seasons=["Summer 2027"]))
        self.assertFalse(left("kind=company"))
        self.assertTrue(left("q=tax massachusetts"))
        self.assertTrue(left("q=old name"))
        self.assertFalse(left("q=tax chicago"))
        self.assertTrue(left("q=ey", title="EY Tax Intern"))
        # Work from home fits every area, but no town.
        self.assertTrue(left("area=chicago", setting="Remote"))
        self.assertTrue(left("area=chicago&stop=Quincy, MA", setting="Remote"))
        self.assertFalse(left("stop=Boston, MA", setting="Remote"))
        self.assertFalse(left("q=ey", title="Tax Survey Intern"))
        self.assertTrue(left("q=nyc", **both))
        self.assertTrue(left("q=ma"))
        self.assertFalse(left("q=ma", title="Tax Intern, Marketing", spots={"chicago": ["Chicago, IL"]}, places=["Chicago, IL"]))
        self.assertTrue(left("q=illinois coop cpa", title="Tax Co-op", cpa=True, spots={"chicago": ["Chicago, IL"]}, places=["Chicago, IL"]))


    def test_a_first_day_of_your_own(self):
        def left(starts, day="2027-07-01"):
            return alerts.fits(job(starts=starts), alerts.chosen("start=" + day), {}, TODAY)
        self.assertEqual(alerts.chosen("https://example.com/#start=2027-07-01")["start"], "2027-07-01")
        self.assertEqual([alerts.chosen("start=" + x)["start"] for x in ("July", "2027-7-1", "")], ["", "", ""])
        self.assertEqual([left([x]) for x in ("2027-06-30", "2027-07-01", "2027-08-16")], [False, True, True])
        self.assertTrue(left(["2027-06-07", "2027-07-06"]))                       # a second group is late enough
        self.assertTrue(left(["2027-07-01/2027-07-31"]))
        self.assertTrue(left(["2027-05-01/2027-07-31"]))                          # it may start late enough, and nobody knows
        self.assertFalse(left(["2027-05-01/2027-05-31"]))
        self.assertTrue(alerts.fits(job(), alerts.chosen("start=2027-07-01"), {}, TODAY))
        self.assertTrue(left(["2026-01-05"], ""))
        self.assertFalse(left(["2027-03-02/2027-05-01"]))                         # "immediate start", up since March 2

    def test_reads_what_you_say_about_yourself(self):
        self.assertEqual(alerts.chosen("https://example.com/#field=Tax&grad=2028-12&gpa=3.2&visa=1")["me"], {"grad": "2028-12", "gpa": "3.2", "visa": "1"})
        self.assertEqual(alerts.chosen("grad=2028-12&gpa=3,2")["me"], {"grad": "2028-12", "gpa": "3.2"})
        self.assertEqual(alerts.chosen("grad=May 2028&gpa=great&visa=0")["me"], {})                         # what it can't read leaves nothing out

    def test_leaves_out_what_rules_you_out(self):
        def out(me="grad=2028-12&gpa=3.2", **more):
            return alerts.rules_out(job(**more), alerts.chosen(me)["me"], TODAY)
        window = {"graduation": "in words"}
        for graduates, no in ((["2028-06", "2029-06"], False), (["2028-12", ""], False), (["", "2028-12"], False), (["2029-01", ""], True), (["", "2028-11"], True), (["2027-12", "2028-06"], True), ([], False)):
            self.assertEqual(out(graduates=graduates, **window), no, graduates)
        self.assertFalse(out(graduates=["2028-12", ""], standing="Senior", **window))                             # dates count more than words
        # Someone who graduates in December 2028 is a sophomore this winter, a junior in the next one and a senior after summer 2028.
        for standing, seasons, no in (("Sophomore", [], False), ("Sophomore or above", [], False), ("Senior", [], True), ("Junior or senior", ["Winter 2027"], True), ("Junior or senior", ["Winter 2028"], False), ("Junior or senior", ["2027"], False),
                                      ("Junior", ["Summer 2027"], False), ("Senior", ["Summer 2027"], True), ("Senior", ["Winter 2028"], True), ("Senior", ["Summer 2028"], False), ("Senior", ["Winter 2028", "Summer 2028"], False),
                                      ("Rising junior", ["Summer 2027"], False), ("Rising junior", ["Summer 2028"], True), ("Rising senior", ["Summer 2027"], True), ("Rising senior", ["Summer 2028"], False), ("Rising junior", [], False),
                                      ("Graduate student", ["Summer 2027"], True), ("90 credits or more", [], False), ("Undergraduate", [], False)):
            self.assertEqual(out(standing=standing, seasons=seasons), no, (standing, seasons))
        for gpa, no in (("3.0 or higher", False), ("3.2 or higher", False), ("3.5 or higher", True), ("3.5 preferred", False), ("", False)):
            self.assertEqual(out(gpa=gpa), no, gpa)
        self.assertFalse(out(visa="No visa sponsorship"))                       # only who says so needs one
        self.assertTrue(out("visa=1", visa="No visa sponsorship"))
        self.assertFalse(out("sort=new", graduates=["2027-12", "2028-06"], gpa="4.0 or higher", standing="Senior", **window))
        rows = [job(1, gpa="3.5 or higher"), job(2)]
        self.assertEqual([m["content"] for m in look(rows, up(job(99)), "gpa=3.2")[0]], ["New at Firm 2 (Boston): tax"])


class Told(unittest.TestCase):
    """What is told, when, and that it is told once."""
    def setUp(self):
        self.old = job(99, firstSeen="2026-12-01T10:00:00Z", posted="2026-12-01")
        self.seen = look([self.old])[1]                                     # what is known after a first look

    def test_each_posting_has_its_own_message(self):
        messages, seen, over = look([self.old, job(1), job(2, firstSeen="2026-12-30T11:00:00Z")], self.seen)
        self.assertEqual(over, [])
        self.assertEqual([m["content"] for m in messages], ["New at Firm 1 (Boston): tax", "New at Firm 2 (Boston): tax"])     # the newest is the last
        self.assertEqual(look([self.old, job(1), job(2)], seen)[0], [])
        self.assertEqual(len(look([job(3)], seen)[0]), 1)

    def test_at_any_hour_but_silently_at_night(self):
        for hour, silent in ((3, True), (6, True), (7, False), (12, False), (22, False), (23, True)):
            message, = look([job(1)], self.seen, now=datetime(2026, 12, 30, hour, 30, tzinfo=alerts.NEW_YORK))[0]
            self.assertEqual(message.get("flags"), 4096 if silent else None, hour)

    def test_what_isnt_new(self):
        seen = look([job(1)], self.seen)[1]
        week, month = NOW + timedelta(days=7), NOW + timedelta(days=30)

        def new(rows, memory, **more):
            return len(look(rows, memory, **more)[0])
        self.assertEqual(new([job(5, company="Firm 1", url="https://jobs.example.com/again")], seen, now=week), 0)         # the same one again, under another id
        self.assertEqual(new([job(5, company="Firm 1", seasons=["Summer 2028"])], seen, now=week), 1)                      # for another season
        self.assertEqual(new([job(5, company="Firm 1")], seen, now=month), 1)                                              # put up again a month later
        self.assertEqual(new([job(1)], look([], seen, now=month)[1], now=month), 0)                                       # it was away and is back
        self.assertEqual(new([job(1, unsure=True), job(2, deadline="2026-12-29"), job(3, posted="2023-03-09")], self.seen), 0)
        self.assertEqual(new([job(1)], look([job(1, unsure=True)], self.seen)[1]), 1)                                      # now someone has seen it on the employer's own page

    def test_a_posting_waits_for_its_text(self):
        bare = job(1, more="/1", firstSeen="2026-12-30T21:55:00Z")
        messages, seen, over = look([bare], self.seen)
        self.assertEqual(messages, [])                                      # its first day isn't known yet
        self.assertEqual(len(look([dict(bare, read=True)], seen)[0]), 1)
        self.assertEqual(look([dict(bare, read=True, starts=["2027-05-10/2027-05-20"])], seen, "start=2027-06-10")[0], [])
        self.assertEqual(len(look([bare], seen, now=NOW + timedelta(hours=12))[0]), 1)                                      # it can't be read: better than nothing

    def test_an_old_posting_is_found_rather_than_new(self):
        message, = look([job(1, posted="2026-10-08")], self.seen)[0]
        self.assertTrue(message["content"].startswith("Found at Firm 1"))
        self.assertIn("Posted October 8", text_of(message))
        self.assertIn("Posted November 14, 2025", text_of(look([job(1, posted="2025-11-14", seasons=["Summer 2027"])], self.seen)[0][0]))

    def test_without_a_memory(self):
        fresh = (NOW - timedelta(minutes=5)).isoformat()
        messages, seen, over = look([job(1), job(2, firstSeen=fresh)])
        self.assertEqual(len(messages), 1)
        self.assertEqual(look([job(1), job(2)], seen)[0], [])

    def test_many_at_once_take_turns(self):
        rows = [job(n, firstSeen="2026-12-30T10:%02d:00Z" % n, deadline="2027-01-01") for n in range(1, 24)]
        told, seen = [], self.seen
        for count in (10, 10, 3, 0):
            messages, seen, over = look(rows, seen)
            self.assertEqual(len(messages), count)
            told += [m["content"] for m in messages]
        self.assertEqual(len(told), 23)                                     # each once, and the card is the reminder as well
        self.assertEqual(len(set(told)), 23)
        self.assertTrue(told[9].startswith("New at Firm 23"))                # the newest come first

    def test_closing_dates(self):
        rows = [dict(self.old, deadline="2027-01-02"), job(98, firstSeen="2026-12-01T10:00:00Z", deadline="2027-01-03")]
        seen = look(rows, now=NOW - timedelta(hours=5))[1]                     # before the hour for reminders
        messages, seen, over = look(rows, seen)
        self.assertEqual([m["content"] for m in messages], ["Closes Saturday at Firm 99 (Boston): tax"])
        self.assertIn("**Closes Saturday, January 2**", text_of(messages[0]))
        self.assertEqual(look(rows, seen)[0], [])
        self.assertEqual(len(look(rows, seen, now=NOW + timedelta(days=1))[0]), 1)
        self.assertEqual(look(rows, seen, now=NOW + timedelta(days=1), hour=24)[0], [])                                   # switched off
        message, = look([job(1, deadline="2026-12-31")], self.seen)[0]          # new and closing: once is enough
        self.assertEqual(message["content"], "New at Firm 1 (Boston): tax, closes tomorrow")

    def test_a_posting_with_a_first_day(self):
        row = job(1, opens="2027-01-04")
        message, = look([row], self.seen)[0]
        self.assertEqual(message["content"], "New at Firm 1 (Boston): tax, opens Monday")
        self.assertIn("**You can apply from Monday, January 4**", text_of(message))
        seen, day = look([row], self.seen)[1], datetime(2027, 1, 4, 3, 0, tzinfo=alerts.NEW_YORK)
        self.assertEqual(look([row], seen, now=day)[0], [])                      # not in the middle of the night
        message, = look([row], seen, now=day.replace(hour=8))[0]
        self.assertEqual(message["content"], "Open now at Firm 1 (Boston): tax")
        self.assertEqual(look([row], look([row], seen, now=day.replace(hour=8))[1], now=day.replace(hour=9))[0], [])

    def test_firms_that_open(self):
        def firm(**opens):
            return {"about": "Accounting firm", "site": "https://firm.example.com/", "offices": ["Boston, MA"], "opens": opens}
        firms = {"January": firm(usual="January to March", months=[1, 3]), "August": firm(usual="August", months=[8, 8]), "Always": firm(usual="All year", months=[1, 12]),
                 "Exact": firm(usual="January", months=[1, 1], next="2027-01-11", note="For summer 2028"), "Twice": firm(usual="September and January", months=[9, 1]), "Long": firm(usual="September to January", months=[9, 1]), "Seen once": firm(usual="January", months=[1, 1], once=True), "Firm 99": firm(usual="January", months=[1, 1])}
        new_year = datetime(2027, 1, 4, 17, 5, tzinfo=alerts.NEW_YORK)
        (message,), seen, *_ = look([self.old], self.seen, employers=firms, now=new_year)
        self.assertEqual(message["content"], "Usually open their applications in January: January, Seen once and Twice")
        self.assertIn("[Seen once](https://firm.example.com/), going by one earlier round", text_of(message))
        self.assertEqual(look([self.old], seen, employers=firms, now=new_year + timedelta(days=1))[0], [])
        (message,), seen, *_ = look([self.old], seen, employers=firms, now=new_year.replace(day=10))
        self.assertEqual(message["content"], "Exact opens its internship applications tomorrow")
        self.assertIn("For summer 2028.", text_of(message))
        for day in (11, 12, 25):                              # and nothing vaguer afterwards
            self.assertEqual(look([self.old], seen, employers=firms, now=new_year.replace(day=day))[0], [])
        for text in ("area=chicago", "kind=company", "season=Summer 2028", "q=tax"):
            self.assertEqual(look([], self.seen, text, firms, new_year)[0], [], text)

    def test_once_more_to_see_that_it_works(self):
        rows = [job(n, posted="2026-12-%02d" % n) for n in range(10, 20)]
        seen = look(rows)[1]
        messages, after, over = look(rows, seen, again=True)
        self.assertEqual([m["content"][:14] for m in messages], ["New at Firm 17", "New at Firm 18", "New at Firm 19"])
        self.assertEqual(after, seen)
        self.assertEqual(len(look(rows + [job(1)], seen, again=True)[0]), 1)      # something new will do


class TakenDown(unittest.TestCase):
    """A posting that has closed takes its messages with it."""
    def after(self, hours, rows, memory):
        messages, memory, over = look(rows, memory, now=NOW + timedelta(hours=hours))
        return [m["content"] for m in messages], memory, [m["id"] for m in over]

    def test_once_it_has_left_the_list_for_two_hours(self):
        memory = up(job(1), job(2))
        messages, memory, over = self.after(0, [job(2)], memory)
        self.assertEqual((messages, over), ([], []))
        self.assertEqual(self.after(1.9, [job(2)], memory)[2], [])
        self.assertEqual(self.after(2, [job(2)], memory)[2], ["1"])
        self.assertEqual(self.after(2, [job(2)], self.after(1, [job(1), job(2)], memory)[1])[2], [])                 # it was back in between
        self.assertEqual(self.after(30, [], memory)[2], ["1"])                                                      # an empty list is a mistake, so the other one stays
        self.assertEqual(self.after(30, [], self.after(20, [], memory)[1])[2], ["1"])

    def test_after_its_last_day_and_with_its_reminders(self):
        row = job(1, deadline="2026-12-31")
        memory = up(row, job(2))
        memory["sent"].append(dict(memory["sent"][0], id="7"))
        self.assertEqual(self.after(24, [row, job(2)], memory)[2], [])                                              # the last day itself
        self.assertEqual(self.after(38, [job(2)], self.after(35, [row, job(2)], memory)[1])[2], ["1", "7"])

    def test_when_it_starts_before_your_first_day(self):
        rows = [job(1, starts=["2027-06-28"]), job(2, starts=["2027-07-01"]), job(3, starts=["2027-06-01/2027-08-31"]), job(4, starts=["2027-05-24", "2027-07-12"]), job(5), job(6, starts=["2027-05-01/2027-05-31"])]
        memory = up(*rows)
        memory["sent"].append(dict(memory["sent"][0], id="7"))                                                       # its reminder
        gone = lambda text: [m["id"] for m in look(rows, memory, text)[2]]
        self.assertEqual(gone("start=2027-07-01"), ["1", "6", "7"])
        self.assertEqual(gone("sort=new"), [])                                                                       # nobody gave a first day
        after = look(rows, dict(memory, sent=[m for m in memory["sent"] if m["id"] not in "167"], removed={k: "2026-12-30" for r in (rows[0], rows[5]) for k in alerts.marks(r)}), "start=2027-07-01")
        self.assertEqual((after[0], after[2]), ([], []))                                                             # and they don't come back
        self.assertEqual(look([job(1, starts=["2027-07-06"])] + rows[1:], after[1], "start=2027-07-01")[0][0]["content"], "Open again at Firm 1 (Boston): tax")      # unless the employer moves the day

    def test_it_comes_back_when_the_posting_does(self):
        memory = up(job(1), job(2))
        memory.update(sent=memory["sent"][1:], removed={k: "2026-12-30" for k in alerts.marks(job(1))})
        messages, after, over = self.after(1, [job(1), job(2)], memory)
        self.assertEqual(messages, ["Open again at Firm 1 (Boston): tax"])
        self.assertEqual(after["removed"], {})
        self.assertEqual(self.after(1, [job(1), job(2)], after)[0], [])
        self.assertEqual(alerts.prepare([job(1)], {}, {}, "sort=new", memory, 17, NOW)[0][0]["message"]["flags"], alerts.SILENT)       # no news, so no sound

    def test_the_same_posting_under_another_id_takes_its_place(self):
        twin = job(5, company="Firm 1")
        memory = up(job(1))
        self.assertEqual(self.after(0, [twin], memory)[0], [])                                                       # it looks like the one that already has a message
        memory = self.after(0, [twin], memory)[1]
        self.assertEqual(self.after(2, [twin], memory)[2], ["1"])
        memory.update(sent=[], removed={k: "2026-12-30" for k in alerts.marks(job(1))})
        self.assertEqual(self.after(3, [twin], memory)[0], ["Open again at Firm 1 (Boston): tax"])
        both = dict(up(twin), removed=memory["removed"])
        self.assertEqual(self.after(3, [twin], both)[0], [])                                                         # it has one of its own

    def test_what_nobody_asked_for_stays_away_when_it_comes_back(self):
        now_finance = job(1, fields=["Finance"])
        memory = dict(up(now_finance, job(2)), removed={k: "2026-12-30" for k in alerts.marks(now_finance)})
        self.assertEqual(look([now_finance, job(2)], memory, "field=Tax")[0], [])

    def test_firms_and_months_go_when_their_time_has_passed(self):
        firms = {name: {"about": "Accounting firm", "site": "https://firm.example.com/", "offices": ["Boston, MA"], "opens": opens} for name, opens in
                 (("Exact", {"usual": "January", "months": [1, 1], "next": "2027-01-05"}), ("Usual", {"usual": "January", "months": [1, 1]}))}
        letters, over, memory = alerts.prepare([job(2)], firms, {}, "sort=new", up(job(2)), 17, datetime(2027, 1, 4, 17, 5, tzinfo=alerts.NEW_YORK))
        self.assertEqual([x["about"] for x in letters], [{"until": "2027-01-12"}, {"until": "2027-01-31"}])
        memory["sent"] = [dict(x["about"], id=str(n)) for n, x in enumerate(letters)]
        for day, gone in ((12, []), (13, ["0"]), (31, ["0"])):
            self.assertEqual([m["id"] for m in look([job(2)], memory, now=datetime(2027, 1, day, 12, 0, tzinfo=alerts.NEW_YORK))[2]], gone)
        self.assertEqual(len(look([job(2)], memory, now=datetime(2027, 2, 1, 12, 0, tzinfo=alerts.NEW_YORK))[2]), 2)

    def test_many_at_once_take_turns(self):
        rows = [job(n) for n in range(1, 40)]
        memory = self.after(0, [job(99)], up(*rows))[1]
        self.assertEqual(len(self.after(3, [job(99)], memory)[2]), 25)


class Memory(unittest.TestCase):
    HOOK = "https://discord.com/api/webhooks/1/secret-word"

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        thing = mock.patch.object(alerts, "MEMORY", os.path.join(folder.name, "alerts.json"))
        thing.start()
        self.addCleanup(thing.stop)

    def test_gives_nobodys_filter_away(self):
        rows = [job(1), job(2, fields=["Audit"]), job(3, deadline="2026-12-31")]
        old = look([job(99)])[1]
        one, other = (look(rows, old, text)[1] for text in ("field=Tax", "field=Audit"))
        self.assertEqual(one["seen"], other["seen"])
        alerts.remember(dict(one, sent=[{"id": "1234567890", "job": "abc"}], removed={"xyz": "2026-12-30"}), self.HOOK)
        with open(alerts.MEMORY, encoding="utf-8") as f:
            kept = json.load(f)
        self.assertEqual(sorted(kept), ["own", "seen"])
        for word in (b"1234567890", b"abc", b"xyz", b"sent"):
            self.assertNotIn(word, alerts.base64.b64decode(kept["own"]))
        first = kept["own"]
        alerts.remember(alerts.recall(self.HOOK), self.HOOK)
        with open(alerts.MEMORY, encoding="utf-8") as f:
            self.assertNotEqual(json.load(f)["own"], first)                      # so nobody can tell whether anything changed

    def test_comes_back_whole_and_only_with_the_same_webhook(self):
        memory = {"seen": {"a": "2026-12-30"}, "sent": [{"id": "1", "job": "é"} for _ in range(60)], "removed": {"b": "2026-12-30"}, "unknown": "2026-12-30T10:00:00+00:00"}
        alerts.remember(memory, self.HOOK)
        self.assertEqual(alerts.recall(self.HOOK), memory)
        self.assertEqual(alerts.recall(self.HOOK + "x"), dict(memory, sent=[], removed={}))

    def test_older_and_broken_ones(self):
        self.assertEqual(alerts.recall(self.HOOK), {"seen": {}, "sent": [], "removed": {}})
        for text, seen in (('{"seen": {"a": "2026-12-30"}}', {"a": "2026-12-30"}), ('{"seen": {}, "own": "%%%"}', {}), ('{"seen": {}, "own": 5}', {}), ("[]", {}), ("nonsense", {}), ('{"told": 1}', {})):
            with open(alerts.MEMORY, "w", encoding="utf-8") as f:
                f.write(text)
            self.assertEqual(alerts.recall(self.HOOK), {"seen": seen, "sent": [], "removed": {}}, text)


class Message(unittest.TestCase):
    def card(self, text="", logos=None, **more):
        return alerts.card(job(1, **more), alerts.chosen(text), logos or {}, TODAY)

    def test_what_it_says(self):
        message = self.card(company="Withum", title="Audit [Winter] Intern_2028", places=["Braintree, MA", "Boston, MA"], spots={"boston": ["Braintree, MA", "Boston, MA"]}, fields=["Tax", "Audit"], pay="$30/hr", seasons=["Winter 2028"],
                            deadline="2027-01-15", url="https://a.example.com/x (1)", standing="Junior or senior", gpa="3.0 or higher", dates="January – March", hours="40 hours a week", setting="Hybrid", logos={"Withum": {"file": "withum.png"}})
        self.assertEqual(message["content"], "New at Withum (Boston and Braintree): tax and audit, Winter 2028, $30/hr")
        self.assertEqual(message["embeds"], [{"title": "Audit [Winter] Intern\\_2028", "url": "https://a.example.com/x%20%281%29", "color": 0xCF202E, "thumbnail": {"url": alerts.feeds.home() + "logos/withum.png"},
                                              "description": "**Closes January 15**\nJunior or senior · GPA 3.0 or higher\nJanuary – March · 40 hours a week · Hybrid", "footer": {"text": "Posted today"}}])
        self.assertEqual([(b["label"], b["url"]) for b in message["components"][0]["components"]], [("Open the posting", "https://a.example.com/x%20%281%29"), ("Details", alerts.feeds.home() + "#job=" + alerts.feeds.short_id("x:1"))])
        self.assertEqual(message["allowed_mentions"], {"parse": []})
        self.assertNotIn("flags", message)

    def test_from_which_day(self):
        def said(*starts, seasons=("Summer 2027",)):
            return self.card(seasons=list(seasons), starts=list(starts))["content"].split(": ", 1)[1]
        self.assertEqual(said("2027-06-07"), "tax, Summer 2027 from June 7")
        self.assertEqual(said("2027-06-07", "2027-06-21"), "tax, Summer 2027 from June 7 or 21")
        self.assertEqual(said("2027-05-24", "2027-06-14"), "tax, Summer 2027 from May 24 or June 14")
        self.assertEqual(said("2027-06-01/2027-06-09"), "tax, Summer 2027 from early June")
        self.assertEqual(said("2027-05-21/2027-05-31", "2027-06-01/2027-06-30"), "tax, Summer 2027 from late May or June")
        self.assertEqual(said("2027-05-01/2027-07-31"), "tax, Summer 2027")
        self.assertEqual(said("2028-01-03", "2028-06-05", seasons=("Winter 2028", "Summer 2028")), "tax, Winter 2028 or Summer 2028")

    def test_a_posting_that_says_little(self):
        self.assertNotIn("description", self.card()["embeds"][0])
        does = ["Prepare tax returns", "Research questions", "Help the team"]
        self.assertEqual(self.card(gpa="3.0 or higher", does=does)["embeds"][0]["description"], "GPA 3.0 or higher\n• Prepare tax returns\n• Research questions")
        self.assertEqual(self.card(gpa="3.0 or higher", hours="Full-time", does=does)["embeds"][0]["description"], "GPA 3.0 or higher\nFull-time")

    def test_where_it_is(self):
        def where(text="", **more):
            return alerts.where(job(1, **more), alerts.chosen(text))
        many = {"spots": {"boston": ["Woburn, MA", "Braintree, MA", "Boston, MA"], "nyc": ["New York City, NY"]}}
        self.assertEqual(where(**many), "Boston, Woburn and 2 more")
        self.assertEqual(where("stop=Braintree, MA", **many), "Braintree, Boston and Woburn")
        self.assertEqual(where("area=nyc", **many), "New York City")
        self.assertEqual(where(setting="Remote"), "remote")
        self.assertEqual(where(noOffice=True), "office not named")
        self.assertIn("Boston, Woburn, Braintree, New York City", text_of(self.card(**many)))
        self.assertIn("Department of Finance (Queens)", self.card(company="City of New York, Department of Finance", spots={"nyc": ["Queens, NY"]}, logos={"City of New York": {"file": "nyc.png"}})["content"])

    def test_nobody_is_pinged_and_nothing_is_formatted_by_a_title(self):
        message = self.card(title="@everyone <@1> **Intern** `x` ||y|| # z", company="A*B")
        self.assertIn("@everyone \\<@1\\> \\*\\*Intern\\*\\* \\`x\\` \\|\\|y\\|\\| \\# z", text_of(message))
        self.assertIn("A\\*B", message["content"])

    def test_nothing_is_too_long_for_discord(self):
        message = self.card(title="Accounting internship " * 30, note="word " * 200, url="https://jobs.example.com/" + "long/" * 200, company="A firm with a long name " * 40, only="Only " + "x" * 400)
        box, = message["embeds"]
        self.assertLessEqual(len(box["title"]), 256)
        self.assertLessEqual(len(box["description"]), 1000)
        self.assertLessEqual(len(message["content"]), 500)
        self.assertEqual([b["label"] for b in message["components"][0]["components"]], ["Details"])          # the other link is too long for a button, and the title has it
        self.assertEqual(alerts.cut("Tax Intern, Boston", 13), "Tax Intern…")
        self.assertEqual(alerts.cut("x" * 20, 10), "x" * 9 + "…")


class Discord(BaseHTTPRequestHandler):
    """Stands in for Discord: gives the answers it was told to, in turn. A message that it takes gets a number: 1, 2, 3."""
    answers, got, down, number = [], [], [], 0

    def answer(self, said):
        status, headers = self.answers.pop(0)
        self.send_response(status)
        for k, v in headers.items():
            self.send_header(k, v)
        self.end_headers()
        if status == 200:
            Discord.number += 1
            self.wfile.write(b'{"id": "%d"}' % Discord.number)
        elif status != 204:
            self.wfile.write(said)

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.got.append((self.path, self.headers["User-Agent"], json.loads(body)))
        self.answer(b'{"message": "no"}')

    def do_DELETE(self):
        self.down.append(self.path)
        code = 10015 if self.answers[0][1].pop("webhook", None) else 10008
        self.answer(b'{"message": "Unknown", "code": %d}' % code)

    def log_message(self, *args):
        pass


class Sending(unittest.TestCase):
    def setUp(self):
        self.server = HTTPServer(("127.0.0.1", 0), Discord)
        threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True).start()
        self.url = "http://127.0.0.1:%d/api/webhooks/123/secret-word" % self.server.server_port
        Discord.answers, Discord.got, Discord.down, Discord.number = [], [], [], 0
        folder = tempfile.TemporaryDirectory()
        for thing in (mock.patch.object(alerts, "WEBHOOK", alerts.re.compile("http://127.*")), mock.patch.object(alerts, "MEMORY", os.path.join(folder.name, "alerts.json")), mock.patch.object(alerts, "MESSAGES", os.path.join(folder.name, "messages.json"))):
            thing.start()
            self.addCleanup(thing.stop)
        self.addCleanup(folder.cleanup)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def answers(self, *answers):
        Discord.answers[:] = answers
        waits = []
        return alerts.post(self.url, {"content": "é"}, waits.append), waits

    def test_sends(self):
        self.assertEqual(self.answers((200, {})), (("1", ""), []))
        path, agent, message = Discord.got[0]
        self.assertEqual((path, message), ("/api/webhooks/123/secret-word?wait=true&with_components=true", {"content": "é"}))
        self.assertIn("internship-list", agent)

    def test_waits_when_asked(self):
        self.assertEqual(self.answers((429, {"Retry-After": "2"}), (200, {})), (("1", ""), [2.0]))
        self.assertEqual(self.answers((429, {"Retry-After": "900"}))[0], ("", "Discord is busy (429)"))
        self.assertEqual(self.answers((500, {}), (502, {}), (503, {}))[0], ("", "Discord is busy (503)"))
        self.assertEqual(self.answers((200, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset-After": "1.5"})), (("2", ""), [1.5]))        # before it has to be told

    def test_takes_down(self):
        def down(*answers):
            Discord.answers[:] = answers
            return alerts.take_down(self.url, ["11", "12", "13"], lambda s: None)
        self.assertEqual(down((204, {}), (404, {}), (204, {})), (["11", "12", "13"], ""))                              # someone was faster with the second one
        self.assertEqual(Discord.down, ["/api/webhooks/123/secret-word/messages/%d" % n for n in (11, 12, 13)])
        self.assertEqual(down((204, {}), (404, {"webhook": "gone"})), (["11"], "Discord doesn't know this webhook any more (404)"))
        self.assertEqual(down((429, {"Retry-After": "900"})), ([], "Discord is busy (429)"))
        with mock.patch("builtins.print"):
            self.assertEqual(down((204, {}), (400, {}), (204, {})), (["11", "12", "13"], ""))                          # one odd message doesn't hold up the others

    def test_never_repeats_the_address(self):
        for code in (400, 401, 404):
            problem = self.answers((code, {}))[0][1]
            self.assertTrue(problem)
            self.assertNotIn("secret", problem)
        self.server.shutdown()
        self.server.server_close()
        self.assertEqual(alerts.post(self.url, {"content": "é"}), ("", "Discord couldn't be reached (ConnectionRefusedError)"))

    def test_only_discord(self):
        with mock.patch.object(alerts, "WEBHOOK", parse.re.compile(r"https://discord\.com/.+")):
            self.assertEqual(alerts.post("https://example.com/secret", {}), ("", "The webhook doesn't look like one from Discord"))

    def run_main(self, *words, **settings):
        output = os.path.join(os.path.dirname(alerts.MEMORY), "output")
        settings = dict({"DISCORD_WEBHOOK": self.url, "GITHUB_OUTPUT": output}, **settings)
        with mock.patch.object(alerts.sys, "argv", ["alerts.py", *words]), mock.patch.dict(os.environ, settings), mock.patch("builtins.print") as said:
            code = alerts.main()
        with open(output, "a+", encoding="utf-8") as f:
            f.seek(0)
            told = f.read()
        self.said = " ".join(str(c[1][0]) for c in said.mock_calls)
        self.assertNotIn("secret", self.said)
        self.assertNotRegex(self.said, r"\bFirm|\d+ (new|sent|of)\b")              # anyone can read it
        return code, told

    def test_one_odd_posting_doesnt_hold_up_the_others(self):
        letters = [{"keys": [], "message": alerts.card(job(n), EVERY, {}, TODAY)} for n in (1, 2, 3)]
        Discord.answers[:] = [(400, {}), (200, {}), (400, {}), (400, {}), (200, {})]
        with mock.patch("builtins.print"):
            self.assertEqual(alerts.send(self.url, letters, lambda s: None), (["1", "", "2"], ""))
        plain = Discord.got[1][2]
        self.assertEqual(plain["content"], "New at Firm 1 (Boston): tax\nhttps://jobs.example.com/1")
        self.assertNotIn("embeds", plain)

    def test_the_whole_way(self):
        def now(n):
            return job(n, firstSeen=datetime.now(timezone.utc).isoformat(), posted="")
        jobs, real, files = {"jobs": [now(1), now(2), now(3)]}, alerts.load, (alerts.EMPLOYERS, alerts.LOGOS)
        with mock.patch.object(alerts, "load", lambda path, default: jobs if path == alerts.JOBS else {} if path in files else real(path, default)), mock.patch.object(alerts, "PAUSE", 0), mock.patch.object(alerts, "USUAL_HOUR", 24):
            self.assertEqual(self.run_main(DISCORD_WEBHOOK=""), (0, ""))
            self.assertEqual(self.run_main(), (0, "note=true\n"))
            # Discord goes away after the first message: nothing is lost or told twice, and the next update tries again.
            Discord.answers[:] = [(200, {}), (404, {})]
            self.assertEqual(self.run_main("--send")[0], 1)
            self.assertEqual(self.run_main()[1].count("note=true"), 1)           # but not at once, when there is no such webhook
            with mock.patch.object(alerts, "REST", timedelta(0)):
                self.assertEqual(self.run_main()[1].count("note=true"), 2)
            Discord.answers[:] = [(200, {}), (200, {})]
            self.assertEqual(self.run_main("--send")[0], 0)
            self.assertEqual(sorted(m["content"] for _, _, m in Discord.got[:1] + Discord.got[2:]), ["New at Firm %d (Boston): tax" % n for n in (1, 2, 3)])
            self.assertEqual(self.run_main()[1].count("note=true"), 2)           # nothing new, so nothing to send or to note
            self.assertEqual(self.run_main("--again")[1].count("note=true"), 3)
            # Now two of them close, and their messages go. One is back a day later.
            sent = alerts.recall(self.url)["sent"]
            self.assertEqual(sorted(m["id"] for m in sent), ["1", "2", "3"])
            numbers = {m["job"]: m["id"] for m in sent}
            everything, jobs["jobs"] = jobs["jobs"], jobs["jobs"][:1]
            self.run_main()
            self.assertEqual(self.run_main("--send"), (0, "note=true\n" * 4))
            self.assertEqual(Discord.down, [])
            with mock.patch.object(alerts, "GONE", timedelta(0)):
                self.run_main()
                Discord.answers[:] = [(204, {}), (429, {"Retry-After": "900"})]
                self.assertEqual(self.run_main("--send")[0], 1)                  # the second one has to wait
                self.run_main()
                Discord.answers[:] = [(204, {})]
                self.assertEqual(self.run_main("--send")[0], 0)
            closed = [numbers[alerts.marks(j)[0]] for j in everything[1:]]
            self.assertEqual([p.rsplit("/", 1)[1] for p in Discord.down], [closed[0], closed[1], closed[1]])
            self.assertEqual([m["id"] for m in alerts.recall(self.url)["sent"]], [numbers[alerts.marks(everything[0])[0]]])
            jobs["jobs"] = everything[:2]
            self.run_main()
            Discord.answers[:] = [(200, {})]
            self.assertEqual(self.run_main("--send")[0], 0)
            self.assertEqual(Discord.got[-1][2]["content"], "Open again at Firm 2 (Boston): tax")

    def test_a_message_only_to_check(self):
        Discord.answers[:] = [(200, {}), (204, {})]
        with mock.patch.object(alerts, "PAUSE", 0):
            self.assertEqual(self.run_main("--check"), (0, ""))
            self.assertEqual(Discord.down, ["/api/webhooks/123/secret-word/messages/1"])
            self.assertEqual(self.said, "Posted a message and took it down again.")
            self.assertEqual(Discord.got[0][2]["flags"], alerts.SILENT)
            Discord.answers[:] = [(200, {}), (404, {"webhook": "gone"})]
            self.assertEqual(self.run_main("--check")[0], 1)


class Stale(unittest.TestCase):
    def test_up_for_half_a_year_with_nothing_ahead(self):
        def stale(**more):
            return parse.stale(job(**more), TODAY)
        self.assertTrue(stale(posted="2023-03-09"))
        self.assertTrue(stale(posted="2026-06-01", seasons=["Summer 2026"]))
        self.assertFalse(stale(posted="2026-06-01", seasons=["Winter 2028"]))
        self.assertFalse(stale(posted="2026-06-01", deadline="2027-01-31"))
        self.assertFalse(stale(posted="2026-07-15"))
        self.assertFalse(stale(posted=""))


if __name__ == "__main__":
    unittest.main()
