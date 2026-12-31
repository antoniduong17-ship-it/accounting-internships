"""Files for following the list from elsewhere: a feed of new postings and a calendar of
closing dates, for everything and for each of the page's three places.

  site/data/new-all.xml, new-ma.xml, new-nyc.xml, new-chicago.xml                  Atom
  site/data/closing-all.ics, closing-ma.ics, closing-nyc.ics, closing-chicago.ics  iCalendar
"""
import os
import re
from datetime import date, timedelta
from xml.sax.saxutils import escape, quoteattr

NAMES = {"all": ("", ("boston", "mass", "nyc", "chicago")), "ma": (" in Massachusetts", ("boston", "mass")),
         "nyc": (" in New York City", ("nyc",)), "chicago": (" in Chicago", ("chicago",))}
NEWEST = 60                                                    # postings in a feed
BAD = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")      # not allowed in XML


def home():
    """The site's own address, from the repository's name when GitHub runs this."""
    owner, name = os.environ.get("GITHUB_REPOSITORY", "antoniduong17-ship-it/accounting-internships").split("/")
    return "https://%s.github.io/%s/" % (owner.lower(), name)


def short_id(text):
    """The same short name for a posting that the page puts into its links (shortId in util.js)."""
    h = 2166136261
    for unit in re.findall(b"..", text.encode("utf-16-le", "surrogatepass"), re.S):
        h = (h ^ int.from_bytes(unit, "little")) * 16777619 & 0xFFFFFFFF
    out = ""
    while h:
        h, digit = divmod(h, 36)
        out = "0123456789abcdefghijklmnopqrstuvwxyz"[digit] + out
    return out or "0"


def cities(job, areas):
    return list(dict.fromkeys(re.sub(r", [A-Z]{2}$", "", p) for a in areas for p in job["spots"].get(a, [])))


def facts(job):
    """What a reader wants to know before opening it, in one line."""
    closes = job.get("deadline") and "Closes %s %d" % (date.fromisoformat(job["deadline"]).strftime("%B"), date.fromisoformat(job["deadline"]).day)
    return ". ".join(x for x in (job.get("pay") and "Pays " + job["pay"], ", ".join(job.get("seasons", [])), job.get("length"),
                                 job.get("graduation") and "Graduating " + job["graduation"] or job.get("standing"), job.get("gpa") and "GPA " + job["gpa"], closes) if x)


def counts(job, areas):
    """Whether it counts for these areas. What can be done from anywhere counts for all of them."""
    return not job["spots"] or any(job["spots"].get(a) for a in areas)


def feed(jobs, area, updated):
    where, areas = NAMES[area]
    text = lambda s: escape(BAD.sub("", s))
    rows = sorted((j for j in jobs if counts(j, areas)), key=lambda j: (j["firstSeen"], j["id"]), reverse=True)[:NEWEST]
    out = ['<?xml version="1.0" encoding="utf-8"?>', '<feed xmlns="http://www.w3.org/2005/Atom">',
           "<title>New accounting internships%s</title>" % where, "<id>%sdata/new-%s.xml</id>" % (home(), area),
           '<link rel="self" type="application/atom+xml" href=%s/>' % quoteattr("%sdata/new-%s.xml" % (home(), area)), "<link href=%s/>" % quoteattr(home()),
           "<updated>%s</updated>" % (rows[0]["firstSeen"] if rows else updated), "<author><name>Accounting internships</name></author>"]
    for j in rows:
        here = home() + "#job=" + short_id(j["id"])
        body = "<p>%s</p>%s<p><a href=%s>Details, trains and who to write to</a></p>" % (
            escape(facts(j)), "<ul>%s</ul>" % "".join("<li>%s</li>" % escape(d) for d in j["does"]) if j.get("does") else "", quoteattr(here))
        out.append("<entry><title>%s</title><id>%s</id><link href=%s/><updated>%s</updated><content type=\"html\">%s</content></entry>" % (
            text("%s, %s (%s)" % (j["title"], j["company"], ", ".join(cities(j, areas)))), here, quoteattr(BAD.sub("", j["url"])), j["firstSeen"], text(body)))
    return "\n".join(out + ["</feed>", ""])


def fold(line):
    """Calendar lines hold 75 bytes at most; the rest continues on lines that start with a space."""
    out, size = [""], 0
    for c in line:
        n = len(c.encode("utf-8"))
        if size + n > 74:
            out.append(" ")
            size = 1
        out[-1] += c
        size += n
    return "\r\n".join(out)


def calendar(jobs, area, updated):
    where, areas = NAMES[area]
    safe = lambda s: re.sub(r"([\\;,])", r"\\\1", BAD.sub("", s)).replace("\n", "\\n")
    stamp = re.sub(r"[-:]", "", updated)
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Accounting internships//EN", "METHOD:PUBLISH", "X-WR-CALNAME:Internships closing%s" % where,
           "REFRESH-INTERVAL;VALUE=DURATION:PT6H", "X-PUBLISHED-TTL:PT6H"]
    for j in sorted(jobs, key=lambda j: (j.get("deadline") or "", j["id"])):
        if j.get("deadline") and counts(j, areas):
            day = date.fromisoformat(j["deadline"])
            out += ["BEGIN:VEVENT", "UID:%s@accounting-internships" % short_id(j["id"]), "DTSTAMP:" + stamp, "DTSTART;VALUE=DATE:" + day.strftime("%Y%m%d"),
                    "DTEND;VALUE=DATE:" + (day + timedelta(1)).strftime("%Y%m%d"), "SUMMARY:" + safe("Last day to apply: %s, %s" % (j["title"], j["company"])),
                    "LOCATION:" + safe(", ".join(cities(j, areas))), "DESCRIPTION:" + safe("\n".join(x for x in (facts(j), j["url"]) if x)), "URL:" + BAD.sub("", j["url"]), "TRANSP:TRANSPARENT", "END:VEVENT"]
    return "\r\n".join(fold(line) for line in out + ["END:VCALENDAR"]) + "\r\n"


def write(folder, jobs, updated):
    os.makedirs(folder, exist_ok=True)
    for area in NAMES:
        for name, text in (("new-%s.xml" % area, feed(jobs, area, updated)), ("closing-%s.ics" % area, calendar(jobs, area, updated))):
            with open(os.path.join(folder, name), "w", encoding="utf-8", newline="") as f:
                f.write(text)
