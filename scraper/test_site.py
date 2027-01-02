"""Checks on the page's own files: that they fit together, and that what people wrote into them is in order."""
import calendar
import glob
import json
import os
import re
import unittest
from datetime import date

import details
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

    def test_what_the_page_keeps_for_later_is_there(self):
        worker, made = read("sw.js"), {"data/status.json", "data/links.json"}          # those two come with each run
        self.assertEqual(worker.count("?v=dev"), 1)
        for name in re.findall(r'"([^"]+)"', re.search(r"const LISTS = \[(.*?)\]", worker).group(1)):
            self.assertTrue(name in made or os.path.exists(os.path.join(SITE, name)), name)
        app = json.loads(read("app.webmanifest"))
        for icon in app["icons"]:
            self.assertTrue(os.path.exists(os.path.join(SITE, icon["src"])), icon)
        with open(os.path.join(HERE, "..", ".github", "workflows", "update.yml"), encoding="utf-8") as f:
            stamped = re.search(r"sed -i \"s/\?v=dev/.*", f.read()).group(0)
        self.assertIn("site/sw.js", stamped)

    def test_the_form_filler_fits_the_page(self):
        folder = os.path.join(HERE, "..", "extension")
        with open(os.path.join(folder, "manifest.json"), encoding="utf-8") as f:
            filler = json.load(f)
        page = re.search(r'<link rel="canonical" href="([^"]+)"', read("index.html")).group(1)
        self.assertEqual(filler["homepage_url"], page)
        self.assertEqual(filler["content_scripts"][0]["matches"], [page + "*"])
        self.assertEqual(re.search(r'const NEWEST = "([\d.]+)"', read("js", "apply.js")).group(1), filler["version"])
        self.assertNotIn("host_permissions", filler)                                      # it sees only the pages that it names, and others when you click its button
        with open(os.path.join(folder, filler["background"]["service_worker"]), encoding="utf-8") as f:
            more = re.findall(r'importScripts\("([^"]+)"\)', f.read())
        with open(os.path.join(folder, filler["options_ui"]["page"]), encoding="utf-8") as f:
            more += re.findall(r'(?:src|href)="([^"]+)"', f.read())
        for name in [s for c in filler["content_scripts"] for s in c["js"]] + list(filler["icons"].values()) + [filler["background"]["service_worker"], filler["options_ui"]["page"]] + more:
            self.assertTrue(os.path.exists(os.path.join(folder, name)), name)
        for site in filler["content_scripts"][1]["matches"]:                              # a server that many use for other things would let strangers' pages in
            self.assertRegex(site, r"^https://(\*\.)?[\w-]+(\.[\w-]+)+/")
        self.assertNotIn("https://*.oraclecloud.com/*", filler["content_scripts"][1]["matches"])

    def test_the_page_runs_no_inline_code(self):
        self.assertNotRegex(read("index.html"), r"<script>|\son\w+=|\sstyle=")


class WrittenByHand(unittest.TestCase):
    def test_employers(self):
        everyone = json.loads(read("employers.json"))
        for name, e in everyone.items():
            with self.subTest(name):
                self.assertLessEqual(set(e), {"about", "site", "students", "email", "people", "linkedin", "phone", "offices", "takes", "note", "page", "ask", "also", "was", "opens", "form", "runs"})
                self.assertLessEqual(len(e.get("about", "")), 95)
                self.assertLessEqual(len(e.get("note", "")), 200)
                for url in [e.get("site"), e.get("students"), e.get("page"), e.get("people", {}).get("url")] + [m["from"] for m in e.get("email", [])] + [m["url"] for m in e.get("ask", [])]:
                    self.assertTrue(url is None or url.startswith(("https://", "http://")), url)
                for m in e.get("email", []):
                    self.assertRegex(m["to"], r"^[\w.+-]+@[\w-]+(\.[\w-]+)+$")
                    self.assertTrue(m["for"] and m.get("script") in (None, True))                  # script: only a browser shows it there
                # How its people's addresses are built, and the page of its own that shows several of them.
                if "form" in e:
                    self.assertIn(e["form"]["like"], re.search(r'const how = [^{]*\{(.*?)\}\[form\.like\]', read("js", "known.js")).group(1))
                    self.assertTrue(re.fullmatch(r"[\w-]+(\.[\w-]+)+", e["form"]["at"]) and e["form"]["from"].startswith(("https://", "http://")), e["form"])
                if "phone" in e:
                    self.assertRegex(e["phone"], r"^\d{3}-\d{3}-\d{4}$")
                self.assertTrue(all(near.spots([o]) for o in e.get("offices", [])), e.get("offices"))
                # Other names, and the firms that are part of it now. One of those that is still on the list by itself would be found twice.
                self.assertFalse({*e.get("also", []), *e.get("was", [])} & set(everyone))
                self.assertTrue(all(isinstance(x, str) and x == x.strip() != "" for x in e.get("also", []) + e.get("was", [])))

    def test_when_their_interns_work(self):
        for name, e in json.loads(read("employers.json")).items():
            for r in e.get("runs", []):
                with self.subTest(name):
                    self.assertLessEqual(set(r), {"season", "dates", "from", "by", "note"})
                    self.assertRegex(r["season"], r"^(?:(?:Winter|Spring|Summer|Fall) )?20\d\d$")
                    first = details.starts(r["dates"], [r["season"]], "2026-12-31")
                    self.assertTrue(first and all(d[:7] == d[-10:][:7] and d[:4] in (r["season"][-4:], str(int(r["season"][-4:]) - 1)) for d in first), first)
                    self.assertTrue(r["from"].startswith("https://") and re.match(r"(?:its|another|a|the) ", r["by"]) and not r["by"].endswith("."))
                    self.assertTrue(len(r.get("note", "")) <= 130 and not r.get("note", "").endswith("."))
            self.assertEqual(len({r["season"] for r in e.get("runs", [])}), len(e.get("runs", [])), name)

    def test_when_they_open(self):
        for name, e in json.loads(read("employers.json")).items():
            if "opens" not in e:
                continue
            o = e["opens"]
            with self.subTest(name):
                self.assertLessEqual(set(o), {"usual", "months", "last", "next", "note", "from", "by", "sure", "once"})
                self.assertTrue(e.get("offices"), "only firms with an office nearby, because the page and the alerts go by that")
                self.assertTrue(0 < len(o["usual"]) <= 32 and o["usual"][0].isupper())
                self.assertTrue(len(o["months"]) == 2 and all(m in range(1, 13) for m in o["months"]))
                said = [list(calendar.month_name).index(m) for m in re.findall("|".join(calendar.month_name[1:]), o["usual"])]
                self.assertTrue(o["months"] == [1, 12] if o["usual"] == "All year" else not said or said[0] == o["months"][0])
                self.assertTrue(" and " not in o["usual"] or said == o["months"])                     # two rounds
                self.assertIn(o.get("once"), (None, True))
                self.assertTrue(o["by"] and o["from"].startswith(("https://", "http://")))
                self.assertIn(o["sure"], ("firm", "campus", "postings", "guide"))
                self.assertRegex(o.get("last", {}).get("month", "2026-09"), r"^20\d\d-(0[1-9]|1[0-2])$")
                self.assertTrue(not o.get("next") or day(o["next"]))
                self.assertTrue(len(o.get("note", "")) <= 130 and not o.get("note", "").endswith("."))      # the page puts the stop

    def test_the_guide(self):
        guide, everyone, script = json.loads(read("guide.json")), json.loads(read("employers.json")), read("js", "guide.js")
        buttons = set(re.findall(r'"([a-z ]+)": (?:writing\(|\(\) =>)', script))
        said = lambda x: self.assertTrue(("from" in x) == ("by" in x) and x.get("from", "https://").startswith(("https://", "http://")), x)      # a source has a name and an address, or there is none
        for p in guide["parts"]:
            with self.subTest(p["title"]):
                self.assertRegex(p["id"], r"^[a-z]+$")
                for b in p["blocks"]:
                    self.assertLessEqual(set(b), {"title", "points", "inOrder", "items", "links", "say", "more", "prep", "go"})
                    self.assertLessEqual(set(b.get("go", [])), buttons)
                    for x in b.get("points", []):
                        said(x)
                        self.assertTrue(x["how"].endswith((".", "?", '"', ")")) and len(x["how"]) <= 330, x)
                    self.assertTrue(all(x["url"].startswith("https://") for x in b.get("links", [])))
        for name, g in guide["firms"].items():
            with self.subTest(name):
                self.assertIn(name, everyone)
                self.assertLessEqual(set(g), {"checked", "steps", "tips", "hear"})
                self.assertTrue(day(g["checked"]) and (2 <= len(g["steps"]) <= 9 or not g["steps"] and g["tips"]))         # all of its steps, or only what it says about them
                if "hear" in g:
                    self.assertTrue(5 <= g["hear"]["days"] <= 60 and g["hear"]["text"].endswith("."), g["hear"])
                for s in g["steps"] + g.get("tips", []):
                    said(s)
                    self.assertTrue("from" in s and 0 < len(s["text"]) <= 330 and len(s.get("name", "")) <= 60 and len(s.get("when", "")) <= 60, s)
                    self.assertTrue(s["text"].endswith((".", "?", '"', ")")), s["text"])
        for s in guide["usual"]["big"] + guide["usual"]["small"]:
            self.assertTrue(s["name"] and s["text"] and s["when"])
        self.assertLessEqual(set(guide["refs"]), set(everyone))
        for l in guide["lookup"]:
            self.assertTrue(l["name"] and l["what"] and (l.get("site") or l["url"].startswith("https://")), l)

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
                self.assertTrue(r["url"].startswith("https://") and (near.spots(r["places"]) or (r["places"], r.get("setting")) == (["Remote"], "Remote")))
                self.assertLessEqual(day(r["seen"]), day(r["until"]))
                self.assertTrue(not r.get("opens") or day(r["opens"]) <= day(r["until"]))
                self.assertTrue(not r.get("deadline") or r["deadline"] == r["until"])
                self.assertLessEqual(set(r["fields"]), {"Tax", "Audit", "Accounting", "Advisory", "Finance"})
                self.assertTrue(not r.get("pay") or r["pay"] in ("Unpaid",) or re.match(r"^(Up to )?\$[\d.,k]+(–[\d.,k]+)?(/(hr|wk|mo|yr)| stipend)$", r["pay"]), r.get("pay"))
                self.assertTrue(not r.get("graduation") or parse.graduation_range(r["graduation"]))


if __name__ == "__main__":
    unittest.main()
