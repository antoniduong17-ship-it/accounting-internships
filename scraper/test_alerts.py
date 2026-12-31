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
    return "\n".join([message["content"]] + [x for e in message["embeds"] for x in (e["title"], e["description"], e.get("footer", {}).get("text", ""))])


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

    def test_leads_back_to_the_page(self):
        pick = alerts.chosen("stop=Braintree, MA&field=Tax~Audit&q=excel")
        self.assertEqual(alerts.chosen(alerts.address(pick)), pick)
        self.assertEqual(alerts.address(EVERY), alerts.feeds.home())


class Timing(unittest.TestCase):
    def test_once_a_day_from_the_hour_on(self):
        yesterday = {"sent": "2026-12-29"}
        self.assertTrue(alerts.due(yesterday, 17, NOW))
        self.assertFalse(alerts.due({"sent": "2026-12-30"}, 17, NOW))
        self.assertFalse(alerts.due(yesterday, 18, NOW))
        self.assertTrue(alerts.due(yesterday, 17, NOW + timedelta(hours=5)))        # 10 at night
        self.assertFalse(alerts.due(yesterday, 17, NOW + timedelta(hours=6)))       # 11
        self.assertTrue(alerts.due({"sent": "2026-12-30"}, 17, NOW, asked=True))

    def test_without_a_memory_it_has_one_chance(self):
        self.assertTrue(alerts.due({}, 17, NOW))
        self.assertFalse(alerts.due({}, 17, NOW + timedelta(minutes=10)))

    def test_summer_time(self):
        self.assertFalse(alerts.due({"sent": "x"}, 17, datetime(2027, 7, 1, 20, 59, tzinfo=timezone.utc)))
        self.assertTrue(alerts.due({"sent": "x"}, 17, datetime(2027, 7, 1, 21, 0, tzinfo=timezone.utc)))


class Told(unittest.TestCase):
    def go(self, jobs, state=None, text="sort=new", employers=None, now=NOW):
        return alerts.prepare(jobs, employers or {}, text, state or {}, now)

    def test_each_posting_once(self):
        message, state, found = self.go([job(1), job(2)])
        self.assertEqual(found, (2, 0, 0))
        self.assertEqual((state["sent"], state["seen"]), ("2026-12-30", ["x:1", "x:2"]))
        self.assertEqual(self.go([job(1), job(2)], state)[0], None)
        # One that came in between the last look and the last message still counts, an old one that only now fits doesn't.
        later = NOW + timedelta(days=1)
        self.assertEqual(self.go([job(1), job(3), job(4, firstSeen="2026-12-20T10:00:00Z")], state, now=later)[2], (1, 0, 0))
        # The memory is about the whole list, so that it gives nobody's filter away.
        one, other = (self.go([job(1), job(2, fields=["Audit"])], text=text)[1] for text in ("field=Tax", "field=Audit"))
        self.assertEqual(one, other)

    def test_nothing_to_tell(self):
        self.assertEqual(self.go([job(1, unsure=True), job(2, deadline="2026-12-29"), job(3, posted="2023-03-09"), job(4, firstSeen="2026-12-01T10:00:00Z")])[0], None)

    def test_the_day_is_new_yorks(self):
        self.assertEqual(self.go([job(1)], now=datetime(2026, 12, 31, 3, 0, tzinfo=timezone.utc))[1]["sent"], "2026-12-30")

    def test_closing_dates_get_one_word(self):
        rows = [job(1, deadline="2027-01-02", firstSeen="2026-12-01T10:00:00Z"), job(2, deadline="2027-01-03", firstSeen="2026-12-01T10:00:00Z")]
        message, state, found = self.go(rows)
        self.assertEqual(found, (0, 1, 0))
        self.assertIn("**closes Saturday, January 2**", text_of(message))
        self.assertTrue(message["content"].startswith("Closing soon: Firm 1 (Boston)"))
        self.assertEqual(self.go(rows, state)[0], None)
        self.assertEqual(self.go([job(1, deadline="2026-12-31")])[2], (1, 0, 0))              # new and closing: once is enough

    def test_firms_that_open(self):
        def firm(**opens):
            return {"about": "", "site": "https://firm.example.com/", "offices": ["Boston, MA"], "opens": opens}
        firms = {"January": firm(usual="January to March", months=[1, 3]), "August": firm(usual="August", months=[8, 8]), "Always": firm(usual="All year", months=[1, 12]),
                 "Exact": firm(usual="January", months=[1, 1], next="2027-01-11"), "Twice": firm(usual="September and January", months=[9, 1]), "Long": firm(usual="September to January", months=[9, 1]), "Seen once": firm(usual="January", months=[1, 1], once=True), "Firm 1": firm(usual="January", months=[1, 1])}
        new_year, state = datetime(2027, 1, 4, 22, 5, tzinfo=timezone.utc), {"sent": "2026-12-30", "at": NOW.isoformat(), "seen": ["x:1"]}
        message, after, found = self.go([job(1)], state, employers=firms, now=new_year)
        self.assertEqual(found, (0, 0, 3))
        self.assertIn("**[Seen once](https://firm.example.com/)** may start taking applications this month, as it did last time", text_of(message))
        self.assertIn("**[Twice](https://firm.example.com/)** usually starts taking applications this month", text_of(message))
        self.assertIn("**[January](https://firm.example.com/)** usually starts taking applications this month", text_of(message))
        self.assertEqual(self.go([job(1)], after, employers=firms, now=new_year + timedelta(days=1))[0], None)
        message, after, found = self.go([job(1)], after, employers=firms, now=datetime(2027, 1, 10, 22, 5, tzinfo=timezone.utc))
        self.assertIn("**[Exact](https://firm.example.com/)** opens tomorrow", text_of(message))
        self.assertIn("**[Exact](https://firm.example.com/)** opens tomorrow", text_of(self.go([job(1, company="Exact")], state, employers=firms, now=datetime(2027, 1, 10, 22, 5, tzinfo=timezone.utc))[0]))      # also when it has something on the list
        for day in (11, 12, 25):                              # and nothing vaguer afterwards
            self.assertEqual(self.go([job(1)], after, employers=firms, now=datetime(2027, 1, day, 22, 5, tzinfo=timezone.utc))[0], None)
        self.assertEqual(self.go([], state, "area=chicago", firms, new_year)[0], None)
        self.assertEqual(self.go([], state, "kind=company", firms, new_year)[0], None)

    def test_a_posting_with_a_first_day(self):
        row = job(1, firstSeen="2026-12-01T10:00:00Z", opens="2027-01-04")
        self.assertEqual(self.go([row])[0], None)
        message, after, found = self.go([row], now=datetime(2027, 1, 4, 22, 5, tzinfo=timezone.utc))
        self.assertIn("**[Firm 1: Tax Intern](https://jobs.example.com/1)** opened today", text_of(message))
        self.assertEqual(self.go([row], after, now=datetime(2027, 1, 5, 22, 5, tzinfo=timezone.utc))[0], None)


class Message(unittest.TestCase):
    def test_what_it_says(self):
        rows = [job(1, company="Withum", title="Audit [Winter] Intern_2028", places=["Braintree, MA", "Boston, MA"], spots={"boston": ["Braintree, MA", "Boston, MA"]}, pay="$30/hr", seasons=["Winter 2028"], deadline="2027-01-15", url="https://a.example.com/x (1)"),
                job(2, company="City of New York, Department of Finance", kind="company", places=["Queens, NY"], spots={"nyc": ["Queens, NY"]}), job(3, company="Far LLP", setting="Remote", spots={"nyc": ["New York City, NY"]})]
        message = alerts.prepare(rows, {}, "", {}, NOW)[0]
        self.assertEqual(message["content"], "3 new accounting internships: Withum (Boston), City of New York (Queens), Far LLP (Remote)")
        self.assertEqual([e["title"] for e in message["embeds"]], ["Massachusetts, 1 new", "New York City, 1 new", "Remote, 1 new"])
        self.assertEqual(message["embeds"][0]["description"], "**[Audit (Winter) Intern\\_2028](https://a.example.com/x%%20%%281%%29)**\nWithum · Boston and 1 more · $30/hr · Winter 2028 · **closes January 15** · [details](%s#job=%s)" % (alerts.feeds.home(), alerts.feeds.short_id("x:1")))
        self.assertEqual(message["embeds"][-1]["footer"]["text"], "Your filter: tax, audit, accounting in all three places. At most one message a day.")
        self.assertEqual(message["allowed_mentions"], {"parse": []})

    def test_what_closes_soon_comes_first(self):
        rows = [job(1, title="Audit Intern", company="A LLP"), job(2, title="Tax Intern", company="A LLP"), job(3, company="B LLP", posted="2026-12-01"), job(4, company="C LLP", deadline="2026-12-31", firstSeen="2026-12-01T10:00:00Z")]
        message = alerts.prepare(rows, {}, "", {}, NOW)[0]
        self.assertEqual([e["title"] for e in message["embeds"]], ["Closing soon", "Massachusetts, 3 new"])
        self.assertEqual(message["content"], "3 new accounting internships: A LLP (Boston), B LLP (Boston). 1 closes soon")
        # Every employer once before anyone twice.
        self.assertEqual([x for x in message["embeds"][1]["description"].split("\n") if "LLP" in x][1][:5], "B LLP")

    def test_nobody_is_pinged_and_nothing_is_formatted_by_a_title(self):
        message = alerts.prepare([job(1, title="@everyone <@1> **Intern** `x` ||y|| # z", company="A*B")], {}, "", {}, NOW)[0]
        self.assertIn("@everyone \\<@1\\> \\*\\*Intern\\*\\* \\`x\\` \\|\\|y\\|\\| \\# z", text_of(message))
        self.assertIn("A\\*B", message["content"])

    def test_a_long_day_still_fits(self):
        def many(n, **more):
            return [job(100 * n + i, url="https://jobs.example.com/" + "long/" * 40 + str(i), title="Accounting internship " + "word " * 18, company="A firm with a long name %d%d" % (n, i), **more) for i in range(30)]
        places = [{"spots": {"boston": ["Boston, MA"]}}, {"spots": {"nyc": ["New York City, NY"]}}, {"spots": {"chicago": ["Chicago, IL"]}}, {"setting": "Remote"}]
        everything = [j for n, p in enumerate(places) for j in many(n, **p)]
        ending = many(7, deadline="2026-12-31") and [dict(j, firstSeen="2026-12-01T10:00:00Z") for j in many(7, deadline="2026-12-31")]
        for rows in (everything, many(0), everything + ending, ending):
            message, state, found = alerts.prepare(rows, {}, "", {}, NOW)
            self.assertFalse(alerts.too_long(message["embeds"]))
            self.assertLessEqual(len(message["content"]), 300)
            self.assertLessEqual(len(message["embeds"]), 10)
            self.assertIn("more on the page", text_of(message))
        message = alerts.prepare(everything, {}, "", {}, NOW)[0]
        self.assertEqual([e["title"] for e in message["embeds"]], ["Massachusetts, 30 new", "New York City, 30 new", "Chicago, 30 new", "Remote, 30 new"])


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
        for thing in (mock.patch.object(alerts, "WEBHOOK", alerts.re.compile("http://127.*")), mock.patch.object(alerts, "MEMORY", os.path.join(folder.name, "alerts.json")), mock.patch.object(alerts, "MESSAGE", os.path.join(folder.name, "message.json"))):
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
        self.assertEqual((path, message), ("/api/webhooks/123/secret-word?wait=true", {"content": "é"}))
        self.assertIn("internship-list", agent)

    def test_waits_when_asked(self):
        self.assertEqual(self.answers((429, {"Retry-After": "2"}), (200, {})), ("", [2.0]))
        self.assertEqual(self.answers((429, {"Retry-After": "900"}))[0], "Discord is busy (429)")
        self.assertEqual(self.answers((500, {}), (502, {}), (503, {}))[0], "Discord is busy (503)")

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

    def test_the_whole_way(self):
        jobs = {"jobs": [job(1, firstSeen=datetime.now(timezone.utc).isoformat(), posted="")]}
        real = alerts.load
        with mock.patch.object(alerts, "load", lambda path, default: jobs if path == alerts.JOBS else {} if path == alerts.EMPLOYERS else real(path, default)):
            self.assertEqual(self.run_main("--now", DISCORD_WEBHOOK=""), (0, ""))
            self.assertEqual(self.run_main("--now"), (0, "send=true\n"))
            # Discord is away: nothing is lost, and the next update tries again.
            Discord.answers[:] = [(404, {})]
            self.assertEqual(self.run_main("--send")[0], 1)
            self.assertEqual(alerts.load(alerts.MEMORY, None), {})
            self.run_main("--now")
            Discord.answers[:] = [(200, {})]
            self.assertEqual(self.run_main("--send")[0], 0)
            self.assertEqual(Discord.got[-1][2]["content"], "A new accounting internship: Firm 1 (Boston)")
            before = len(Discord.got)
            self.assertEqual(self.run_main("--now")[1].count("send=true"), 2)             # nothing new: no third message
            self.assertEqual(len(Discord.got), before)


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
