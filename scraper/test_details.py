"""python3 -m unittest discover scraper"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import details
import parse
import scrape


def under(heading, *texts):
    return "<p><b>%s</b></p><ul>%s</ul>" % (heading, "".join("<li>%s</li>" % t for t in texts))


def fact(name, *texts):
    """What one fact is when the posting says these things, each in a paragraph of its own."""
    return details.details("".join(t if t.startswith("<") else "<p>%s</p>" % t for t in texts)).get(name)


class Duties(unittest.TestCase):
    def lines(self, *texts):
        return fact("does", *texts) or []

    def test_the_postings_own_words(self):
        page = under("Key Responsibilities:", "Assist with accounts payable and accounts receivable processing.", "Support month-end and year-end closing procedures.",
                     "Perform bank and account reconciliations under supervision.") + under("Qualifications:", "Pursuing a degree in Accounting.", "Maintain a GPA of 3.0 and prepare tax returns.")
        self.assertEqual(self.lines(page), ["Assist with accounts payable and accounts receivable processing", "Support month-end and year-end closing procedures",
                                            "Perform bank and account reconciliations under supervision"])

    def test_one_form_for_every_verb(self):
        for text, want in (("Completing audit testing on accounts such as cash or fixed assets", "Complete audit testing on accounts such as cash or fixed assets"),
                           ("Helping to draft management letter comments and the audit report", "Help to draft management letter comments and the audit report"),
                           ("Assists senior staff with tax audits", "Assist senior staff with tax audits"), ("Preparation of financial statements", "Prepare financial statements"),
                           ("You will reconcile cash accounts", "Reconcile cash accounts"), ("The intern will be responsible for posting journal entries", "Post journal entries"),
                           ("Accounting Support: Record journal entries and maintaining records in QuickBooks", "Record journal entries and maintain records in QuickBooks"),
                           ("Gathering information, identifying themes and clearly communicating findings", "Gather information, identify themes and clearly communicate findings"),
                           ("Consulting with clients on transaction structuring and drafting tax aspects of agreements", "Consult with clients on transaction structuring and drafting tax aspects of agreements"),
                           ("Using Argus and Excel, design financial models for discounted cash flow analysis", "Design financial models for discounted cash flow analysis"),
                           ("Financial statement tie-outs", "Financial statement tie-outs")):
            self.assertEqual(self.lines(under("What you'll do", text, "Calculate tax extension payments"))[:1], [want], text)

    def test_long_ones_end_where_they_still_make_sense(self):
        for text, want in (
                ("Maintain and update detailed database of financial reports and contracts received from all NBA teams and the NBA league office",
                 "Maintain and update detailed database of financial reports and contracts received from all NBA teams"),
                ("Support finance and compliance projects, including financial analysis, reconciliations, compliance testing, and internal audit support.",
                 "Support finance and compliance projects, including financial analysis, reconciliations and compliance testing"),
                ("Analyze financial data, identify trends or variances, and assist in preparing reports and schedules for internal stakeholders.",
                 "Analyze financial data, identify trends or variances, and assist in preparing reports"),
                ("Research and analyze issues in connection with the preparation, review, and delivery of tax returns and written tax advice.",
                 "Research and analyze issues in connection with the preparation, review, and delivery of tax returns"),
                ("Prepares project reports for clients, which include our approach, research, quantitative analysis and final results of the tax work.", "Prepare project reports for clients")):
            line = self.lines(under("Responsibilities", text, "Prepare journal entries"))[0]
            self.assertEqual(line, want)
            self.assertLessEqual(len(line), 110)

    def test_accounting_before_filler(self):
        page = under("Your role", "Collaborate with team members", "Attend weekly team meetings and training", "Prepare individual and partnership tax returns", "Gain hands-on experience",
                     "Research tax questions", "Build your professional network", "Draft workpapers for audits", "Reconcile bank accounts", "Record invoices", "Other duties as assigned")
        self.assertEqual(self.lines(page), ["Prepare individual and partnership tax returns", "Draft workpapers for audits", "Reconcile bank accounts", "Record invoices"])

    def test_what_is_not_a_duty(self):
        for page in (under("What You'll Need:", "Prepare to work with tax returns and invoices", "Maintain a 3.0 GPA in accounting classes"),
                     under("What we offer", "Learn how tax returns are prepared", "Develop your accounting skills", "Attend audit training"),
                     under("Responsibilities", "Support day-to-day responsibilities in Accounting department", "Attend trainings led by leaders", "Develop your teamwork and leadership skills"),
                     under("Responsibilities", "Models and Solutions", "Financial Controls:"), "We prepare tax returns for 500 clients. Our auditors test internal controls."):
            self.assertEqual(self.lines(page), [], page)

    def test_the_later_parts_when_nothing_else_is_said(self):
        long = ("Analyze losses: Review detailed documentation, prepare analyses and schedules for supervisor review, and learn to prepare loss calculations.",
                "Take ownership: Take initiative on file assignments, begin handling smaller assignments on your own, and deliver high-quality workpapers, reports and letters on time.")
        self.assertEqual(self.lines(under("What You Can Expect:", *long)), ["Review detailed documentation", "Prepare analyses and schedules for supervisor review", "Deliver high-quality workpapers, reports and letters on time"])
        self.assertEqual(self.lines(under("What You Can Expect:", "Meet your mentor, join our team events, and build your network.", "Learn about the firm, attend workshops, and explore careers.")), [])

    def test_without_a_heading(self):
        self.assertEqual(self.lines("<ul><li>Prepare tax returns</li><li>Draft memos</li><li>Reconcile accounts</li></ul>"), ["Prepare tax returns", "Draft memos", "Reconcile accounts"])
        self.assertEqual(self.lines("As a tax intern, you will prepare tax returns. You'll also reconcile bank accounts."), ["Prepare tax returns", "Reconcile bank accounts"])
        self.assertEqual(self.lines("The intern's work includes preparing information for audits, gathering accounting data, and booking journal entries."),
                         ["Prepare information for audits", "Gather accounting data", "Book journal entries"])

    def test_text_without_line_breaks(self):
        """Workday's public pages give the whole text as one line."""
        page = "%s Duties: Assists with components of income tax provisions Tax Consulting Assists with tax research and drafts memos Tax Compliance Prepares simple tax returns for review " \
               "Special Projects: Reconciles accounts of the firm's clients Qualifications: Pursuing a degree in accounting" % ("BDO is a national firm of accountants and consultants. " * 18)
        self.assertEqual(self.lines(page), ["Assist with components of income tax provisions", "Assist with tax research and draft memos",
                                            "Prepare simple tax returns for review", "Reconcile accounts of the firm's clients"])


class Facts(unittest.TestCase):
    def check(self, name, *pairs):
        for texts, want in pairs:
            self.assertEqual(fact(name, *([texts] if isinstance(texts, str) else texts)), want, texts)

    def test_send(self):
        self.check("send", ("Apply with your resume and, if you like, a short cover letter.", ["Resume", "Cover letter (optional)"]), ("You'll need 10 minutes, your resume and unofficial transcripts.", ["Resume", "Transcript"]),
                   (under("Please submit the following:", "Resume", "Unofficial transcript", "Writing sample (optional)"), ["Resume", "Transcript", "Writing sample (optional)"]),
                   ("Upload your (1) resume, (2) cover letter and (3) contact details for three supervisor references.", ["Resume", "Cover letter", "References"]),
                   ("BMO does not accept unsolicited resumes from any source other than a candidate.", None), ("Please do not submit resumes to this email address.", None),
                   ("Accomplishments that will strengthen your resume", None), ("You must submit a project that helps us get to know you beyond your resume.", None),
                   ("Work on deals, including analyzing offers and supporting execution from letter of intent through close.", None), (under("Perks", "Resume workshops"), None))

    def test_length(self):
        self.check("length", ("Throughout the 8-10 week program, interns work alongside senior colleagues.", "8–10 weeks"), ("This is a six-month internship.", "6 months"),
                   ("Duration: 10-week summer internship (June–August 2027)", "10 weeks"), ("Over six months, you'll learn how our processes work.", "6 months"),
                   ("Interns are expected to commit to at least eight weeks.", "At least 8 weeks"), ("The internship offers 20 weeks of parental leave.", None),
                   ("The two-year finance track of our development program", None), ("Interns work 3 days per week in the office.", None),
                   ("An extension of the internship for an additional 3 months is possible.", None), ("Interview selections are made within 2 weeks of applying to our internship.", None))

    def test_dates(self):
        self.check("dates", ("Internship Dates: June 8, 2027 – July 30, 2027", "Jun 8 – Jul 30"), ("This internship is scheduled for January 11,2027 – June 28, 2027.", "Jan 11 – Jun 28"),
                   ("Internship dates: 5/17/2027 to 8/13/2027", "May 17 – Aug 13"), ("The internship starts June 7, 2027.", "From Jun 7"), ("A paid internship beginning in May/June 2027", "From May or June"),
                   ("Our program takes place from early June to mid August.", "Early June – mid August"), ("The internship runs from June 3 to August 2</span><span>7, 2027.", "Jun 3 – Aug 27"),
                   ("The internship lasts 12 consecutive weeks and includes two cohorts lasting from dates in May until August and June until September.", "May – August or June – September"),
                   ("Summer Session 1: Monday, June 7, 2027 - Friday, July 30, 2027. Summer Session 2: Monday, June 21, 2027 - Friday, August 13, 2027.", "Jun 7 – Jul 30 or Jun 21 – Aug 13"),
                   ("Join us for the summer internship (June - August). Program dates: June 7, 2027 to August 13, 2027.", "Jun 7 – Aug 13"),
                   ("Our internships run from January to April and from June to August.", None),
                   ("This application is for a full-time (40 hours/week) 14-week internship role from mid-May - August 2027*.", "Mid May – August"),
                   ("This application is for a full-time (40 hours/week) 7-month co-op role from May - December 2027*. Resume review begins in Dec 2026. *The anticipated start date for this role is mid-May 2027.", "Mid May – December"),
                   ("Our summer internship runs from June to August 2027. Interns start on June 14, 2027.", "Jun 14 – August"), ("The internship runs from June 7 to August 13, 2027. It starts in June.", "Jun 7 – Aug 13"),
                   ("Our summer internship runs from June to August 2027. Training begins May 24.", "June – August"),
                   ("Applications for the internship are accepted from November 13, 2026, through January 1, 2027.", None),
                   ("This role is for an immediate start.", "Right away"), ("Paid internship, starting immediately.", "Right away"), ([under("Start date", "ASAP")], "Right away"), ("Our tax interns start as soon as possible.", "Right away"),
                   ("The internship starts June 7, 2027, or immediately for students who are free.", "From Jun 7"), ("Send your resume as soon as possible.", None), ("A great place to start. Immediate feedback on your work.", None), ("Interns make an immediate impact.", None),
                   ("Interns graduating between December 2027 and June 2028", None), ("Interview period: October 1 to November 15", None))

    def test_starts(self):
        def first(said, *seasons, seen="2026-10-01", title=""):
            return details.starts(said, seasons, seen, title)
        for said, seasons, days in (
                ("Jun 7 – Aug 13", ["Summer 2027"], ["2027-06-07"]), ("From Jun 7", ["Summer 2027"], ["2027-06-07"]), ("June 7 to August 20, 2027", ["Summer 2027"], ["2027-06-07"]),
                ("Jun 7 – Jul 30 or Jun 21 – Aug 13", ["Summer 2027"], ["2027-06-07", "2027-06-21"]), ("June 7 to July 30, or June 21 to August 13", ["Summer 2027"], ["2027-06-07", "2027-06-21"]),
                ("May 17 or 24 – Aug 6", ["Summer 2027"], ["2027-05-17", "2027-05-24"]), ("From May 24 or Jun 14", ["Summer 2027"], ["2027-05-24", "2027-06-14"]),
                ("Jan 5 – Apr 16 or May 25 – Aug 6", ["Spring 2027", "Summer 2027"], ["2027-01-05", "2027-05-25"]), ("Jan – Apr 2028 or Jun – Aug 2028", ["Spring 2028", "Summer 2028"], ["2028-01-01/2028-01-31", "2028-06-01/2028-06-30"]),
                ("Early June – mid August", ["Summer 2028"], ["2028-06-01/2028-06-09"]), ("Mid January – mid April", ["Winter 2028"], ["2028-01-10/2028-01-20"]), ("Late May or early June – August", ["Summer 2027"], ["2027-05-21/2027-05-31", "2027-06-01/2027-06-09"]),
                ("Jul 5 – Dec 17", ["Fall 2027"], ["2027-07-05"]), ("Dec 6 2027 – Mar 3 2028", ["Winter 2028"], ["2027-12-06"]), ("Dec 6 – Mar 3 2028", ["Winter 2028"], ["2027-12-06"]),
                ("June – August", [], ["2027-06-01/2027-06-30"]), ("From November", [], ["2026-11-01/2026-11-30"]),              # the next one after the day it was up
                ("", ["Summer 2027"], ["2027-05-01/2027-07-31"]), ("", ["Fall 2027"], ["2027-07-01/2027-10-31"]), ("", ["2028"], ["2028-01-01/2028-12-31"]), ("", [], []), (None, [], [])):
            self.assertEqual(first(said, *seasons), days, (said, seasons))
        self.assertEqual(first("Right away", seen="2027-02-10"), ["2027-02-10/2027-04-11"])
        self.assertEqual(first("", "Summer 2027", title="May 2027 College Leadership Program"), ["2027-05-01/2027-05-31"])
        self.assertEqual(first("", "Summer 2027", title="Tax Intern (Class of May 2028)"), ["2027-05-01/2027-07-31"])

    def test_tools(self):
        self.check("tools", ("Proficiency in Microsoft Office, especially Excel and PowerPoint", ["Excel", "PowerPoint"]), ([under("What we offer", "Training"), "Experience with QuickBooks is a plus."], ["QuickBooks"]), ("Microsoft Office skills", ["Microsoft Office"]),
                   ("Familiarity with ERP systems (e.g., NetSuite, SAP, Oracle, Workday Financials)", ["NetSuite", "SAP", "Oracle", "Workday"]), ("Using CCH and UltraTax", ["CCH", "UltraTax"]),
                   ("Languages such as Excel, Stata, R, Python or SQL", ["Excel", "SQL", "Python", "R", "Stata"]), ("SAP as service provider: we use the following session cookies", None),
                   ("Apply through Workday. ASAP!", None), ("Excel in a fast-paced environment with access to R&D tax credits. Word of mouth matters.", None), ("Access to the best mentors", None))

    def test_topics(self):
        self.check("topics", ("You will reconcile accounts, post journal entries and test internal controls for SOX.", ["Reconciliations", "Journal entries", "Audit testing", "Internal controls", "SOX"]),
                   ("Assist with the month-end close and accounts payable.", ["Month-end close", "Accounts payable"]), ("Assist with audits, reviews, compilations", ["Auditing"]),
                   ("Perform tax technical research and review ASC 842 leases.", ["Tax research", "Lease accounting"]), ("Finish on time and within budget at Grant Thornton.", None),
                   ("Work with Tax, Accounts Payable and Payroll to gather data.", None), (under("About us", "We provide audit services and tax returns to our clients."), None),
                   ("Pursuing a degree in Accounting, Finance, or Data Analytics", None))
        self.assertEqual(len(fact("topics", "Reconcile accounts, journal entries, accruals, fixed assets, payroll, invoices, budgets, forecasts, tax returns, SOX and GAAP")), 8)

    def test_the_work_before_what_one_should_know(self):
        page = under("Qualifications", "Knowledge of GAAP, tax returns and payroll") + under("Responsibilities", "Prepare bank reconciliations")
        self.assertEqual(fact("topics", page), ["Reconciliations", "Tax returns", "Payroll", "GAAP"])

    def test_majors(self):
        self.check("majors", ("Pursuing a bachelor's degree in Accounting, Finance or a related field", ["Accounting", "Finance"]), ("Majoring in Mathematics or Data Analytics", ["Mathematics", "Data analytics"]),
                   ("Pursuing a degree in Accounting or a related field, such as Finance or Business Administration", ["Accounting", "Finance", "Business"]),
                   ("Degree in Emergency Management or Public Administration", ["Public administration"]), ("Bachelor's degree with an interest in taxation", None), ("We are a leading accounting and finance firm.", None))
        self.assertEqual(len(fact("majors", "Degree in Economics, Statistics, Mathematics, Engineering, Computer Science, Finance or Accounting")), 5)

    def test_cpa(self):
        self.check("cpa", ("Must be CPA eligible by graduation", True), ("On track to complete 150 credit hours", True), ("Plans to pursue a CPA license", True),
                   ("Learn what it takes to be a staff accountant for a growing national CPA firm.", None), ("Future certification interest to include CPA, CIA or CFA", None), ("Benefits include CPA exam reimbursement.", None))

    def test_perks(self):
        self.check("perks", ("Full time offers for interns who perform", ["Can lead to a full-time offer"]), ("Pay Rate: $43.50 per hour + relocation stipend", ["Relocation help"]),
                   ("Relocation Support: Financial assistance, housing, and a commuting stipend", ["Housing help", "Relocation help"]), ("We can also offer class credit where applicable.", ["College credit possible"]),
                   ("Possible contribution towards academic credits", ["College credit possible"]), ("This internship is not eligible for full-time conversion.", None),
                   ("There is no relocation or housing assistance for this position.", None), ("The intern must provide their own housing.", None), ("We finance affordable housing.", None),
                   ("Dental, vision, 401(k) contribution, relocation assistance, parental leave", None), ("Tax interns will assist in providing quality CPA services.", None),
                   ("This is not a position which receives school credits.", None), ("Candidates must have additional academic credits to complete before obtaining their degree", None))

    def test_write(self):
        self.check("write", ("Questions? Contact internships@example.com.", "internships@example.com"), ("Send your resume to careers@example.com", "careers@example.com"),
                   ("If you need an accommodation during the application process, email hiring@example.com.", None), ("Report fraud to careers@example.com. Contact us with questions.", None),
                   ("Questions? Contact jane.doe@example.com.", None), ("Our emails come from @example.com only.", None))

    def test_only(self):
        self.check("only", (under("To apply for the Memorial Internship, students must be:", "A resident of the city of Boston, Chelsea, Revere or Winthrop."), "Only for people who live in Boston, Chelsea, Revere or Winthrop"),
                   ("Applicants must be actively enrolled in a New York State college, university, or graduate program, or be a resident of New York State, attending a college elsewhere.",
                    "Only for students at a New York State college or people who live in New York State"),
                   ("Please note that this role is only open to students enrolled at Suffolk University who are available in spring.", "Only for students at Suffolk University"),
                   ("This internship is only open to current undergraduate students.", "Only for undergraduate students"), ("If you are a resident of California, you must read our privacy notice.", None),
                   ("Must be a U.S. citizen or permanent resident of the United States", None), ("Must be enrolled at an accredited college or a U.S. university", None),
                   ("Only applicants under consideration will be contacted", None), ("Priority will be given to residents of Boston", None))

    def test_needs(self):
        self.check("needs", ("Valid driver's license required.", ["Driver's license"]), ("Anticipated graduation date within one year of internship", ["Graduation within a year of the internship"]),
                   (under("Basic Qualifications:", "Travel to assigned client locations is required.", "Must have access to reliable transportation to those locations"), ["A way to get to clients"]),
                   ("Must have reliable transportation to and from your assigned office", ["A way to get to work"]), ("Fluent in Japanese and English - written and verbal.", ["Fluent Japanese"]),
                   ("Completion of at least one college-level accounting course is required", ["One accounting course"]), ("Successful completion of two accounting courses prior to the start", ["Two accounting courses"]),
                   ("Must have completed introductory accounting courses", ["Introductory accounting courses"]), ("Valid driver's license preferred.", None), (under("Preferred qualifications", "Bilingual in English and Spanish"), None),
                   ("Completion of at least one accounting course is preferred", None), ("Pay includes a transportation stipend. You are in the driver's seat.", None),
                   ("No sponsorship, with the exception of candidates who are bilingual in Japanese and English", None))


class Reading(unittest.TestCase):
    """The other facts that postings turned out to say in more ways."""

    def test_no_sponsorship_in_other_words(self):
        for text in ("Indefinite right to work in the United States.", "Is permanently authorized to work in the United States", "Authorized to work in the United States on a permanent basis",
                     "This position is not eligible for employment-based immigration sponsorship.",
                     "Must be legally authorized to work in the United States without sponsorship, with the exception of qualified candidates who are bilingual in Japanese and English."):
            self.assertEqual(parse.visa(text), "No visa sponsorship", text)
        self.assertEqual(parse.visa("Must be authorized to work in the United States. Permanent employees get a pension."), "")

    def test_a_gpa_among_the_wishes(self):
        for text, want in ((under("PREFERRED QUALIFICATIONS", "A cumulative GPA of 3.0 or above."), "3.0 preferred"), (under("Nice to have:", "Knowledge of Excel", "3.0 GPA"), "3.0 preferred"),
                           (under("Minimum qualifications", "3.0 GPA"), "3.0 or higher"), (under("Preferred qualifications", "Knowledge of Excel") + under("Required skills:", "GPA of 3.0"), "3.0 or higher"),
                           (under("Preferred qualifications", "GPA of 3.0 is required"), "3.0 or higher")):
            self.assertEqual(parse.gpa(text), want, text)

    def test_graduation_at_the_earliest(self):
        for text, want, dates in (("Expected graduation of May 2028, at the earliest", "May 2028 or later", ["2028-05", ""]), ("Graduating in June 2029 at the latest", "Jun 2029 or earlier", ["", "2029-06"]),
                                  ("with a graduation date of Winter 2027 or Spring 2028", "Winter 2027 or Spring 2028", ["2027-12", "2028-06"]),
                                  ("with an expected graduation date in Winter 2027 or Summer 2028", "Winter 2027 or Summer 2028", ["2027-12", "2028-09"]),
                                  ("Preferred graduation between December 2027 – June 2028 and December 2028 – June 2029", "Dec 2027 – Jun 2029", ["2027-12", "2029-06"]),
                                  ("Graduating from May 2028 to August 2028, or May 2029 to August 2029", "May 2028 – Aug 2029", ["2028-05", "2029-08"])):
            self.assertEqual((parse.graduation(text), parse.graduation_range(want)), (want, dates), text)
        self.assertEqual(parse.seasons("Financial Analyst Intern", "Currently enrolled with a graduation date of Winter 2027 or Spring 2028"), [])

    def test_who_may_apply(self):
        for text, want in (("Education: At a minimum, Bachelor's degree in Accountancy from an accredited university", "Graduates"), ("Must have earned a bachelor's degree in accounting", "Graduates"),
                           ("Must have a bachelor's degree or be a student pursuing one", ""), ("At a minimum, a senior or recent graduate via an Accounting Bachelor's degree program", "Senior or recent graduate"),
                           ("In 1st or 2nd year at a 4-year institution", "First-year or sophomore"), ("Entering their third or fourth year of study in fall 2027", "Rising junior or senior"),
                           ("Preferably in the second or third year of study", "")):
            self.assertEqual(parse.standing(text), want, text)

    def test_a_posting_that_changed(self):
        """The form with pay and dates that a stored posting lacked, because it was read before they were added."""
        text = "Available for the full term (January 18 to May 21, 2027), at least 20 hours per week. The pay for this internship is $24 per hour."
        self.assertEqual((parse.pay(text), fact("dates", text)), ("$24/hr", "Jan 18 – May 21"))
        self.assertEqual(parse.pay("The compensation range for this role is: $0.00 - $0.00. This is an unpaid campus leadership event."), "Unpaid")


class Keeping(unittest.TestCase):
    page = under("Responsibilities", "Prepare tax returns", "Reconcile bank accounts") + "<p>Use Excel. Send your resume to careers@example.com. Valid driver's license required.</p>"

    def job(self, text):
        board = {"key": "lever/example", "name": "Example", "kind": "company", "ats": "lever", "board": "example"}
        raw = {"id": "1", "title": "Tax Intern", "url": "https://example.com/1", "places": ["Boston, MA"], "text": text}
        return raw, board, scrape.build(raw, board, None)

    def test_facts_reach_the_posting(self):
        job = self.job(self.page)[2]
        self.assertEqual({k: job.get(k) for k in details.KEYS if k in job}, details.details(self.page))
        self.assertEqual((job["does"], job["needs"], job["write"]), (["Prepare tax returns", "Reconcile bank accounts"], ["Driver's license"], "careers@example.com"))

    def test_a_fact_that_is_no_longer_there_goes(self):
        raw, board, job = self.job(self.page)
        again = scrape.build(dict(raw, text=""), board, job)                         # the list alone says nothing about it
        self.assertEqual(again["does"], job["does"])
        scrape.add_detail(again, {"text": "<p>Join us. You will use Tableau.</p>"}, board)
        self.assertEqual({k: again[k] for k in details.KEYS if k in again}, {"tools": ["Tableau"]})


if __name__ == "__main__":
    unittest.main()
