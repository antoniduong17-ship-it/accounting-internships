import re
import unittest
import xml.etree.ElementTree as xml

import feeds

A = "{http://www.w3.org/2005/Atom}"


def job(n=1, **more):
    return dict({"id": "lever/x:%d" % n, "title": "Tax Intern", "company": "Sikich", "url": "https://jobs.lever.co/x/%d?a=1&b=2" % n, "firstSeen": "2026-12-%02dT10:00:00Z" % n,
                 "deadline": "", "pay": "", "seasons": [], "graduation": "", "gpa": "", "spots": {"boston": ["Boston, MA"]}}, **more)


class Feeds(unittest.TestCase):
    def test_short_id_is_the_one_the_page_uses(self):
        self.assertEqual(feeds.short_id("workday/withum.wd108/CR_Career_Site:JR-100356"), "y1dyqm")
        self.assertEqual(feeds.short_id("oracle/ebqb.fa.us2.oraclecloud.com/CX_1001:15083"), "1jlpyed")
        self.assertNotEqual(feeds.short_id("é😀"), feeds.short_id("e"))

    def test_feed(self):
        rows = [job(1), job(3, title="Audit <Intern> & \x07Co-op", pay="$30/hr", deadline="2027-01-15", does=["Test controls & balances"]), job(2, spots={"nyc": ["Brooklyn, NY"]})]
        root = xml.fromstring(feeds.feed(rows, "all", "2026-12-30T00:00:00Z").encode())
        entries = root.findall(A + "entry")
        self.assertEqual([e.find(A + "title").text for e in entries], ["Audit <Intern> & Co-op, Sikich (Boston)", "Tax Intern, Sikich (Brooklyn)", "Tax Intern, Sikich (Boston)"])
        self.assertEqual(entries[0].find(A + "link").get("href"), "https://jobs.lever.co/x/3?a=1&b=2")
        self.assertIn("Pays $30/hr. Closes January 15", entries[0].find(A + "content").text)
        self.assertIn("<li>Test controls &amp; balances</li>", entries[0].find(A + "content").text)
        self.assertEqual(root.find(A + "updated").text, "2026-12-03T10:00:00Z")
        self.assertEqual(len(xml.fromstring(feeds.feed(rows, "nyc", "")).findall(A + "entry")), 1)
        self.assertEqual(xml.fromstring(feeds.feed([], "chicago", "2026-12-30T00:00:00Z")).find(A + "updated").text, "2026-12-30T00:00:00Z")

    def test_calendar(self):
        rows = [job(1), job(2, title="Tax Intern; Boston, MA " + "é" * 60, deadline="2027-12-31", pay="$30/hr"), job(3, deadline="2027-01-05", spots={"chicago": ["Chicago, IL"]})]
        text = feeds.calendar(rows, "all", "2026-12-30T01:02:03Z")
        self.assertTrue(all(len(line.encode()) <= 75 for line in text.split("\r\n")))
        self.assertNotIn("\n", text.replace("\r\n", ""))
        whole = text.replace("\r\n ", "")
        self.assertEqual(re.findall(r"DTSTART;VALUE=DATE:(\d+)", whole), ["20270105", "20271231"])
        self.assertIn("DTEND;VALUE=DATE:20280101", whole)
        self.assertIn("SUMMARY:Last day to apply: Tax Intern\\; Boston\\, MA " + "é" * 60 + "\\, Sikich", whole)
        self.assertIn("DESCRIPTION:Pays $30/hr. Closes December 31\\nhttps://", whole)
        self.assertEqual(feeds.calendar(rows, "ma", "2026-12-30T01:02:03Z").count("BEGIN:VEVENT"), 1)


if __name__ == "__main__":
    unittest.main()
