"""python3 -m unittest discover scraper"""
import gzip
import html
import io
import json
import os
import sys
import tempfile
import time
import unittest
import urllib.error
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import mock

from concurrent.futures import ThreadPoolExecutor as real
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
        for title in ("Summer 2027 Intern, Abandoned and Unclaimed Property Consulting", "Credits & Incentives Intern", "Cost Segregation Intern"):
            self.assertEqual((parse.is_match(title, "firm"), parse.fields(title, "firm")), (True, ["Tax"]), title)
        self.assertFalse(parse.is_match("Cybersecurity Intern (Summer 2027)", "firm"))
        self.assertFalse(parse.is_match("Resource Management Intern", "firm"))
        self.assertFalse(parse.is_match("2027 Business Technology Advisory Consulting Intern", "firm"))

    def test_a_co_op_without_its_hyphen(self):
        for title in ("Accounting Co op", "Co op, IT SOX and Audit", "Tax Co Op Fall 2099", boards.title_from_path("/job/Quincy-MA/Co-op--Internal-Audit_R1"), boards.words_of("fall-2099-accounting-co-op")):
            self.assertTrue(parse.is_match(title, "company"), title)
        for title in ("Audit Co-operative Banks", "Tax Co Op Manager", "Accounting Co Operations Lead"):
            self.assertFalse(parse.is_match(title, "company"), title)
        self.assertTrue(boards.STUDENT.search("Co Op (Fixed Term)") and boards.STUDENT.search("Co-ops"))

    def test_a_summer_student_is_an_intern(self):
        for title in ("Summer Student - Derivatives Accounting", "Tax Summer Students 2099"):
            self.assertTrue(parse.is_match(title, "company") and not parse.is_short(title), title)
        self.assertFalse(parse.is_match("Student Accounts Representative, Summer", "company"))

    def test_law_student_roles_are_not_accounting(self):
        for title in ("Boston - Tax JD - Intern - Summer 2027", "Tax LLM Intern", "Tax Law Internship"):
            self.assertFalse(parse.is_match(title, "firm"), title)
        self.assertTrue(parse.is_match("Boston - Tax - Intern - Summer 2027", "firm"))

    def test_what_public_employers_call_an_intern(self):
        for title in ("Student Trainee (Financial Auditor)", "Student Cooperative - Office of Audit", "Tax Audit Intern", "Accounting College Aide", "Student Trainee (Internal Revenue Agent)"):
            self.assertEqual(parse.topic(title, "company"), "accounting", title)
        self.assertEqual(parse.fields("Student Trainee (Internal Revenue Agent)"), ["Tax"])
        self.assertEqual((parse.topic("Payroll College Aide", "company"), parse.topic("W2 and FICA Unit College Aide", "company"), parse.topic("Internal Revenue Agent", "company")), ("accounting", "accounting", ""))

    def test_a_program_that_only_has_the_employers_name(self):
        for title, name in (("Summer 2027 FOX Corporation Internship Program - New York, NY", "FOX"), ("2027 Graham Capital Summer Internship – CT / NYC", "Graham Capital Management"), ("Bank of America Summer Internship", "Bank of America"),
                            ("Internship at Acme (Boston)", "Acme"), ("Summer Internship Program", "T.G. Gallagher"), ("2027 Summer Intern (HYBRID)", "Acme")):
            self.assertTrue(parse.only_names(title, name), title)
        for title, name in (("2027 Summer Internship - Investment Services", "Point72"), ("FOX News Production Internship", "FOX"), ("Sales Intern - Boston", "Sale"), ("FOX Careers", "FOX"), ("Marketing Intern", "Acme")):
            self.assertFalse(parse.only_names(title, name), title)

    def test_a_few_days_at_a_firm_are_not_an_internship(self):
        for title in ("2027 Expo - Summer Student Leadership Program", "Tour de Firm Leadership Program 2027", "Summer Leadership Academy"):
            self.assertTrue(parse.is_short(title), title)
        for title in ("2027 Summer Leadership Internship", "Tax Intern", "2027 Summer Analyst, Corporate Accounting", "Accounting College Aide", "Tax Manager"):
            self.assertFalse(parse.is_short(title), title)

    def test_returnships_are_not_internships(self):
        self.assertFalse(parse.is_match("2027 | Americas | Returnship Program | Dallas | Internal Audit | Seasonal Intern", "company"))

    def test_finance_roles_are_kept_apart(self):
        for title in ("Finance Intern", "Summer 2027: Category Finance Intern (May through August)", "2027 Summer Finance Internships",
                      "FP&A Intern", "Corporate Treasury Operations Intern (Summer 2027)", "Fund Operations Co-op"):
            self.assertEqual(parse.topic(title, "company"), "finance", title)
            self.assertEqual(parse.fields(title), ["Finance"], title)
        for title in ("Corporate Financial Planning & Analysis Intern", "FP A Intern", "Commercial Credit Admin Intern", "Shared Services Intern", "AP Analyst Intern", "Intern, Billing", "Summer Financial Analyst", "Data & Digital Finance Business Partner Intern",
                      "Royalties Intern", "Entity Risk Management Summer Intern", "Product Control Analyst Co-op", "Regulatory Reporting Intern"):
            self.assertEqual(parse.topic(title, "company"), "finance", title)
        self.assertEqual(parse.topic("Finance & Accounting Intern", "company"), "accounting")
        # At an accounting firm, investment banking is a finance internship as well. It is listed if it asks for accounting students.
        title = "Consultative Offerings - Investment Banking Summer Analyst - Corporate Finance"
        self.assertEqual((parse.topic(title, "firm"), parse.topic(title, "company"), parse.fields(title, "firm")), ("finance", "", ["Finance"]))
        self.assertEqual((parse.topic("Restructuring Intern", "firm"), parse.fields("Restructuring Intern", "firm")), ("finance", ["Finance"]))
        self.assertEqual((parse.topic("Intern, Assurance & Advisory Services", "company"), parse.topic("Mission Assurance Intern", "company")), ("accounting", ""))
        for title in ("Commercial Banking Intern", "Financial Planning Intern", "Product Intern", "Business Development Intern", "Finance Manager", "Financial Advisor Intern", "Financial Engineering Intern", "MBA Finance Intern", "Marketing Intern",
                      "Summer Analyst - Corporate Finance Advisory", "Finance Data Science Intern", "Summer Investment Banking Analyst", "Financial Analyst",
                      "Summer Analyst, Engineering - Salt Lake City"):
            self.assertEqual(parse.topic(title, "company"), "", title)
        self.assertEqual((parse.topic("SALT Intern, Salt Lake City", "company"), parse.fields("SALT Intern")), ("accounting", ["Tax"]))      # state and local tax

    def test_asks_for_accounting_students(self):
        for text in ("Pursuing a Bachelor's degree in Finance, Accounting or a related field", "Majoring in Finance or Accounting",
                     "Basic knowledge of accounting principles", "An Accounting or Finance major", "Get hands-on accounting experience", "Help to keep fund accounting records",
                     "Pursuing a bachelor's degree in a business-related field (e.g., Accounting, Finance, Economics)"):
            self.assertTrue(parse.wants_accounting(text), text)
        for text in ("You will sit near the accounting team. Pursuing a degree in Finance.", "Studying engineering", "",
                     "Reconcile campaign results and help with month-end close."):
            self.assertFalse(parse.wants_accounting(text), text)
        for text in ("Prepare journal entries, account reconciliations and accruals.",                                     # accounting in all but name
                     "Reconcile purchase price variances and take part in month-end closing."):
            self.assertTrue(parse.wants_accounting(text), text)

    def test_asks_for_accounting_students_bullet_by_bullet(self):
        apart = "<li>Work with the accounting team on its monthly reports</li><li>Pursuing a bachelor's degree in Finance, Economics or Mathematics</li>"
        self.assertFalse(parse.wants_accounting(apart))
        self.assertFalse(parse.wants_accounting("Work with the accounting team on its monthly reports\nPursuing a bachelor's degree in Finance or Economics"))
        for text in ("<p>Pursuing a bachelor's degree in one of these:</p><ul><li>Finance</li><li>Accounting</li></ul>", "&lt;li&gt;Pursuing a degree in Finance or Accounting&lt;/li&gt;",
                     "<p>You are working toward a degree in finance or\naccounting</p>"):
            self.assertTrue(parse.wants_accounting(text), text)

    def test_the_work_a_description_is_about(self):
        text = "<p>You will prepare tax returns.</p><li>Audit procedures for clients</li>"
        self.assertEqual((parse.work(text, "plain"), parse.work(text, "finance"), parse.work("Join us.", "plain")), (["Tax", "Audit"], ["Tax"], []))
        self.assertEqual(parse.work("Reconcile accounts, post journal entries and help with month-end close.", "finance"), ["Accounting"])
        self.assertEqual(parse.fields("Summer 2028 Internship", "firm", ["Tax", "Audit"]), ["Tax", "Audit"])
        self.assertEqual(parse.fields("Accounting Intern", "firm", ["Tax"]), ["Tax", "Accounting"])
        self.assertEqual(parse.fields("Finance Intern", "company", ["Accounting"]), ["Accounting", "Finance"])
        for title, kind in (("Tax Intern", "firm"), ("Accounting Intern", "company")):              # these say it themselves
            self.assertEqual(parse.fields(title, kind, ["Audit"]), parse.fields(title, kind), title)

    def test_a_firms_plain_titles_need_a_closer_look(self):
        for title in ("Fall 2027 Co-op", "Summer 2028 Internship", "2027 Internship", "Winter Internship Program 2028 - Boston, MA", "Summer 2027 Intern (New York City)"):
            self.assertEqual((parse.topic(title, "firm"), parse.fields(title, "firm"), parse.fields(title, "company")), ("plain", ["Accounting"], ["Finance"]), title)
        for title in ("Summer 2027 Corporate Internship", "Business Operations & Corporate Functions Co-op Opportunities", "Undergraduate Intern"):
            self.assertEqual((parse.topic(title, "firm"), parse.topic(title, "company")), ("", "plain"), title)
        self.assertEqual(parse.topic("Technology Intern Summer 2027", "firm"), "")
        self.assertEqual(parse.topic("Transfer Pricing Intern", "firm"), "accounting")

    def test_an_employer_whose_titles_never_say_it(self):
        self.assertEqual([parse.topic("BRI Intern", "company", wide) for wide in (False, True)], ["", "plain"])
        self.assertEqual([parse.topic(t, "company", True) for t in ("Tax Intern", "Finance Intern", "Tax Manager", "Tax JD Intern")], ["accounting", "finance", "", ""])
        self.assertEqual(parse.fields("BRI Intern", "company", ["Audit"], True), ["Audit", "Finance"])

    def test_fields(self):
        self.assertEqual(parse.fields("Summer 2027/Winter 2028 Tax or Audit Internship"), ["Tax", "Audit"])
        self.assertEqual(parse.fields("Finance/Accounting Intern"), ["Accounting", "Finance"])
        self.assertEqual(parse.fields("M&A Advisory Internship"), ["Advisory"])
        self.assertEqual((parse.fields("Risk & Audit Intern", "firm"), parse.fields("Risk & Audit Intern")), (["Audit", "Advisory"], ["Audit"]))      # a company's own risk team advises nobody
        self.assertEqual((parse.fields("Risk Intern", "firm"), parse.fields("A/P A/R Intern")), (["Advisory"], ["Accounting"]))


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
        self.check("Winter 2026-2027 Tax Internship", "Winter 2027")
        self.check("Tax Intern, 2026/27 Winter", "Winter 2027")
        self.check("Fall 2026-2027 Audit Co-op", "Fall 2026")

    def test_description_ignores_graduation_dates(self):
        text = "Must graduate between Spring 2028 and Fall 2028. This is a Summer 2027 internship in our tax group."
        self.assertEqual(parse.seasons("Tax Intern", text), ["Summer 2027"])
        self.assertEqual(parse.seasons("Tax Intern", "Expected graduation Spring 2028."), [])
        self.assertEqual(parse.seasons("Accounting Intern", "Pay is $24/hr for Summer 2027."), ["Summer 2027"])
        self.assertEqual(parse.seasons("Accounting Intern", "Runs from June 7, 2027 through August 13, 2027."), ["Summer 2027"])
        self.assertEqual(parse.seasons("Tax Intern", "January - April 2028, 40 hours a week"), ["Winter 2028"])

    def test_start_dates(self):
        for text, want in (("The start date will be Thursday, June 3, 2027", ["Summer 2027"]), ("The anticipated duration of this co-op is July 5, 2027 - December 17, 2027.", ["Fall 2027"]),
                           ("Our program is 10 weeks, beginning on Tuesday, June 1, 2027.", ["Summer 2027"]), ("You will start on January 19, 2027.", ["Spring 2027"]),
                           ("We review applications starting September 1, 2026.", []), ("Applications open. Interviews begin September 8, 2026.", []),
                           ("You must have started a degree and graduate by June 1, 2028.", []), ("Our fiscal year begins January 1, 2027.", []),
                           ("Candidates may apply through August 31, 2026.", []), ("We take applications from June through August 2026.", []),
                           ("The program runs May through August 2027.", ["Summer 2027"]), ("Able to work full-time (40 hours a week) during the internship (June 7 - August 13, 2027)", ["Summer 2027"]),
                           ("Full-time offers begin September 1, 2027.", []), ("This full-time internship starts on June 7, 2027.", ["Summer 2027"]), ("Graduating between May 2027 and August 2028", []), ("Winter 2026-2027 internship, 20 hours a week.", ["Winter 2027"])):
            self.assertEqual(parse.seasons("Accounting Intern", text), want, text)
        text = "Read before applying: all interns are required to begin in person on June 7, 2027."
        self.assertEqual(parse.seasons("Accounting Intern", text, "2026-12-18"), ["Summer 2027"])
        self.assertEqual(parse.seasons("Accounting Intern", "How to apply: begin on September 1, 2026.", "2026-08-26"), [])

    def test_a_summer_without_a_year_is_the_next_one(self):
        now = date(2026, 12, 29)
        for title, text, posted in (("Summer Intern, Finance", "Join us.", "2026-12-07"), ("Tax Intern", "This onsite summer internship is paid.", "2027-02-01"),
                                    ("Tax Audit Intern", "Full-time from June - August.", "2026-12-16")):
            self.assertEqual(parse.seasons(title, text, posted, now), ["Summer 2027"], text)
        for title, text, posted in (("Summer Intern", "Join us.", ""), ("Summer Intern", "Join us.", "2026-06-05"), ("Tax Intern", "We take summer interns and a fall co-op.", "2026-12-07"),
                                    ("Accounting Intern", "We offer a paid summer internship.", "2025-09-15")):               # still up long after that summer
            self.assertEqual(parse.seasons(title, text, posted, now), [], text)
        self.assertEqual(parse.seasons("2028 Tax Intern", "Our summer internship", "2026-12-07", now), ["Summer 2028"])
        for text in ("Our summer internship and our winter internship", "Join us for the spring semester or for a summer internship"):
            self.assertEqual(parse.seasons("2028 Tax Intern", text, "2026-12-07", now), ["2028"], text)

    def test_other_seasons_without_a_year(self):
        now = date(2026, 12, 29)
        for title, text, posted, want in (("Winter Tax Intern", "Good interns are asked back for our summer internship.", "2026-12-07", ["Winter 2027"]),
                                          ("Private Tax - Winter Intern", "We also have a June - August program.", "2026-11-02", ["Winter 2027"]),
                                          ("Fall Accounting Intern", "Join us.", "2027-03-01", ["Fall 2027"]), ("Fall Accounting Intern", "Join us.", "2026-12-07", []),
                                          ("Winter Tax Intern", "Join us.", "2025-11-02", []), ("Winter Tax Intern", "Join us.", "", []), ("Winter/Spring Tax Intern", "Join us.", "2026-12-07", []),
                                          ("Memorial Internship", "Our 2027 Summer Student Program is open. You are a junior or senior as of fall 2027.", "2026-12-29", ["Summer 2027"]),
                                          ("Memorial Internship", "Read about our 2026 Summer Student Program.", "2026-12-29", []),
                                          ("2028 Tax Intern", "Read about our 2027 Winter Internship Program.", "2026-12-29", ["2028"]), ("2028 Tax Intern", "Our 2028 Winter Internship Program", "2026-12-29", ["Winter 2028"]),
                                          ("Audit Intern", "DURATION: May 17th – August 13th", "2026-11-18", ["Summer 2027"])):
            self.assertEqual(parse.seasons(title, text, posted, now), want, (title, text))

    def test_more_ways_to_say_when(self):
        for title, want in (("Tax Intern - Busy Season 2027", ["Winter 2027"]), ("Finance Intern - January 2027", ["Spring 2027"]), ("Audit Intern, June - August 2027", ["Summer 2027"]),
                            ("Co-op (July - December 2027), Finance", ["Fall 2027"]), ("Tax Intern (January - April 2028)", ["Winter 2028"]), ("Accounting Intern (Graduating May 2028)", ["2028"])):
            self.assertEqual(parse.seasons(title), want, title)
        for text, want in (("You will help during busy season 2027.", ["Winter 2027"]), ("Someone will be in touch with details in Spring 2027.", []), ("The internship may continue through summer 2027.", []),
                           ("You may work with us in May. The office moves in 2027.", []), ("Applications are reviewed June to August 2027.", [])):
            self.assertEqual(parse.seasons("Tax Intern", text), want, text)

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
                ("HOUSTON, TX", ("Houston, TX", "TX")), ("Remote", ("Remote", "")), ("Remote - United States", ("Remote", "")), ("Work@Home, GA", ("Remote, GA", "GA")),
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
        for text in ("Newton Office", "Branch | Newton", "Example Bank - Newton"):
            self.assertEqual(parse.place(text, {"Newton": "MA"}), ("Newton, MA", "MA"), text)
        for text in ("Central Library", "BPL - Central Library"):                                       # a building
            self.assertEqual(parse.place(text, {"Central Library": "Brooklyn, NY"}), ("Brooklyn, NY", "NY"), text)
        self.assertEqual(parse.city_in_title("Finance Intern, Central Library", {"Central Library": "Brooklyn, NY"}), ("Brooklyn, NY", "NY"))
        self.assertEqual([parse.place(text, {"Newton": "MA"})[1] for text in ("London Office", "Newtonville", "Newton, Kansas")], ["XX", "", "KS"])
        self.assertEqual(parse.city_in_title("Audit/Tax Internship Lansing (2027)", {"Lansing": "MI"}), ("Lansing, MI", "MI"))
        self.assertEqual(parse.city_in_title("Audit/Tax Internship Orlando (2027)"), ("Orlando, FL", "FL"))
        self.assertEqual(parse.city_in_title("Tax Intern"), ("", ""))

    def test_state_in_title(self):
        self.assertEqual(parse.state_in_title("Tax Intern - Winter 2028 - Akron/Canton, OH"), "OH")
        self.assertEqual(parse.state_in_title("Tax Intern, Core Tax"), "")

    def test_abroad(self):
        for text in ("Milano", "Zürich", "Genève", "Toronto, Ontario, Canada", "Bogota, Colombia", "Warsaw, Poland", "London, United Kingdom"):
            self.assertEqual(parse.place(text)[1], "XX", text)


    def test_offices_named_in_the_text(self):
        for text, want in (
                ("Ability to commute to our North Bethesda, MD; Waltham, MA; or Lexington, KY office at least 3 days a week", ["North Bethesda, MD", "Waltham, MA", "Lexington, KY"]),
                ("This role is based in one of our Boston, Chicago or Dallas offices.", ["Boston", "Chicago", "Dallas"]),
                ("This role is based in our Menlo Park, CA office", []),                    # the list already says so
                ("Primary Location of Employment : Houston, TX, Princeton, NJ, Lehi UT, Boston MA Based on placement, the schedule is hybrid", ["Houston, TX", "Princeton, NJ", "Lehi, UT", "Boston, MA"]),
                ("Location: Houston, TX, US, 77010 Company: Example", []), ("Location: Boston, MA (Hybrid)", []),
                ("We have offices in Boston, New York and Chicago. Work with our Tax office.", []),
                ("We serve clients through our offices in Boston and Chicago.", [])):
            self.assertEqual(parse.offices(text), want, text)
        for text, want in (("This position is in-person based out of our New Jersey office.", "New Jersey"), ("This role is based in our New York, NY office", "New York, NY"),
                           ("Based at our global headquarters", ""), ("Work with teams based in our Boston and Chicago offices", ""), ("We serve clients from our New Jersey office.", "")):
            self.assertEqual(parse.office(text), want, text)
        for text, want in (("RATE: $26 LOCATION: New York City, NY DURATION: May 17th", "New York City, NY"), ("Location: Remote", ""), ("Our location: a short walk from Boston, MA", "")):
            self.assertEqual(parse.location(text), want, text)


class FromHome(unittest.TestCase):
    def test_a_place_that_names_the_whole_country(self):
        for place in ("US - Remote (Any Location)", "Remote - United States", "Remote, USA", "United States", "United States (Remote)", "US Remote", "Work@Home USA", "Remote (U.S.)", "USA - Remote Worker",
                      "Home Based - United States", "Remote Nationwide", "Anywhere in the US (Remote)"):
            self.assertTrue(parse.nationwide(place), place)
        for place in ("Remote", "Any Location", "Remote - Pennsylvania", "US-PA-Remote", "Remote - East Coast US", "Austin, TX, United States", "New York, NY, USA", "Remote, Canada", "Remote - CA, US", "US Bank Tower", ""):
            self.assertFalse(parse.nationwide(place), place)

    def test_tied_to_some_states_or_an_office(self):
        for text in ("Candidates must reside in one of the following states: AL, AZ, CO.", "You must live in Ohio.", "This role is remote but within 50 miles of our Dallas office.", "Must be within commuting distance.",
                     "Open to residents of Wisconsin only", "This position is remote and open to people in the following states: WI, CO, TX", "We are hiring in select states only.", "Remote in these locations: Ohio, Kentucky"):
            self.assertTrue(parse.tied(text), text)
        for text in ("You must reside in the United States.", "Must be located in the U.S. to apply", "This is a remote position.", "Work within a team in these areas: tax, audit", "Prepare certain state tax returns and these state filings.",
                     "Help with tax filings in certain states.", "For candidates located in New York, the pay range is $20 to $30.", "Applicants in certain states may see a different salary."):
            self.assertFalse(parse.tied(text), text)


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
                ("a $500 referral bonus and $20 - $30 million deals", ""), ("no numbers", ""),
                ("Pay is $25/hour and 40 hours per week.", "$25/hr"), ("$20 - $24 per hour, 35 to 40 hours", "$20–24/hr"),
                ("Pay range: $800 - $1,000 per week", "$800–1,000/wk"), ("Monthly salary: $4,500 - $5,500", "$4,500–5,500/mo"),
                ("Interns get a bi-weekly stipend of $1,600.", ""), ("Interns get a weekly stipend of $800.", "$800/wk"),
                ("Anticipated weekly base salary range $1,000-2,000", "$1,000–2,000/wk"), ("$1,000 to 2,000 per week", "$1,000–2,000/wk"), ("Weekly pay is $900 and 40 hours", "$900/wk")):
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
        self.assertEqual(parse.pay("DURATION: June 7th – August 13th RATE: $26 RESPONSIBILITIES: Assist", ["NY"]), "$26/hr")
        self.assertEqual(parse.pay("The anticipated base gross salary in Chicago, IL is $1,850.00 per week."), "$1,850/wk")
        self.assertEqual(parse.pay("The expected monthly base salary for this position is $5,500. The applicable annual base salary is"), "$5,500/mo")
        for text in ("A monthly transit benefit of $315 and $3 per month", "Interns from afar get a monthly housing allowance of $2,000."):
            self.assertEqual(parse.pay(text), "", text)
        self.assertEqual(parse.pay("You pay $25 for parking. The cost of our rate card is $40."), "")

    def test_unusual_forms(self):
        for text, want in (("Pay Range: 20.70 - 25.30", "$20.70–25.30/hr"), ("Salary: $17.00 Pay Type: Hourly", "$17/hr"), ("Rate: $17.50/per hour", "$17.50/hr"),
                           ("This is an unpaid internship.", "Unpaid"), ("The internship is unpaid.", "Unpaid"), ("This is not an unpaid internship.", ""), ("Employees get unpaid leave.", ""),
                           ("Our internships are unpaid.", "Unpaid"), ("Some internships are unpaid.", ""), ("Salary Range From $0 to $0 Hourly", "Unpaid"), ("We offer paid and unpaid internships.", ""),
                           ("Unpaid internship, with a stipend. Pay is $20 per hour.", "$20/hr")):
            self.assertEqual(parse.pay(text), want, text)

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
                ("must graduate by May 2028", "May 2028 or earlier"), ("graduating before December 2029", "Dec 2029 or earlier"), ("graduation in June 2029 or earlier", "Jun 2029 or earlier"),
                ("graduating in 2027 or later", "2027 or later"), ("If you graduate by May 2027, you can start full-time.", ""),
                ("rising junior (graduating 2029) or senior (graduating 2028)", "2028 – 2029"), ("You are a Spring 2028 graduate of a four-year college.", "Spring 2028"), ("Summer 2027 Graduate Intern", ""),
                ("graduate students welcome. The program runs June 2027 to August 2027", ""), ("", "")):
            self.assertEqual(parse.graduation(text), want, text)

    def test_range(self):
        for text, want in (("Dec 2027 – Sep 2028", ["2027-12", "2028-09"]), ("Dec 2027 or later", ["2027-12", ""]), ("", []),
                           ("Spring 2028 or later", ["2028-03", ""]), ("Winter 2027", ["2027-01", "2027-12"]), ("Winter 2027 or Summer 2028", ["2027-12", "2028-09"]),
                           ("Spring 2028", ["2028-03", "2028-06"]), ("2027 – 2029", ["2027-01", "2029-12"]), ("2028", ["2028-01", "2028-12"]),
                           ("Jun 2029 or earlier", ["", "2029-06"]), ("2027 or later", ["2027-01", ""])):
            self.assertEqual(parse.graduation_range(text), want, text)

    def test_gpa(self):
        for text, want in (("GPA of 3.0 or higher", "3.0 or higher"), ("minimum GPA: 3.20", "3.2 or higher"), ("a 3.25 minimum GPA", "3.25 or higher"),
                           ("Preferred GPA of 3.0 or above", "3.0 preferred"), ("3.5 GPA preferred", "3.5 preferred"), ("GPA: 3.0 (3.5 preferred)", "3.0 or higher"),
                           ("Minimum GPA of 3.0 required, 3.5 preferred", "3.0 or higher"), ("at least a 3.3 on a 4.0 scale cumulative GPA", "3.3 or higher"),
                           ("Bachelor's degree. 3.0 GPA. Preferred skills: Excel", "3.0 or higher"), ("No GPA is needed", ""), ("", ""),
                           ("<li>Minimum 3.0 GPA</li><li>Preferred: two years of Excel</li>", "3.0 or higher"), ("Interns typically have a GPA of 3.5 or above", "3.5 preferred")):
            self.assertEqual(parse.gpa(text), want, text)


class Terms(unittest.TestCase):
    """What else a posting says about who may apply, and about days and hours."""

    def check(self, read, *pairs):
        for text, want in pairs:
            self.assertEqual(read(text), want, text)

    def test_setting(self):
        self.check(parse.setting, ("You will be in the office 3 days a week.", "3 days in the office"), ("Hybrid: three days per week in our Boston office", "3 days in the office"),
                   ("Able to work from our Chelsea office 1-2 days a week.", "1–2 days in the office"), ("On-site five days a week", "On-site"), ("1 day a week in the office", "1 day in the office"),
                   ("This is a hybrid role.", "Hybrid"), ("#LI-Hybrid", "Hybrid"), ("This role is fully in person.", "On-site"), ("The position is on-site.", "On-site"),
                   ("Work Schedule: This is an onsite role with a 40-hour week.", "On-site"),
                   ("The format of this placement is remote. Students telecommute.", "Remote"), ("This is a fully remote internship.", "Remote"), ("The internship is 100% remote.", "Remote"), ("#LI-Remote", "Remote"),
                   ("Format: On-site; Full-time and part-time opportunities", "On-site"), ("Work arrangement: Remote", "Remote"), ("Work Arrangement: Hybrid (in-office and remote work)", "Hybrid"),
                   ("Coinbase is a remote-first, but not remote-only company.", ""), ("The internship will be at least partially remote.", ""), ("This position is remote-friendly.", ""),
                   ("The role is not eligible for remote work.", ""), ("Some positions may be open to remote or hybrid work.", ""),
                   ("Some roles may be hybrid.", ""), ("You may work from home 2 days a week.", ""), ("We build hybrid vehicles.", ""), ("Join us.", ""))

    def test_hours(self):
        self.check(parse.hours, ("Work 20-40 hours per week.", "20–40 hours a week"), ("Approximately 20 hours a week", "20 hours a week"), ("40 hours per week", "40 hours a week"),
                   ("Work Schedule: Full-time, 37.5 hours per week", "37.5 hours a week"), ("Must be able to work a full-time, 40-hour-per-week schedule", "40 hours a week"),
                   ("An onsite role with a mandatory 40-hour work week", "40 hours a week"), ("Schedule: Full-time Internship: Monday to Thursday (~32 hours)", "32 hours a week"),
                   ("Workweek Mon-Fri Hours Per Week 35 Workday From 8 AM", "35 hours a week"), ("Hours Per Week 20. Able to work 10 to 20 hours per week.", "10–20 hours a week"),
                   ("Interns work 50-55 hours per week in the busy season.", "50–55 hours a week"),
                   ("Available for the full term, at least 20 hours per week", "20+ hours a week"), ("You may work up to 20 hours per week.", "Up to 20 hours a week"),
                   ("Up to 17 1/2 hours weekly when class is in session/Up to 35 hours weekly when it is not", ""),
                   ("Full-time in summer, 40 hours per week. 16 hours per week in the school year.", ""), ("A year-round paid internship. 16 hours per week.", "Year-round"),
                   ("The program lasts for up to one year.", "Year-round"), ("This is a part-time internship.", "Part-time"), ("Part-time internship, full-time in summer", ""),
                   ("This is a full-time internship (5 days per week).", "Full-time"), ("This is a full-time, 10-week internship.", "Full-time"), ("Interns can be part-time or full-time.", "Full-time or part-time"),
                   ("Full-Time: a minimum of 30 hours a week. Part-Time: a minimum of 20 hours and up to 29 hours per week.", "Full-time or part-time"),
                   ("Some may require work hours that exceed the standard 40-hour work week.", ""), ("Strong interns receive full-time offers.", ""), ("The internship may lead to full-time employment.", ""),
                   ("Full-time interns are eligible for benefits.", ""), ("Benefits go to interns scheduled to work a minimum of 30 hours per week.", ""),
                   ("Employees who work 20 hours per week are eligible for benefits.", ""), ("Join us.", ""))

    def test_visa(self):
        self.check(parse.visa, ("We do not sponsor visas for this position.", "No visa sponsorship"), ("Must be authorized to work in the U.S. without sponsorship.", "No visa sponsorship"),
                   ("Interns aren't eligible for U.S. visa sponsorship.", "No visa sponsorship"), ("Must be a U.S. citizen or permanent resident.", "US citizens and permanent residents only"),
                   ("This role requires permanent authorization to work in the U.S. (i.e., U.S. citizen or permanent resident).", "US citizens and permanent residents only"),
                   ("You must be a United States citizen.", "US citizens only"), ("Must be a U.S. citizen or otherwise authorized to work.", ""), ("We sponsor local events.", ""), ("Visa sponsorship is available.", ""))

    def test_standing(self):
        self.check(parse.standing, ("We welcome rising seniors.", "Rising senior"), ("rising junior (graduating 2029) or senior (graduating 2028)", "Rising junior or senior"),
                   ("Current undergraduate student (sophomore or junior status)", "Sophomore or junior"), ("A junior or senior majoring in accounting", "Junior or senior"),
                   ("Undergraduate (Junior/Senior) or Graduate student", "Junior or above"), ("You must be a junior in college to apply.", "Junior"), ("Sophomore standing or higher", "Sophomore or above"), ("Minimum Sophomore standing required, Junior or Senior standing preferred.", "Sophomore or above"),
                   ("Ideal candidates are rising seniors.", ""), ("Ideal qualifications: must be a rising junior or rising senior.", "Rising junior or senior"),
                   ("Have completed two years of college (rising juniors do qualify)", ""),
                   ("Work with junior and senior staff.", ""), ("90 credit hours completed", "90 credits or more"), ("Completed at least 60 credits", "60 credits or more"),
                   ("Completed at least 15 credits of accounting", ""), ("Reports to the Senior Director", ""), ("Join us.", ""))


class Deadline(unittest.TestCase):
    def test_formats(self):
        for text, want in (
                ("Applications are due January 8, 2027.", "2027-01-08"), ("The application deadline is January 15th, 2027", "2027-01-15"),
                ("Please apply by 1/31/2027", "2027-01-31"), ("Applications will be accepted through Jan 4, 2027", "2027-01-04"),
                ("The internship runs from June 7, 2027 to August 13, 2027", ""), ("Apply now", ""), ("deadline: 2/30/2027", ""),
                ("Priority deadline: October 1, 2026. We read applications as they come in.", ""),
                ("Apply by January 5, 2027 for full consideration. Applications close January 31, 2027.", "2027-01-31"),
                ("Round one applications are due October 1, 2026. Round two applications are due January 15, 2027.", "2027-01-15"),
                ("The deadline was extended from January 5, 2027 to January 31, 2027.", "2027-01-31")):
            self.assertEqual(parse.deadline(text), want, text)

    def test_dates_in_every_form(self):
        for value, want in (("2026-12-01T09:30:00-05:00", "2026-12-01"), ("2026-12-01", "2026-12-01"), (1796083200, "2026-12-01"), (1796083200000, "2026-12-01"), ("Dec 1, 2026", "2026-12-01"),
                            ("December 1, 2026", "2026-12-01"), ("1 Dec 2026", "2026-12-01"), ("12/1/2026", "2026-12-01"), ("12/01/26", "2026-12-01"), ("Tue Dec 01 02:00:00 UTC 2026", "2026-12-01"),
                            ("0000-00-00", ""), ("0001-01-01T00:00:00", ""), ("1/1/0001", ""), ("1970-01-01", ""), (0, ""), ("2126-12-25T11:32:48+00:00", ""), ("2026-02-30", ""), ("Open until filled", ""), (None, "")):
            self.assertEqual(boards.day(value), want, value)

    def test_the_last_day_to_apply(self):
        for value, want in (("2027-01-01T03:00:00-05:00", "2026-12-31"), ("2027-01-01T04:59:00Z", "2026-12-31"), ("2027-01-15T23:59:00-05:00", "2027-01-15"), ("2027-01-15T12:00:00-05:00", "2027-01-15"),
                            ("2027-01-15T00:00:00Z", "2027-01-15"), ("2027-01-15", "2027-01-15"), ("2027-02-30T10:00:00Z", ""), ("", ""), (None, "")):
            self.assertEqual(boards.last_day(value), want, value)
        self.assertEqual((boards.day_before("2027-01-01"), boards.day_before("")), ("2026-12-31", ""))
        self.assertEqual((boards.day("2026-12-11T03:30:00Z"), boards.day("2026-12-11T00:00:00Z"), boards.day("2026-12-11T18:30:00+00:00")), ("2026-12-10", "2026-12-11", "2026-12-11"))      # New York's day

    def test_one_year_default_is_not_a_deadline(self):
        job = {"posted": "2026-12-17"}
        scrape.set_deadline(job, "2027-12-17")
        self.assertEqual(job["deadline"], "")
        scrape.set_deadline(job, "2027-01-04")
        self.assertEqual(job["deadline"], "2027-01-04")
        for job, value in ((job, "2026-12-01"), ({}, "0001-01-01")):
            scrape.set_deadline(job, value)
            self.assertEqual(job["deadline"], "")

    def test_the_last_day_lasts_all_day(self):
        with mock.patch.object(scrape, "now", lambda: datetime(2027, 1, 1, 6, tzinfo=timezone.utc)):         # 1 am in Boston, midnight in Chicago
            self.assertEqual(scrape.today(), date(2026, 12, 31))


PAGE = """<script>postingAvailable: true</script><script type="application/ld+json">{"@type": "JobPosting", "title": "Tax Intern (Winter 2028)",
"datePosted": "2026-12-14", "validThrough": "2026-12-31", "description": "Pay is $30 - $35 per hour",
"jobLocation": {"address": {"addressCountry": "%s", "addressLocality": "Boston"}}}</script>"""


class Calls(unittest.TestCase):
    """What fetch does with the answers it gets, on a clock of its own."""

    def setUp(self):
        self.clock, self.calls = [1000.0], []
        for target, name, value in ((boards.time, "monotonic", lambda: self.clock[0]), (boards.time, "sleep", lambda s: self.clock.__setitem__(0, self.clock[0] + s)),
                                    (boards.urllib.request, "urlopen", self.open), (boards, "free_at", {}), (boards, "resting", {}), (boards, "until", float("inf"))):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def open(self, request, timeout):
        self.calls.append((request.full_url, self.clock[0] - 1000))
        code, body, headers = self.answer
        if code != 200:
            error = urllib.error.HTTPError(request.full_url, code, "no", headers, io.BytesIO())
            self.addCleanup(error.close)
            raise error
        response = mock.MagicMock(status=200, headers=headers)
        response.__enter__.return_value = response
        response.read.return_value = body
        return response

    def test_packed_files_are_unpacked_even_when_the_site_does_not_say_so(self):
        self.answer = (200, gzip.compress(b"<urlset></urlset>"), {})
        self.assertEqual(boards.site_list("https://a.test/jobs.xml.gz"), "<urlset></urlset>")

    def test_half_an_emoji_does_not_get_in(self):
        self.answer = (200, b'{"whole": "Tax Intern \\ud83d\\ude80", "half": "Tax Intern \\ud83d", "path": "C:\\\\ud83d"}', {})
        self.assertEqual(boards.fetch("https://a.test/1"), {"whole": "Tax Intern \U0001f680", "half": "Tax Intern ", "path": "C:\\ud83d"})

    def test_a_host_that_says_slow_down_is_left_alone(self):
        self.answer = (429, b"", {"Retry-After": "900"})
        for url in ("https://a.test/1", "https://a.test/2", "https://b.test/1"):
            self.assertRaises(boards.RateLimited, boards.fetch, url)
        self.assertEqual([url for url, _ in self.calls], ["https://a.test/1", "https://b.test/1"])
        self.clock[0] += 901
        self.assertRaises(boards.RateLimited, boards.fetch, "https://a.test/3")
        self.assertEqual(len(self.calls), 3)

    def test_nothing_is_asked_when_the_run_is_out_of_time(self):
        self.answer = (200, b"{}", {})
        with mock.patch.object(boards, "until", 1025.0), mock.patch.dict(boards.PACE, {"slow.test": 10}):
            for _ in range(3):
                boards.fetch("https://slow.test/1")
            self.assertRaises(boards.RateLimited, boards.fetch, "https://slow.test/1")
        self.assertEqual([at for _, at in self.calls], [0, 10, 20])

    def test_a_server_error_is_worth_one_more_try_but_not_on_workday(self):
        self.answer = (503, b"", {})
        for url in ("https://a.test/1", "https://x.wd1.myworkdayjobs.com/1"):
            self.assertRaises(RuntimeError, boards.fetch, url)
        self.assertEqual([url[8:9] for url, _ in self.calls], ["a", "a", "x"])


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

    def test_avature_reads_a_list_of_its_own_to_the_end(self):
        def page(ids, *next_ones):
            jobs = "".join('<article class="article--result "><h3><a class="link" href="https://apply.co.test/en_US/careers/JobDetail/Tax-Intern/%d">Tax Intern %d</a></h3>'
                           '<span>Co US</span><span class="list-item-location">%s</span></article>' % (n, n, spot) for n, spot in ids)
            return jobs + "".join('<a href="https://apply.co.test/en_US/careers/SearchJobs/?3_5_3=4&amp;jobSort=relevancy&amp;jobRecordsPerPage=2&amp;jobOffset=%d">page</a>' % n for n in next_ones)
        found = self.read("avature", {"jobOffset=2": page([(3, "Multiple Locations")], 0, 4), "jobOffset=4": page([(4, "Boston, Massachusetts, United States"), (1, "Boston")], 0, 2),
                                      "3_5_3=4": page([(1, "Chicago, Illinois, United States; New York, New York, United States"), (2, "Tempe, Arizona, United States")], 2)},
                          board="apply.co.test/en_US/careers", lists=["3_5_3=4&sort=relevancy"], rows=2)
        self.assertEqual([(r["id"], r["places"], r["partial"]) for r in found], [("1", ["Chicago, Illinois", "New York, New York"], False), ("2", ["Tempe, Arizona"], False),
                                                                                ("3", ["Multiple Locations"], True), ("4", ["Boston, Massachusetts"], False)])
        self.assertEqual(self.asked, ["https://apply.co.test/en_US/careers/SearchJobs?3_5_3=4&sort=relevancy"] + [
            "https://apply.co.test/en_US/careers/SearchJobs/?3_5_3=4&jobSort=relevancy&jobRecordsPerPage=2&jobOffset=%d" % n for n in (2, 4)])

    ROW = '''<li class="opening-job job"><a href="https://jobs.smartrecruiters.com/Co/%d-tax-intern" class="link"><h4 class="title">Tax Intern %d</h4>%s</a></li>'''

    def test_smartrecruiters_reads_a_long_list_page_by_page(self):
        spot = '<ul><li class="job-desc">Boston, MA</li><li class="job-desc">Intern</li></ul>'
        found = self.read("smartrecruiters", {
            "/co?search=intern": "".join(self.ROW % (n, n, spot) for n in range(49)),
            "search=intern&page=1": "".join(self.ROW % (n, n, spot) for n in range(48, 72)), "search=intern&page=2": self.ROW % (90, 90, spot),
            "/co?search=co-op": self.ROW % (90, 90, spot), "search=co-op&page=1": self.ROW % (91, 91, spot)})
        self.assertEqual((len(found), len(self.asked)), (74, 5))
        self.assertEqual((found[0]["id"], found[0]["title"], found[0]["places"]), ("0", "Tax Intern 0", ["Boston, MA"]))

    def test_smartrecruiters_opens_only_the_towns_the_site_covers(self):
        more = '<a data-more="/co/api/more" href="?search=%s&amp;page=0&amp;location=%s" class="more">More</a>'
        page = lambda words, *towns: "".join('<section data-qty="9"><h3 class="opening-title">%s</h3>%s%s</section>' % (town, self.ROW % (n, n, ""), more % (words, town.replace(", ", "%2C%20")))
                                             for n, town in towns)
        found = self.read("smartrecruiters", {"/co?search=intern": page("intern", (0, "Chicago, IL"), (1, "Peoria, IL")), "search=intern&page=0&location=Chicago%2C%20IL": self.ROW % (0, 0, "") + self.ROW % (7, 7, ""),
                                              "/co?search=co-op": page("co-op", (0, "Chicago, IL"), (8, "Boston, MA")), "search=co-op&page=0&location=": self.ROW % (9, 9, "")})
        self.assertEqual([(r["id"], r["places"]) for r in found], [("0", ["Chicago, IL"]), ("7", ["Chicago, IL"]), ("1", ["Peoria, IL"]), ("9", ["Chicago, IL"]), ("8", ["Boston, MA"])])
        self.assertEqual(len(self.asked), 5)

    def test_smartrecruiters_page_of_the_employers_own_design(self):
        found = self.read("smartrecruiters", {"/co?search": "<h1>Work for the city</h1>", "page=0": self.ROW % (5, 5, "")})
        self.assertEqual([(r["id"], r["places"]) for r in found], [("5", [""])])

    def test_oracle_asks_three_ways_and_lists_each_job_once(self):
        row = {"Id": 7, "Title": "Tax Intern", "PrimaryLocation": "Boston, MA, United States", "secondaryLocations": [{"Name": "Chicago, IL, United States"}]}
        found = self.read("oracle", {"": {"items": [{"requisitionList": [row]}]}}, board="host.test/CX")
        self.assertEqual((len(self.asked), [(r["id"], len(r["places"])) for r in found]), (3, [("7", 2)]))
        rows = lambda *ids: {"items": [{"TotalJobsCount": 120, "requisitionList": [dict(row, Id=n) for n in ids]}]}       # a "full" page can come up short
        found = self.read("oracle", {"offset=0": rows(*range(99)), "offset=100": rows(*range(100, 120))}, board="host.test/CX")
        self.assertEqual((len(self.asked), len(found)), (6, 119))

    def test_oracle_takes_the_town_from_the_address_when_the_list_only_names_a_state(self):
        office = {"TownOrCity": "Boston", "Region2": "MA", "Country": "US"}
        for item, want in (({"PrimaryLocation": "MA, United States"}, ["Boston, MA"]), ({"PrimaryLocation": "United States"}, ["Boston, MA"]),
                           ({"PrimaryLocation": "Salem, MA, United States"}, []), ({"PrimaryLocation": "United States", "WorkplaceType": "Remote"}, []),
                           ({"PrimaryLocation": "MA, United States", "secondaryLocations": [{"Name": "Lowell, MA, United States"}]}, []),
                           ({"PrimaryLocation": "United Arab Emirates", "workLocation": [dict(office, Country="AE")]}, [])):
            with self.subTest(item), mock.patch.object(boards, "fetch", lambda *_: {"items": [dict({"workLocation": [office, {}]}, **item)]}):
                self.assertEqual(boards.oracle_detail({"board": "host.test/CX"}, "7")["places"], want)

    def test_a_search_for_interns_leaves_out_co_ops(self):
        row = '<td class="jv-job-list-name"> <a href="/co/job/%s">%s</a></td><td class="jv-job-list-location">Quincy, MA</td>'
        found = self.read("jobvite", {"q=intern&p=0": row % ("a", "Tax Intern"), "q=co-op&p=0": row % ("a", "Tax Intern") + row % ("b", "Tax Co-op"), "&p=1": ""})
        self.assertEqual([(r["id"], r["title"]) for r in found], [("a", "Tax Intern"), ("b", "Tax Co-op")])
        item = '<h2 class="listing-title"></h2><li class="list-item"><a href="/careers/co/jobs/%d/x">%s</a><ul class="list-meta"> <li>Quincy</li></ul>'
        found = self.read("neogov", {"keyword=intern": item % (5, "Tax Intern"), "keyword=co-op": item % (6, "Tax Co-op")}, state="MA")
        self.assertEqual([(r["id"], r["places"]) for r in found], [("5", ["Quincy, MA"]), ("6", ["Quincy, MA"])])

    def test_neogov(self):
        self.assertEqual(self.read("neogov", {"agency=co": '<h2 class="listing-title"></h2>No jobs found.'}, state="MA"), [])
        found = self.read("neogov", {"agency=co": """<h2 class="listing-title"></h2><ul><li class="list-item" data-job-id="55"><h3><a aria-label="x" class="item-details-link" href="/careers/co/jobs/55/treasurer-intern"
            rel="">Treasurer-Controller Intern</a></h3><ul class="list-meta"> <li>10 Park Plaza, Everett</li><li>$16.50 - $24.00 Hourly</li></ul></li></ul>"""}, state="MA")
        self.assertEqual([(r["id"], r["title"], r["url"], parse.place(r["places"][0])[0]) for r in found],
                         [("55", "Treasurer-Controller Intern", "https://www.governmentjobs.com/careers/co/jobs/55/treasurer-intern", "Everett, MA")])
        row = '<div class="span4"><div class=" term-description">%s</div></div><div class="span8"><p>%s</p></div>'
        page = '<p>$99 an hour</p><div id="info">%s<div id="details-benefits">$80 an hour</div></div>' % "".join(row % r for r in (
            ("Salary", "$16.50 - $24.00 Hourly"), ("Opening Date", "12/16/2026"), ("Closing Date", "1/9/2027 11:59 PM Eastern")))
        with mock.patch.object(boards, "fetch", lambda *_, **__: page):
            fact = boards.neogov_detail({}, "https://x.test")
        self.assertEqual((fact["posted"], fact["deadline"], parse.pay(fact["text"])), ("2026-12-16", "2027-01-09", "$16.50–24/hr"))

    def test_new_york_states_own_list(self):
        row = '<tr class="odd"><td>%s</td><td><a href="vacancyDetailsView.cfm?id=%s">%s</a></td><td>Hourly</td><td>12&#x2f;01&#x2f;26</td><td>01&#x2f;06&#x2f;27</td><td>Taxation &amp; Finance, State</td><td>%s</td></tr>'
        found = self.read("nystate", {"vacancyTable": "<table><tr><th>Item</th></tr>%s%s</table>" % (
            row % (5, 5, "Student Assistant &#x28;Audit Intern&#x29;", "Kings"), row % (6, 6, "Audit Intern", "Albany"))}, board="jobs.test")
        self.assertEqual([(r["id"], r["title"], r["places"], r["posted"], r["deadline"]) for r in found],
                         [("5", "Student Assistant (Audit Intern)", ["Brooklyn, NY"], "2026-12-01", "2027-01-06"), ("6", "Audit Intern", ["Albany County, NY"], "2026-12-01", "2027-01-06")])
        self.assertEqual((found[0]["url"], found[0]["agency"]), ("https://jobs.test/public/vacancyDetailsView.cfm?id=5", "Department of Taxation and Finance"))

    def test_a_page_of_another_kind_is_not_an_empty_list(self):
        for name, board in (("neogov", "co"), ("nystate", "jobs.test"), ("jobsnyc", "jobs.test"), ("successfactors", "jobs.test"), ("sitemap", "jobs.test/map.xml"), ("jobquery", "jobs.test")):
            with self.assertRaisesRegex(RuntimeError, "couldn't be read"):
                self.read(name, {"robots.txt": "", "": "<html><h1>Just a moment...</h1></html>"}, board=board, state="MA")

    def test_agency_names(self):
        for name, want in (("DEPT OF FINANCE", "Department of Finance"), ("Finance, Department of", "Department of Finance"), ("OFF OF PAYROLL ADMINISTRATION", "Office of Payroll Administration"),
                           ("NYC HOUSING AUTHORITY", "NYC Housing Authority"), ("Taxation & Finance, State", "Taxation & Finance, State"),
                           ("Helen Hayes Hospital, Health - Helen Hayes Hospital", "Helen Hayes Hospital, Health - Helen Hayes Hospital"), ("COMMISSION ON HUMAN RIGHTS", "Commission on Human Rights")):
            self.assertEqual(boards.proper(name), want)

    def test_new_york_citys_own_list(self):
        link = "<url><loc>https://jobs.test/job/%s-jid-%d</loc></url>"
        found = self.read("jobsnyc", {"vacanciessitemap": "<urlset>%s</urlset>" % "".join(link % row for row in (
            ("tax-audit-intern-in-manhattan", 1), ("tax-audit-intern-in-manhattan", 2), ("college-aide-in-outside-nyc", 3), ("audit-intern-in-nyc-all-boros", 4), ("audit-intern-in-staten-island", 5)))}, board="jobs.test")
        self.assertEqual([(r["id"], r["title"], r["places"]) for r in found], [
            ("1", "tax audit intern", ["Manhattan, NY"]), ("2", "tax audit intern", ["Manhattan, NY"]), ("3", "college aide", []),
            ("4", "audit intern", ["New York City, NY"]), ("5", "audit intern", ["Staten Island, NY"])])
        board, page = {"twins": {"https://jobs.test/a"}}, """<h1>Tax Audit Intern</h1> Agency: <b>DEPT OF FINANCE</b> Posted on 12/16/2026 Location MANHATTAN Salary range: $17.00 – $19.50
            Help the auditors. Job ID 816593 Posted until 2027-01-23 Title code 10234 %s"""
        facts = '<script type="application/ld+json">{"@type": "JobPosting", "title": "Tax Audit Intern", "datePosted": "2026-12-17T11:37:45+00:00", "validThrough": "2126-12-17"}</script>'
        with mock.patch.object(boards, "fetch", lambda *_, **__: page % facts):
            first, other = boards.jobsnyc_detail(board, "https://jobs.test/a"), boards.jobsnyc_detail(board, "https://jobs.test/b")
        self.assertEqual((first["title"], other["title"]), ("Tax Audit Intern (job 816593)", "Tax Audit Intern"))
        self.assertEqual((first["agency"], first["posted"], first["deadline"], parse.pay(first["text"])), ("Department of Finance", "2026-12-16", "2027-01-23", "$17–19.50/hr"))
        with mock.patch.object(boards, "fetch", lambda *_, **__: page % ""):
            self.assertRaises(boards.NothingShown, boards.jobsnyc_detail, board, "https://jobs.test/a")

    def test_usajobs(self):
        def row(number, title, agency="Federal Deposit Insurance Corporation", department="Other Agencies and Independent Organizations", status=boards.OPEN):
            return {"usajobsControlNumber": number, "positionTitle": title, "hiringAgencyName": agency, "hiringDepartmentName": department, "positionOpeningStatus": status,
                    "positionOpenDate": "2026-10-19", "positionCloseDate": "2026-10-30", "positionlocations": [
                        {"positionLocationCity": "Braintree", "positionLocationState": "Massachusetts", "positionLocationCountry": "United States"},
                        {"positionLocationCity": "Naples", "positionLocationState": None, "positionLocationCountry": "Italy"}]}
        first = {"data": [row(1, "Student Trainee"), row(2, "STUDENT TRAINEE (AUDIT)", "Office of Inspector General", "Department of Transportation")],
                 "paging": {"metadata": {"continuationToken": "a+b"}}}
        found = self.read("usajobs", {"continuationtoken=a%2Bb": {"data": [row(3, "Audit Intern", None, "Department of the Air Force"), row(4, "Audit Intern", status="Job closed")]},
                                      "PositionSeries=0599": first, "PositionSeries=1199": {"data": []}}, series=["0599", "1199"])
        self.assertEqual([(r["id"], r["title"], r["agency"]) for r in found], [
            ("1", "Student Trainee (Financial Management)", "Federal Deposit Insurance Corporation"), ("2", "Student Trainee (Audit)", "Department of Transportation, Office of Inspector General"),
            ("3", "Audit Intern", "Department of the Air Force")])
        self.assertEqual((found[0]["places"], found[0]["deadline"], len(self.asked)), (["Braintree, Massachusetts", "Naples, Italy"], "2026-10-30", 3))
        facts = dict(row(1, "Student Trainee"), minimumSalary=18.0, maximumSalary=24.5, salaryType="Per Hour")
        for answer, want in ((facts, "$18–24.50/hr"), (dict(facts, positionOpeningStatus="Job canceled"), boards.Gone), (None, boards.NothingShown)):
            with mock.patch.object(boards, "fetch", lambda url, **_: {"data": [{"summary": "Help."}] if "announcementtext" in url else [answer] if answer else []}):
                if answer is facts:
                    self.assertEqual(parse.pay(boards.usajobs_detail({}, "1")["text"]), want)
                else:
                    self.assertRaises(want, boards.usajobs_detail, {}, "1")

    def test_jobquery(self):
        rows = [{"requisitionId": "5_USA, MA", "title": "Finance Intern", "location": "Quincy, MA, USA", "datePosted": "2026-12-01"}, {"requisitionId": "6", "title": "Tax Intern"}]
        found = self.read("jobquery", {"sitemap.xml": "<urlset><loc>https://jobs.test/job/x/finance-intern/5_USA%2C%20MA</loc><loc>https://jobs.test/about/6</loc></urlset>",
                                       "search=intern": {"results": rows, "totalCount": 2}, "search=co-op": {"results": rows[:1], "totalCount": 1}}, board="jobs.test")
        self.assertEqual([(r["id"], r["url"], r["places"], r["posted"]) for r in found], [("5_USA, MA", "https://jobs.test/job/x/finance-intern/5_USA%2C%20MA", ["Quincy, MA, USA"], "2026-12-01")])
        with mock.patch.object(boards, "allowed", lambda _: True), mock.patch.object(boards, "fetch", lambda *_, **__: PAGE % "US"):
            self.assertEqual((boards.jobquery_detail({}, "https://jobs.test/a")["posted"], boards.jobquery_detail({}, "https://jobs.test/a")["deadline"]), ("2026-12-14", ""))

    def test_talnet_whatever_the_facts_are_called(self):
        entry = '<entry xml:base="x"><id>https://co.tal.net/so/pm/1/opp/%s-Audit-Intern/en-GB</id><title>Audit &amp; Tax Intern</title><published>2026-12-21T17:00:00Z</published><content type="xhtml"><div>%s<br/></div></content></entry>'
        feed = "<feed>" + "".join(entry % x for x in (("7", "ID:7<br/>Location:New York, Chicago<br/>Opportunity Closing Date:1 Mar 2027 12:00 AM EST"),
                                                      ("8", "Program ID:8<br/>City:Boston<br/>Program closing date:28 Feb 2027 11:55 PM EST<br/>Program country:United States"),
                                                      ("9", "Title:Audit Intern<br/>Application Deadline:7 Jan 2027 11:55 PM +04<br/>Program country:Spain"))) + "</feed>"
        found = self.read("talnet", {"": feed}, board="co.tal.net/feed")
        self.assertEqual([(r["id"], r["title"], [p.strip() for p in r["places"]], r["posted"], r["deadline"], r["abroad"]) for r in found],
                         [("7", "Audit & Tax Intern", ["New York", "Chicago"], "2026-12-21", "2027-02-28", False), ("8", "Audit & Tax Intern", ["Boston"], "2026-12-21", "2027-02-28", False),
                          ("9", "Audit & Tax Intern", [""], "2026-12-21", "2027-01-07", True)])

    def test_what_a_page_keeps_in_its_attributes_is_not_its_text(self):
        body = "<p>%s</p>" % ("Help the tax team with returns. " * 20)
        text = boards.page_text('<html><body><div data-props="{&quot;other&quot;:&quot;&lt;p&gt;Hybrid, $90 an hour&lt;/p&gt;&quot;}" data-x=\'Remote\'>%s</div></body></html>' % body)
        self.assertIn("Help the tax team", text)
        self.assertNotRegex(parse.clean(text), "Hybrid|Remote")
        self.assertIn("Audit", boards.page_text('<div data-props="Audit intern"></div>'))      # nothing else to go by

    def test_taleo_columns_in_any_order(self):
        soon = boards.day(time.time() + 9 * 86400)
        rows = [{"contestNo": "A", "column": ["Tax Intern", '["Massachusetts-Boston"]', "Dec 1, 2026"]}, {"contestNo": "B", "column": ["Audit Intern", soon, "$18 - $23"]}]
        found = self.read("taleo", {"": {"requisitionList": rows, "pagingData": {"pageSize": 25}}}, board="co.taleo.net/ex/1", places=["Chicago, IL"])
        self.assertEqual([(r["title"], r["places"], r.get("posted"), r.get("deadline")) for r in found],
                         [("Tax Intern", ["Boston, Massachusetts"], "2026-12-01", None), ("Audit Intern", ["Chicago, IL"], None, soon)])

    def test_applicantpro_and_pay_from_the_facts(self):
        found = self.read("applicantpro", {"/core/jobs/42": {"data": {"jobs": [{"id": 9, "title": "Intern, Internal Audit", "jobUrl": "https://co.applicantpro.com/jobs/9", "jobLocation": "Chelsea, MA, United States"}]}}}, board="co/42")
        self.assertEqual([(r["id"], r["url"], r["places"]) for r in found], [("9", "https://co.applicantpro.com/jobs/9", ["Chelsea, MA, United States"])])
        self.assertIn("https://co.applicantpro.com/core/", self.asked[0])
        self.read("applicantpro", {"": {"data": {"jobs": []}}}, board="co.isolvedhire.com/42")             # the same system under another name
        self.assertIn("https://co.isolvedhire.com/core/jobs/42", self.asked[0])
        page = '<script type="application/ld+json">%s</script>'
        facts = {"@type": "JobPosting", "description": "Help the auditors.", "baseSalary": {"value": {"unitText": "HOUR", "minValue": "19", "maxValue": "22"}}}
        for info, want in ((facts, "$19–22/hr"), (dict(facts, description="Pay is $25 per hour."), "$25/hr"), (dict(facts, baseSalary={"value": 20}), ""), (dict(facts, baseSalary=None), "")):
            with mock.patch.object(boards, "fetch", lambda *_, **__: page % json.dumps(info)):
                self.assertEqual(parse.pay(boards.page_detail({}, "https://x.test")["text"]), want)

    def test_applicantpro_asks_for_the_text_its_page_leaves_out(self):
        facts = '<script type="application/ld+json">{"@type": "JobPosting", "description": "Help the auditors.", "datePosted": "2026-12-11"}</script>'
        job = {"description": "<p>Help the auditors.</p>", "startDateRef": "09-Mar-2026", "endDateRef": "07-Jan-2027", "untilFilled": 0, "payDetails": ""}
        site = {"/core/jobs/42/9/job-details": {"data": job}, "/core/jobs/42/8/job-details": {"data": dict(job, untilFilled=1, payDetails="$25/hr")},
                "/jobs/7": facts, "/jobs/9": 'jobInfo : {"mdiDollar":"20-30 per hour"}', "/jobs/8": "jobInfo : {}"}
        with mock.patch.object(boards, "fetch", lambda url, **_: next(answer for piece, answer in site.items() if piece in url)):
            found = [boards.DETAILS["applicantpro"]({"board": "co.isolvedhire.com/42"}, "https://co.isolvedhire.com/jobs/%d" % n) for n in (7, 8, 9)]
        self.assertEqual([(d["posted"], d["deadline"], parse.pay(d["text"])) for d in found], [("2026-12-11", "", ""), ("2026-03-09", "", "$25/hr"), ("2026-03-09", "2027-01-07", "$20–30/hr")])
        self.assertTrue(all("Help the auditors." in d["text"] for d in found))

    def test_gem_puts_the_state_back(self):
        def office(town, name):
            return {"location": {"name": town}, "name": name}
        posts = [{"id": "am9", "title": "Accounting Intern", "absolute_url": "https://jobs.gem.com/co/am9", "first_published_at": "2026-12-01T16:49:09.881Z", "content": "<p>x</p>",
                  "location": {"name": "Aurora, United States"}, "offices": offices} for offices in
                 ([office("Aurora, United States", "Corporate Headquarters/Aurora, IL"), office("Quincy, United States", "MA - Quincy"), office("New York, United States", "New York City Area")],
                  [office("Montréal, Canada", "Montréal")], [])]
        found = self.read("gem", {"/co/job_posts/": posts})
        self.assertEqual([r["places"] for r in found], [["Aurora, IL", "Quincy, MA", "New York, NY"], ["Montréal, Canada"], ["Aurora, United States"]])
        self.assertEqual((found[0]["url"], found[0]["posted"], found[0]["text"]), ("https://jobs.gem.com/co/am9", "2026-12-01", "<p>x</p>"))

    def test_myjobs_uses_the_token_its_page_gives_everyone(self):
        def rows(ids, **more):
            return {"count": 102, "jobRequisitions": [dict({"reqId": str(n), "jobTitle": "26-12 Tax Intern", "publishedJobTitle": "Tax Intern", "postingDate": None, "requisitionLocations": [
                {"address": {"cityName": "Quincy", "countrySubdivisionLevel1": {"codeValue": "MA"}, "country": {"codeValue": "USA"}}}]}, **more) for n in ids]}
        site = {"/career-site/co": {"myJobsToken": "abc"}, "skip=0": rows(range(100)), "skip=100": rows([100, 101], postingDate="2026-12-11T19:45:51Z", requisitionLocations=[{"address": {"cityName": "Leeds", "country": {"codeValue": "GBR"}}}])}
        found = self.read("myjobs", site)
        self.assertEqual((len(found), len(self.asked)), (102, 3))                # one call for the token, two for the list
        self.assertEqual([(r["title"], r["places"], r["posted"], r["abroad"]) for r in (found[0], found[-1])],
                         [("Tax Intern", ["Quincy, MA"], "", False), ("Tax Intern", ["Leeds"], "2026-12-11", True)])
        self.assertEqual(found[0]["url"], "https://myjobs.adp.com/co/cx/job-details?reqId=0")
        sent = []
        with mock.patch.object(boards, "fetch", lambda url, headers=None: sent.append(headers) or rows([7], jobDescription="Help the tax team.", jobQualifications="Pay is $25 per hour.")):
            self.assertEqual(boards.myjobs_detail({"board": "co", "token": "abc"}, "7")["text"], "Help the tax team. Pay is $25 per hour.")
        self.assertEqual(sent, [{"myJobsToken": "abc"}])
        with mock.patch.object(boards, "fetch", lambda *_, **__: {"jobRequisitions": []}):
            self.assertRaises(boards.NothingShown, boards.myjobs_detail, {"board": "co", "token": "abc"}, "7")

    def test_cornerstone(self):
        page = '<script>if(!csod.context  || !csod.context.token)  csod.context={"corp":"co","cultureID":1,"cultureName":"en-US","endpoints":{"cloud":"https://us.api.csod.test/","api":"/"},"token":"abc"};var x={};</script>'
        rows = [{"requisitionId": n, "displayJobTitle": "Accounting/Finance Intern", "postingEffectiveDate": "11/4/2026", "postingExpirationDate": ends, "externalDescription": "x",
                 "locations": [{"city": "Lowell", "state": state, "country": country}]} for n, ends, state, country in ((3826, "-", "MA", "US"), (4484, "6/30/2027", None, "TR"))]
        found = self.read("cornerstone", {"/careersite/4/home?c=co": page, "external/jobs": {"data": {"totalCount": 2, "requisitions": rows}}}, board="co/4")
        self.assertEqual([(r["id"], r["places"], r["posted"], r["deadline"], r["abroad"]) for r in found],
                         [("3826", ["Lowell, MA"], "2026-11-04", "", False), ("4484", ["Lowell"], "2026-11-04", "2027-06-30", True)])
        self.assertEqual((found[0]["url"], len(self.asked)), ("https://co.csod.com/ux/ats/careersite/4/home/requisition/3826?c=co", 3))
        with self.assertRaisesRegex(RuntimeError, "changed"):
            self.read("cornerstone", {"/home?c=co": "<h1>We'll be right back</h1>"}, board="co/4")

    def test_trinet(self):
        row = '<tr class="job" id="position_3"><td><a class="break-all-word" href="/companies/7-co/jobs/116683-tax-audit-intern">Tax &amp; Audit Intern</a></td>\n<td class="type">Intern</td>\n<td class="location">NYC Corporate</td></tr>'
        table = '<table class="table job-list"><tbody>%s</tbody></table>'
        found = self.read("trinet", {"/companies/7-co/jobs": table % row}, board="7-co")
        self.assertEqual([(r["id"], r["title"], r["url"], r["places"]) for r in found],
                         [("116683", "Tax & Audit Intern", "https://app.trinethire.com/companies/7-co/jobs/116683-tax-audit-intern", ["NYC Corporate"])])
        self.assertEqual(self.read("trinet", {"": table % '<tr class="no-job"><td>Currently no openings available.</td></tr>'}), [])
        self.assertRaises(RuntimeError, self.read, "trinet", {"": "<h1>We'll be right back</h1>"})
        page = '<li><span class="map-pin-icon"></span>\n  New York, NY\n </li><div class="job-descr content"><p>Pay is $20 per hour.</p></div><aside><form>Apply by 2027</form></aside>'
        with mock.patch.object(boards, "fetch", lambda *_, **__: page):
            fact = boards.trinet_detail({}, "https://app.trinethire.com/x")
        self.assertEqual((fact["places"], parse.clean(fact["text"])), (["New York, NY"], "Pay is $20 per hour."))

    def test_zoho_keeps_its_list_in_the_page(self):
        jobs = [{"id": "81", "Posting_Title": "Audit & Tax Intern", "City": "Boston", "State": "Massachusetts", "Country": "United States", "Date_Opened": "2026-12-14", "Job_Description": 'Say "hello".', "Remote_Job": False},
                {"id": "82", "Posting_Title": "Tax Intern", "City": None, "State": None, "Country": "India", "Remote_Job": True}]
        page = '<input type="hidden" value="%s" id="meta"><input type="hidden" value="%s" id="jobs"><input type="hidden" value="{}" id="x">'
        found = self.read("zoho", {"": page % ("{}", html.escape(json.dumps(jobs)))}, board="co.zohorecruit.com/jobs/Careers")
        self.assertEqual([(r["title"], r["url"], r["places"], r["posted"], r["text"], r["abroad"]) for r in found],
                         [("Audit & Tax Intern", "https://co.zohorecruit.com/jobs/Careers/81", ["Boston, Massachusetts"], "2026-12-14", 'Say "hello".', False),
                          ("Tax Intern", "https://co.zohorecruit.com/jobs/Careers/82", ["Remote"], "", None, True)])
        self.assertRaises(RuntimeError, self.read, "zoho", {"": "<h1>We'll be right back</h1>"})

    def test_eightfold_goes_page_by_page(self):
        def rows(ids, count=12):
            return {"positions": [{"id": n, "name": "Tax Intern", "locations": ["Boston, MA, United States", "New York, NY"], "t_create": 1767052800} for n in ids], "count": count}
        found = self.read("eightfold", {"query=intern&start=0": rows(range(10)), "query=intern&start=10": rows([10, 11]), "query=co-op&start=0": rows([3, 12], 2)}, board="co.eightfold.ai/co.com/apply")
        self.assertEqual((len(found), len(self.asked), found[0]["posted"], found[0]["places"]), (13, 3, "2025-12-30", ["Boston, MA, United States", "New York, NY"]))
        self.assertEqual(found[0]["url"], "https://co.eightfold.ai/careers/job/0")
        found = self.read("eightfold", {"pcsx/search": {"data": rows([1])}}, board="jobs.co.test/co.com/pcsx")
        self.assertEqual([r["id"] for r in found], ["1"])

    def test_sitemap_takes_titles_from_the_links(self):
        links = lambda *paths: "<urlset>%s</urlset>" % "".join("<url><loc>https://jobs.co.test%s</loc></url>" % p for p in paths)
        found = self.read("sitemap", {
            "robots.txt": "User-agent: *\nDisallow: /apply", "/map.xml": links("/jobs1.xml", "/pages.xml"), "/pages.xml": links("/job/9/Tax-Intern"),
            "/jobs1.xml": links("/us/en/job/R-100234/2027-Tax-Intern%2C-Boston", "/us/en/job/R-100234/2027-Tax-Intern%2C-Boston", "/job/new-york/audit-intern/4843/9281",
                                "/us/en/internships", "/us/en/job/R-7/Tax-Manager")}, board="jobs.co.test/map.xml")
        self.assertEqual([(r["id"], r["title"]) for r in found], [("R-100234", "2027 Tax Intern, Boston"), ("9281", "audit intern")])
        self.assertEqual(len(self.asked), 3)                    # the list of other pages is left alone
        found = self.read("sitemap", {"robots.txt": "", "/map.xml": links("/jobs/icims-tax-intern5001/")}, board="jobs.co.test/map.xml")
        self.assertEqual([r["title"] for r in found], ["icims tax intern"])
        with self.assertRaisesRegex(RuntimeError, "empty"):
            self.read("sitemap", {"robots.txt": "", "/map.xml": links()}, board="jobs.co.test/map.xml")
        with self.assertRaisesRegex(RuntimeError, "couldn't be read"):          # one of its lists is a check for robots
            self.read("sitemap", {"robots.txt": "", "/map.xml": links("/jobs1.xml"), "/jobs1.xml": "Just a moment..."}, board="jobs.co.test/map.xml")
        found = self.read("sitemap", {"robots.txt": "User-agent: *\nDisallow: /private/", "/map.xml": links("/jobs1.xml", "/private/jobs2.xml"), "/jobs1.xml": links("/job/tax-intern/123")},
                          board="jobs.co.test/map.xml")
        self.assertEqual((len(found), len(self.asked)), (1, 3))             # and one that is closed to us isn't opened

    def test_sitemap_posting(self):
        page = """<script type="application/ld+json">{"@type": "JobPosting", "title": "Tax Intern", "jobLocation": {"address": {"addressLocality": "%s", "addressCountry": "%s"}}}</script>
            <script>x = {"eagerLoad":["jobDetail"],"jobDetail":{"status":200,"data":{"job":{"title":"Tax Intern","multi_location":[%s]}}}}; more()</script>"""
        many = '{"city":"Boston","cityStateCountry":"Boston, Massachusetts, United States"},{"cityStateCountry":"Austin, Texas, United States"}'
        for text, want in ((page % ("Austin", "United States", many), (["Boston, Massachusetts, United States", "Austin, Texas, United States"], False)),
                           (page % ("Woodlands", "Singapore", '"Woodlands"'), (["Woodlands"], True))):
            with mock.patch.object(boards, "fetch", lambda *_, **__: text), mock.patch.object(boards, "allowed", lambda _: True):
                fact = boards.sitemap_detail({}, "https://jobs.co.test/x")
            self.assertEqual((fact["places"], fact["abroad"]), want)
        with mock.patch.object(boards, "fetch", lambda *_, **__: page % ("Toronto", "Canada", many)), mock.patch.object(boards, "allowed", lambda _: True):
            self.assertFalse(boards.sitemap_detail({}, "https://jobs.co.test/x")["abroad"])           # Toronto is only the first office
        page = '<script type="application/ld+json">{"@type": "JobPosting", "title": "Tax Intern", "datePosted": "2026-12-01", "validThrough": "2027-01-01"}</script>'
        with mock.patch.object(boards, "fetch", lambda *_, **__: page), mock.patch.object(boards, "allowed", lambda _: True):
            facts = [boards.sitemap_detail(board, "https://jobs.co.test/x") for board in ({}, {"dates": False})]
        self.assertEqual([(f["posted"], f["deadline"]) for f in facts], [("2026-12-01", "2027-01-01"), ("", "")])

    def test_sitemap_posting_without_the_standard_facts(self):
        data = """<h1></h1><script>x = {"jobDetail":{"status":200,"data":{"job":{"title":"Audit Analyst, Summer 2027 (Internship)","country":"%s",
            "cityStateCountry":"Chicago, Illinois, United States of America","postedDate":"2026-12-29T00:00","description":"Pay is $25 per hour."}}}};</script>"""
        plain = """<h1>Life at Co</h1><h1>Tax &amp; Audit Intern</h1><p class="search-location">City, State, or ZIP</p><b class="job-location"><i>Location</i> Boston, MA</b>
            <span class="job-date"><b>Date posted</b> Dec. 16, 2026</span>"""
        for page, want in ((data % "United States of America", ("Audit Analyst, Summer 2027 (Internship)", ["Chicago, Illinois, United States of America"], "2026-12-29")),
                           (plain, ("Tax & Audit Intern", ["Boston, MA"], "2026-12-16")), ("<h1>Our internships</h1>", None)):
            with mock.patch.object(boards, "fetch", lambda *_, **__: page), mock.patch.object(boards, "allowed", lambda _: True):
                if want:
                    fact = boards.sitemap_detail({}, "https://jobs.co.test/job/tax-and-audit-intern/12345")
                    self.assertEqual((fact["title"], fact["places"], fact["posted"]), want)
                else:
                    self.assertRaises(boards.Gone, boards.sitemap_detail, {}, "https://jobs.co.test/job/tax-and-audit-intern/12345")

    def test_a_posting_from_home_without_a_town(self):
        facts = '<script type="application/ld+json">{"@type": "JobPosting", "title": "Tax Intern", "description": "Help with returns."%s}</script><h1>Tax Intern</h1>'
        living = ', "jobLocationType": "TELECOMMUTE", "applicantLocationRequirements": %s'
        for page, places in ((facts % "" + "<h3><i></i>  Remote - United States </h3><p>Apply</p>", ["Remote - United States"]), (facts % "" + "<h3>United States</h3>", []), (facts % "" + "<h3>Remote - Ohio</h3>", []),
                             (facts % (living % '{"@type": "Country", "name": "USA"}'), ["Remote, United States"]), (facts % (living % '[{"@type": "State", "name": "Ohio"}]'), []),
                             (facts % (living % '[{"@type": "Country", "name": "US"}, {"@type": "Country", "name": "Canada"}]'), []), (facts % ', "applicantLocationRequirements": {"@type": "Country", "name": "US"}', [])):
            with mock.patch.object(boards, "fetch", lambda *_, **__: page), mock.patch.object(boards, "allowed", lambda _: True):
                self.assertEqual(boards.sitemap_detail({}, "https://jobs.co.test/job/tax-intern/12345")["places"], places, page)

    def test_a_posting_that_names_its_town_only_behind_apply(self):
        page = """<script>var postedDate = "Dec 16, 2026"; var addressLocality = "Virtual";</script><h1>Tax Intern - Summer 2027</h1><p>Help with returns.</p>
            <a href="https://co.wd5.myworkdayjobs.com/Search/job/%s/Tax-Intern---Summer-2027_R189145/apply">Apply</a>"""
        for place, want in (("US---NY-New-York", ["New York, NY"]), ("US---Remote-Any-Location", ["US - Remote Any Location"])):
            with mock.patch.object(boards, "fetch", lambda *_, **__: page % place), mock.patch.object(boards, "allowed", lambda _: True):
                fact = boards.sitemap_detail({}, "https://jobs.co.test/jobs/tax-intern-summer-2027-r-189145-jobs")
            self.assertEqual((fact["title"], fact["places"], fact["posted"]), ("Tax Intern - Summer 2027", want, "2026-12-16"))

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

    def test_successfactors_list_in_full(self):
        item = "<item><title>%s (%s)</title><description><![CDATA[<title>x</title>]]></description><link>https://jobs.co.test/job/x/%d/</link><g:id>%d</g:id><g:location>%s</g:location></item>"
        spots = ("New York,  NY, US, 10001", "Toronto, ON, CA", "Hillsboro, US, 97124", "San Juan-Cupey, PR")
        found = self.read("successfactors", {"sitemap.xml": '<rss xmlns:g="x"><title>Co</title>%s</rss>' % "".join(
            item % ("Tax &amp; Audit Intern (Summer 2027)", spot, n, n, spot) for n, spot in enumerate(spots))}, board="jobs.co.test")
        self.assertEqual({r["title"] for r in found}, {"Tax & Audit Intern (Summer 2027)"})
        self.assertEqual([(r["id"], r["places"], r["abroad"]) for r in found],
                         [("0", ["New York, NY"], False), ("1", [], True), ("2", ["Hillsboro"], False), ("3", ["San Juan-Cupey, PR"], False)])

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
                                             "<link>https://co.test/jobs/1</link><guid>g</guid><tt:locations>%s</tt:locations></item></rss>" % "".join(
                                                 "<tt:location><tt:name>%s</tt:name><tt:city>%s</tt:city><tt:country>United States</tt:country></tt:location>" % spot
                                                 for spot in (("New York, NY", "New York"), ("The Aviary", "Chicago"), ("Remote USA", "New York")))})
        self.assertEqual((found[0]["title"], found[0]["posted"], found[0]["places"], found[0]["abroad"]), ("Audit & Tax Intern", "2026-12-22", ["New York, NY", "Chicago", "Remote USA"], False))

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

    def test_robots_rules(self):
        book = boards.Robots("""# hello
            User-agent: OtherBot
            Disallow: /

            User-agent: *
            User-Agent: Another
            Crawl-delay: 5
            Disallow: /
            Allow: /*/careers   # any language
            Disallow: /*/careers/*page=
            Allow: /$
            Disallow: /a$b/
            Sitemap: https://firm.test/sitemap.xml""")
        for path, open_ in (("", True), ("/", True), ("/x", False), ("/en_US/careers/JobDetail/Tax-Intern/12", True), ("/en_US/careers/Search?page=2", False), ("/careers", False)):
            self.assertEqual(book.allows("https://firm.test" + path), open_, path)
        self.assertEqual(book.wait, 5)
        mine = boards.Robots("User-agent: *\nDisallow: /\n\nUser-agent: internship-list\nDisallow: /private/\nAllow: /private/jobs%20page")
        self.assertEqual([mine.allows("https://firm.test" + p) for p in ("/jobs", "/private/x", "/private/jobs%20page/1")], [True, False, True])
        self.assertTrue(boards.Robots("<html>Not found</html>").allows("https://firm.test/jobs"))
        self.assertFalse(boards.Robots("\ufeffUser-agent: *\nDisallow: /").allows("https://firm.test/jobs"))
        self.assertTrue(boards.Robots("User-agent: *\nDisallow:\nAllow: /jobs\nDisallow: /jobs").allows("https://firm.test/jobs"))

    def test_a_page_its_owner_closes_to_robots_is_not_read(self):
        with self.assertRaises(RuntimeError):
            self.read("page", {"robots.txt": "User-agent: *\nDisallow: /careers", "firm.test/careers": self.PAGE}, board="firm.test/careers", places=[])
        self.assertEqual(self.asked, ["https://firm.test/robots.txt"])

    def test_a_pause_asked_for_is_kept(self):
        waits = []
        with mock.patch.object(boards.time, "sleep", waits.append), mock.patch.dict(boards.PACE, {"slow.test": 10}), mock.patch.object(boards, "free_at", {}):
            for _ in range(3):
                boards.take_turn("slow.test")
            for host in ("a.tal.net", "a.tal.net", "b.tal.net", "tal.net.test"):                        # each employer of a job system has a host of its own
                boards.take_turn(host)
        self.assertEqual([round(w) for w in waits], [0, 10, 20, 0, 10, 0, 0])


class Workday(unittest.TestCase):
    BOARD = {"kind": "firm", "board": "firm.wd1/Site"}

    def use(self, answer, search=None, rules="User-agent: *\nAllow: /Site/"):
        """answer(url) stands in for sitemaps and pages, search(body) for the feed."""
        def fake(url, body=None, raw=False):
            self.asked.append(url)
            if url.endswith("/robots.txt"):
                if isinstance(rules, Exception):
                    raise rules
                return rules
            return answer(url) if raw else (search or refuse)(body)
        self.asked = []
        for p in (mock.patch.object(boards, "fetch", fake), mock.patch.object(boards, "workday_calls", boards.WorkdayCalls(seconds=0))):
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

    def test_an_employer_can_keep_us_out(self):
        self.use(lambda url: "<loc>https://x/Site/job/A/Tax-Intern_1</loc>", rules="\nUser-agent: *\nAllow: /Other/\nDisallow: /SITE/")
        board = dict(self.BOARD)
        for _ in range(2):                       # and is asked only once
            with self.assertRaisesRegex(RuntimeError, "robots.txt"):
                list(boards.workday(board))
        self.assertEqual(self.asked, ["https://firm.wd1.myworkdayjobs.com/robots.txt"])
        board["rules"]["read"] = "2026-01-01"    # until a month has passed
        self.use(lambda url: "<loc>https://x/Site/job/A/Tax-Intern_1</loc>")
        self.assertEqual(len(list(boards.workday(board))), 1)

    def test_finds_the_text_for_a_careers_site_that_shows_its_pages_to_people_only(self):
        listed, asked = [{"externalPath": "/job/Austin-TX/Tax-Intern_R-1002345"}, {"externalPath": "/job/Boston-MA/2028-Tax-Intern_R-100234-1"}], []
        def search(body):
            asked.append(body)
            return {"jobPostings": listed} if body else {"jobPostingInfo": {"title": "2028 Tax Intern", "location": "Boston, MA", "jobDescription": "Help with returns.", "startDate": "2026-12-16"}}
        for address in ("en/jobs/r-100234/2028-tax-intern/", "jobs/tax-intern-summer-2027-boston-r-100234/", "careers/job/details/req-100234-tax-intern-2027"):
            self.use(None, search)
            board = {"kind": "company", "board": "jobs.co.test/sitemap.xml", "workday": "co.wd1/Site"}
            fact = boards.sitemap_detail(board, "https://jobs.co.test/" + address) if "req-" not in address else None
            if fact:
                self.assertEqual((fact["title"], fact["places"], fact["text"], fact["posted"]), ("2028 Tax Intern", ["Boston, MA"], "Help with returns.", "2026-12-16"))
                self.assertEqual([u.split("myworkdayjobs.com")[1] for u in self.asked], ["/robots.txt", "/wday/cxs/co/Site/jobs", "/wday/cxs/co/Site/job/Boston-MA/2028-Tax-Intern_R-100234-1"])
                self.assertTrue(board["rules"]["open"])                 # kept, so that it isn't asked again for a month
            else:
                self.assertRaisesRegex(RuntimeError, "REQ-100234", boards.sitemap_detail, board, "https://jobs.co.test/" + address)
        self.assertEqual({b["searchText"] for b in asked if b}, {"R-100234", "REQ-100234"})
        self.assertEqual([boards.NUMBER.findall(x)[-1] for x in ("en/jobs/2137146/tax-intern-may-2027/", "jobs/jr15532/tax-intern-2028/", "jobs-details/R-124521/tax-intern")], ["2137146", "jr15532", "R-124521"])

    def test_waits_with_such_a_text_while_workday_turns_us_away(self):
        board = {"kind": "company", "board": "jobs.co.test/sitemap.xml", "workday": "co.wd1/Site"}
        self.use(None)                                                  # the search says no
        self.assertRaises(boards.RateLimited, boards.sitemap_detail, board, "https://jobs.co.test/jobs/r-100234/tax-intern/")
        boards.workday_calls.refusal("https://co.wd1.myworkdayjobs.com/x")
        asked = len(self.asked)
        self.assertRaises(boards.RateLimited, boards.sitemap_detail, board, "https://jobs.co.test/jobs/r-100234/tax-intern/")
        self.assertEqual(len(self.asked), asked)                        # and a data center that rests isn't asked at all

    def test_the_other_kind_of_address(self):
        page = "<loc>https://wd5.myworkdaysite.com/recruiting/firm/Site/job/Boston-MA/Tax-Intern_R1</loc>"
        self.use(lambda url: page, rules=RuntimeError("Board answered 500"))
        self.assertRaises(RuntimeError, list, boards.workday({"kind": "firm", "board": "wd5/firm/Site"}))
        self.use(lambda url: page, rules=RuntimeError("Board answered 422"))              # it has no robots.txt
        jobs = list(boards.workday({"kind": "firm", "board": "wd5/firm/Site"}))
        self.assertEqual(jobs[0]["url"], "https://wd5.myworkdaysite.com/recruiting/firm/Site/job/Boston-MA/Tax-Intern_R1")
        self.assertEqual(self.asked, ["https://wd5.myworkdaysite.com/robots.txt", "https://wd5.myworkdaysite.com/recruiting/firm/Site/siteMap.xml"])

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
        self.assertTrue(board["cut_off"] and board["whole"])
        self.use(lambda url: "".join("<loc>https://x/Site/job/A/Job_%d</loc>" % n for n in range(100)))       # and now the search refuses
        self.assertEqual(len(list(boards.workday(board))), 100)
        self.assertTrue(board["cut_off"] and not board["whole"])

    def test_job_page(self):
        self.use(lambda url: PAGE % "United States of America")
        d = boards.workday_detail(self.BOARD, "/job/Boston/Tax-Intern_R1")
        # Workday takes a posting down as its end date begins, so the last day to apply is the one before.
        self.assertEqual((d["posted"], d["deadline"], d["places"], d["abroad"], d["one_place"]), ("2026-12-14", "2026-12-30", ["Boston"], False, True))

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

    def test_waits_longer_after_each_refusal_and_then_stops(self):
        calls = boards.WorkdayCalls(patience=4)
        for seconds in (15, 30, 60):
            calls.refusal("https://firm.wd1.myworkdayjobs.com/Site/siteMap.xml")
            self.assertAlmostEqual(calls.rest("other.wd1/Site"), seconds, delta=1)
        self.assertEqual(calls.rest("other.wd12/Site"), 0)
        calls.refusal("firm.wd1/Site")
        self.assertEqual(calls.rest("other.wd1/Site"), float("inf"))
        self.assertRaises(boards.Paused, calls.wait, "other.wd1/Site")
        calls.refusal("firm.wd5/Site", after=70)                 # Workday asked for longer
        self.assertAlmostEqual(calls.rest("firm.wd5/Site"), 70, delta=1)
        calls.until = time.monotonic() + 60                      # and that is past the end of this run
        self.assertRaises(boards.Paused, calls.wait, "firm.wd5/Site")

    def test_any_answer_but_a_refusal_resets_the_count(self):
        def answer(url):
            raise boards.Gone("Not found (404)")
        self.use(answer)
        boards.workday_calls.refused["wd1"] = 1
        self.assertRaises(boards.Gone, list, boards.workday(dict(self.BOARD)))
        self.assertEqual(boards.workday_calls.refused["wd1"], 0)

    def test_an_answer_about_the_rules_does_not(self):
        def answer(url):
            if url.endswith("/robots.txt"):
                return ""
            raise boards.RateLimited("no")
        self.use(answer)
        with mock.patch.object(boards.time, "sleep"):
            for count in (1, 2):
                self.assertRaises(boards.RateLimited, list, boards.workday(dict(self.BOARD, rules=None)))
                self.assertEqual(boards.workday_calls.refused["wd1"], count)

    def test_others_are_read_while_a_data_center_rests(self):
        clock, order, lines = [0.0], [], []

        def read(board):
            boards.workday_calls.wait(board["board"])
            order.append((board["name"], clock[0]))
            if board["name"].startswith("Busy"):
                boards.workday_calls.refusal(board["board"])
                raise boards.RateLimited("no")
            boards.workday_calls.answer(board["board"])
            return []
        todo = [{"ats": "workday", "kind": "company", "name": n, "key": n, "board": "x.wd%d/%s" % (1 if n.startswith("Busy") else 12, n[-1])}
                for n in ("Busy 1", "Busy 2", "Calm 1", "Busy 3", "Calm 2", "Calm 3", "Busy 4")]
        state = {b["key"]: {"jobs": [], "ok": "2026-12-0%dT00:00:00Z" % n, "tried": "", "error": "", "fails": 0, "reads": {}} for n, b in enumerate(todo, 1)}
        def tick():                                             # time passes while we choose, too
            clock[0] += 1e-6
            return clock[0]
        with mock.patch.object(time, "monotonic", tick), mock.patch.object(time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s)), \
                mock.patch.dict(boards.READERS, workday=read), mock.patch.object(boards, "workday_calls", boards.WorkdayCalls(patience=3)), \
                mock.patch("builtins.print", lambda line, **_: lines.append(line)):
            scrape.workday_pass(todo, state)
        self.assertEqual([(name, round(at)) for name, at in order], [("Busy 1", 0), ("Calm 1", 4), ("Calm 2", 8), ("Calm 3", 12), ("Busy 2", 16), ("Busy 3", 46)])
        self.assertEqual(lines[-2:], ["wd1      3 checked, 3 of them without an answer, 1 wait for the next run",
                                      "wd12     3 checked, 0 of them without an answer, 0 wait for the next run"])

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

    def test_a_page_without_its_posting_gets_a_second_look(self):
        def blank(*_):
            raise boards.NothingShown("x")
        reads = {}
        old, _ = self.run_check(lambda b: [self.raw()], self.detail, reads=reads)
        long_ago = {k: "2026-01-01T00:00:00Z" for k in reads}
        once, _ = self.run_check(lambda b: [self.raw()], blank, old, reads=dict(long_ago))
        self.assertEqual((len(once), once[0]["missed"]), (1, True))
        self.assertNotIn("missed", self.run_check(lambda b: [self.raw()], self.detail, once, dict(long_ago))[0][0])
        self.assertEqual(self.run_check(lambda b: [self.raw()], blank, once, dict(long_ago))[0], [])
        self.assertEqual(self.run_check(lambda b: [self.raw()], blank)[0], [])           # never seen before, so nothing to keep

    def test_a_page_that_cannot_be_read_lets_the_others_go_first(self):
        def broken(*_):
            raise RuntimeError("Board answered 500")
        reads = {}
        with mock.patch("builtins.print"):
            jobs, _ = self.run_check(lambda b: [self.raw()], broken, reads=reads)
        self.assertFalse(jobs[0].get("read"))
        self.assertTrue(timedelta(days=2) < scrape.now() - scrape.when(reads[jobs[0]["id"]]) < scrape.DETAIL_AGAIN)

    def test_a_list_that_is_suddenly_empty_is_not_believed_at_once(self):
        board = dict(self.BOARD, ats="lever")
        near_one = dict(self.raw(place="Boston, MA"), firstSeen="2026-12-01T00:00:00Z", places=["Boston, MA"], topic="accounting")
        row = {"jobs": [near_one], "ok": "2026-12-01T00:00:00Z", "tried": "", "error": "", "fails": 0, "reads": {}}

        def go(rows):
            with mock.patch.dict(boards.READERS, lever=lambda b: rows), mock.patch("builtins.print"):
                scrape.update(board, row)
            return len(row["jobs"]), row["error"]
        self.assertEqual(go([]), (1, "Its list came back empty"))
        self.assertTrue(row["failing"])
        self.assertEqual(go([dict(self.raw(place="Boston, MA"), partial=False)]), (1, ""))
        self.assertEqual((row["failing"], "empty" in row), ("", False))
        go([])
        row["empty"] = scrape.stamp(scrape.now() - timedelta(hours=3))
        self.assertEqual(go([]), (0, ""))
        row["jobs"] = [near_one]
        self.assertEqual(go([dict(self.raw(), title="Sales Manager")]), (0, ""))         # a list with other things on it is a real one

    def test_a_posting_that_was_only_away_for_a_while_is_not_new(self):
        board, row = dict(self.BOARD, ats="lever"), {"jobs": [], "ok": "", "tried": "", "error": "", "fails": 0, "reads": {}}
        clock = [datetime(2026, 12, 1, tzinfo=timezone.utc)]

        def go(days, *rows):
            clock[0] += timedelta(days=days)
            with mock.patch.dict(boards.READERS, lever=lambda b: list(rows)), mock.patch("builtins.print"), mock.patch.object(scrape, "now", lambda: clock[0]):
                scrape.update(board, row)
            return [j["firstSeen"][:10] for j in row["jobs"]]
        one, other = (dict(self.raw(n, title, "Boston, MA"), partial=False) for n, title in (("1", "Tax Intern"), ("2", "Audit Intern")))
        self.assertEqual(go(0, one, other), ["2026-12-01"] * 2)
        self.assertEqual(go(3, other), ["2026-12-01"])
        self.assertEqual(go(2, one, other), ["2026-12-01"] * 2)
        go(1, other)
        self.assertEqual(go(9, one, other), ["2026-12-16", "2026-12-01"])             # posted again after more than a week
        self.assertEqual(row["was"], {})

    def test_a_posting_that_is_not_shown_does_not_hide_its_twin(self):
        job = {"id": "1", "company": "Firm", "title": "Summer Internship", "topic": "plain", "places": ["Boston, MA"], "url": "https://x.test/1", "firstSeen": "2026-12-01T00:00:00Z", "suits": False}
        twin, repeat = dict(job, id="2", suits=True, firstSeen="2026-12-02T00:00:00Z"), dict(job, id="3", suits=True, firstSeen="2026-12-03T00:00:00Z")
        self.assertEqual([j["id"] for j in scrape.tidy([job, twin, repeat]) if scrape.settled(j) == "near"], ["2"])

    def test_a_closing_date_in_the_text_can_change(self):
        board, text = dict(self.BOARD, ats="lever"), "Applications are due %s."
        raw = dict(self.raw(place="Boston, MA"), text=text % "January 5, 2099", posted="2098-12-20", url="http://x.test/1")
        job = scrape.build(raw, board, None)
        self.assertEqual((job["deadline"], job["url"]), ("2099-01-05", "https://x.test/1"))
        self.assertEqual(scrape.build(dict(raw, text=text % "January 31, 2099"), board, job)["deadline"], "2099-01-31")
        self.assertEqual(scrape.build(dict(raw, text="Join us."), board, job)["deadline"], "")
        self.assertEqual(scrape.build(dict(raw, deadline="2099-02-01"), board, job)["deadline"], "2099-01-05")      # the text is stricter than the job system
        self.assertEqual(scrape.build(dict(raw, text="Join us.", deadline="2099-02-01"), board, job)["deadline"], "2099-02-01")
        with mock.patch.object(scrape, "now", lambda: datetime(2099, 1, 10, tzinfo=timezone.utc)):                    # but an old date in a posting that is still up says nothing
            self.assertEqual(scrape.build(dict(raw, deadline="2099-02-01"), board, job)["deadline"], "2099-02-01")

    def test_facts_that_are_only_kept_when_there_are_any(self):
        board = dict(self.BOARD, ats="lever")
        raw = dict(self.raw(place="Boston, MA"), text="Hybrid. A part-time internship for rising seniors. We do not sponsor visas.")
        job = scrape.build(raw, board, None)
        self.assertEqual([job[k] for k in ("setting", "hours", "standing", "visa")], ["Hybrid", "Part-time", "Rising senior", "No visa sponsorship"])
        job = scrape.build(dict(raw, text="Join us."), board, job)
        self.assertFalse({"setting", "hours", "standing", "visa", "work", "says", "season", "label", "office"} & set(job))

    def test_the_office_in_the_text_beats_the_head_office(self):
        board, raw = dict(self.BOARD, ats="lever"), dict(self.raw(place="New York, NY"), partial=False)
        job = scrape.build(dict(raw, text="This position is in-person based out of our New Jersey office."), board, None)
        self.assertEqual((job["places"], scrape.settled(job)), (["New Jersey"], "elsewhere"))
        self.assertEqual(scrape.build(raw, board, job)["places"], ["New Jersey"])                    # also when only the list is read
        for places, text in ((["New York, NY", "Newark, NJ"], "This role is based in our New Jersey office."), (["New York, NY"], "This role is based in our New York office.")):
            self.assertEqual(scrape.build(dict(raw, places=places, text=text), board, None)["places"][0], "New York City, NY", text)

    def test_a_list_that_only_names_the_state_keeps_the_town(self):
        board, raw = dict(self.BOARD, ats="oracle"), dict(self.raw(place="MA, United States"), partial=False)
        job = scrape.build(raw, board, None)
        self.assertEqual(job["places"], ["Massachusetts"])
        scrape.add_detail(job, {"places": ["Boston, MA"], "text": "Join us."}, board)
        for place, want in (("MA, United States", "Boston, MA"), ("United States", "Boston, MA"), ("NY, United States", "New York"), ("Remote", "Remote"), ("Lowell, MA, United States", "Lowell, MA")):
            self.assertEqual(scrape.build(dict(raw, places=[place]), board, job)["places"], [want], place)

    def test_a_posting_that_gets_another_office_is_read_again(self):
        reads = {}
        old, _ = self.run_check(lambda b: [self.raw()], lambda *_: dict(self.detail(), places=["Dallas, TX", "Tampa, FL"]), reads=reads)
        self.assertEqual(scrape.settled(old[0]), "elsewhere")
        reads.update({k: scrape.stamp(scrape.now() - timedelta(hours=5)) for k in reads})
        same, _ = self.run_check(lambda b: [self.raw()], None, old, dict(reads))
        self.assertEqual(scrape.settled(same[0]), "elsewhere")
        more, _ = self.run_check(lambda b: [self.raw(place="3 Locations")], None, old, reads, feed=self.detail)
        self.assertEqual((more[0]["places"], scrape.settled(more[0])), (["Boston, MA", "Hartford, CT"], "near"))

    def test_the_season_of_the_heading_above_a_link(self):
        board, raw = dict(self.BOARD, ats="page"), dict(self.raw(title="2027 Tax Internship", place="Boston, MA"), season="Summer 2027", text="Join us.")
        self.assertEqual(scrape.build(raw, board, None)["seasons"], ["Summer 2027"])
        self.assertEqual(scrape.build(dict(raw, title="Winter 2028 Tax Internship"), board, None)["seasons"], ["Winter 2028"])

    def test_the_pay_a_job_system_gives_goes_first(self):
        board, raw = dict(self.BOARD, ats="lever"), dict(self.raw(place="Boston, MA"), text="Our cashiers make $15 - $16 per hour.")
        self.assertEqual(scrape.build(dict(raw, pay="$25 - $30 per hour"), board, None)["pay"], "$25–30/hr")
        self.assertEqual(scrape.build(dict(raw, pay="Competitive"), board, None)["pay"], "$15–16/hr")

    def test_the_season_a_page_gives_stays_when_the_title_only_has_a_year(self):
        board, raw = dict(self.BOARD, ats="oracle"), dict(self.raw(title="2027 Corporate Tax Internship", place="Boston, MA"), guess=False)
        job = scrape.build(raw, board, None)
        self.assertEqual(job["seasons"], ["2027"])
        scrape.add_detail(job, {"text": "The internship runs from June to August 2027."}, board)
        self.assertEqual(job["seasons"], ["Summer 2027"])
        self.assertEqual(scrape.build(raw, board, job)["seasons"], ["Summer 2027"])
        for title, want in (("2027 Corporate  Tax Intern", "Summer 2027"), ("2028 Corporate Tax Internship", "2028"), ("Corporate Tax Internship, Fall 2027", "Fall 2027"), ("Corporate Tax Internship", "Summer 2027")):
            self.assertEqual(scrape.build(dict(raw, title=title), board, job)["seasons"], [want], title)

    def test_a_list_that_is_a_day_off_does_not_change_the_date(self):
        board, raw = dict(self.BOARD, ats="paylocity"), dict(self.raw(place="Boston, MA"), posted="2026-10-14")
        job = scrape.build(raw, board, None)
        self.assertEqual(job["posted"], "2026-10-14")
        scrape.add_detail(job, {"posted": "2026-10-13", "text": "Join us."}, board)
        self.assertEqual(scrape.build(raw, board, job)["posted"], "2026-10-13")
        self.assertEqual(scrape.build(dict(raw, posted="2026-12-01"), board, job)["posted"], "2026-12-01")         # posted again

    def test_the_agency_is_part_of_the_employers_name(self):
        board = dict(self.BOARD, ats="lever", name="City")
        job = scrape.build(dict(self.raw(), agency="Department of Finance"), board, None)
        self.assertEqual(job["company"], "City, Department of Finance")
        scrape.add_detail(job, {"agency": "Office of Payroll", "text": "x"}, board)
        self.assertEqual(scrape.build(self.raw(), board, job)["company"], "City, Office of Payroll")      # a list without agencies keeps it

    def test_first_seen_and_places_survive_an_update(self):
        old, _ = self.run_check(lambda b: [self.raw()], self.detail)
        old[0]["firstSeen"] = "2026-01-01T00:00:00Z"
        new, _ = self.run_check(lambda b: [self.raw()], self.main_office, old)
        self.assertEqual((new[0]["firstSeen"], new[0]["places"]), ("2026-01-01T00:00:00Z", ["Boston, MA", "Hartford, CT"]))
        self.assertNotIn("partial", new[0])

    def test_nothing_is_posted_tomorrow(self):
        with mock.patch.object(scrape, "today", lambda: scrape.date(2027, 1, 4)):
            for posted, want in (("2027-01-05", "2027-01-04"), ("2027-01-04", "2027-01-04"), ("2026-12-20", "2026-12-20")):
                job = scrape.build(dict(self.raw(), posted=posted), self.BOARD, None)
                self.assertEqual(job["posted"], want)
                scrape.add_detail(job, {"posted": posted, "text": "Join us."}, self.BOARD)                # and its own page may say so too
                self.assertEqual(job["posted"], want)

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

    def test_an_employer_whose_titles_never_say_it(self):
        def ask(text, **board):
            with mock.patch.object(self, "BOARD", dict(self.BOARD, kind="company", **board)):
                jobs, _ = self.run_check(lambda b: [self.raw(title="Portfolio Analyst Intern", place="")], lambda *_: {"places": [], "text": text})
            return [(scrape.settled(j), j["places"], j["topic"]) for j in jobs]
        self.assertEqual(ask("Location: Boston, MA. Pursuing a degree in Finance or Accounting.", wide=True), [("near", ["Boston, MA"], "plain")])
        self.assertEqual(ask("Location: Boston, MA. Pursuing a degree in Urban Planning.", wide=True), [("elsewhere", ["Boston, MA"], "plain")])
        self.assertEqual(ask("Location: Boston, MA. Pursuing a degree in Finance or Accounting."), [])

    def test_finance_role_turned_down_by_an_older_rule_is_read_again(self):
        def stored(**more):
            job = dict(self.raw(place="Boston-MA"), title="Finance Intern", topic="finance", places=["Boston, MA"], states=["MA"], read=True, firstSeen="2026-12-01T00:00:00Z")
            row = {"jobs": [dict(job, **more)], "ok": "2026-12-01T00:00:00Z", "reads": {"1": scrape.stamp(scrape.now())}}
            with mock.patch.object(scrape, "load", lambda path, default: {"x/y": row} if path.endswith("quick.json") else default):
                row = scrape.load_state([{"key": "x/y", "ats": "x", "name": "Y", "kind": "company"}])["x/y"]
            return scrape.settled(row["jobs"][0]), scrape.worth_reading(row["jobs"][0], {"ats": "x"}, row["reads"])
        self.assertEqual(stored(asks=False), ("unsure", True))
        self.assertEqual(stored(asks=True), ("near", True))
        self.assertEqual(stored(suits=False), ("elsewhere", False))

    def test_new_rules_make_stored_postings_due_until_they_are_read(self):
        job = {"id": "1", "title": "Tax Intern", "places": ["Boston, MA"], "states": ["MA"], "read": True, "more": "/1", "firstSeen": "2026-12-01T00:00:00Z"}
        memory = {"x/y": {"jobs": [job, dict(job, id="2", places=["Dallas, TX"], states=["TX"])], "ok": "2026-12-01T00:00:00Z", "parser": 1, "reads": dict.fromkeys("12", scrape.stamp(scrape.now()))}}
        for _ in range(2):                                           # its employer isn't due in the first run
            with mock.patch.object(scrape, "load", lambda path, default: memory if path.endswith("quick.json") else default):
                row = scrape.load_state([{"key": "x/y", "ats": "x", "name": "Y", "kind": "company"}])["x/y"]
            memory = json.loads(json.dumps({"x/y": row}))
            self.assertEqual([scrape.worth_reading(j, {"ats": "x"}, row["reads"]) for j in row["jobs"]], [True, False])

    def test_a_list_made_with_new_rules_fills_an_older_memory(self):
        job = {"id": "1", "board": "x/y", "title": "Tax Intern", "places": ["Boston, MA"], "states": ["MA"], "read": True, "more": "/1", "firstSeen": "2026-12-01T00:00:00Z"}
        def facts(stored, listed):
            files = {"quick.json": {"x/y": {"jobs": [job], "ok": "2026-12-02T00:00:00Z", "parser": stored, "reads": {"1": scrape.stamp(scrape.now())}}}, "jobs.json": {"parser": listed, "jobs": [dict(job, does=["File returns"])]}}
            with mock.patch.object(scrape, "load", lambda path, default: files.get(os.path.basename(path), default)):
                row = scrape.load_state([{"key": "x/y", "ats": "x", "name": "Y", "kind": "company"}])["x/y"]
            return [j.get("does") for j in row["jobs"]], row["reads"]["1"] == ""
        self.assertEqual(facts(1, scrape.PARSER), ([["File returns"]], True))                      # and it is read again soon all the same
        self.assertEqual(facts(1, 1), ([None], True))
        self.assertEqual(facts(scrape.PARSER, scrape.PARSER), ([None], False))                     # a memory that is up to date knows better

    def test_a_finance_role_with_other_offices_waits_for_the_full_list(self):
        jobs, _ = self.run_check(lambda b: [self.raw(title="Finance Intern")], lambda *_: dict(self.main_office(), text="Pursuing a degree in Accounting"))
        self.assertEqual((jobs[0]["places"], jobs[0]["suits"], scrape.settled(jobs[0])), (["Hartford, CT"], True, "unsure"))

    def test_a_place_that_is_only_the_country_could_be_here(self):
        job = {"id": "1", "title": "Tax Intern", "topic": "accounting", "places": ["United States"], "more": "/1"}
        self.assertEqual([scrape.settled(j) for j in (job, dict(job, read=True), dict(job, topic="finance"), dict(job, topic="finance", suits=True), dict(job, topic="finance", suits=False))],
                         ["unsure", "unsure", "unsure", "unsure", "elsewhere"])
        self.assertTrue(scrape.worth_reading(job, {"ats": "taleo"}, {}))
        self.assertFalse(scrape.worth_reading(dict(job, read=True), {"ats": "taleo"}, {"1": scrape.stamp(scrape.now() - timedelta(hours=9))}))

    def test_what_its_page_said_about_the_country_is_remembered(self):
        job = {"id": "1", "title": "Tax Intern", "places": ["Chelmsford, MA"], "states": ["MA"], "abroad": True, "read": True, "firstSeen": "2026-12-01T00:00:00Z", "agency": "Unit"}
        with mock.patch.object(scrape, "load", lambda path, default: {"x/y": {"jobs": [job], "ok": "2026-12-01T00:00:00Z"}} if path.endswith("quick.json") else default):
            kept = scrape.load_state([{"key": "x/y", "ats": "x", "name": "Y", "kind": "company"}])["x/y"]["jobs"][0]
        self.assertEqual((kept["abroad"], kept["company"]), (True, "Y, Unit"))

    def test_the_longest_waiting_go_first_and_time_can_run_out(self):
        clock, seen = [0.0], []
        todo = [{"key": k, "ats": "lever", "kind": "firm"} for k in ("fresh", "old", "never", "older")]
        state = {k: {"ok": ok, "tried": "", "jobs": []} for k, ok in (("fresh", "2026-12-09"), ("old", "2026-12-02"), ("never", ""), ("older", "2026-12-01"))}

        def update(board, _):
            seen.append(board["key"])
            clock[0] += 10
        with mock.patch.object(scrape, "update", update), mock.patch.object(scrape, "ThreadPoolExecutor", lambda _: real(1)), \
                mock.patch.object(scrape.time, "monotonic", lambda: clock[0]), mock.patch.object(boards, "until", 25):
            scrape.quick_pass(todo, state)
        self.assertEqual(seen, ["never", "older", "old"])

    def test_whose_turn(self):
        def row(fails=0, **minutes):
            return dict({"ok": "", "tried": "", "fails": fails, "jobs": []}, **{k: scrape.stamp(scrape.now() - scrape.timedelta(minutes=m)) for k, m in minutes.items()})
        rows = {"newer": row(tried=40, ok=40), "refused": row(1, tried=5, ok=300), "old": row(tried=90, ok=90), "never": row(), "rested": row(4, tried=100, ok=900)}
        self.assertEqual(sorted(rows, key=lambda k: scrape.turn(self.BOARD, rows[k])), ["never", "rested", "old", "newer", "refused"])
        self.assertEqual(sorted(("firm", "company"), key=lambda k: scrape.turn({"kind": k}, row(tried=60, ok=60))), ["firm", "company"])
        rows = {"seen whole": row(tried=60, ok=60, whole=60), "newest only": row(tried=40, ok=40, whole=2000)}
        self.assertEqual(sorted(rows, key=lambda k: scrape.turn(self.BOARD, rows[k])), ["newest only", "seen whole"])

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
        self.assertEqual([(f["name"], f["open"], f["takes"], f["url"]) for f in found],
                         [("Takes", False, True, "https://takes.test/jobs"), ("Unread", False, False, "https://unread.test"), ("Until", True, True, "https://until.test")])
        self.assertEqual(found[1]["spots"], {"boston": ["Boston, MA"], "chicago": ["Chicago, IL"]})
        self.assertEqual(len(scrape.worth_asking(rows, date(2027, 1, 10))), 2)
        rows[3].update(later={"note": "Had an audit intern.", "url": "https://later.test"}, down="2027-01-15")
        for on, want in ((date(2027, 1, 9), ("Until January 9. Its job list is down until about January 15.", True, "https://until.test")),
                         (date(2027, 1, 15), ("Had an audit intern. Its job list is down until about January 15.", False, "https://later.test")),
                         (date(2027, 1, 16), ("Had an audit intern.", False, "https://later.test"))):
            last = scrape.worth_asking(rows, on)[-1]
            self.assertEqual((last["note"], last["open"], last["url"]), want)

    def test_the_employer_list_itself(self):
        rows = scrape.load(os.path.join(os.path.dirname(os.path.abspath(scrape.__file__)), "boards.json"), [])
        for day in (date(2026, 12, 30), date(2036, 1, 1)):                       # now, and when every "until" is over
            for row in scrape.worth_asking(rows, day):
                self.assertRegex(row["url"], r"^https?://[\w-]+(\.[\w-]+)+(/|$)", row["name"])
                self.assertTrue(row["spots"], row["name"])
        lists = [(b["ats"], b["board"].lower()) for b in rows if b["ats"] != "none"]
        self.assertEqual([b for b in lists if lists.count(b) > 1], [])
        self.assertEqual({b["ats"] for b in rows} - set(boards.READERS), {"none"})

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
        job = {"title": "Audit Intern", "kind": "firm", "topic": "accounting", "places": ["New York City, NY", "Atlanta, GA", "Los Angeles, CA"], "states": ["CA", "GA", "NY"]}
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
    places = "Boston, MA", "Dallas, TX", "Boston, MA"                # the third repeats the first
    more = ()

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.at = lambda *names: os.path.join(folder.name, *names)
        for name, value in dict(HERE=folder.name, DATA=folder.name, JOBS=self.at("jobs.json"), STATUS=self.at("status.json"), SOURCES=self.at("sources.json"), STATE=self.at("state"), EMPLOYERS=self.at("employers.json")).items():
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
            for n, place in enumerate(self.places):
                yield {"id": str(n), "title": "Tax Intern Summer 2099", "url": "https://x.test/%d" % n, "places": [place], "text": self.text}
            yield from self.more

        def workday(board):
            yield {"id": "R1", "title": title, "url": "https://x.test/R1", "places": ["Hartford-CT"], "more": "/R1", "partial": True, "guess": True}
            yield {"id": "R2", "title": "Audit Intern", "url": "https://x.test/R2", "places": ["Boston-MA"], "more": "/R2", "partial": True, "guess": True}
        with mock.patch.dict(boards.READERS, lever=lever, workday=workday), mock.patch("builtins.print"), \
                mock.patch.dict(boards.DETAILS, workday=lambda b, more: {"places": ["Hartford" if more == "/R1" else "Boston"], "one_place": True, "text": "x"}), \
                mock.patch.object(boards, "workday_feed", lambda *_: None), mock.patch.object(boards, "workday_calls", boards.WorkdayCalls()):
            scrape.run(SimpleNamespace(**dict(dict(workday=False, all=False, only=None), **flags)))
        return scrape.load(scrape.JOBS, {}).get("jobs"), scrape.load(scrape.STATUS, {})

    def test_half_an_emoji_does_not_stop_the_update(self):
        self.more = ({"id": "8", "title": "Tax Intern \ud83d", "url": "https://x.test/8", "places": ["Quincy, MA"], "text": self.text},)
        jobs, _ = self.go()
        self.assertEqual(sorted(j["title"].strip() for j in jobs), ["Tax Intern", "Tax Intern Summer 2099"])
        self.assertTrue(os.path.exists(self.at("new-all.xml")))

    def test_the_two_runs_share_one_list(self):
        jobs, status = self.go()
        self.assertEqual([(j["company"], j["spots"]) for j in jobs], [("Quick Co", {"boston": ["Boston, MA"]})])
        sources = scrape.load(scrape.SOURCES, {})
        self.assertEqual((sources["lever/broken"]["error"], sources["workday/slow.wd1/Site"]["ok"], status["maybe"], status["employers"]), ("Board answered 500", "", [], 3))
        with open(self.at("new-ma.xml"), encoding="utf-8") as f:
            self.assertEqual(f.read().count("<entry>"), 1)

        jobs, _ = self.go(workday=True)                 # leaves the site's files for the next quick run
        self.assertEqual(len(jobs), 1)
        jobs, status = self.go()
        self.assertEqual(sorted(j["company"] for j in jobs), ["Quick Co", "Slow Firm"])
        self.assertEqual([(m["company"], m["places"]) for m in status["maybe"]], [("Slow Firm", ["Hartford, CT"])])
        self.assertTrue(scrape.load(scrape.SOURCES, {})["workday/slow.wd1/Site"]["ok"])

    def test_postings_written_up_by_hand(self):
        row = {"employer": "Broken Co", "title": "Accounting Intern", "url": "https://x.test/h", "places": ["Quincy, MA"], "fields": ["Accounting"], "seasons": ["Summer 2099"],
               "graduation": "Dec 2098 – May 2099", "seen": "2026-12-30", "until": "2099-01-01"}
        scrape.save(self.at("byhand.json"), [row, dict(row, title="Old Intern", until="2020-01-01"), dict(row, title="Closed Intern", deadline="2020-01-01"), dict(row, title="Far Intern", places=["Dallas, TX"]),
                                             dict(row, employer="Quick Co", title="Tax intern summer 2099"),
                                             dict({k: row[k] for k in ("employer", "url", "places", "seen", "until")}, title="Bare Accounting Intern")])
        jobs, _ = self.go()
        self.assertEqual(sorted(j["title"] for j in jobs), ["Accounting Intern", "Bare Accounting Intern", "Tax Intern Summer 2099"])       # the last one is on Quick Co's own list
        bare = next(j for j in jobs if j["title"].startswith("Bare"))
        self.assertEqual((bare["seasons"], bare["fields"], bare["pay"], bare["graduates"]), ([], [], "", []))       # the page counts on these
        hand = next(j for j in jobs if j["board"] == "hand" and j is not bare)
        self.assertEqual((hand["id"], hand["by"], hand["kind"], hand["spots"], hand["graduates"]), ("hand/broken-co-accounting-intern-summer-2099-quincy-ma", "hand", "company", {"boston": ["Quincy, MA"]}, ["2098-12", "2099-05"]))
        self.assertEqual(self.go()[0], jobs)

    def test_when_it_can_start(self):
        self.text = "Summer 2099 internship. The program starts on June 8, 2099."
        row = {"employer": "Broken Co", "title": "Accounting Intern", "url": "https://x.test/h", "places": ["Quincy, MA"], "seasons": ["Fall 2099"], "seen": "2026-12-30", "until": "2099-01-01"}
        scrape.save(self.at("byhand.json"), [row, dict(row, title="Audit Intern", dates="Jul 6 – Aug 7 or Sep 8 – Dec 18"), dict(row, title="Tax Intern", seasons=[])])
        jobs, _ = self.go()
        self.assertEqual({j["title"]: j.get("starts") for j in jobs}, {"Tax Intern Summer 2099": ["2099-06-08"], "Accounting Intern": ["2099-07-01/2099-10-31"], "Audit Intern": ["2099-07-06", "2099-09-08"], "Tax Intern": None})
        self.assertEqual(self.go()[0], jobs)

    def test_from_home_anywhere_in_the_country(self):
        for text, there in (("This position is fully remote and can be based anywhere in the U.S. Compensation: $20 an hour", True), ("Location: Remote (anywhere in the US)", True), ("Work from anywhere in the country.", True),
                            ("Fully remote position. We have customers anywhere in the USA", False), ("This position is remote.", False), ("You can live anywhere in the USSR", False)):
            self.assertEqual(parse.anywhere(text), there, text)
        self.places = "Remote", "Dallas, TX", "Boston, MA"
        self.more = ({"id": "8", "title": "Audit Intern Summer 2099", "url": "https://x.test/8", "places": ["Remote"], "text": "This position is fully remote, for people who live in Texas."},
                     {"id": "9", "title": "Accounting Intern Summer 2099", "url": "https://x.test/9", "places": ["United States"], "text": "This is a remote internship. You can live anywhere in the United States."})
        self.text = "This position is fully remote and can be based anywhere in the U.S. Application closes: February 14, 2099."
        row = {"employer": "Broken Co", "title": "Tax Intern", "url": "https://x.test/h", "places": ["Remote"], "setting": "Remote", "seen": "2026-12-30", "until": "2099-01-01"}
        scrape.save(self.at("byhand.json"), [row, dict(row, title="Far Tax Intern", places=["Dallas, TX"])])
        jobs, status = self.go()
        self.assertEqual(sorted((j["company"], j["url"][-1], j["setting"], str(j["spots"])) for j in jobs if not j["spots"]), [("Broken Co", "h", "Remote", "{}"), ("Quick Co", "0", "Remote", "{}"), ("Quick Co", "9", "Remote", "{}")])
        self.assertEqual([j["url"] for j in jobs if j["spots"]], ["https://x.test/2"])
        self.assertEqual(status["maybe"], [])
        for name in ("new-ma.xml", "new-chicago.xml", "new-all.xml"):
            with open(self.at(name), encoding="utf-8") as f:
                self.assertEqual(f.read().count("<entry>"), 3 + (name != "new-chicago.xml"), name)
        with open(self.at("closing-nyc.ics"), encoding="utf-8") as f:
            self.assertIn("Tax Intern Summer 2099", f.read())
        self.assertEqual(self.go()[0], jobs)

    def test_from_home_by_the_lists_own_place(self):
        def row(n, place, text):
            return {"id": n, "title": "Audit Intern %s Summer 2099" % n, "url": "https://x.test/" + n, "places": [place], "text": text}
        self.text = "This position is remote."
        self.places = "Remote - United States", "Dallas, TX", "Boston, MA"
        self.more = (row("7", "US - Remote (Any Location)", "Help with SOX."), row("8", "Remote - United States", "Help with SOX. You must live in Ohio."), row("9", "United States", "Help with SOX."),
                     row("10", "United States", "This is a remote position."), row("11", "Remote", "This is a remote position."), row("12", "Remote - US", "This is a hybrid role."))
        jobs, status = self.go()
        self.assertEqual(sorted((j["url"].rsplit("/", 1)[1], j["setting"]) for j in jobs if not j["spots"]), [("0", "Remote"), ("10", "Remote"), ("7", "Remote")])
        self.assertEqual(self.go()[0], jobs)

    def test_when_the_employer_says_it_elsewhere(self):
        self.text = "Summer 2099 internship."
        row = {"employer": "Broken Co", "title": "Tax Intern", "url": "https://x.test/h", "places": ["Quincy, MA"], "seasons": ["Summer 2099"], "seen": "2026-12-30", "until": "2099-01-01"}
        scrape.save(self.at("byhand.json"), [dict(row, title=title + " Tax Intern", **more) for title, more in {
            "Bare": {}, "June": {"dates": "June – August"}, "May": {"dates": "Late May – August"}, "Exact": {"dates": "Jun 15 – Aug 20"}, "Fall": {"seasons": ["Fall 2099"]}, "Two": {"seasons": ["Spring 2099", "Summer 2099"]}}.items()])
        runs = [{"season": "Summer 2099", "dates": "Jun 8 – Aug 14", "from": "https://x.test/program", "by": "its internship page"}, {"season": "Summer 2098", "dates": "Jun 2 – Aug 8", "from": "https://x.test/old", "by": "its internship page"}]
        scrape.save(self.at("employers.json"), {"Broken Co": {"runs": runs}})
        jobs, _ = self.go()
        said = {j["title"].split()[0]: (j.get("dates"), j.get("datesFrom"), j["starts"]) for j in jobs if j["company"] == "Broken Co"}
        self.assertEqual(said["Bare"], ("Jun 8 – Aug 14", "https://x.test/program", ["2099-06-08"]))
        self.assertEqual(said["June"], said["Bare"])
        self.assertEqual([said[x][1] for x in ("May", "Exact", "Fall", "Two")], [None] * 4)           # the posting itself knows better, or it is another season
        self.assertEqual(said["Exact"][2], ["2099-06-15"])
        self.assertEqual(self.go()[0], jobs)

    def test_right_away_counts_only_without_a_season(self):
        self.text = "Summer 2099 internship. To start as soon as possible, full time."
        row = {"employer": "Broken Co", "title": "Tax Intern", "url": "https://x.test/h", "places": ["Quincy, MA"], "dates": "Right away", "seen": "2026-12-30", "until": "2099-01-01"}
        scrape.save(self.at("byhand.json"), [row])
        jobs = {j["title"]: j for j in self.go()[0]}
        summer, now = jobs["Tax Intern Summer 2099"], jobs["Tax Intern"]
        self.assertEqual((summer.get("dates"), summer["starts"], now["dates"]), (None, ["2099-05-01/2099-07-31"], "Right away"))
        self.assertRegex(now["starts"][0], r"^20\d\d-\d\d-\d\d/20\d\d-\d\d-\d\d$")

    def test_a_second_look_at_a_posting_by_hand_does_not_make_it_new(self):
        row = {"employer": "Broken Co", "title": "Accounting Intern", "url": "https://x.test/h", "places": ["Quincy, MA"], "seen": "2026-12-30", "until": "2099-01-01"}
        scrape.save(self.at("byhand.json"), [row])
        self.go()
        scrape.save(self.at("byhand.json"), [dict(row, seen="2027-02-01", pay="$20/hr"), dict(row, places=["Chicago, IL"], seen="2027-02-01")])
        jobs = [j for j in self.go()[0] if j["board"] == "hand"]
        self.assertEqual({(j["places"][0], j["firstSeen"][:10], j["pay"]) for j in jobs}, {("Quincy, MA", "2026-12-30", "$20/hr"), ("Chicago, IL", "2027-02-01", "")})
        self.assertEqual(len({j["id"] for j in jobs}), 2)                # the same job in two cities is two postings

    def test_a_posting_by_hand_lives_as_long_as_it_is_on_the_employers_list(self):
        row = {"employer": "Quick Co", "title": "Early careers program", "url": "https://x.test/apply?job=5001", "places": ["Boston, MA"], "seen": "2026-12-30", "until": "2099-01-01", "pay": "$30/hr", "note": "One application for all teams."}
        scrape.save(self.at("byhand.json"), [row])
        listed = lambda jobs: [(j["title"], j["board"], j["pay"], j.get("note")) for j in jobs if j["title"].startswith("Early")]
        self.assertEqual(listed(self.go()[0]), [("Early careers program", "hand", "$30/hr", "One application for all teams.")])      # not on the list so far: only we know of it
        self.more = [{"id": "5001", "title": "Early Careers Program 2099", "url": "https://x.test/5001", "places": ["Boston, MA"], "text": "Pay: $31 per hour"}]
        self.assertEqual(listed(self.go()[0]), [("Early Careers Program 2099", "lever/quick", "$31/hr", "One application for all teams.")])  # its title alone would not have counted
        self.more = []
        self.assertEqual(listed(self.go()[0]), [])                       # taken down, long before "until"
        self.assertEqual(listed(self.go()[0]), [])

    def test_which_posting_a_link_leads_to(self):
        for link, number, url, want in (("https://boards.test/co/jobs/4721074005", "4721074005", "https://co.test/jobs?gh_jid=4721074005", True), ("https://co.test/job/848", "848", "https://co.test/x", True),
                                        ("https://co.test/job/1848", "848", "https://co.test/x", False), ("https://uni.test/jobs/co-audit-intern/", "audit-intern", "https://co.test/careers", False),
                                        ("https://co.test/a", "12", "http://co.test/a", True), ("https://co.test/12", "12", None, False)):
            self.assertEqual(scrape.is_at(link, number, url), want, link)
        self.assertTrue(scrape.is_theirs({"employer": "City of New York, Office of Payroll Administration"}, "City of New York"))
        self.assertFalse(scrape.is_theirs({"employer": "Fox News Media"}, "FOX"))

    def test_what_someone_read_in_a_posting_fills_the_gaps(self):
        listed = self.go()[0][0]
        self.assertEqual((listed["pay"], listed["board"]), ("", "lever/quick"))
        row = {"employer": "Quick Co", "title": "Something else", "url": listed["url"], "places": ["Chicago, IL"], "seen": "2026-12-30", "until": "2099-01-01", "pay": "$17/hr", "does": ["File invoices"], "fields": ["Audit"], "seasons": ["Fall 2099"]}
        scrape.save(self.at("byhand.json"), [row])
        self.assertEqual(self.go()[0], [dict(listed, pay="$17/hr", does=["File invoices"], fields=["Audit"], picked=True)])
        self.assertEqual(scrape.fill_in([dict(listed, topics=["Tax provision"])], [dict(row, topics=["Payroll"])])[0]["topics"], ["Payroll"])      # a menu can fool us, not a person
        scrape.save(self.at("byhand.json"), [dict(row, deadline="2020-01-01")])
        self.assertEqual(self.go()[0], [])                               # it says there that it has closed

    def test_the_same_job_posted_once_per_town_is_not_hiding_offices(self):
        self.go(workday=True, title="Audit Intern")
        self.assertEqual(self.go(title="Audit Intern")[1]["maybe"], [])

    def test_a_posting_elsewhere_that_names_an_office_here_might_count(self):
        self.text = "You can commute to our Dallas, TX or Waltham, MA office."
        self.assertEqual([(m["company"], m["places"]) for m in self.go()[1]["maybe"]], [("Quick Co", ["Dallas, TX"])])

    def test_a_posting_that_only_names_the_country_might_count(self):
        self.places = ("United States",)
        self.assertEqual([(m["company"], m["places"]) for m in self.go()[1]["maybe"]], [("Quick Co", ["United States"])])
        with mock.patch.object(parse, "is_match", lambda *_: False), mock.patch.object(parse, "topic", lambda *_: "finance"):
            self.assertEqual(self.go()[1]["maybe"], [])                  # a finance posting that doesn't ask for accounting

    def test_postings_go_when_their_list_has_failed_for_weeks(self):
        self.go()
        path = self.at("state", "quick.json")
        for days, left in ((13, 1), (15, 0)):
            state = scrape.load(path, {})
            state["lever/quick"]["failing"] = scrape.stamp(scrape.now() - timedelta(days=days))
            scrape.save(path, state)
            with mock.patch.object(scrape, "due", lambda *_: False):
                self.assertEqual(len(self.go()[0]), left)

    def test_a_published_posting_newer_than_the_memory_is_kept(self):
        jobs, _ = self.go()
        late = dict(jobs[0], id="workday/slow.wd1/Site:R9", board="workday/slow.wd1/Site", company="Slow Firm", kind="firm", firstSeen="2099-01-01T00:00:00Z")
        scrape.save(scrape.JOBS, {"jobs": jobs + [late]})            # found by someone's own run and published with it
        self.assertEqual(sorted(j["company"] for j in self.go()[0]), ["Quick Co", "Slow Firm"])
        scrape.save(scrape.JOBS, {"jobs": jobs + [dict(late, id="lever/quick:9", board="lever/quick", title="Audit Intern")]})
        self.assertEqual([j["title"] for j in self.go()[0]], ["Tax Intern Summer 2099"])      # until its board is read and doesn't have it

    def test_a_posting_that_moves_to_another_board_is_not_new(self):
        jobs, _ = self.go()
        scrape.save(scrape.JOBS, {"jobs": [dict(jobs[0], id="old:1", board="gone", firstSeen="2026-12-01T00:00:00Z")]})
        for name in ("quick", "workday"):
            if os.path.exists(self.at("state", name + ".json")):
                os.remove(self.at("state", name + ".json"))
        for _ in range(2):                                           # and stays that way
            self.assertEqual([j["firstSeen"] for j in self.go()[0]], ["2026-12-01T00:00:00Z"])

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
