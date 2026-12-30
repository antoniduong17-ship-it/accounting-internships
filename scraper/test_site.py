"""Checks on the page's own files: that they fit together, and that what people wrote into them is in order."""
import glob
import json
import os
import re
import unittest
from datetime import date

import near
import parse

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(HERE, "..", "site")


def read(*path):
    with open(os.path.join(SITE, *path), encoding="utf-8") as f:
        return f.read()


def day(text):
    return date.fromisoformat(text)


class Files(unittest.TestCase):
    def test_scripts_and_styles_carry_the_version_mark(self):
        page = read("index.html")
        for name in re.findall(r'(?:src|href)="([^":#]+\.(?:js|css)[^"]*)"', page):
            self.assertTrue(name.endswith("?v=dev"), name)
            self.assertTrue(os.path.exists(os.path.join(SITE, name[:-6])), name)
        for path in glob.glob(os.path.join(SITE, "js", "*.js")):
            for name in re.findall(r'^import\b[^"\n]*"([^"]+)"', read("js", os.path.basename(path)), re.M):
                self.assertRegex(name, r"^\./[\w-]+\.js\?v=dev$", path)
                self.assertTrue(os.path.exists(os.path.join(SITE, "js", name[2:-6])), name)

    def test_every_icon_and_element_exists(self):
        page, scripts = read("index.html"), "".join(read("js", os.path.basename(p)) for p in glob.glob(os.path.join(SITE, "js", "*.js")))
        icons = set(re.findall(r'<symbol id="i-([\w-]+)"', page))
        self.assertEqual(set(re.findall(r'\bicon\("([\w-]+)"', scripts)) - icons - {"w-"}, set())
        made = set(re.findall(r'\bid: "([\w-]+)"', scripts))
        self.assertEqual(set(re.findall(r'\$\("([\w-]+)"\)', scripts)) - set(re.findall(r'\bid="([\w-]+)"', page)) - made, set())

    def test_the_page_runs_no_inline_code(self):
        self.assertNotRegex(read("index.html"), r"<script>|\son\w+=|\sstyle=")


class WrittenByHand(unittest.TestCase):
    def test_employers(self):
        for name, e in json.loads(read("employers.json")).items():
            with self.subTest(name):
                self.assertLessEqual(set(e), {"about", "site", "students", "email", "people", "linkedin", "phone", "offices", "takes", "note", "page", "ask"})
                self.assertLessEqual(len(e.get("about", "")), 95)
                self.assertLessEqual(len(e.get("note", "")), 200)
                for url in [e.get("site"), e.get("students"), e.get("page"), e.get("people", {}).get("url")] + [m["from"] for m in e.get("email", [])] + [m["url"] for m in e.get("ask", [])]:
                    self.assertTrue(url is None or url.startswith(("https://", "http://")), url)
                for m in e.get("email", []):
                    self.assertRegex(m["to"], r"^[\w.+-]+@[\w-]+(\.[\w-]+)+$")
                    self.assertTrue(m["for"])
                if "phone" in e:
                    self.assertRegex(e["phone"], r"^\d{3}-\d{3}-\d{4}$")
                self.assertTrue(all(near.spots([o]) for o in e.get("offices", [])), e.get("offices"))

    def test_logos(self):
        for name, l in json.loads(read("logos", "logos.json")).items():
            self.assertTrue(os.path.exists(os.path.join(SITE, "logos", l["file"])), name)

    def test_events(self):
        for x in json.loads(read("events.json")):
            with self.subTest(x["name"]):
                self.assertIn(x["kind"], ("event", "program", "group"))
                self.assertIn(x["area"], ("boston", "nyc", "chicago", "online"))
                self.assertTrue(x["url"].startswith("https://"))
                self.assertLessEqual(len(x.get("note", "")), 150)
                self.assertTrue(x["kind"] != "event" or x.get("date"))
                for key in ("date", "ends", "apply_by"):
                    self.assertTrue(not x.get(key) or day(x[key]))

    def test_postings_written_up_by_hand(self):
        with open(os.path.join(HERE, "byhand.json"), encoding="utf-8") as f:
            rows = json.load(f)
        with open(os.path.join(HERE, "boards.json"), encoding="utf-8") as f:
            names = {b["name"].split(", ")[0] for b in json.load(f)}
        for r in rows:
            with self.subTest("%s, %s" % (r["employer"], r["title"])):
                self.assertIn(r["employer"].split(", ")[0], names)
                self.assertTrue(r["url"].startswith("https://") and near.spots(r["places"]))
                self.assertLessEqual(day(r["seen"]), day(r["until"]))
                self.assertTrue(not r.get("opens") or day(r["opens"]) <= day(r["until"]))
                self.assertTrue(not r.get("deadline") or r["deadline"] == r["until"])
                self.assertLessEqual(set(r["fields"]), {"Tax", "Audit", "Accounting", "Advisory", "Finance"})
                self.assertTrue(not r.get("pay") or r["pay"] in ("Unpaid",) or re.match(r"^(Up to )?\$[\d.,k]+(–[\d.,k]+)?(/(hr|wk|mo|yr)| stipend)$", r["pay"]), r.get("pay"))
                self.assertTrue(not r.get("graduation") or parse.graduation_range(r["graduation"]))


if __name__ == "__main__":
    unittest.main()
