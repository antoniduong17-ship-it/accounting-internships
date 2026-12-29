"""python3 -m unittest discover scraper"""
import os
import sys
import tempfile
import time
import unittest
from datetime import date
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import boards
import near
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

    def test_finance_roles_are_kept_apart(self):
        for title in ("Finance Intern", "Summer 2027: Category Finance Intern (May through August)", "2027 Summer Finance Internships",
                      "FP&A Intern", "Corporate Treasury Operations Intern (Summer 2027)", "Fund Operations Co-op"):
            self.assertEqual(parse.topic(title, "company"), "finance", title)
            self.assertEqual(parse.fields(title), ["Finance"], title)
        self.assertEqual(parse.topic("Finance & Accounting Intern", "company"), "accounting")
        for title in ("Finance Manager", "Financial Advisor Intern", "Financial Engineering Intern", "MBA Finance Intern", "Marketing Intern",
                      "Summer Analyst - Corporate Finance Advisory", "Finance Data Science Intern"):
            self.assertEqual(parse.topic(title, "company"), "", title)

    def test_asks_for_accounting_students(self):
        for text in ("Pursuing a Bachelor's degree in Finance, Accounting or a related field", "Majoring in Finance or Accounting",
                     "Basic knowledge of accounting principles", "An Accounting or Finance major"):
            self.assertTrue(parse.wants_accounting(text), text)
        for text in ("You will sit near the accounting team. Pursuing a degree in Finance.", "Studying engineering", ""):
            self.assertFalse(parse.wants_accounting(text), text)

    def test_a_firms_plain_titles_need_a_closer_look(self):
        for title in ("Fall 2027 Co-op", "Summer 2028 Internship", "2027 Internship", "Winter Internship Program 2028 - Boston, MA", "Summer 2027 Intern (New York City)"):
            self.assertEqual((parse.topic(title, "firm"), parse.topic(title, "company")), ("plain", ""), title)
        self.assertEqual(parse.topic("Technology Intern Summer 2027", "firm"), "")
        self.assertEqual(parse.topic("Transfer Pricing Intern", "firm"), "accounting")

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
                ("Washington DC USA", ("Washington, DC", "DC")), ("Denver Tech Center", ("Denver, CO", "CO")), ("Chicago-Riverside Plaza", ("Chicago, IL", "IL")),
                ("Greater Boston Area", ("Boston, MA", "MA")), ("Braintree Massachusetts", ("Braintree, MA", "MA")), ("NYC", ("Nyc, NY", "NY")),
                ("New York City Metropolitan Area", ("New York City, NY", "NY")), ("Hybrid - Boston, MA", ("Boston, MA", "MA")),
                ("Charleston West Virginia", ("Charleston, WV", "WV")), ("Multiple Locations", ("", "")), ("West Virginia", ("West Virginia", "WV"))):
            self.assertEqual(parse.place(text), want, text)

    def test_formats_with_streets_and_offices(self):
        for text, want in {
            "FL Lakeland - 117 N. Massachusetts": "Lakeland, FL", "MA Boston Office": "Boston, MA", "NY New York - 1 Penn Plaza": "New York, NY",
            "USA - Massachusetts - Boston": "Boston, MA", "Waltham Massachusetts USA": "Waltham, MA", "New York NY 1250 Broadway": "New York, NY",
            "IL03 Chicago Monroe St": "Chicago, IL", "Hub on Causeway, Boston, MA": "Boston, MA", "Flushing, New York": "Flushing, NY",
        }.items():
            self.assertEqual(parse.place(text)[0], want, text)
        self.assertEqual(parse.place("New England")[1], "")            # not England
        for text in ("Hybrid - New York, NY", "NY - New York", "New York - Hybrid", "135 W 26th Street, New York, NY 10001",
                     "New York, NY 10007, United States", "Example HQ (New York, NY)", "New York - Park Avenue"):
            self.assertEqual(near.settle(parse.place(text)[0]), "New York City, NY", text)
        self.assertEqual(near.settle(parse.place("Flushing, Queens, United States")[0]), "Queens, NY")
        self.assertEqual(parse.place("New York - Rochester")[0], "Rochester, NY")
        self.assertEqual(near.settle("Flushing, NY"), "Queens, NY")

    def test_a_text_that_lists_several_places(self):
        def read(text):
            return [parse.place(p)[0] for p in parse.places_in(text)]
        self.assertEqual(read("McLean, VA, New York, NY, Chicago, IL"), ["McLean, VA", "New York, NY", "Chicago, IL"])
        self.assertEqual(read("San Francisco, CA • New York, NY • United States"), ["San Francisco, CA", "New York, NY"])
        self.assertEqual(read("Chicago, New York or Remote"), ["Chicago, IL", "New York, NY", "Remote"])
        self.assertEqual(read("New York, New York, United States, San Francisco, California, United States"), ["New York, NY", "San Francisco, CA"])
        self.assertEqual(read("Austin TX, Chicago IL, London UK"), ["Austin, TX", "Chicago, IL"])
        self.assertEqual(read("NYC / remote"), ["Nyc, NY", "Remote"])
        for one in ("Brooklyn, New York", "Albany, New York", "168 Nagle Ave., New York, NY", "Hub on Causeway, Boston, MA", "Paris, TX",
                    "Washington, District of Columbia", "Akron/Canton, OH", "Research and Development, Boston, MA", "3 Locations"):
            self.assertEqual(parse.places_in(one), [one])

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


    def test_offices_named_in_the_text(self):
        for text, want in (
                ("Ability to commute to our North Bethesda, MD; Waltham, MA; or Lexington, KY office at least 3 days a week", ["North Bethesda, MD", "Waltham, MA", "Lexington, KY"]),
                ("This role is based in one of our Boston, Chicago or Dallas offices.", ["Boston", "Chicago", "Dallas"]),
                ("This role is based in our Menlo Park, CA office", []),                    # the list already says so
                ("We have offices in Boston, New York and Chicago. Work with our Tax office.", []),
                ("We serve clients through our offices in Boston and Chicago.", [])):
            self.assertEqual(parse.offices(text), want, text)


class Areas(unittest.TestCase):
    def test_every_town_is_there(self):
        self.assertEqual(len(near.TOWNS), 351)
        self.assertEqual(set(near.TOWN.values()), set(near.TOWNS))
        self.assertIn("Red Line", near.TOWNS["Braintree"][2])

    def test_one_name_per_place(self):
        for text, want in (("Chestnut Hill, MA", "Newton, MA"), ("Foxboro, MA", "Foxborough, MA"), ("Seaport District, MA", "Boston, MA"), ("New York, NY", "New York City, NY"),
                           ("Nyc, NY", "New York City, NY"), ("Long Island City, NY", "Queens, NY"), ("Chicagoland, IL", "Chicago, IL"), ("Rochester, NY", "Rochester, NY"),
                           ("Boston, NY", "Boston, NY"), ("Massachusetts", "Massachusetts"), ("Remote", "Remote")):
            self.assertEqual(near.settle(text), want)
            self.assertEqual(near.settle(near.settle(text)), want)

    def test_area(self):
        for place, want in (("Boston, MA", "boston"), ("Braintree, MA", "boston"), ("Andover, MA", "boston"), ("Framingham, MA", "boston"), ("Worcester, MA", "mass"),
                            ("Springfield, MA", "mass"), ("Massachusetts", "mass"), ("New York City, NY", "nyc"), ("Brooklyn, NY", "nyc"), ("Rochester, NY", ""),
                            ("Chicago, IL", "chicago"), ("Schaumburg, IL", ""), ("Jersey City, NJ", ""), ("Remote", ""), ("Boston, NY", "")):
            self.assertEqual(near.area(place), want, place)
        self.assertEqual(near.spots(["Chicago, IL", "Dallas, TX", "Boston, MA", "Braintree, MA"]), {"boston": ["Boston, MA", "Braintree, MA"], "chicago": ["Chicago, IL"]})

    def test_miles(self):
        self.assertAlmostEqual(near.miles(near.TOWNS["Boston"], near.TOWNS["Braintree"]), 10.8, delta=.2)


class Pay(unittest.TestCase):
    def test_formats(self):
        for text, want in (
                ("range is $30.00 - $40.00 per hour", "$30–40/hr"), ("The rate of pay is $30/hour.", "$30/hr"),
                ("$23.00 – 27.00 USD/hour", "$23–27/hr"), ("Pay: $33.00-$36.00 in CO; $30.00-$33.00 elsewhere", "$30–36/hr"),
                ("$29.25 to $48.00", "$29.25–48/hr"), ("$35,000 to $65,000 annually", "$35–65k/yr"),
                ("hourly compensation of $25.50", "$25.50/hr"), ("We manage $40 billion in assets", ""),
                ("a $500 referral bonus and $20 - $30 million deals", ""), ("no numbers", "")):
            self.assertEqual(parse.pay(text), want, text)

    def test_the_range_for_the_postings_own_region(self):
        bdo = ("California Range: $40.00/hr - $45.00/hr Illinois Range: $36.00/hr - $40.00/hr Massachusetts Range: $36.50/hr - $40.50/hr "
               "NYC/Long Island/Westchester Range: $37.00/hr - $41.00/hr Washington DC Range: $34.00/hr - $38.00/hr At BDO")
        self.assertEqual([parse.pay(bdo, [s]) for s in ("MA", "NY", "IL")], ["$36.50–40.50/hr", "$37–41/hr", "$36–40/hr"])
        self.assertEqual(parse.pay(bdo, ["MA", "NY"]), "$36.50–41/hr")
        self.assertEqual(parse.pay("See the ranges by city. California Salary Range: $74000 - $100000 KPMG LLP", ["NY"]), "")
        ey = ("The base salary range for this job in all geographic locations in the US is $24.04 to $35.00 per hour. "
              "The base salary range for New York City Metro Area and California is $28.85 to $40.00 per hour.")
        self.assertEqual([parse.pay(ey, s) for s in (["MA"], ["NY"], ["MA", "NY"])], ["$24.04–35/hr", "$28.85–40/hr", "$24.04–40/hr"])
        self.assertEqual(parse.pay("Our Chicago office pays interns well. $25 - $27 per hour.", ["MA"]), "$25–27/hr")
        self.assertEqual(parse.pay("Internship US Pay Rate $20.00 USD Where an employee", ["NY"]), "$20/hr")

    def test_a_maximum_alone(self):
        self.assertEqual(parse.pay("Maximum Salary Range: $22.00 Hourly"), "Up to $22/hr")
        self.assertEqual(parse.pay("Minimum: $20.00 Hourly Maximum: $22.00 Hourly"), "$20–22/hr")


class Graduation(unittest.TestCase):
    def test_formats(self):
        for text, want in (
                ("Final Graduation Date of Dec 2027 – Sept 2028 required", "Dec 2027 – Sep 2028"),
                ("graduating between December 2027 and June 2028", "Dec 2027 – Jun 2028"),
                ("a graduation date on or after December 2027", "Dec 2027 or later"),
                ("Graduate in Spring of 2028 or later", "Spring 2028 or later"),
                ("expected graduation of Winter 2027 or Summer 2028", "Winter 2027 or Summer 2028"),
                ("Start Season & Year: Summer 2028 Earliest Graduation Date: Nov 2028 Latest Graduation Date: Sep 2029 At KPMG", "Nov 2028 – Sep 2029"),
                ("candidates graduating in December 2027/Summer 2028 with an academic focus", "Dec 2027 or Summer 2028"),
                ("We welcome rising seniors graduating in Spring 2028 to apply", "Spring 2028"),
                ("an expected graduation date in 2027, 2028, or 2029", "2027 – 2029"), ("Expected graduation: May 2028", "May 2028"), ("graduating in 2028.", "2028"),
                ("must graduate by May 2028", ""),                                      # no first date, so nothing to compare with
                ("graduate students welcome. The program runs June 2027 to August 2027", ""), ("", "")):
            self.assertEqual(parse.graduation(text), want, text)

    def test_range(self):
        for text, want in (("Dec 2027 – Sep 2028", ["2027-12", "2028-09"]), ("Dec 2027 or later", ["2027-12", ""]), ("", []),
                           ("Spring 2028 or later", ["2028-03", ""]), ("Winter 2027 or Summer 2028", ["2027-01", "2028-09"]),
                           ("Spring 2028", ["2028-03", "2028-06"]), ("2027 – 2029", ["2027-01", "2029-12"]), ("2028", ["2028-01", "2028-12"])):
            self.assertEqual(parse.graduation_range(text), want, text)

    def test_gpa(self):
        for text, want in (("GPA of 3.0 or higher", "3.0 or higher"), ("minimum GPA: 3.20", "3.2 or higher"), ("a 3.25 minimum GPA", "3.25 or higher"),
                           ("Preferred GPA of 3.0 or above", "3.0 preferred"), ("3.5 GPA preferred", "3.5 preferred"), ("GPA: 3.0 (3.5 preferred)", "3.0 or higher"),
                           ("Minimum GPA of 3.0 required, 3.5 preferred", "3.0 or higher"), ("at least a 3.3 on a 4.0 scale cumulative GPA", "3.3 or higher"),
                           ("Bachelor's degree. 3.0 GPA. Preferred skills: Excel", "3.0 or higher"), ("No GPA is needed", ""), ("", "")):
            self.assertEqual(parse.gpa(text), want, text)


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


class Readers(unittest.TestCase):
    """Each reader against a cut-down copy of what the real site sends."""

    def read(self, name, answers, **board):
        """What a reader finds when the site gives these answers, by a piece of the address."""
        self.asked = []

        def fetch(url, *_, **__):
            self.asked.append(url)
            for piece, answer in answers.items():
                if piece in url:
                    return answer
            raise boards.Gone(url)
        with mock.patch.object(boards, "fetch", fetch), mock.patch.object(boards, "rules", {}), mock.patch.object(boards, "free_at", {}), mock.patch.dict(boards.PACE):
            return [dict(r) for r in boards.READERS[name](dict({"kind": "firm", "board": "co"}, **board))]

    ROW = '''<li class="opening-job job"><a href="https://jobs.smartrecruiters.com/Co/%d-tax-intern" class="link"><h4 class="title">Tax Intern %d</h4>%s</a></li>'''

    def test_smartrecruiters_reads_a_long_list_page_by_page(self):
        spot = '<ul><li class="job-desc">Boston, MA</li><li class="job-desc">Intern</li></ul>'
        found = self.read("smartrecruiters", {
            "/co?search": "".join(self.ROW % (n, n, spot) for n in range(49)),
            "page=1": "".join(self.ROW % (n, n, spot) for n in range(48, 72)), "page=2": self.ROW % (90, 90, spot)})
        self.assertEqual((len(found), len(self.asked)), (73, 3))
        self.assertEqual((found[0]["id"], found[0]["title"], found[0]["places"]), ("0", "Tax Intern 0", ["Boston, MA"]))

    def test_smartrecruiters_opens_only_the_towns_the_site_covers(self):
        more = '<a data-more="/co/api/more" href="?search=intern&amp;page=0&amp;location=%s" class="more">More</a>'
        page = "".join('<section data-qty="9"><h3 class="opening-title">%s</h3>%s%s</section>' % (town, self.ROW % (n, n, ""), more % code)
                       for n, (town, code) in enumerate((("Chicago, IL", "Chicago%2C%20IL"), ("Peoria, IL", "Peoria%2C%20IL"))))
        found = self.read("smartrecruiters", {"/co?search": page, "location=Chicago%2C%20IL": self.ROW % (0, 0, "") + self.ROW % (7, 7, "")})
        self.assertEqual([(r["id"], r["places"]) for r in found], [("0", ["Chicago, IL"]), ("7", ["Chicago, IL"]), ("1", ["Peoria, IL"])])
        self.assertEqual(len(self.asked), 2)

    def test_smartrecruiters_page_of_the_employers_own_design(self):
        found = self.read("smartrecruiters", {"/co?search": "<h1>Work for the city</h1>", "page=0": self.ROW % (5, 5, "")})
        self.assertEqual([(r["id"], r["places"]) for r in found], [("5", [""])])

    def test_oracle_asks_three_ways_and_lists_each_job_once(self):
        row = {"Id": 7, "Title": "Tax Intern", "PrimaryLocation": "Boston, MA, United States", "secondaryLocations": [{"Name": "Chicago, IL, United States"}]}
        found = self.read("oracle", {"": {"items": [{"requisitionList": [row]}]}}, board="host.test/CX")
        self.assertEqual((len(self.asked), [(r["id"], len(r["places"])) for r in found]), (3, [("7", 2)]))

    def test_successfactors_reads_the_town_from_the_link(self):
        links = ["https://jobs.co.test/Co/job/" + x for x in ("Chicago-GL-Accounting-Intern%2C-Summer-2027-IL-60654-4704/11/", "North-Reading-Tax-&amp;-Audit-Co-Op-MA/12/",
                                                              "New-York-Tax-Intern-NY-10001/13/", "Jubei-City-Accounts-Payable-Intern/14/", "Austin-Tax-Intern-TX-78702/15/")]
        found = self.read("successfactors", {"sitemap.xml": "<urlset>%s</urlset>" % "".join("<url><loc>%s</loc></url>" % x for x in links)}, board="jobs.co.test")
        self.assertEqual([(r["id"], r["title"], r["places"]) for r in found], [
            ("11", "GL Accounting Intern, Summer 2027", ["Chicago, IL"]), ("12", "Tax & Audit Co Op", ["North Reading, MA"]), ("13", "Tax Intern", ["New York, NY"]),
            ("14", "Jubei City Accounts Payable Intern", []), ("15", "Austin Tax Intern", ["Austin, TX"])])
        page = """<span itemprop="title" class="x">GL Accounting Intern,  Summer 2027</span><meta itemprop="addressLocality" content="Chicago"><meta itemprop="addressRegion" content="IL">
            <meta itemprop="addressCountry" content="US"><meta itemprop="datePosted" content="Thu Dec 24 02:00:00 UTC 2026"><span itemprop="description">Pay is $25 per hour.</span>"""
        with mock.patch.object(boards, "fetch", lambda *_, **__: page):
            fact = boards.facts_detail({}, "https://jobs.co.test/x")
        self.assertEqual((fact["title"], fact["places"], fact["posted"], fact["abroad"]), ("GL Accounting Intern, Summer 2027", ["Chicago, IL"], "2026-12-24", False))

    def test_adp_goes_on_after_a_short_page(self):
        def page(ids):
            return {"jobRequisitions": [{"itemID": str(n), "requisitionTitle": "Tax Intern", "requisitionLocations": [
                {"address": {"cityName": "Boston", "countrySubdivisionLevel1": {"codeValue": "MA"}}}]} for n in ids], "meta": {"totalNumber": 29}}
        found = self.read("adp", {"skip=0": page(range(19)), "skip=20": page(range(19, 29))})
        self.assertEqual((len(found), found[-1]["places"]), (29, ["Boston, MA"]))

    def test_smaller_feeds(self):
        found = self.read("breezy", {"": [{"id": "a", "name": "Tax Intern", "url": "https://co.breezy.hr/p/a", "published_date": "2026-12-01T10:00:00Z",
                                           "location": {"name": "Chicago, IL", "country": {"id": "US"}}}]})
        self.assertEqual((found[0]["places"], found[0]["posted"], found[0]["abroad"]), (["Chicago, IL"], "2026-12-01", False))
        found = self.read("clearcompany", {"": {"results": [{"id": "a", "positionTitle": "2028 Internship", "applyLink": "https://co.clearcompany.com/careers/jobs/a/apply",
                                                             "description": "x", "locations": [{"city": "Woburn", "subdivision": "MA", "country": "US"}]}]}})
        self.assertEqual((found[0]["url"], found[0]["places"]), ("https://co.clearcompany.com/careers/jobs/a", ["Woburn, MA"]))
        found = self.read("teamtailor", {"": "<rss><title>Co</title><item><title>Audit &amp; Tax Intern</title><description>x</description><pubDate>Tue, 22 Dec 2026 17:42:37 +0000</pubDate>"
                                             "<link>https://co.test/jobs/1</link><guid>g</guid><tt:name>New York, NY</tt:name><tt:country>United States</tt:country></item></rss>"})
        self.assertEqual((found[0]["title"], found[0]["posted"], found[0]["places"], found[0]["abroad"]), ("Audit & Tax Intern", "2026-12-22", ["New York, NY"], False))

    PAGE = """<head><title>Tax Internships 2027</title></head><nav><a href="/x">Tax Intern 2027</a></nav>
        <h2>Internship</h2> <div><a href="/fall"><span>Fall 2027</span> Co-op</a></div> <p>We hire a Tax Intern every 2027 season. Ask us.</p>
        <li>Accounting Intern - Tax Season</li> <h3>Audit Internships</h3> <p>Audit Intern</p> <p>Tax Manager 2027</p>"""

    def test_a_firms_own_page(self):
        found = self.read("page", {"robots.txt": "User-agent: *\nDisallow: /private", "firm.test/careers": self.PAGE},
                          board="firm.test/careers", places=["Quincy, MA"], skip=["Accounting Intern - Tax Season"])
        self.assertEqual([(r["title"], r["url"], r["places"]) for r in found],
                         [("Fall 2027 Co-op", "https://firm.test/fall", ["Quincy, MA"]), ("Audit Intern", "https://firm.test/careers", ["Quincy, MA"])])

    def test_a_posting_that_is_a_file_is_linked_but_not_read(self):
        with mock.patch.object(boards, "fetch", side_effect=AssertionError("fetched")):
            self.assertIsNone(boards.own_page_detail({}, "https://firm.test/Accounting-Intern.PDF?v=2"))

    def test_a_page_its_owner_closes_to_robots_is_not_read(self):
        with self.assertRaises(RuntimeError):
            self.read("page", {"robots.txt": "User-agent: *\nDisallow: /careers", "firm.test/careers": self.PAGE}, board="firm.test/careers", places=[])
        self.assertEqual(self.asked, ["https://firm.test/robots.txt"])

    def test_a_pause_asked_for_is_kept(self):
        waits = []
        with mock.patch.object(boards.time, "sleep", waits.append), mock.patch.dict(boards.PACE, {"slow.test": 10}), mock.patch.object(boards, "free_at", {}):
            for _ in range(3):
                boards.take_turn("slow.test")
        self.assertEqual([round(w) for w in waits], [0, 10, 20])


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

    def test_stops_after_two_refusals_in_a_row(self):
        q = boards.Queue(0, 9)
        q.refusal()
        q.wait()
        q.refusal()
        self.assertRaises(boards.Paused, q.wait)

    def test_rests_before_it_stops(self):
        q = boards.Queue(0, 9, rests=1, rest=50)
        q.refusal(), q.refusal()
        self.assertAlmostEqual(q.next - time.monotonic(), 50, delta=1)
        q.refusal(after=70)                  # out of rests
        self.assertRaises(boards.Paused, q.wait)
        q = boards.Queue(0, 9, rests=1, rest=50)
        q.refusal(), q.refusal(after=70)     # Workday asked for longer
        self.assertAlmostEqual(q.next - time.monotonic(), 70, delta=1)
        q.until = time.monotonic() + 60      # and that is past the end of this run
        self.assertRaises(boards.Paused, q.wait)

    def test_the_feed_never_says_a_posting_has_closed(self):
        def missing(_=None):
            raise boards.Gone("Not found (404)")
        self.use(lambda url: PAGE % "US", missing)
        self.assertTrue(boards.workday_detail(self.BOARD, "/job/x_R1")["one_place"])


class Updating(unittest.TestCase):
    BOARD = {"ats": "workday", "kind": "firm", "name": "Firm", "board": "firm.wd1/Site", "key": "workday/firm.wd1/Site"}

    def run_check(self, rows, detail, known=(), reads=None, feed=None):
        with mock.patch.dict(boards.READERS, workday=rows), mock.patch.dict(boards.DETAILS, workday=detail), \
                mock.patch.object(boards, "workday_feed", feed or (lambda *_: None)):
            return scrape.check(self.BOARD, list(known), {} if reads is None else reads)

    def raw(self, n="1", title="Tax Intern Winter 2028", place="2 Locations"):
        return {"id": n, "title": title, "url": "https://x.test/" + n, "places": [place], "more": "/job/" + n, "partial": True, "guess": True}

    def detail(self, *_):
        return {"places": ["Hartford, CT", "Boston, MA"], "posted": "2026-12-20", "deadline": "2099-01-01", "text": "$30 - $35 per hour"}

    def main_office(self, *_):
        return {"places": ["Hartford"], "one_place": True, "text": "Join us"}

    def test_new_job_gets_details(self):
        jobs, error = self.run_check(lambda b: [self.raw()], self.detail)
        self.assertEqual(error, "")
        self.assertEqual((jobs[0]["places"], jobs[0]["pay"], jobs[0]["seasons"]), (["Boston, MA", "Hartford, CT"], "$30–35/hr", ["Winter 2028"]))
        self.assertEqual(scrape.settled(jobs[0]), "near")

    def test_failure_keeps_old_jobs(self):
        old, _ = self.run_check(lambda b: [self.raw()], self.detail)

        def broken(_):
            raise RuntimeError("Board answered 500")
        jobs, error = self.run_check(broken, self.detail, old)
        self.assertEqual((jobs, error), (old, "Board answered 500"))

    def test_job_missing_from_search_is_kept_until_its_page_says_gone(self):
        reads = {}
        old, _ = self.run_check(lambda b: [self.raw()], self.detail, reads=reads)
        self.assertEqual(len(self.run_check(lambda b: [], self.detail, old, reads)[0]), 1)

        def gone(*_):
            raise boards.Gone("x")
        self.assertEqual(self.run_check(lambda b: [], gone, old, reads)[0], [])

    def test_closed_job_goes_even_when_its_offices_were_never_known(self):
        reads = {}
        old, _ = self.run_check(lambda b: [self.raw(place="Boston-MA")], lambda *_: dict(self.main_office(), places=["Boston"]), reads=reads)
        self.assertEqual((scrape.settled(old[0]), old[0]["partial"]), ("near", True))

        def gone(*_):
            raise boards.Gone("x")
        self.assertEqual(self.run_check(lambda b: [], gone, old, reads)[0], [])

    def test_first_seen_and_places_survive_an_update(self):
        old, _ = self.run_check(lambda b: [self.raw()], self.detail)
        old[0]["firstSeen"] = "2026-01-01T00:00:00Z"
        new, _ = self.run_check(lambda b: [self.raw()], self.main_office, old)
        self.assertEqual((new[0]["firstSeen"], new[0]["places"]), ("2026-01-01T00:00:00Z", ["Boston, MA", "Hartford, CT"]))
        self.assertNotIn("partial", new[0])

    def test_main_office_elsewhere_waits_for_the_full_list(self):
        reads = {}
        jobs, _ = self.run_check(lambda b: [self.raw()], self.main_office, reads=reads)
        self.assertEqual((jobs[0]["places"], scrape.settled(jobs[0])), (["Hartford, CT"], "unsure"))
        # Four hours on, only the feed is asked, and its answer settles it.
        reads.update({k: scrape.stamp(scrape.now() - scrape.timedelta(hours=5)) for k in reads})
        again, _ = self.run_check(lambda b: [self.raw()], None, jobs, reads)
        self.assertEqual(scrape.settled(again[0]), "unsure")
        again, _ = self.run_check(lambda b: [self.raw()], None, jobs, reads, feed=self.detail)
        self.assertEqual((again[0]["places"], scrape.settled(again[0])), (["Boston, MA", "Hartford, CT"], "near"))

    def test_a_place_in_the_title_settles_it(self):
        read = mock.Mock()
        jobs, _ = self.run_check(lambda b: [self.raw(title="Tax Intern - Winter 2028 - Dallas", place="Dallas-TX")], read)
        self.assertEqual(scrape.settled(jobs[0]), "elsewhere")
        read.assert_not_called()

    def test_a_title_with_its_own_town_is_for_that_town(self):
        jobs, _ = self.run_check(lambda b: [self.raw(title="Audit Internship Ann Arbor (2099)")], lambda *_: dict(self.main_office(), places=["Ann Arbor, MI"]))
        self.assertEqual(scrape.settled(jobs[0]), "elsewhere")

    def test_title_that_turns_out_wrong_is_remembered_not_shown(self):
        jobs, _ = self.run_check(lambda b: [self.raw()], lambda *_: dict(self.detail(), title="Tax Intern Coordinator"))
        self.assertEqual(scrape.settled(jobs[0]), "elsewhere")

    def test_finance_role_needs_to_ask_for_accounting(self):
        def ask(text, title="Finance Intern"):
            jobs, _ = self.run_check(lambda b: [self.raw(title=title, place="Boston-MA")], lambda *_: {"places": ["Boston, MA"], "text": text})
            return scrape.settled(jobs[0])
        self.assertEqual(ask("Pursuing a degree in Finance or Accounting"), "near")
        self.assertEqual(ask("Pursuing a degree in Economics"), "elsewhere")
        self.assertEqual(ask("Pursuing a degree in Accounting", "Summer 2099 Internship"), "near")
        read = mock.Mock()
        self.run_check(lambda b: [self.raw(title="Finance Intern", place="Dallas-TX")], read)      # not worth a call
        read.assert_not_called()

    def test_whose_turn(self):
        def row(fails=0, **minutes):
            return dict({"ok": "", "tried": "", "fails": fails, "jobs": []}, **{k: scrape.stamp(scrape.now() - scrape.timedelta(minutes=m)) for k, m in minutes.items()})
        rows = {"never": row(), "old": row(tried=90, ok=90), "newer": row(tried=40, ok=40), "refused": row(1, tried=5, ok=300), "often": row(4, tried=100, ok=900)}
        self.assertEqual(sorted(rows, key=lambda k: scrape.turn(self.BOARD, rows[k]))[:3], ["never", "old", "newer"])
        self.assertEqual(sorted(("firm", "company"), key=lambda k: scrape.turn({"kind": k}, row(tried=60, ok=60))), ["firm", "company"])

    def test_how_often(self):
        def due(ats, minutes, kind="firm"):
            return scrape.due({"ats": ats, "kind": kind}, {"tried": scrape.stamp(scrape.now() - scrape.timedelta(minutes=minutes)), "jobs": []})
        self.assertEqual([due("lever", 10), due("lever", 10, "company"), due("lever", 60, "company")], [True, False, True])
        self.assertEqual([due("kpmg", 10), due("kpmg", 60), due("page", 60), due("page", 200)], [False, True, False, True])

    def test_employers_worth_asking(self):
        rows = [{"ats": "page", "kind": "firm", "name": "Takes", "board": "takes.test/jobs", "places": ["Braintree, MA"], "note": "Offers internships."},
                {"ats": "page", "kind": "firm", "name": "Watched", "board": "watched.test", "places": ["Quincy, MA"]},
                {"ats": "none", "kind": "firm", "name": "Unread", "places": ["Boston, MA", "Chicago, IL"], "url": "https://unread.test"},
                {"ats": "none", "kind": "firm", "name": "Until", "places": ["Dedham, MA"], "url": "https://until.test", "note": "Until January 9.", "takes": True, "until": "2027-01-09"}]
        found = scrape.worth_asking(rows, date(2027, 1, 9))
        self.assertEqual([(f["name"], f["takes"], f["url"]) for f in found],
                         [("Takes", True, "https://takes.test/jobs"), ("Unread", False, "https://unread.test"), ("Until", True, "https://until.test")])
        self.assertEqual(found[1]["spots"], {"boston": ["Boston, MA"], "chicago": ["Chicago, IL"]})
        self.assertEqual(len(scrape.worth_asking(rows, date(2027, 1, 10))), 2)

    def test_which_postings_get_opened(self):
        far = {"id": "1", "title": "Tax Intern", "topic": "accounting", "places": ["Dallas, TX"], "more": "/1"}
        fresh, lever, workday = {"1": scrape.stamp(scrape.now())}, {"ats": "greenhouse"}, {"ats": "workday"}
        self.assertTrue(scrape.worth_reading(far, lever, {}))                  # once, in case the text names an office nearby
        self.assertFalse(scrape.worth_reading(dict(far, read=True), lever, fresh))
        self.assertFalse(scrape.worth_reading(dict(far, topic="finance"), lever, {}))
        self.assertFalse(scrape.worth_reading(far, workday, {}))               # Workday's calls are better spent elsewhere
        self.assertTrue(scrape.worth_reading(dict(far, places=["Boston, MA"]), workday, {}))
        self.assertFalse(scrape.worth_reading(dict(far, abroad=True), lever, {}))

    def test_pay_is_for_the_office_nearby(self):
        job = {"title": "Audit Intern", "topic": "accounting", "places": ["New York City, NY", "Atlanta, GA", "Los Angeles, CA"], "states": ["CA", "GA", "NY"]}
        scrape.read_text(job, "California Range: $40 - $45 New York Range: $37 - $41 Georgia Range: $30 - $33")
        self.assertEqual(job["pay"], "$37–41/hr")

    def test_unwanted(self):
        job = {"kind": "firm", "url": "https://x.test", "seasons": ["Winter 2028"], "deadline": ""}
        day = date(2026, 12, 29)
        self.assertTrue(scrape.wanted(job, day))
        self.assertTrue(scrape.wanted(dict(job, deadline="2026-12-29"), day))
        self.assertFalse(scrape.wanted(dict(job, deadline="2026-12-28"), day))
        self.assertFalse(scrape.wanted(dict(job, abroad=True), day))
        self.assertFalse(scrape.wanted(dict(job, seasons=["Summer 2026"]), day))
        self.assertFalse(scrape.wanted(dict(job, url="javascript:alert(1)"), day))


class WholeRun(unittest.TestCase):
    """Both kinds of run, with made-up boards and a folder of their own."""
    text = "Graduating Dec 2099 – May 2100"

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.at = lambda *names: os.path.join(folder.name, *names)
        for name, value in dict(HERE=folder.name, JOBS=self.at("jobs.json"), STATUS=self.at("status.json"), STATE=self.at("state")).items():
            p = mock.patch.object(scrape, name, value)
            p.start()
            self.addCleanup(p.stop)
        scrape.save(self.at("boards.json"), [
            {"ats": "lever", "kind": "company", "name": "Quick Co", "board": "quick"}, {"ats": "lever", "kind": "company", "name": "Broken Co", "board": "broken"},
            {"ats": "workday", "kind": "firm", "name": "Slow Firm", "board": "slow.wd1/Site"}])

    def go(self, title="Tax Intern", **flags):
        def lever(board):
            if board["board"] == "broken":
                raise RuntimeError("Board answered 500")
            for n, place in enumerate(("Boston, MA", "Dallas, TX", "Boston, MA")):       # the third repeats the first
                yield {"id": str(n), "title": "Tax Intern Summer 2099", "url": "https://x.test/%d" % n, "places": [place], "text": self.text}

        def workday(board):
            yield {"id": "R1", "title": title, "url": "https://x.test/R1", "places": ["Hartford-CT"], "more": "/R1", "partial": True, "guess": True}
            yield {"id": "R2", "title": "Audit Intern", "url": "https://x.test/R2", "places": ["Boston-MA"], "more": "/R2", "partial": True, "guess": True}
        with mock.patch.dict(boards.READERS, lever=lever, workday=workday), mock.patch("builtins.print"), \
                mock.patch.dict(boards.DETAILS, workday=lambda b, more: {"places": ["Hartford" if more == "/R1" else "Boston"], "one_place": True, "text": "x"}), \
                mock.patch.object(boards, "workday_feed", lambda *_: None), mock.patch.object(boards, "workday_queue", boards.Queue(0, 50)):
            scrape.run(SimpleNamespace(**dict(dict(workday=False, all=False, only=None), **flags)))
        return scrape.load(scrape.JOBS, {}).get("jobs"), scrape.load(scrape.STATUS, {})

    def test_the_two_runs_share_one_list(self):
        jobs, status = self.go()
        self.assertEqual([(j["company"], j["spots"]) for j in jobs], [("Quick Co", {"boston": ["Boston, MA"]})])
        self.assertEqual(status["boards"]["lever/broken"]["error"], "Board answered 500")
        self.assertEqual((status["boards"]["workday/slow.wd1/Site"]["ok"], status["maybe"]), ("", []))

        jobs, _ = self.go(workday=True)                 # leaves the site's files for the next quick run
        self.assertEqual(len(jobs), 1)
        jobs, status = self.go()
        self.assertEqual(sorted(j["company"] for j in jobs), ["Quick Co", "Slow Firm"])
        self.assertEqual([(m["company"], m["places"]) for m in status["maybe"]], [("Slow Firm", ["Hartford, CT"])])
        self.assertTrue(status["boards"]["workday/slow.wd1/Site"]["ok"])

    def test_the_same_job_posted_once_per_town_is_not_hiding_offices(self):
        self.go(workday=True, title="Audit Intern")
        self.assertEqual(self.go(title="Audit Intern")[1]["maybe"], [])

    def test_a_posting_elsewhere_that_names_an_office_here_might_count(self):
        self.text = "You can commute to our Dallas, TX or Waltham, MA office."
        self.assertEqual([(m["company"], m["places"]) for m in self.go()[1]["maybe"]], [("Quick Co", ["Dallas, TX"])])

    def test_losing_the_memory_loses_nothing_published(self):
        self.go(workday=True)
        before, _ = self.go()
        for name in ("quick", "workday"):
            os.remove(self.at("state", name + ".json"))
        after, _ = self.go()
        self.assertEqual(before, after)

    def test_list_is_only_written_when_it_changes(self):
        self.go()
        os.utime(scrape.JOBS, (1, 1))
        self.go()
        self.assertEqual(os.stat(scrape.JOBS).st_mtime, 1)

    def test_an_employer_that_is_removed_takes_its_postings_along(self):
        self.go()
        scrape.save(self.at("boards.json"), scrape.load(self.at("boards.json"), [])[1:] + [{"ats": "lever", "kind": "company", "name": "New Co", "board": "new"}])
        jobs, _ = self.go()
        self.assertEqual({j["company"] for j in jobs}, {"New Co"})


if __name__ == "__main__":
    unittest.main()
