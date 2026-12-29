"""python3 -m unittest discover scraper"""
import os
import sys
import unittest
from datetime import date
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boards
import parse
import scrape


def refuse(_=None):
    raise boards.RateLimited("no")


class Matching(unittest.TestCase):
    def test_keeps_accounting_internships(self):
        for title in ("Tax Intern Winter 2028", "Winter 2027 Audit Internship - New England", "Internal Audit & Assurance Intern",
                      "Finance/Accounting Intern - Summer 2027", "Los Angeles - Audit - Intern - Winter 2028",
                      "2028 Staff Accountant Intern", "Accounts Payable Intern", "Internal Audit Intern (Summer 2027)",
                      "Tax Intern- Spring 2027", "2027 | Americas | New York | Internal Audit | Summer Analyst",
                      "Financial Reporting Intern (Summer 2027)", "SOX Compliance Intern"):
            self.assertTrue(parse.is_match(title, "company"), title)

    def test_drops_everything_else(self):
        for title in ("Software Quality Assurance Intern", "Product Security Assurance Internship", "Senior Tax Associate",
                      "Internal Audit Manager", "International Tax Associate", "Marketing Intern", "Account Executive Intern",
                      "Audit Associate (January 2027) - Cranford, NJ", "Process Controls Intern", "Tax Manager - Spring 2027",
                      "Intern Recruiter, Tax", "Staff Accountant", "Quality Assurance Technician Co-op", "Tax Staff - Summer 2027",
                      "2027 Software Tools and Assurance Grad Intern", "Summer Intern - CI Process Adherence Audit"):
            self.assertFalse(parse.is_match(title, "company"), title)

    def test_firms_get_wider_net(self):
        self.assertTrue(parse.is_match("Assurance Co-op", "firm"))
        for title in ("M&A Advisory Internship - Summer 2027", "2027 Summer Leadership Program"):
            self.assertTrue(parse.is_match(title, "firm"), title)
            self.assertFalse(parse.is_match(title, "company"), title)
        self.assertFalse(parse.is_match("Cybersecurity Intern (Summer 2027)", "firm"))
        self.assertFalse(parse.is_match("Resource Management Intern", "firm"))
        self.assertFalse(parse.is_match("2027 Business Technology Advisory Consulting Intern", "firm"))

    def test_law_student_roles_are_not_accounting(self):
        for title in ("Boston - Tax JD - Intern - Summer 2027", "Tax LLM Intern", "Tax Law Internship"):
            self.assertFalse(parse.is_match(title, "firm"), title)
        self.assertTrue(parse.is_match("Boston - Tax - Intern - Summer 2027", "firm"))

    def test_returnships_are_not_internships(self):
        self.assertFalse(parse.is_match("2027 | Americas | Returnship Program | Dallas | Internal Audit | Seasonal Intern", "company"))

    def test_fields(self):
        self.assertEqual(parse.fields("Summer 2027/Winter 2028 Tax or Audit Internship"), ["Tax", "Audit"])
        self.assertEqual(parse.fields("Finance/Accounting Intern"), ["Accounting"])
        self.assertEqual(parse.fields("M&A Advisory Internship"), ["Advisory"])


class Seasons(unittest.TestCase):
    def check(self, title, *want):
        self.assertEqual(parse.seasons(title), list(want), title)

    def test_titles(self):
        self.check("Tax Intern Winter 2028", "Winter 2028")
        self.check("Summer 2027/Winter 2028 Tax or Audit Internship", "Summer 2027", "Winter 2028")
        self.check("2027 Tax Winter Intern - Real Estate", "Winter 2027")
        self.check("Tax Intern- Spring 2027", "Spring 2027")
        self.check("Dallas Spring 2027 & Summer 2027 Accounting Internship", "Spring 2027", "Summer 2027")
        self.check("Aprio Spring/Fall 2027 Internship Application - Audit", "Spring 2027", "Fall 2027")
        self.check("2027 Summer Intern, Finance & Accounting", "Summer 2027")
        self.check("FY27 Winter Audit Internship", "Winter 2027")
        self.check("2027 Audit or Tax Intern", "2027")
        self.check("Audit Spring Internship 2027", "Spring 2027")
        self.check("2027 NextGen Summer Internship - Tax", "Summer 2027")
        self.check("Accounting Intern")

    def test_description_ignores_graduation_dates(self):
        text = "Must graduate between Spring 2028 and Fall 2028. This is a Summer 2027 internship in our tax group."
        self.assertEqual(parse.seasons("Tax Intern", text), ["Summer 2027"])
        self.assertEqual(parse.seasons("Tax Intern", "Expected graduation Spring 2028."), [])
        self.assertEqual(parse.seasons("Accounting Intern", "Pay is $24/hr for Summer 2027."), ["Summer 2027"])
        self.assertEqual(parse.seasons("Accounting Intern", "Runs from June 7, 2027 through August 13, 2027."), ["Summer 2027"])
        self.assertEqual(parse.seasons("Tax Intern", "January - April 2028, 40 hours a week"), ["Winter 2028"])

    def test_over(self):
        d = date(2026, 12, 29)
        self.assertTrue(parse.season_over(["Summer 2026"], d))
        self.assertFalse(parse.season_over(["Summer 2026", "Winter 2027"], d))
        self.assertFalse(parse.season_over(["2026"], d))
        self.assertFalse(parse.season_over([], d))


class Places(unittest.TestCase):
    def test_formats(self):
        for text, want in (
                ("Boston, MA", ("Boston, MA", "MA")), ("Boston, MA, United States", ("Boston, MA", "MA")),
                ("Boston, Massachusetts, United States of America", ("Boston, MA", "MA")),
                ("USA-NY-New York City-66 Hudson Blvd E", ("New York City, NY", "NY")), ("NY-Rochester", ("Rochester, NY", "NY")),
                ("USA - MA - Tewksbury", ("Tewksbury, MA", "MA")), ("New York, New York", ("New York, NY", "NY")),
                ("Century City, California", ("Century City, CA", "CA")), ("Dallas", ("Dallas, TX", "TX")),
                ("Chattanooga, Tennessee, USA", ("Chattanooga, TN", "TN")), ("Texas, Dallas", ("Dallas, TX", "TX")),
                ("HOUSTON, TX", ("Houston, TX", "TX")), ("Remote", ("Remote", "")), ("Remote - United States", ("Remote", "")),
                ("United States", ("United States", "")), ("3 Locations", ("", "")), ("Washington, DC", ("Washington, DC", "DC")), ("Washington", ("Washington, DC", "DC")),
                ("Century City California", ("Century City, CA", "CA")),
                ("Seattle, Washington", ("Seattle, WA", "WA")), ("Albuquerque, New Mexico", ("Albuquerque, NM", "NM")),
                ("Princeton - NJ - US", ("Princeton, NJ", "NJ")), ("Dublin, OH", ("Dublin, OH", "OH")),
                ("New York", ("New York, NY", "NY")), ("Chicago IL USA", ("Chicago, IL", "IL")), ("US TX Austin", ("Austin, TX", "TX")),
                ("USA-CORP Westmont IL-Westmont - 700 Oakmont", ("Westmont, IL", "IL")),
                ("Washington DC USA", ("Washington, DC", "DC")), ("Denver Tech Center", ("Denver, CO", "CO")), ("Chicago-Riverside Plaza", ("Chicago, IL", "IL"))):
            self.assertEqual(parse.place(text), want, text)

    def test_reading_a_stored_place_again_changes_nothing(self):
        for text in ("Boston, MA", "USA-NY-New York City-66 Hudson Blvd E", "Remote - United States", "Remote, MA", "Philadelphia (Malvern), PA",
                     "Washington", "Seattle, Washington", "New York", "United States", "Massachusetts", "Denver Tech Center", "Southfield"):
            once = parse.place(text)
            self.assertEqual(parse.place(once[0]), once, text)

    def test_city_only_boards(self):
        self.assertEqual(parse.place("Wakefield", {"Wakefield": "MA"}), ("Wakefield, MA", "MA"))
        self.assertEqual(parse.city_in_title("Audit/Tax Internship Lansing (2027)", {"Lansing": "MI"}), ("Lansing, MI", "MI"))
        self.assertEqual(parse.city_in_title("Audit/Tax Internship Orlando (2027)"), ("Orlando, FL", "FL"))
        self.assertEqual(parse.city_in_title("Tax Intern"), ("", ""))

    def test_state_in_title(self):
        self.assertEqual(parse.state_in_title("Tax Intern - Winter 2028 - Akron/Canton, OH"), "OH")
        self.assertEqual(parse.state_in_title("Tax Intern, Core Tax"), "")

    def test_abroad(self):
        for text in ("Toronto, Ontario, Canada", "Bogota, Colombia", "Warsaw, Poland", "London, United Kingdom"):
            self.assertEqual(parse.place(text)[1], "XX", text)


class Pay(unittest.TestCase):
    def test_formats(self):
        for text, want in (
                ("range is $30.00 - $40.00 per hour", "$30–40/hr"), ("The rate of pay is $30/hour.", "$30/hr"),
                ("$23.00 – 27.00 USD/hour", "$23–27/hr"), ("Pay: $33.00-$36.00 in CO; $30.00-$33.00 elsewhere", "$30–36/hr"),
                ("$29.25 to $48.00", "$29.25–48/hr"), ("$35,000 to $65,000 annually", "$35–65k/yr"),
                ("hourly compensation of $25.50", "$25.50/hr"), ("We manage $40 billion in assets", ""),
                ("a $500 referral bonus and $20 - $30 million deals", ""), ("no numbers", "")):
            self.assertEqual(parse.pay(text), want, text)


class Graduation(unittest.TestCase):
    def test_formats(self):
        for text, want in (
                ("Final Graduation Date of Dec 2027 – Sept 2028 required", "Dec 2027 – Sep 2028"),
                ("graduating between December 2027 and June 2028", "Dec 2027 – Jun 2028"),
                ("a graduation date on or after December 2027", "Dec 2027 or later"),
                ("Graduate in Spring of 2028 or later", "Spring 2028 or later"),
                ("expected graduation of Winter 2027 or Summer 2028", "Winter 2027 or Summer 2028"),
                ("graduate students welcome. The program runs June 2027 to August 2027", ""), ("", "")):
            self.assertEqual(parse.graduation(text), want, text)


class Deadline(unittest.TestCase):
    def test_formats(self):
        for text, want in (
                ("Applications are due January 8, 2027.", "2027-01-08"), ("The application deadline is January 15th, 2027", "2027-01-15"),
                ("Please apply by 1/31/2027", "2027-01-31"), ("Applications will be accepted through Jan 4, 2027", "2027-01-04"),
                ("The internship runs from June 7, 2027 to August 13, 2027", ""), ("Apply now", ""), ("deadline: 2/30/2027", "")):
            self.assertEqual(parse.deadline(text), want, text)

    def test_one_year_default_is_not_a_deadline(self):
        job = {"posted": "2026-12-17"}
        scrape.set_deadline(job, "2027-12-17")
        self.assertEqual(job["deadline"], "")
        scrape.set_deadline(job, "2027-01-04")
        self.assertEqual(job["deadline"], "2027-01-04")


PAGE = """<script>postingAvailable: true</script><script type="application/ld+json">{"@type": "JobPosting", "title": "Tax Intern (Winter 2028)",
"datePosted": "2026-12-14", "validThrough": "2026-12-31", "description": "Pay is $30 - $35 per hour",
"jobLocation": {"address": {"addressCountry": "%s", "addressLocality": "Boston"}}}</script>"""


class Workday(unittest.TestCase):
    BOARD = {"kind": "firm", "board": "firm.wd1/Site"}

    def use(self, answer, search=None):
        """answer(url) stands in for sitemaps and pages, search(body) for the feed."""
        def fake(url, body=None, raw=False):
            result = answer(url) if raw else (search or refuse)(body)
            return result
        for p in (mock.patch.object(boards, "fetch", fake), mock.patch.object(boards, "workday_queue", boards.Queue(0, 50))):
            p.start()
            self.addCleanup(p.stop)

    def test_reads_the_sitemap(self):
        self.use(lambda url: "<loc>https://firm.wd1.myworkdayjobs.com/Site/job/Boston-MA/Tax-Intern---Winter-2028_R1-1</loc>"
                             "<loc>https://firm.wd1.myworkdayjobs.com/Site/job/XMLNAME-2027-Audit-Intern_R2</loc>")
        board = dict(self.BOARD)
        jobs = list(boards.workday(board))
        self.assertEqual([j["title"] for j in jobs], ["Tax Intern - Winter 2028", "2027 Audit Intern"])
        self.assertEqual((jobs[0]["id"], jobs[0]["places"], jobs[1]["places"]), ("R1-1", ["Boston, MA"], []))
        self.assertEqual(jobs[0]["url"], "https://firm.wd1.myworkdayjobs.com/Site/job/Boston-MA/Tax-Intern---Winter-2028_R1-1")
        self.assertFalse(board["cut_off"])

    def test_place_from_path(self):
        for part, want in (("NY-Rochester", "Rochester, NY"), ("Chicago-IL-USA", "Chicago, IL"), ("USA-NY-New-York-City-66-Hudson-Blvd-E", "New York City, NY"),
                           ("Century-City-California", "Century City California"), ("Austin", "Austin"), ("San-Salvador", "San Salvador")):
            self.assertEqual(boards.place_from_path(part), want)

    def test_cut_off_sitemap_also_searches_with_the_boards_own_filter(self):
        asked = []

        def search(body):
            asked.append(body)
            return {"jobPostings": [{"title": "Tax Intern", "externalPath": "/job/Boston/Tax-Intern_R777", "locationsText": "Boston, MA"}],
                    "facets": [{"facetParameter": "workerSubType", "values": [
                        {"descriptor": "Regular", "id": "r"}, {"descriptor": "Intern (Fixed Term)", "id": "i"}, {"descriptor": "Internal", "id": "x"},
                        {"descriptor": "Temporary (Seasonal)", "id": "t"}]}]}
        self.use(lambda url: "".join("<loc>https://x/Site/job/A/Job_%d</loc>" % n for n in range(100)), search)
        board = dict(self.BOARD)
        self.assertEqual(list(boards.workday(board))[-1]["id"], "R777")
        self.assertEqual(asked[1]["appliedFacets"], {"workerSubType": ["i", "t"]})
        self.assertTrue(board["cut_off"])

    def test_job_page(self):
        self.use(lambda url: PAGE % "United States of America")
        d = boards.workday_detail(self.BOARD, "/job/Boston/Tax-Intern_R1")
        self.assertEqual((d["posted"], d["deadline"], d["places"], d["abroad"], d["one_place"]), ("2026-12-14", "2026-12-31", ["Boston"], False, True))

    def test_job_page_abroad_and_closed(self):
        self.use(lambda url: PAGE % "India")
        self.assertTrue(boards.workday_detail(self.BOARD, "/job/x_R1")["abroad"])
        self.use(lambda url: "<script>postingAvailable: false</script>")
        self.assertRaises(boards.Gone, boards.workday_detail, self.BOARD, "/job/x_R1")
        self.use(lambda url: "<html>something new</html>")
        self.assertRaises(RuntimeError, boards.workday_detail, self.BOARD, "/job/x_R1")

    def test_search_feed_is_left_alone_after_two_refusals(self):
        calls = []

        def search(body):
            calls.append(1)
            raise boards.RateLimited("no")
        self.use(lambda url: PAGE % "US", search)
        for _ in range(5):
            boards.workday_detail(self.BOARD, "/job/x_R1")
        self.assertEqual(len(calls), 2)

    def test_days_ago(self):
        today = boards.days_ago("Posted Today")
        self.assertRegex(today, r"^20\d\d-\d\d-\d\d$")
        self.assertGreater(today, boards.days_ago("Posted Yesterday"))
        self.assertGreater(boards.days_ago("Posted 30 Days Ago"), boards.days_ago("Posted 30+ Days Ago"))
        self.assertEqual(boards.days_ago(None), "")

    def test_stops_at_the_cap(self):
        q = boards.Queue(0, 1)
        q.wait()
        self.assertRaises(boards.Paused, q.wait)

    def test_stops_after_three_refusals_in_a_row(self):
        q = boards.Queue(0, 9)
        q.refusal(), q.refusal()
        q.wait()
        q.refusal()
        self.assertRaises(boards.Paused, q.wait)


class Updating(unittest.TestCase):
    BOARD = {"ats": "workday", "kind": "firm", "name": "Firm", "board": "firm.wd1/Site", "key": "workday/firm.wd1/Site"}

    def run_check(self, rows, detail, known=()):
        with mock.patch.dict(boards.READERS, workday=rows), mock.patch.dict(boards.DETAILS, workday=detail):
            return scrape.check(self.BOARD, list(known), {})

    def raw(self, n="1", title="Tax Intern Winter 2028"):
        return {"id": n, "title": title, "url": "https://x.test/" + n, "places": ["2 Locations"], "more": "/job/" + n}

    def detail(self, *_):
        return {"places": ["Boston, MA", "Hartford, CT"], "posted": "2026-12-20", "deadline": "2099-01-01", "text": "$30 - $35 per hour"}

    def test_new_job_gets_details(self):
        jobs, error = self.run_check(lambda b: [self.raw()], self.detail)
        self.assertEqual(error, "")
        self.assertEqual((jobs[0]["places"], jobs[0]["pay"], jobs[0]["seasons"]), (["Boston, MA", "Hartford, CT"], "$30–35/hr", ["Winter 2028"]))

    def test_failure_keeps_old_jobs(self):
        old, _ = self.run_check(lambda b: [self.raw()], self.detail)

        def broken(_):
            raise RuntimeError("Board answered 500")
        jobs, error = self.run_check(broken, self.detail, old)
        self.assertEqual((jobs, error), (old, "Board answered 500"))

    def test_job_missing_from_search_is_kept_until_its_page_says_gone(self):
        old, _ = self.run_check(lambda b: [self.raw()], self.detail)
        self.assertEqual(len(self.run_check(lambda b: [], self.detail, old)[0]), 1)

        def gone(*_):
            raise boards.Gone("x")
        self.assertEqual(self.run_check(lambda b: [], gone, old)[0], [])

    def test_first_seen_and_places_survive_an_update(self):
        old, _ = self.run_check(lambda b: [self.raw()], self.detail)
        old[0]["firstSeen"] = "2026-01-01T00:00:00Z"
        new, _ = self.run_check(lambda b: [self.raw()], lambda *_: {"places": ["Boston"], "one_place": True}, old)
        self.assertEqual((new[0]["firstSeen"], new[0]["places"]), ("2026-01-01T00:00:00Z", ["Boston, MA", "Hartford, CT"]))

    def test_whose_turn(self):
        def ago(**minutes):
            return {k: scrape.stamp(scrape.now() - scrape.timedelta(minutes=m)) for k, m in minutes.items()}
        rows = {"never": {}, "old": ago(tried=90, ok=90), "newer": ago(tried=40, ok=40), "refused": ago(tried=5, ok=300)}
        self.assertEqual(sorted(rows, key=lambda k: scrape.turn(rows[k])), ["never", "old", "newer", "refused"])

    def test_unwanted(self):
        job = {"kind": "firm", "url": "https://x.test", "seasons": ["Winter 2028"], "deadline": ""}
        day = date(2026, 12, 29)
        self.assertTrue(scrape.wanted(job, day))
        self.assertTrue(scrape.wanted(dict(job, deadline="2026-12-29"), day))
        self.assertFalse(scrape.wanted(dict(job, deadline="2026-12-28"), day))
        self.assertFalse(scrape.wanted(dict(job, abroad=True), day))
        self.assertFalse(scrape.wanted(dict(job, seasons=["Summer 2026"]), day))
        self.assertFalse(scrape.wanted(dict(job, url="javascript:alert(1)"), day))
        self.assertTrue(scrape.unsure(dict(job, more="/job/1", places=["Subang"])))
        self.assertFalse(scrape.unsure(dict(job, more="/job/1", places=["Subang"], read=True)))
        self.assertFalse(scrape.unsure(dict(job, more="/job/1", states=["MA"])))


if __name__ == "__main__":
    unittest.main()
