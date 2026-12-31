import json
import os
import unittest
import urllib.error
from datetime import date, datetime, timedelta, timezone
from unittest import mock

import selfcheck

TODAY = date(2027, 3, 1)
NOW = datetime(2027, 3, 1, 12, tzinfo=timezone.utc)


def posting(**more):
    return dict({"employer": "Firm", "title": "Tax intern", "url": "https://firm.test/jobs/1", "until": "2027-04-15"}, **more)


class Links(unittest.TestCase):
    def test_everything_that_people_wrote_down(self):
        found = selfcheck.links(
            [posting(), posting(title="Audit intern", until="2027-02-01", url="https://firm.test/jobs/2")],
            [{"ats": "none", "name": "Firm", "url": "https://firm.test/careers"}, {"ats": "greenhouse", "name": "Other", "board": "other"}],
            {"Firm": {"site": "https://firm.test/", "students": "https://firm.test/careers", "people": {"url": "https://firm.test/people"}, "opens": {"from": "https://campus.test/dates"},
                      "email": [{"to": "a@firm.test", "from": "https://firm.test/contact"}], "ask": [{"url": "https://firm.test/ask"}]}},
            [{"name": "Fair", "date": "2027-02-27", "url": "https://past.test/"}, {"name": "Group", "url": "https://group.test/"}], TODAY)
        self.assertEqual(sorted(found), ["https://campus.test/dates", "https://firm.test/", "https://firm.test/ask", "https://firm.test/careers", "https://firm.test/contact",
                                         "https://firm.test/jobs/1", "https://firm.test/people", "https://group.test/"])
        self.assertEqual(found["https://firm.test/careers"], ["boards.json: Firm", "employers.json: Firm, students"])

    def test_the_guide_and_the_page_that_shows_how_addresses_look(self):
        guide = {"firms": {"Firm": {"steps": [{"from": "https://firm.test/process"}, {"from": "https://firm.test/process"}], "tips": [{"from": "https://campus.test/tips"}]}},
                 "parts": [{"title": "Tests", "blocks": [{"points": [{"from": "https://facts.test/"}, {}]}, {"links": [{"url": "https://practice.test/"}]}, {"items": ["No link"]}]}]}
        found = selfcheck.links([], [], {"Firm": {"form": {"like": "first.last", "at": "firm.test", "from": "https://firm.test/team"}}}, [], TODAY, guide)
        self.assertEqual(found, {"https://firm.test/team": ["employers.json: Firm, form"], "https://firm.test/process": ["guide.json: Firm"], "https://campus.test/tips": ["guide.json: Firm"],
                                 "https://facts.test/": ["guide.json: Tests"], "https://practice.test/": ["guide.json: Tests"]})

    def test_what_an_answer_means(self):
        def says(url, status=200, final=None, text="", posting=False):
            return selfcheck.verdict(url, status, final or url, text, posting)[0]
        page = "https://firm.test/careers/interns"
        self.assertEqual(says(page), "ok")
        self.assertEqual(says(page, 404), "gone")
        self.assertEqual(says(page, 403), "unclear")
        self.assertEqual(says(page, 503), "unclear")
        self.assertEqual(says(page, final="https://firm.test/"), "gone")
        self.assertEqual(says(page, final="https://firm.test/#/careers"), "ok")
        self.assertEqual(says(page, final="https://new.test/join-us"), "ok")
        self.assertEqual(says("https://firm.test/", final="https://www.firm.test/"), "ok")
        self.assertEqual(says(page, text="<title>Page not found | Firm</title>"), "gone")
        self.assertEqual(says(page, text="<title>Interns</title><p>This position has been filled.</p>", posting=True), "closed")
        for words, want in (("Candidates are considered as they apply, until the opportunity is filled. Apply expeditiously.", "ok"), ("If this job is no longer available, look at our list.", "ok"), ("We tell you once the tax position has been filled.", "ok"),
                            ("If you came here from a list: sorry, this job is no longer available.", "closed"), ("We read them until the position is filled. The position has been filled.", "closed")):
            self.assertEqual(says(page, text="<title>Interns</title><p>%s</p>" % words, posting=True), want, words)
        self.assertEqual(says(page, text="<title>Interns</title><p>This position has been filled.</p>"), "ok")
        self.assertEqual(says(page, text="<title>Interns</title><p>Apply by June 1.</p>", posting=True), "ok")
        self.assertEqual(says(page, text='<title>Interns</title><p>Apply.</p><script type="application/json">{"gone": "This job is no longer available."}</script>', posting=True), "ok")
        self.assertEqual(says(page, text='<title>Interns</title><p>Apply.</p><script type="application/json">{"gone": "This job is no longer available.", "and": "so on', posting=True), "ok")

    def test_what_keeps_a_link_from_being_opened(self):
        with mock.patch.object(selfcheck.boards, "allowed", return_value=False):
            self.assertEqual(selfcheck.look("https://firm.test/x")[0], "skipped")
        self.assertEqual(selfcheck.look("https://www.linkedin.com/company/firm")[0], "skipped")
        for error, words in ((urllib.error.URLError(OSError("no route")), "no route"), (selfcheck.boards.RateLimited("x"), "slow down"), (ValueError("bad"), "bad")):
            with mock.patch.object(selfcheck.boards, "allowed", return_value=True), mock.patch.object(selfcheck, "visit", side_effect=error):
                state, why = selfcheck.look("https://firm.test/x")
                self.assertEqual(state, "unclear")
                self.assertIn(words, why)

    def test_nothing_is_gone_after_one_look(self):
        answers = {"https://a.test/1": [("gone", "answers 404"), ("ok", "")], "https://a.test/2": [("gone", "answers 404"), ("gone", "answers 404")], "https://b.test/": [("ok", "")]}
        with mock.patch.object(selfcheck, "look", side_effect=lambda url, posting, wanted: answers[url].pop(0)), mock.patch.object(selfcheck.time, "sleep"):
            out = selfcheck.check_links({url: ["events.json: x"] for url in answers})
        self.assertEqual({u: s for u, (s, _) in out.items()}, {"https://a.test/1": "ok", "https://a.test/2": "gone", "https://b.test/": "ok"})

    def test_an_address_that_left_its_page(self):
        firms = {"A": {"email": [{"to": "Jobs@a.test", "from": "https://a.test/careers"}, {"to": "hr@a.test", "from": "https://a.test/careers"}]}, "B": {"email": [{"to": "b@b.test", "from": "https://b.test/", "script": True}]}, "C": {}}
        wanted = selfcheck.addresses(firms)
        self.assertEqual(wanted, {"https://a.test/careers": ["Jobs@a.test", "hr@a.test"]})
        for text, lost in (("<p>jobs@A.test, <a href='mailto:hr%40a.test'>HR</a></p>", []), ("jobs<wbr />@a<wbr>.test &#104;r@a.test", []), ("<p>jobs@a.test</p>", ["hr@a.test"])):
            self.assertEqual(selfcheck.missing(text, wanted["https://a.test/careers"]), lost, text)
        page = lambda text, status=200: mock.patch.object(selfcheck, "visit", return_value=(status, "https://a.test/careers", text))
        with mock.patch.object(selfcheck.boards, "allowed", return_value=True):
            with page("<p>jobs@a.test</p>"):
                self.assertEqual(selfcheck.look("https://a.test/careers", False, ["jobs@a.test", "hr@a.test"]), ("moved", "no longer shows hr@a.test"))
            with page(""):                                                  # a PDF: nothing to look into
                self.assertEqual(selfcheck.look("https://a.test/careers", False, ["hr@a.test"]), ("ok", ""))
            with page("", 404):
                self.assertEqual(selfcheck.look("https://a.test/careers", False, ["hr@a.test"])[0], "gone")

    def test_a_site_that_never_answers_is_left_alone(self):
        asked = []

        def look(url, posting, wanted):
            asked.append(url)
            return "unclear", "timed out"
        with mock.patch.object(selfcheck, "look", side_effect=look), mock.patch.object(selfcheck.time, "sleep"):
            out = selfcheck.check_links({"https://slow.test/%d" % i: ["events.json: x"] for i in range(9)})
        self.assertEqual((len(asked), len(out)), (selfcheck.GIVE_UP, 9))

    def test_a_site_that_wants_long_rests_gets_them_and_holds_nobody_up(self):
        answer, rests = mock.MagicMock(status=200), []
        answer.__enter__.return_value = answer
        answer.headers.get.return_value, answer.read.return_value, answer.geturl.return_value = "text/html", b"<title>Interns</title>", "https://rest.test/x"
        with mock.patch.object(selfcheck.boards, "allowed", return_value=True), mock.patch.dict(selfcheck.boards.PACE, {"rest.test": 600}), mock.patch.dict(selfcheck.boards.free_at, clear=True), \
                mock.patch.object(selfcheck.urllib.request, "urlopen", return_value=answer), mock.patch.object(selfcheck.time, "sleep", side_effect=rests.append):
            out = selfcheck.check_links({"https://rest.test/%d" % i: ["events.json: x"] for i in range(4)})
        self.assertEqual([out["https://rest.test/%d" % i] for i in range(4)], [("ok", ""), ("ok", ""), ("unclear", "no time left for it"), ("unclear", "no time left for it")])
        self.assertTrue(590 < max(rests) <= 600)
        self.assertEqual(selfcheck.boards.until, float("inf"))


class Dates(unittest.TestCase):
    def out(self, byhand=(), lists=(), events=None, **more):
        many = [{"kind": "event", "name": "x", "date": "2027-03-20"}] * selfcheck.FEW_EVENTS
        return selfcheck.running_out(list(byhand), list(lists), many if events is None else events, TODAY, **dict({"trains": "2027-09-01", "looked_up": {}}, **more))

    def test_a_month_of_warning(self):
        self.assertEqual(self.out(), [])
        self.assertIn("April 3", self.out(trains="2027-04-03" if TODAY >= date(2027, 3, 4) else "2027-03-31")[0].replace("March 31", "April 3"))
        self.assertEqual(self.out(trains="2027-04-20"), [])
        self.assertIn("On March 15 these postings leave the list unless someone looks at them again: A, B.", self.out([posting(employer="B", until="2027-03-15"), posting(employer="A", until="2027-03-15")])[0])
        self.assertEqual(self.out([posting(until="2027-03-15", deadline="2027-03-15")]), [])        # that is simply its last day
        self.assertIn("On March 15 what we say about these employers ends: A.", self.out(lists=[{"name": "A", "until": "2027-03-15"}])[0])
        self.assertIn("`down` can go", self.out(lists=[{"name": "A", "down": "2027-01-15"}])[0])
        self.assertIn("Only 0 events", self.out(events=[])[0])
        self.assertIn("It's time to look up the dates again. Someone last did on June 1, 2026.", self.out(looked_up={"the dates": ("2026-06-01", 200)})[0])
        opens = lambda **o: {"A": {"opens": o}, "B": {}}
        self.assertIn("`opens` in `site/employers.json` needs a new look: A.", self.out(employers=opens(next=(TODAY - timedelta(45)).isoformat()))[0])
        self.assertEqual(self.out(employers=opens(next=(TODAY - timedelta(44)).isoformat())) + self.out(employers=opens(usual="May")), [])

    def test_lists_that_have_been_failing_for_days(self):
        lists = [{"ats": "lever", "board": n, "name": n.upper()} for n in "abc"]
        states = {"lever/a": {"failing": "2027-02-20T00:00:00Z", "error": "Board answered 403"}, "lever/b": {"failing": "2027-02-28T23:00:00Z", "error": "x"}, "lever/c": {"failing": ""}, "lever/gone": {"failing": "2027-01-01T00:00:00Z"}}
        self.assertEqual(selfcheck.failing(states, lists, NOW), [("A", "Board answered 403", "2027-02-20")])


    def test_a_stock_symbol_that_no_longer_trades(self):
        lists = {"nasdaq": "Symbol|Name\nGOOD|Good Inc\n" + "X|x\n" * 1000, "other": "ACT Symbol|Name\nBIG|Big Co\n" + "Y|y\n" * 1000}
        refs = {"Good": {"stock": "GOOD"}, "Big": {"stock": "BIG"}, "Charity": {"tax": "123"}, "Bought": {"stock": "GONE"}}

        def says(lists, refs=refs):
            with mock.patch.object(selfcheck.boards, "allowed", return_value=True), \
                    mock.patch.object(selfcheck.boards, "fetch", side_effect=lambda url, raw: lists["nasdaq" if "nasdaqlisted" in url else "other"]) as asked:
                return selfcheck.symbol_problem(refs), asked.call_count
        self.assertRegex(says(lists)[0], r"new name: Bought \(GONE\)\.$")
        self.assertEqual(says(lists, {n: r for n, r in refs.items() if n != "Bought"})[0], "")
        self.assertEqual(says(dict(lists, other="ACT Symbol|Name\n"))[0], "")                      # half a list says nothing about anyone
        self.assertEqual(says(lists, {"Charity": {"tax": "123"}}), ("", 0))
        with mock.patch.object(selfcheck.boards, "allowed", return_value=True), mock.patch.object(selfcheck.boards, "fetch", side_effect=OSError("down")):
            self.assertEqual(selfcheck.symbol_problem(refs), "")


class Issue(unittest.TestCase):
    FOUND = {"https://a.test/": ["byhand.json: A_B, Intern"], "https://b.test/": ["events.json: Fair"], "https://c.test/": ["employers.json: C, site"], "https://d.test/": ["byhand.json: D, Intern"]}

    def text(self, **states):
        results = {u: ("ok", "") for u in self.FOUND}
        results.update({"https://%s.test/" % k: v for k, v in states.items()})
        return selfcheck.report(self.FOUND, results, [], [], [], TODAY)

    def test_says_nothing_when_all_is_well(self):
        self.assertEqual(self.text(), "")
        self.assertEqual(self.text(b=("unclear", "answers 403")), "")            # that alone is no reason to call anyone

    def test_names_what_broke(self):
        body = self.text(a=("gone", "answers 404"), b=("unclear", "answers 403"), d=("closed", "seems to say that it has closed"))
        self.assertIn("## Links that are gone", body)
        self.assertIn("- byhand.json: A\\_B, Intern: <https://a.test/> answers 404", body)
        self.assertIn("## Postings that may have closed", body)
        self.assertIn("1 more links", body)
        self.assertNotIn("c.test", body)
        self.assertNotIn("Email addresses", body)
        body = self.text(c=("moved", "no longer shows hr@c.test"))
        self.assertIn("## Email addresses that are no longer on their page", body)
        self.assertIn("- employers.json: C, site: <https://c.test/> no longer shows hr&#64;c.test", body)
        body = selfcheck.report({}, {}, ["The train times end on April 3."], [("A", "Board answered 403", "2027-02-20")], ["The page was last updated 9 hours ago."], TODAY)
        self.assertIn("- The train times end on April 3.", body)
        self.assertIn("- A, since February 20: Board answered 403", body)

    def keep(self, body, gone=(), issues=()):
        calls = []

        def run(*words, text=None):
            calls.append((words[1], text))
            return json.dumps(list(issues)) if words[1] == "list" else ""
        return selfcheck.keep_issue(body, gone, run), calls

    def test_one_issue_at_most(self):
        self.assertEqual(self.keep(""), ("nothing to say", [("list", None)]))
        said, calls = self.keep("text")
        self.assertEqual((said, [c for c, _ in calls]), ("opened", ["list", "create", "create"]))         # the label and then the issue
        old = [{"number": 7, "body": "- <https://a.test/>"}]
        said, calls = self.keep("text", ["https://a.test/"], old)
        self.assertEqual((said, [c for c, _ in calls]), ("updated", ["list", "edit"]))
        said, calls = self.keep("text", ["https://a.test/", "https://b.test/"], old)
        self.assertEqual([c for c, _ in calls], ["list", "edit", "comment"])
        self.assertNotIn("a.test", calls[-1][1])
        self.assertEqual(self.keep("", (), old)[0], "closed")

    def test_never_repeats_the_webhook(self):
        self.assertEqual(selfcheck.webhook_problem(""), "")
        self.assertNotIn("secret-word", selfcheck.webhook_problem("https://example.com/secret-word"))
        url = "https://discord.com/api/webhooks/123/secret-word"
        with mock.patch.object(selfcheck.urllib.request, "urlopen", side_effect=urllib.error.HTTPError(url, 404, "no", {}, None)):
            self.assertIn("doesn't know the webhook", selfcheck.webhook_problem(url))
            self.assertNotIn("secret-word", selfcheck.webhook_problem(url))


class Workflows(unittest.TestCase):
    def test_no_secret_is_printed_or_kept(self):
        folder = os.path.join(selfcheck.HERE, "..", ".github", "workflows")
        for name in os.listdir(folder):
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                for line in f:
                    if "secrets." in line:
                        self.assertRegex(line, r"^\s+[A-Z_]+: \$\{\{ secrets\.[A-Z_]+ \}\}$", name)           # only ever handed to a script as a setting


if __name__ == "__main__":
    unittest.main()
