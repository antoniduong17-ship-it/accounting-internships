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


def look(jobs, seen=None, text="sort=new", employers=None, now=NOW, hour=17, **more):
    """What comes of one look at the list: (messages, memory, new ones, waiting ones)."""
    letters, known, new, left = alerts.prepare(jobs, employers or {}, {}, text, seen or {}, hour, now, **more)
    return [x["message"] for x in letters], known, new, left


class Filter(unittest.TestCase):
    def test_reads_a_link_to_the_page(self):
        pick = alerts.chosen("https://someone.github.io/accounting-internships/#stop=Braintree%2C+MA~Quincy%2C+MA&area=nyc&field=Tax%7EAudit&season=none&kind=firm&q=excel&sort=pay&job=abc")
        self.assertEqual(pick, {"area": ["nyc"], "stop": ["Braintree, MA", "Quincy, MA"], "field": ["Tax", "Audit"], "season": ["none"], "kind": ["firm"], "q": "excel"})
        self.assertEqual(alerts.chosen("area=boston~mass")["area"], ["ma"])                                # as older links have it
        self.assertEqual(alerts.chosen(" ")["field"], ["Tax", "Audit", "Accounting"])                    # nothing saved
        self.assertFalse(any(alerts.chosen("https://someone.github.io/accounting-internships/").values()))  # everything, as asked

    def test_leaves_what_the_page_would_leave(self):
        def left(text, **more):
            return alerts.fits(job(**more), alerts.chosen(text), {"Firm 1": {"also": ["Old Name"]}})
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


class Told(unittest.TestCase):
    """What is told, when, and that it is told once."""
    def setUp(self):
        self.old = job(99, firstSeen="2026-12-01T10:00:00Z", posted="2026-12-01")
        self.seen = look([self.old])[1]                                     # what is known after a first look

    def test_each_posting_has_its_own_message(self):
        messages, seen, new, left = look([self.old, job(1), job(2, firstSeen="2026-12-30T11:00:00Z")], self.seen)
        self.assertEqual((new, left), (2, 0))
        self.assertEqual([m["content"] for m in messages], ["New at Firm 1 (Boston): tax", "New at Firm 2 (Boston): tax"])     # the newest is the last
        self.assertEqual(look([self.old, job(1), job(2)], seen)[0], [])
        self.assertEqual(look([job(3)], seen)[2], 1)

    def test_at_any_hour_but_silently_at_night(self):
        for hour, silent in ((3, True), (6, True), (7, False), (12, False), (22, False), (23, True)):
            message, = look([job(1)], self.seen, now=datetime(2026, 12, 30, hour, 30, tzinfo=alerts.NEW_YORK))[0]
            self.assertEqual(message.get("flags"), 4096 if silent else None, hour)

    def test_what_isnt_new(self):
        seen = look([job(1)], self.seen)[1]
        week, month = NOW + timedelta(days=7), NOW + timedelta(days=30)
        self.assertEqual(look([job(5, company="Firm 1", url="https://jobs.example.com/again")], seen, now=week)[2], 0)        # the same one again, under another id
        self.assertEqual(look([job(5, company="Firm 1", seasons=["Summer 2028"])], seen, now=week)[2], 1)                     # for another season
        self.assertEqual(look([job(5, company="Firm 1")], seen, now=month)[2], 1)                                             # put up again a month later
        self.assertEqual(look([job(1)], look([], seen, now=month)[1], now=month)[2], 0)                                      # it was away and is back
        self.assertEqual(look([job(1, unsure=True), job(2, deadline="2026-12-29"), job(3, posted="2023-03-09")], self.seen)[0], [])
        self.assertEqual(look([job(1)], look([job(1, unsure=True)], self.seen)[1])[2], 1)                                     # now someone has seen it on the employer's own page

    def test_an_old_posting_is_found_rather_than_new(self):
        message, = look([job(1, posted="2026-10-08")], self.seen)[0]
        self.assertTrue(message["content"].startswith("Found at Firm 1"))
        self.assertIn("Posted October 8", text_of(message))
        self.assertIn("Posted November 14, 2025", text_of(look([job(1, posted="2025-11-14", seasons=["Summer 2027"])], self.seen)[0][0]))

    def test_without_a_memory(self):
        fresh = (NOW - timedelta(minutes=5)).isoformat()
        messages, seen, new, left = look([job(1), job(2, firstSeen=fresh)])
        self.assertEqual(new, 1)
        self.assertEqual(look([job(1), job(2)], seen)[2], 0)

    def test_the_memory_gives_nobodys_filter_away(self):
        rows = [job(1), job(2, fields=["Audit"]), job(3, deadline="2026-12-31")]
        one, other = (look(rows, self.seen, text)[1] for text in ("field=Tax", "field=Audit"))
        self.assertEqual(one, other)

    def test_many_at_once_take_turns(self):
        rows = [job(n, firstSeen="2026-12-30T10:%02d:00Z" % n, deadline="2027-01-01") for n in range(1, 24)]
        told, seen = [], self.seen
        for new, left in ((10, 13), (10, 3), (3, 0), (0, 0)):
            messages, seen, *counts = look(rows, seen)
            self.assertEqual(counts, [new, left])
            told += [m["content"] for m in messages]
        self.assertEqual(len(told), 23)                                     # each once, and the card is the reminder as well
        self.assertEqual(len(set(told)), 23)
        self.assertTrue(told[9].startswith("New at Firm 23"))                # the newest come first

    def test_closing_dates(self):
        rows = [dict(self.old, deadline="2027-01-02"), job(98, firstSeen="2026-12-01T10:00:00Z", deadline="2027-01-03")]
        seen = look(rows, now=NOW - timedelta(hours=5))[1]                     # before the hour for reminders
        messages, seen, new, left = look(rows, seen)
        self.assertEqual((new, [m["content"] for m in messages]), (0, ["Closes Saturday at Firm 99 (Boston): tax"]))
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
        messages, after, new, left = look(rows, seen, again=True)
        self.assertEqual([m["content"][:14] for m in messages], ["New at Firm 17", "New at Firm 18", "New at Firm 19"])
        self.assertEqual(after, seen)
        self.assertEqual(len(look(rows + [job(1)], seen, again=True)[0]), 1)      # something new will do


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
    """Stands in for Discord: gives the answers it was told to, in turn."""
    answers, got = [], []

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.got.append((self.path, self.headers["User-Agent"], json.loads(body)))
        status, headers = self.answers.pop(0)
        self.send_response(status)
        for k, v in headers.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b'{"message": "no"}')

    def log_message(self, *args):
        pass


class Sending(unittest.TestCase):
    def setUp(self):
        self.server = HTTPServer(("127.0.0.1", 0), Discord)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = "http://127.0.0.1:%d/api/webhooks/123/secret-word" % self.server.server_port
        Discord.answers, Discord.got = [], []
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
        self.assertEqual(self.answers((200, {})), ("", []))
        path, agent, message = Discord.got[0]
        self.assertEqual((path, message), ("/api/webhooks/123/secret-word?wait=true&with_components=true", {"content": "é"}))
        self.assertIn("internship-list", agent)

    def test_waits_when_asked(self):
        self.assertEqual(self.answers((429, {"Retry-After": "2"}), (200, {})), ("", [2.0]))
        self.assertEqual(self.answers((429, {"Retry-After": "900"}))[0], "Discord is busy (429)")
        self.assertEqual(self.answers((500, {}), (502, {}), (503, {}))[0], "Discord is busy (503)")
        self.assertEqual(self.answers((200, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset-After": "1.5"})), ("", [1.5]))        # before it has to be told

    def test_never_repeats_the_address(self):
        for code in (400, 401, 404):
            problem = self.answers((code, {}))[0]
            self.assertTrue(problem)
            self.assertNotIn("secret", problem)
        self.server.shutdown()
        self.server.server_close()
        self.assertEqual(alerts.post(self.url, {}), "Discord couldn't be reached (ConnectionRefusedError)")

    def test_only_discord(self):
        with mock.patch.object(alerts, "WEBHOOK", parse.re.compile(r"https://discord\.com/.+")):
            self.assertEqual(alerts.post("https://example.com/secret", {}), "The webhook doesn't look like one from Discord")

    def run_main(self, *words, **settings):
        output = os.path.join(os.path.dirname(alerts.MEMORY), "output")
        settings = dict({"DISCORD_WEBHOOK": self.url, "GITHUB_OUTPUT": output}, **settings)
        with mock.patch.object(alerts.sys, "argv", ["alerts.py", *words]), mock.patch.dict(os.environ, settings), mock.patch("builtins.print") as said:
            code = alerts.main()
        with open(output, "a+", encoding="utf-8") as f:
            f.seek(0)
            told = f.read()
        self.assertNotIn("secret", str(said.mock_calls))
        return code, told

    def test_one_odd_posting_doesnt_hold_up_the_others(self):
        letters = [{"keys": [], "message": alerts.card(job(n), EVERY, {}, TODAY)} for n in (1, 2, 3)]
        Discord.answers[:] = [(400, {}), (200, {}), (400, {}), (400, {}), (200, {})]
        with mock.patch("builtins.print"):
            self.assertEqual(alerts.send(self.url, letters, lambda s: None), (3, ""))
        plain = Discord.got[1][2]
        self.assertEqual(plain["content"], "New at Firm 1 (Boston): tax\nhttps://jobs.example.com/1")
        self.assertNotIn("embeds", plain)

    def test_the_whole_way(self):
        def now(n):
            return job(n, firstSeen=datetime.now(timezone.utc).isoformat(), posted="")
        jobs, real, files = {"jobs": [now(1), now(2), now(3)]}, alerts.load, (alerts.EMPLOYERS, alerts.LOGOS)
        with mock.patch.object(alerts, "load", lambda path, default: jobs if path == alerts.JOBS else {} if path in files else real(path, default)), mock.patch.object(alerts, "PAUSE", 0):
            self.assertEqual(self.run_main(DISCORD_WEBHOOK=""), (0, ""))
            self.assertEqual(self.run_main(), (0, "note=true\nsend=true\n"))
            # Discord goes away after the first message: nothing is lost or told twice, and the next update tries again.
            Discord.answers[:] = [(200, {}), (404, {})]
            self.assertEqual(self.run_main("--send")[0], 1)
            self.assertEqual(self.run_main()[1].count("send=true"), 1)           # but not at once, when there is no such webhook
            with mock.patch.object(alerts, "REST", timedelta(0)):
                self.run_main()
            Discord.answers[:] = [(200, {}), (200, {})]
            self.assertEqual(self.run_main("--send")[0], 0)
            self.assertEqual(sorted(m["content"] for _, _, m in Discord.got[:1] + Discord.got[2:]), ["New at Firm %d (Boston): tax" % n for n in (1, 2, 3)])
            before = self.run_main()[1]
            self.assertEqual(before.count("send=true"), 2)                      # nothing new, so nothing to send or to note
            self.assertEqual(before.count("note=true"), 2)
            self.assertEqual(self.run_main("--again")[1].count("send=true"), 3)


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
