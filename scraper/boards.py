"""Readers for the public job boards employers use.

Each reader yields raw jobs as dicts: id, title, url, places, posted, deadline,
text, abroad. A job that has "more" also has a page of its own, which the
matching function in DETAILS reads. "partial" means it may have more offices
than the ones named. None of these needs a key or a login, and each keeps to
what the site's robots.txt allows. USAJOBS is the one exception: its robots.txt
is for search engines, and its terms invite programs to use this data.
"""
import gzip
import html
import json
import re
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote, unquote, urljoin
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import near
import parse

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; internship-list/1.0)", "Accept": "application/json",
           "Accept-Encoding": "gzip"}
TIMEOUT = 20
PACE = {"api.lever.co": 1, "tal.net": 10}                  # seconds between calls to a host, or to each host of a job system, where a robots.txt asks for a pause
free_at, turns = {}, threading.Lock()
resting = {}                 # hosts that told us to slow down, and until when they are left alone
until = float("inf")         # when this run has to stop calling; scrape.py sets it


class RateLimited(Exception):
    """The board asked us to slow down, or this run has no time left for it. "after" is how
    many seconds it asked for, if it said."""
    after = 0


class Gone(Exception):
    """The posting itself no longer exists."""


class NothingShown(Gone):
    """A page without a posting on it. It may have closed, or the site may be having a bad moment."""


def take_turn(host):
    """Wait for the next moment this host may be called again."""
    with turns:
        at = max(time.monotonic(), free_at.get(host, 0.0))
        if at < resting.get(host, 0.0):
            raise RateLimited("Asked us to slow down (429)")
        if at > until:
            raise RateLimited("No time left for it in this run")
        free_at[host] = at + PACE.get(host, PACE.get(host.partition(".")[2], 0))
    time.sleep(max(0.0, at - time.monotonic()))


def unpack(text, **how):
    """What JSON holds. Where a job system cut a title in the middle of an emoji, the half goes: it can't be saved."""
    found = json.loads(text, **how)
    return json.loads(json.dumps(found, ensure_ascii=False).encode("utf-8", "ignore")) if re.search(r"\\u[dD][89a-fA-F]", text) else found


def fetch(url, body=None, raw=False, headers=None, timeout=TIMEOUT):
    data = json.dumps(body).encode() if body is not None else None
    headers = dict(HEADERS, **dict(headers or {}, **({"Content-Type": "application/json"} if data else {})))
    if raw:
        headers["Accept"] = "*/*"
    host = url.split("/")[2]
    workday = ".myworkday" in host          # which keeps its own time: see WorkdayCalls
    for last_try in (workday, True):
        take_turn(host)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data, headers), timeout=timeout) as r:
                body = r.read()
                if r.status == 202:         # how some sites answer when they want a browser
                    raise RuntimeError("The site checks for robots")
                if body[:2] == b"\x1f\x8b":
                    body = gzip.decompress(body)
                text = body.decode("utf-8", "replace")
                return text if raw else unpack(text)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                error = RateLimited("Asked us to slow down (429)")
                after = e.headers.get("Retry-After") or ""
                error.after = int(after) if after.isdigit() else 0
                if not workday:
                    resting[host] = time.monotonic() + max(error.after, 600)
                raise error
            if e.code in (404, 410):
                raise Gone("Not found (%d)" % e.code)
            if e.code < 500 or last_try:
                raise RuntimeError("Board answered %d" % e.code)
            time.sleep(2)               # a passing server error is worth one more try


class Robots:
    """One site's robots.txt, read as RFC 9309 says: the group that names us or else the one
    for everybody, and in it the longest rule that fits. Python's own reader has no wildcards."""

    def __init__(self, text):
        groups, names, naming = {}, [], False
        for line in text.lstrip("\ufeff").splitlines():
            key, _, value = (part.strip() for part in line.partition("#")[0].partition(":"))
            key = key.lower()
            if key == "user-agent":
                names = (names if naming else []) + [value.lower()]
                groups.setdefault(value.lower(), [])
                naming = True
            elif key in ("allow", "disallow", "crawl-delay"):
                naming = False
                for name in names:
                    groups[name].append((key, value))
        ours = groups.get("internship-list", groups.get("*", []))
        self.wait = next((float(v) for k, v in ours if k == "crawl-delay" and re.match(r"\d+(\.\d+)?$", v)), 0)
        self.rules = [(len(v), k == "allow", re.compile(re.sub(r"\\\$$", "$", re.escape(unquote(v)).replace(r"\*", ".*"))))
                      for k, v in ours if k != "crawl-delay" and v]

    def allows(self, url):
        path = "/" + unquote("/".join(url.split("/")[3:]))
        return max(((size, yes) for size, yes, rule in self.rules if rule.match(path)), default=(0, True))[1]


try:
    NEW_YORK = ZoneInfo("America/New_York")
except ZoneInfoNotFoundError:         # Windows doesn't come with a list of time zones
    NEW_YORK = timezone(timedelta(hours=-5))


def new_york(value):
    """New York's time for a stamp such as 2027-01-01T03:00:00-05:00. None for a date on its own,
    which many systems write as midnight in UTC."""
    m = re.fullmatch(r"(20\d\d-\d\d-\d\d)[T ](\d\d:\d\d)(?::\d\d(?:\.\d+)?)? ?(Z|UTC|[+-]\d\d:?\d\d)", str(value or "").strip())
    if not m or m[2] == "00:00" and not re.search(r"[1-9]", m[3]):
        return None
    zone = m[3][:3] + ":" + m[3][-2:] if m[3][0] in "+-" else "+00:00"
    try:
        return datetime.fromisoformat(m[1] + "T" + m[2] + zone).astimezone(NEW_YORK)
    except ValueError:                # there is no February 30
        return None


def day(value):
    """YYYY-MM-DD from an ISO string, a timestamp, 'Dec 1, 2026', '1 Dec 2026', '12/1/2026' or '12/01/26'.
    '' when there is no date, or only a stand-in for one, such as 0000-00-00 or 1/1/0001."""
    if isinstance(value, (int, float)):
        value = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(value / 1000 if value > 10 ** 11 else value))
    value = str(value or "").strip()
    if re.search(r"(?:Z|UTC|[+-]00:?00)$", value) and new_york(value):
        value = new_york(value).strftime("%Y-%m-%d")
    value = re.sub(r"^\w{3} (\w{3} \d\d) [\d:]+ \w+ (\d{4})$", r"\1, \2", value)       # "Thu Dec 24 02:00:00 UTC 2026"
    value = re.sub(r"^(\d{4}-\d\d-\d\d).*", r"\1", value, flags=re.S)
    for form in ("%Y-%m-%d", "%b %d, %Y", "%B %d, %Y", "%d %b %Y", "%m/%d/%Y", "%m/%d/%y"):
        try:
            found = time.strptime(value, form)
        except ValueError:
            continue
        return time.strftime("%Y-%m-%d", found) if 2000 <= found.tm_year < 2100 else ""
    return ""


def last_day(closes):
    """The last day to apply, from the moment a posting closes. One that closes at 3 in the morning closed the evening before."""
    at = new_york(closes)
    return (at - timedelta(hours=6)).strftime("%Y-%m-%d") if at else day(closes)


def day_before(value):
    """The last day to apply on Workday, which takes a posting down as its end date begins."""
    value = day(value)
    return (date.fromisoformat(value) - timedelta(days=1)).isoformat() if value else ""


def days_ago(text):
    """Workday lists say 'Posted 3 Days Ago'; '30+ days' becomes 31 until the posting itself is read."""
    m = re.search(r"(today|yesterday|(\d+)(\+?) days? ago)", str(text or ""), re.I)
    if not m:
        return ""
    days = int(m[2]) + bool(m[3]) if m[2] else int(m[1].lower() == "yesterday")
    return day(time.time() - days * 86400)


# ---------- job pages ----------

def job_posting(page):
    """The JobPosting facts many job pages carry for search engines, or {}."""
    for m in re.finditer(r"<script[^>]*application/ld(?:\+|&#x2B;)json[^>]*>(.*?)</script>", page, re.S | re.I):
        try:
            found = unpack(m[1], strict=False)
        except ValueError:
            continue
        for item in found if isinstance(found, list) else found.get("@graph") or [found]:
            if isinstance(item, dict) and item.get("@type") == "JobPosting":
                return item
    return {}


def page_text(page, start=None):
    """What a visitor would read, from the element with the given id or class onward."""
    if start and start in page:
        page = page[page.index(start) + len(start):].partition(">")[2]
    page = re.sub(r"<(script|style|noscript|svg|nav|footer|form)\b.*?</\1>", " ", page, flags=re.S | re.I)
    # Some pages keep all their data, other jobs included, in one attribute. A visitor doesn't see that.
    shown = re.sub(r"""\sdata-[\w-]+=(?:"[^"]*"|'[^']*')""", "", page)
    return shown if len(parse.clean(shown)) > 400 else page


def page_detail(board, url, start=None):
    """Works for any system whose job pages are ordinary web pages."""
    return page_facts(fetch(url, raw=True), start)


def foreign(countries):
    """Whether every one of these is named, and none is the United States."""
    return bool(countries) and all(c and not re.match(r"(US|USA|U\.S\..*|United States.*)$", str(c).strip(), re.I) for c in countries)


def page_facts(page, start=None):
    info = job_posting(page)
    spots = info.get("jobLocation") or []
    places, countries = [], []
    for spot in spots if isinstance(spots, list) else [spots]:
        address = (spot or {}).get("address") or {}
        places.append(address if isinstance(address, str)
                      else ", ".join(address[k] for k in ("addressLocality", "addressRegion") if isinstance(address.get(k), str)))
        country = address.get("addressCountry") if isinstance(address, dict) else ""
        countries.append(country.get("name") if isinstance(country, dict) else country)
    # From home, and the only place it asks for is the country.
    living = info.get("applicantLocationRequirements") if str(info.get("jobLocationType")).upper() == "TELECOMMUTE" else None
    living = [str(x.get("name") or "") for x in (living if isinstance(living, list) else [living]) if isinstance(x, dict)]
    if living and not any(places) and all(parse.nationwide(x) for x in living):
        places = ["Remote, United States"]
    return {"title": info.get("title"), "posted": day(info.get("datePosted")), "deadline": last_day(info.get("validThrough")),
            "places": [p for p in places if p], "text": (info.get("description") or page_text(page, start)) + salary(info),
            "abroad": foreign(countries)}


def salary(info):
    """' Pay: $19 - $22 per hour' from a posting's facts, when its own text leaves pay out."""
    pay = info.get("baseSalary") if isinstance(info.get("baseSalary"), dict) else {}
    value = pay.get("value") if isinstance(pay.get("value"), dict) else pay
    unit = {"HOUR": "per hour", "YEAR": "per year"}.get(str(value.get("unitText")).upper())
    low, high = value.get("minValue") or value.get("value"), value.get("maxValue") or value.get("value")
    return " Pay: $%s - $%s %s" % (low, high, unit) if unit and low and high and "$" not in str(info.get("description")) else ""


def squash(text):
    """One line of plain text from a piece of a page."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text))).strip()


SHORT = {"Dept": "Department", "Dept.": "Department", "Off": "Office", "Svcs": "Services", "Sys": "System", "Info": "Information", "Admin": "Administration",
         "Of": "of", "And": "and", "The": "the", "For": "for", "In": "in", "On": "on", "Nyc": "NYC", "Hra": "HRA"}


def proper(name):
    """'Department of Finance' from 'DEPT OF FINANCE' or 'Finance, Department of'."""
    name = re.sub(r"^(.+), (.+ (?:of|for|on)(?: the)?)( - .+)?$", r"\2 \1\3", name.strip())
    if name.isupper():
        name = re.sub(r"[A-Z]+(?:'[A-Z]+)?\.?", lambda m: SHORT.get(m[0].capitalize(), m[0].capitalize()), name)
    return name[:1].upper() + name[1:]


# ---------- Workday ----------
# An employer's robots.txt opens or closes each of its Workday sites to crawlers.
# An open one has a sitemap of its openings, and job pages with standard
# JobPosting data. Those are what this reads. The search feed behind the page is
# more complete for very large employers but often turns automated callers away;
# when it does, we stop asking it for the rest of the run.
# Workday spreads employers over data centers (wd1, wd5, wd12...). They refuse
# together when we go too fast in total, and the busy ones often refuse machines
# like GitHub's at any speed. So there is one slow pace for all of them, and one
# that refuses us is left alone for a while as the others are read.

class Paused(Exception):
    """This run is out of time, or has given up on one of Workday's data centers."""


class WorkdayCalls:
    """Spaces the calls out, and leaves a data center alone for longer each time in a row that it refuses us."""
    def __init__(self, seconds=4.0, patience=5, until=float("inf")):
        self.seconds, self.patience, self.until = seconds, patience, until
        self.next = 0.0
        self.refused, self.free, self.search_refused = {}, {}, {}      # by data center

    def rest(self, address):
        """Seconds a data center still has to be left alone. Endless once it has refused us too often in this run."""
        center = data_center(address)
        if self.refused.get(center, 0) >= self.patience:
            return float("inf")
        return max(0.0, self.free.get(center, 0.0) - time.monotonic())

    def wait(self, address):
        start = max(self.next, time.monotonic() + self.rest(address))
        if start > self.until or start == float("inf"):
            raise Paused()
        time.sleep(max(0.0, start - time.monotonic()))
        self.next = time.monotonic() + self.seconds

    def answer(self, address):
        if not address.endswith("/robots.txt"):         # an answer to that says nothing about the rest
            self.refused[data_center(address)] = 0

    def refusal(self, address, after=0):
        center = data_center(address)
        self.refused[center] = self.refused.get(center, 0) + 1
        self.free[center] = time.monotonic() + max(after, min(120, 7.5 * 2 ** self.refused[center]))


workday_calls = WorkdayCalls()


def data_center(address):
    """'wd5' from a board or an address."""
    return re.search(r"\bwd\d+\b", address)[0]


RULES_AGAIN = 30            # days before reading an employer's robots.txt again
SITEMAP_FULL = 100          # a sitemap this long has probably been cut off
STUDENT = re.compile(r"\bintern(?:s|ships?)?\b|\bco[- ]?ops?\b|\bstudent|\bcampus|\bearly (?:career|talent)", re.I)
SEASONAL = re.compile(r"\bseasonal|\btemporary", re.I)


def _workday_base(board):
    """The addresses of the search feed and of the public site. board is HOST/SITE, or
    HOST/EMPLOYER/SITE for the few on myworkdaysite.com."""
    host, *employer, site = board["board"].split("/")
    if employer:
        root = "https://%s.myworkdaysite.com" % host
        return "%s/wday/cxs/%s/%s" % (root, employer[0], site), "%s/recruiting/%s/%s" % (root, employer[0], site)
    root = "https://%s.myworkdayjobs.com" % host
    return "%s/wday/cxs/%s/%s" % (root, board.get("tenant") or host.split(".")[0], site), "%s/%s" % (root, site)


def _workday_read(url):
    workday_calls.wait(url)
    try:
        page = fetch(url, raw=True)
    except RateLimited as e:
        workday_calls.refusal(url, e.after)
        raise
    except Exception:
        workday_calls.answer(url)
        raise
    workday_calls.answer(url)
    return page


def _workday_rules(board, public):
    """Stop unless the employer's robots.txt lets us in. What it said is kept in board["rules"] for a month."""
    if (board.get("rules") or {}).get("read", "") < day(time.time() - RULES_AGAIN * 86400):
        try:
            text = _workday_read("/".join(public.split("/")[:3]) + "/robots.txt")
        except (Gone, RuntimeError) as e:
            if not re.search(r"\b4\d\d\b", str(e)):
                raise
            text = ""                    # there is no such file, as on myworkdaysite.com, so there are no rules
        board["rules"] = {"read": day(time.time()), "open": Robots(text.lower()).allows(public.lower() + "/sitemap.xml")}
    if not board["rules"]["open"]:
        raise RuntimeError("The employer's robots.txt asks programs to stay out")


def _workday_search(url, body=None):
    """The search feed. None when it has nothing for us or is turning us away."""
    refused, center = workday_calls.search_refused, data_center(url)
    if refused.get(center, 0) >= 2:
        return None
    workday_calls.wait(url)
    try:
        return fetch(url, body)
    except RateLimited:
        refused[center] = refused.get(center, 0) + 1
    except (Gone, RuntimeError):
        pass
    return None


def _workday_filter(facets, firm):
    """The board's own filter for student jobs, e.g. worker type = Intern."""
    for name in ("workerSubType", "jobFamilyGroup"):
        for facet in facets or []:
            if facet.get("facetParameter") != name:
                continue
            ids = [v["id"] for v in facet.get("values") or [] if STUDENT.search(v.get("descriptor") or "")]
            if ids and firm:           # some firms file tax-season interns under "Seasonal"
                ids += [v["id"] for v in facet["values"] if SEASONAL.search(v.get("descriptor") or "") and v["id"] not in ids]
            if ids:
                return {name: ids}
    return {}


def title_from_path(path):
    """'Audit Intern - Winter 2028' from '/job/Chicago-IL-USA/Audit-Intern---Winter-2028_R-51518'."""
    slug = unquote(path.rsplit("/", 1)[-1]).rsplit("_", 1)[0]
    slug = re.sub(r"^XMLNAME-", "", slug)
    slug = re.sub(r"-+", lambda m: {1: " ", 2: ", "}.get(len(m[0]), " - "), slug)
    return slug.strip(" ,-")


def place_from_path(part):
    """'Rochester, NY' from 'NY-Rochester', 'Rochester-NY' or 'USA-NY-Rochester-1-Main-St'."""
    part = unquote(part)
    m = re.match(r"(?:USA?-+)?([A-Z]{2})-+([A-Za-z].*)$", part)
    if m and m[1] != "US":
        return "%s, %s" % (re.split(r"-\d", m[2])[0].replace("-", " "), m[1])
    m = re.match(r"(.+?)-+([A-Z]{2})(?:-+USA?)?$", part)
    if m:
        return "%s, %s" % (m[1].replace("-", " "), m[2])
    return " - ".join(p.replace("-", " ") for p in re.split("-{2,}", part))      # "USA---Massachusetts---Boston"


def workday(board):
    api, public = _workday_base(board)
    firm = board["kind"] == "firm"
    seen = set()
    _workday_rules(board, public)

    # "/job/Boston-MA/Tax-Intern_R1", or "/job/Tax-Intern_R1" when no place is given
    everything = re.findall(r"<loc>\s*([^<\s]+)", _workday_read(public + "/siteMap.xml"))
    links = [link for link in everything if "/job/" in link]
    for link in links:
        path = "/job/" + link.split("/job/", 1)[1]
        seen.add(path.rsplit("_", 1)[-1])
        bits = path.split("/")[2:]
        yield {"id": path.rsplit("_", 1)[-1], "title": title_from_path(path), "url": public + path, "guess": True, "partial": True,
               "places": [place_from_path(bits[0])] if len(bits) > 1 else [], "more": path}
    board["cut_off"] = len(everything) == SITEMAP_FULL           # and then it has the newest ones
    board["whole"] = not board["cut_off"]
    if board["whole"]:
        return

    words = "intern" if firm else "accounting intern"
    answer = _workday_search(api + "/jobs", {"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": words})
    board["whole"] = answer is not None
    filters = _workday_filter((answer or {}).get("facets"), firm)
    for page in range(3 if firm else 2):
        if filters:
            answer = _workday_search(api + "/jobs", {"appliedFacets": filters, "limit": 20, "offset": page * 20,
                                                     "searchText": "" if firm else "accounting"})
        rows = (answer or {}).get("jobPostings") or []
        for j in rows:
            path = j.get("externalPath") or ""
            job_id = path.rsplit("_", 1)[-1]
            if path and job_id not in seen:
                seen.add(job_id)
                yield {"id": job_id, "title": j.get("title"), "url": public + path,
                       "partial": bool(re.fullmatch(r"\d+ locations?", j.get("locationsText") or "", re.I)),
                       "places": [j.get("locationsText")], "posted": days_ago(j.get("postedOn")), "more": path}
        if len(rows) < 20 or not filters:
            break


def workday_feed(board, path):
    """A posting as the feed describes it, with every office it is open in, or
    None when the feed won't say. Only the public page can say it has closed."""
    more = (_workday_search(_workday_base(board)[0] + path) or {}).get("jobPostingInfo")
    if not more:
        return None
    country = (more.get("country") or {}).get("descriptor") or ""
    return {"title": more.get("title"), "posted": day(more.get("startDate")), "deadline": day_before(more.get("endDate")),
            "text": more.get("jobDescription"), "abroad": bool(country) and "United States" not in country,
            "places": [more.get("location")] + (more.get("additionalLocations") or [])}


def workday_detail(board, path):
    """Ask the feed first. When it turns us away, the public page still gives
    everything else, but only the main office."""
    detail = workday_feed(board, path)
    if detail:
        return detail
    public = _workday_base(board)[1]
    page = _workday_read(public + path)
    if re.search(r"postingAvailable:\s*false", page):
        raise Gone("No longer posted")
    info = job_posting(page)
    if not info:
        raise RuntimeError("The job page has changed")
    spot = info.get("jobLocation") or {}
    address = (spot[0] if isinstance(spot, list) and spot else spot or {}).get("address") or {}
    country = str(address.get("addressCountry") or "").strip()
    return {"title": info.get("title"), "posted": day(info.get("datePosted")), "deadline": day_before(info.get("validThrough")),
            "text": info.get("description"), "abroad": bool(country) and "united states" not in country.lower() and country != "US",
            "places": [address.get("addressLocality")], "one_place": True}


# ---------- Oracle Recruiting ----------

def oracle(board):
    """The search is loose, and a large employer has thousands of matches, so this
    takes the best ones first and tries each way of saying it."""
    host, site = board["board"].split("/", 1)
    seen = set()
    for words in ("intern", "internship", "%22co-op%22"):
        for offset in range(0, 300, 100):
            got = fetch("https://%s/hcmRestApi/resources/latest/recruitingCEJobRequisitions?onlyData=true&expand=requisitionList.secondaryLocations"
                        "&finder=findReqs;siteNumber=%s,facetsList=NONE,limit=100,offset=%d,keyword=%s,sortBy=RELEVANCY" % (host, quote(site), offset, words))
            found = (got.get("items") or [{}])[0]
            rows = found.get("requisitionList") or []
            for j in rows:
                if j["Id"] not in seen:
                    seen.add(j["Id"])
                    yield {"id": str(j["Id"]), "title": j.get("Title"),
                           "url": "https://%s/hcmUI/CandidateExperience/en/sites/%s/job/%s" % (host, site, j["Id"]),
                           "places": [j.get("PrimaryLocation")] + [s.get("Name") for s in j.get("secondaryLocations") or []],
                           "posted": day(j.get("PostedDate")), "more": str(j["Id"]),
                           "abroad": (j.get("PrimaryLocationCountry") or "US") != "US"}
            if not rows or offset + 100 >= (found.get("TotalJobsCount") or 0):         # a full page can have fewer than 100
                break


def oracle_detail(board, job_id):
    host, site = board["board"].split("/", 1)
    got = fetch("https://%s/hcmRestApi/resources/latest/recruitingCEJobRequisitionDetails?expand=all&onlyData=true"
                "&finder=ById;Id=%%22%s%%22,siteNumber=%s" % (host, quote(job_id), quote(site)))
    items = got.get("items") or []
    if not items:
        raise Gone("No longer listed")
    j = items[0]
    text = " ".join(heading * bool(j.get(k)) + str(j.get(k) or "") for heading, k in (
        ("", "ExternalDescriptionStr"), ("<h3>Responsibilities</h3>", "ExternalResponsibilitiesStr"), ("<h3>Qualifications</h3>", "ExternalQualificationsStr"), ("", "CorporateDescriptionStr"), ("", "OrganizationDescriptionStr")))
    extra = " ".join("%s: %s" % (f.get("Prompt"), f.get("Value")) for f in j.get("requisitionFlexFields") or [])
    # The list may say just "MA, United States". Then the office's address has the town.
    vague = not j.get("secondaryLocations") and "," not in parse.place(j.get("PrimaryLocation"))[0] and j.get("WorkplaceType") != "Remote"
    offices = [w for w in j.get("workLocation") or [] if vague and w.get("Country") == "US" and w.get("TownOrCity") and w.get("Region2")]
    return {"deadline": last_day(j.get("ExternalPostedEndDate")), "text": text + " " + extra,
            "places": ["%s, %s" % (w["TownOrCity"], w["Region2"]) for w in offices]}


# ---------- systems with a public list ----------

def greenhouse(board):
    for j in fetch("https://boards-api.greenhouse.io/v1/boards/%s/jobs" % quote(board["board"])).get("jobs", []):
        yield {"id": str(j["id"]), "title": j.get("title"), "url": j.get("absolute_url"), "more": str(j["id"]),
               "places": re.split(r"\s*;\s*|\s+\|\s+|\s+or\s+", (j.get("location") or {}).get("name") or ""),
               "posted": day(j.get("first_published") or j.get("updated_at")), "deadline": last_day(j.get("application_deadline"))}


def greenhouse_detail(board, job_id):
    j = fetch("https://boards-api.greenhouse.io/v1/boards/%s/jobs/%s?pay_transparency=true" % (quote(board["board"]), job_id))
    pay = " ".join("$%.2f - $%.2f." % (r["min_cents"] / 100, r["max_cents"] / 100) for r in j.get("pay_input_ranges") or []
                   if r.get("currency_type") == "USD" and r.get("min_cents") and r.get("max_cents"))
    return {"deadline": last_day(j.get("application_deadline")), "text": "%s %s" % (pay, html.unescape(j.get("content") or ""))}


def lever(board):
    for j in fetch("https://api.lever.co/v0/postings/%s?mode=json" % quote(board["board"])):
        c = j.get("categories") or {}
        text = " ".join([j.get("descriptionPlain") or "", j.get("additionalPlain") or ""]
                        + ["<h3>%s</h3>%s" % (x.get("text") or "", x.get("content") or "") for x in j.get("lists") or []])
        r = j.get("salaryRange") or {}
        unit = re.search(r"hour|week|month|year", str(r.get("interval")))          # "per-week-salary"
        if r.get("min") and unit:
            text = "$%s - $%s per %s. " % (r["min"], r.get("max") or r["min"], unit[0]) + text
        yield {"id": j["id"], "title": j.get("text"), "url": j.get("hostedUrl"),
               "places": c.get("allLocations") or [c.get("location")], "posted": day(j.get("createdAt")), "text": text,
               "abroad": (j.get("country") or "US") != "US"}


def ashby(board):
    for j in fetch("https://api.ashbyhq.com/posting-api/job-board/%s?includeCompensation=true" % quote(board["board"])).get("jobs", []):
        yield {"id": j["id"], "title": j.get("title"), "url": j.get("jobUrl"),
               "places": [j.get("location")] + [s.get("location") for s in j.get("secondaryLocations") or []],
               "posted": day(j.get("publishedAt")),
               "text": "%s %s" % ((j.get("compensation") or {}).get("compensationTierSummary") or "", j.get("descriptionPlain") or "")}


def gem(board):
    """The API that Gem offers for showing an employer's jobs elsewhere. It gives a town without its
    state, as in "Quincy, United States", but the office's own name often says which one it is."""
    for j in fetch("https://api.gem.com/job_board/v0/%s/job_posts/" % quote(board["board"])):
        spots = []
        for office in j.get("offices") or [j]:
            town, _, country = ((office.get("location") or {}).get("name") or "").rpartition(", ")
            state = parse.place(office.get("name") or "")[1] if country == "United States" else ""
            spots.append(", ".join(x for x in (town, country if state in ("", "XX") else state) if x))
        yield {"id": j["id"], "title": j.get("title"), "url": j.get("absolute_url"), "places": spots,
               "posted": day(j.get("first_published_at")), "text": j.get("content")}


def workable(board):
    for j in fetch("https://apply.workable.com/api/v1/widget/accounts/%s" % quote(board["board"])).get("jobs", []):
        spots = j.get("locations") or [{"city": j.get("city"), "region": j.get("state"), "country": j.get("country")}]
        yield {"id": j["shortcode"], "title": j.get("title"), "url": j.get("url"), "more": j["shortcode"], "posted": day(j.get("published_on")),
               "places": ["Remote"] if j.get("telecommuting") else ["%s, %s" % (p.get("city"), p.get("region")) for p in spots],
               "abroad": all((p.get("country") or "United States") != "United States" for p in spots)}


def workable_detail(board, code):
    for j in fetch("https://apply.workable.com/api/v1/widget/accounts/%s?details=true" % quote(board["board"])).get("jobs", []):
        if j["shortcode"] == code:
            return {"text": j.get("description")}
    raise Gone("No longer listed")


def bamboohr(board):
    root = "https://%s.bamboohr.com/careers/" % board["board"]
    for j in fetch(root + "list").get("result") or []:
        spot = j.get("location") or {}
        yield {"id": str(j["id"]), "title": j.get("jobOpeningName"), "url": root + str(j["id"]), "more": str(j["id"]),
               "places": [", ".join(x for x in (spot.get("city"), spot.get("state")) if x)],
               "abroad": ((j.get("atsLocation") or {}).get("country") or "United States") != "United States"}


def bamboohr_detail(board, job_id):
    j = (fetch("https://%s.bamboohr.com/careers/%s/detail" % (board["board"], job_id)).get("result") or {}).get("jobOpening") or {}
    if not j:
        raise Gone("No longer listed")
    return {"posted": day(j.get("datePosted")), "text": "%s %s" % (j.get("compensation") or "", j.get("description") or "")}


def recruitee(board):
    for j in fetch("https://%s.recruitee.com/api/offers/" % board["board"]).get("offers") or []:
        spots = j.get("locations") or []
        yield {"id": str(j["id"]), "title": j.get("title"), "url": j.get("careers_url"),
               "posted": day(j.get("published_at")), "deadline": last_day(j.get("close_at")),
               "places": ["Remote"] if j.get("remote") else ["%s, %s" % (p.get("city"), p.get("state_code")) for p in spots],
               "text": "%s %s" % (j.get("description") or "", j.get("requirements") or ""),
               "abroad": bool(spots) and all(p.get("country_code") != "US" for p in spots)}


def pinpoint(board):
    for j in fetch("https://%s.pinpointhq.com/postings.json" % board["board"]).get("data") or []:
        spot = j.get("location") or {}
        yield {"id": str(j["id"]), "title": j.get("title"), "url": j.get("url"), "deadline": last_day(j.get("deadline_at")),
               "places": ["%s, %s" % (spot.get("city"), spot.get("province"))],
               "pay": j.get("compensation"), "text": " ".join([j.get("description") or ""] + ["<h3>%s</h3>%s" % (j.get(k + "_header") or "", j[k]) for k in ("key_responsibilities", "skills_knowledge_expertise") if j.get(k)])}


def breezy(board):
    for j in fetch("https://%s.breezy.hr/json" % board["board"]):
        spots = j.get("locations") or [j.get("location") or {}]
        yield {"id": j["id"], "title": j.get("name"), "url": j.get("url"), "more": j.get("url"), "posted": day(j.get("published_date")),
               "places": ["Remote" if p.get("is_remote") else p.get("name") for p in spots],
               "abroad": all(((p.get("country") or {}).get("id") or "US") != "US" for p in spots)}


def clearcompany(board):
    """board is the id in the address of the firm's feed. https://apply.clearcompany.com/NAME and
    https://NAME.hrmdirect.com/employment/job-openings.php have it in their source, as data-site-id."""
    for j in fetch("https://careers-api.clearcompany.com/v1/" + board["board"]).get("results") or []:
        spots = j.get("locations") or []
        yield {"id": j["id"], "title": j.get("positionTitle"), "url": re.sub(r"/apply$", "", j.get("applyLink") or ""), "text": j.get("description"),
               "places": ["%s, %s" % (p.get("city"), p.get("subdivision")) for p in spots] or [j.get("location")],
               "abroad": bool(spots) and all(p.get("country") != "US" for p in spots)}


def teamtailor(board):
    """An office may be called "Pittsburgh, PA", "Remote USA" or just "The Aviary". Then its town says more."""
    def spot(office):
        name, town = (html.unescape((re.search(r"<tt:%s>(.*?)</tt:%s>" % (tag, tag), office, re.S) or ["", ""])[1]) for tag in ("name", "city"))
        return name if parse.place(name)[1] or parse.REMOTE.search(name) else town or name
    for item in re.findall(r"<item>.*?</item>", fetch("https://%s/jobs.rss" % board["board"], raw=True), re.S):
        fact = {k: html.unescape(v) for k, v in re.findall(r"<(title|link|guid|pubDate|description)>(.*?)</\1>", item, re.S)}
        yield {"id": fact["guid"], "title": fact["title"], "url": fact["link"], "text": fact.get("description"),
               "posted": parsedate_to_datetime(fact["pubDate"]).date().isoformat(),
               "places": [spot(office) for office in re.findall(r"<tt:location>.*?</tt:location>", item, re.S)], "abroad": "<tt:country>" in item and "United States</tt:country>" not in item}


def paylocity(board):
    page = fetch("https://recruiting.paylocity.com/recruiting/jobs/All/" + board["board"], raw=True)
    found = re.search(r"window\.pageData\s*=\s*(\{.*?\});?\s*</script>", page, re.S)
    if not found:
        raise RuntimeError("The board's page has changed")
    for j in unpack(found[1]).get("Jobs") or []:
        spot = j.get("JobLocation") or {}
        town = ", ".join(x for x in (spot.get("City"), spot.get("State")) if x) or spot.get("Metro") or j.get("LocationName")
        url = "https://recruiting.paylocity.com/Recruiting/Jobs/Details/%s" % j["JobId"]
        yield {"id": str(j["JobId"]), "title": j.get("JobTitle"), "url": url, "more": url, "posted": day(j.get("PublishedDate")),
               "places": ["Remote"] if j.get("IsRemote") else [town], "abroad": (spot.get("Country") or "USA") != "USA"}


def paylocity_detail(board, url):
    """The page shows the pay in a block of its own, which the standard facts leave out."""
    page = fetch(url, raw=True)
    pay = re.search(r">\s*Salary Description\s*</div>\s*<div[^>]*>(.*?)</div>", page, re.S)
    return dict(page_facts(page), pay=squash(pay[1]) if pay else "")


def adp(board):
    """board is the careers page's cid, or cid/ccId when the page has a ccId."""
    cid, _, site = board["board"].partition("/")
    where = "cid=%s&ccId=%s&lang=en_US&locale=en_US" % (cid, site or "19000101_000001")
    for skip in range(0, 200, 20):
        got = fetch(ADP + "?%s&timeStamp=%d&%%24top=20&%%24skip=%d" % (where, time.time() * 1000, skip))
        rows = got.get("jobRequisitions") or []
        for j in rows:
            spots = []
            for spot in j.get("requisitionLocations") or []:
                a = spot.get("address") or {}
                spots.append("%s, %s" % (a["cityName"], (a.get("countrySubdivisionLevel1") or {}).get("codeValue")) if a.get("cityName")
                             else (spot.get("nameCode") or {}).get("shortName"))
            ids = {f["nameCode"]["codeValue"]: f.get("stringValue") for f in (j.get("customFieldGroup") or {}).get("stringFields") or []}
            yield {"id": j["itemID"], "title": j.get("requisitionTitle"), "places": spots, "posted": day(j.get("postDate")), "more": j["itemID"],
                   "url": "https://workforcenow.adp.com/mascsr/default/mdf/recruitment/recruitment.html?%s&jobId=%s"
                          % (where, ids.get("ExternalJobID") or "")}
        if skip + 20 >= ((got.get("meta") or {}).get("totalNumber") or 0):      # a page can be a row short
            break


def adp_detail(board, item):
    cid, _, site = board["board"].partition("/")
    got = fetch(ADP + "/%s?cid=%s&ccId=%s&lang=en_US&locale=en_US&timeStamp=%d" % (item, cid, site or "19000101_000001", time.time() * 1000))
    return {"text": got.get("requisitionDescription")}


ADP = "https://workforcenow.adp.com/mascsr/default/careercenter/public/events/staffing/v1/job-requisitions"


def myjobs(board):
    """ADP's other kind of careers site. board is the employer's name in its address, https://myjobs.adp.com/NAME."""
    for skip in range(0, 1000, 100):
        got = _myjobs(board, "apply-custom-filters?$select=reqId,publishedJobTitle,jobTitle,postingDate,requisitionLocations&$top=100&$skip=%d" % skip)
        for j in got.get("jobRequisitions") or []:
            spots = [spot.get("address") or {} for spot in j.get("requisitionLocations") or []]
            yield {"id": str(j["reqId"]), "title": j.get("publishedJobTitle") or j.get("jobTitle"), "posted": day(j.get("postingDate")), "more": str(j["reqId"]),
                   "url": "https://myjobs.adp.com/%s/cx/job-details?reqId=%s" % (board["board"], j["reqId"]),
                   "places": [", ".join(x for x in (a.get("cityName"), (a.get("countrySubdivisionLevel1") or {}).get("codeValue")) if x) for a in spots],
                   "abroad": bool(spots) and all((a.get("country") or {}).get("codeValue", "USA") != "USA" for a in spots)}
        if skip + 100 >= (got.get("count") or 0):
            break


def myjobs_detail(board, job_id):
    j = (_myjobs(board, job_id).get("jobRequisitions") or [{}])[0]
    if not j:
        raise NothingShown("No longer listed")
    return {"posted": day(j.get("postingDate")), "text": "%s %s" % (j.get("jobDescription") or "", j.get("jobQualifications") or "")}


def _myjobs(board, path):
    """The site gives every visitor a token, and its list of openings asks for it."""
    if "token" not in board:
        board["token"] = fetch("https://myjobs.adp.com/public/staffing/v1/career-site/" + board["board"])["myJobsToken"]
    return fetch("https://my.adp.com/myadp_prefix/mycareer/public/staffing/v1/job-requisitions/" + path, headers={"myJobsToken": board["token"]})


def cornerstone(board):
    """board is NAME/SITE, from https://NAME.csod.com/ux/ats/careersite/SITE/home. That page gives every visitor a
    token for its list. The search is loose, so this also asks for co-ops."""
    name, site = board["board"].split("/")
    root, seen = "https://%s.csod.com/ux/ats/careersite/%s/home" % (name, site), set()
    page = fetch("%s?c=%s" % (root, name), raw=True)
    found = re.search(r"csod\.context=(?=\{)", page)
    if not found:
        raise RuntimeError("The board's page has changed")
    context = json.JSONDecoder().raw_decode(page, found.end())[0]
    for words in ("intern", "co-op"):
        for number in range(1, 6):
            got = fetch(context["endpoints"]["cloud"] + "rec-job-search/external/jobs", headers={"Authorization": "Bearer " + context["token"]}, body={
                "careerSiteId": int(site), "careerSitePageId": int(site), "cultureId": context["cultureID"], "cultureName": context["cultureName"],
                "searchText": words, "pageNumber": number, "pageSize": 100})["data"]
            for j in got.get("requisitions") or []:
                if j["requisitionId"] not in seen:
                    seen.add(j["requisitionId"])
                    spots = j.get("locations") or []
                    yield {"id": str(j["requisitionId"]), "title": j.get("displayJobTitle"), "url": "%s/requisition/%s?c=%s" % (root, j["requisitionId"], name),
                           "posted": day(j.get("postingEffectiveDate")), "deadline": day(j.get("postingExpirationDate")), "text": j.get("externalDescription"),
                           "places": [", ".join(x for x in (p.get("city"), p.get("state")) if x) for p in spots],
                           "abroad": bool(spots) and all((p.get("country") or "US") != "US" for p in spots)}
            if number * 100 >= (got.get("totalCount") or 0):
                break


# ---------- systems whose lists are ordinary web pages ----------

def smartrecruiters(board):
    """The employer's public job page; the feed behind it is closed to us. Its
    search is loose. A long list is grouped by town with a few jobs each, so this
    opens a town's full list only when the site covers that town."""
    root, seen = "https://careers.smartrecruiters.com", set()

    def rows(page, town=""):
        for link, job_id, text in re.findall(r'<a href="(https://jobs\.smartrecruiters\.com/[^"/]+/(\d+)[^"]*)"[^>]*>(.*?)</a>', page, re.S):
            if job_id not in seen:
                seen.add(job_id)
                spot = re.search(r'<li class="job-desc">(.*?)</li>', text, re.S)
                yield {"id": job_id, "title": squash(re.search(r"<h4[^>]*>(.*?)</h4>", text, re.S)[1]), "url": link, "more": link,
                       "places": [town or squash(spot[1] if spot else "")]}

    def pages(first, address, town=""):
        for number in range(first, 12):
            page = fetch(root + address % number, raw=True)
            yield from rows(page, town)
            if page.count('class="opening-job') < 24:
                break

    for words in ("intern", "co-op"):
        page = fetch("%s/%s?search=%s" % (root, board["board"], words), raw=True)
        groups = page.split("<section data-qty=")[1:]
        for group in groups:
            town = squash(re.search(r"<h3[^>]*>(.*?)</h3>", group, re.S)[1])
            yield from rows(group, town)
            more = re.search(r'data-more="([^"]+)" href="\?search=%s&amp;page=0&amp;(location=[^"]+)"' % words, group)
            if more and near.area(near.settle(parse.place(town)[0])):
                yield from pages(0, "%s?search=%s&page=%%d&%s" % (more[1], words, more[2].replace("%", "%%")), town)
        if not groups:
            yield from rows(page)
            begun = 'class="opening-job' in page  # not when the employer designed its own page
            yield from pages(1 if begun else 0, "/%s/api/more?search=%s&page=%%d" % (board["board"], words))


def facts_detail(board, url):
    """For systems whose job pages keep the facts in itemprop tags."""
    page = fetch(url, raw=True)
    found = re.findall(r'<meta itemprop="(\w+)" content="([^"]*)"', page)
    fact, title = dict(found), re.search(r'<(h1|span)\b[^>]*itemprop="title"[^>]*>(.*?)</\1>', page, re.S)
    towns, states = ([html.unescape(v) for k, v in found if k == name] for name in ("addressLocality", "addressRegion"))
    pay = "$%s - $%s per %s. " % (fact["minValue"], fact.get("maxValue") or fact["minValue"], fact.get("unitText", "").lower()) if fact.get("minValue") else ""
    shown = re.search(r">\s*Posting (?:Start )?Date:(?:\s|&nbsp;|<[^>]*>)*(\d+/\d+/\d+)", page)
    return {"title": squash(title[2]) if title else "", "posted": day(fact.get("datePosted") or shown and shown[1]), "places": ["%s, %s" % p for p in zip(towns, states)],
            "abroad": fact.get("addressCountry", "US").strip() not in ("US", "United States"), "text": pay + page_text(page, 'itemprop="description"')}


def successfactors(board):
    """board is the careers site's address. Its sitemap lists every opening, either in full
    or by a link that runs the town, title, state and zip code together."""
    page = site_list("https://%s/sitemap.xml" % board["board"])
    for item in re.findall(r"<item>.*?</item>", page, re.S):
        item = item.partition("<description>")[0] + item.rpartition("</description>")[2]
        fact = {k: html.unescape(v).strip() for k, v in re.findall(r"<(title|link|g:id|g:location)>(.*?)</\1>", item, re.S)}
        where = fact.get("g:location", "")                                             # "Boston, MA, US, 02110"
        spot = [w.strip() for w in where.split(",") if not re.search(r"\d", w)]
        country = spot.pop() if len(spot) > 2 or spot[-1:] == ["US"] else "US"
        yield {"id": fact["g:id"], "title": fact["title"].replace(" (%s)" % where, ""), "url": fact["link"], "more": fact["link"],
               "places": [", ".join(spot)] if country == "US" else [], "abroad": country != "US"}
    for link in re.findall(r"<loc>\s*([^<\s]+/job/[^<\s]+/\d+)/?\s*</loc>", page):
        link = html.unescape(link) + "/"
        slug, job_id = link.split("/job/")[1].split("/")[:2]
        text, state = re.match(r"(.*?)(?:-([A-Z]{2})(?:-\d{5}(?:-\d{4})?)?)?$", unquote(slug)).groups()
        words = text.split("-")
        town = next((t for t in (" ".join(words[:n]) for n in (1, 2, 3)) if
                     (t.lower() in near.TOWN if state == "MA" else near.area(near.settle("%s, %s" % (t, state))))), "") if state else ""
        yield {"id": job_id, "title": " ".join(words)[len(town):].strip(), "url": link, "more": link, "guess": True,
               "places": ["%s, %s" % (town or words[0], state)] if state else []}


def jazzhr(board):
    page = fetch("https://%s.applytojob.com/apply" % board["board"], raw=True)
    for m in re.finditer(r"list-group-item-heading'?\"?>\s*<a href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>(.*?)</ul>", page, re.S):
        spot = re.search(r"fa-map-marker[^>]*></i>([^<]*)", m[3])
        yield {"id": m[1].split("/apply/")[-1].split("/")[0], "title": squash(m[2]), "url": m[1], "more": m[1],
               "places": [squash(spot[1])] if spot else []}


def jazzhr_detail(board, url):
    return page_detail(board, url, 'id="job-description"')


def jobvite(board):
    seen = set()
    for words in ("intern", "co-op"):
        for number in range(8):
            page = fetch("https://jobs.jobvite.com/%s/search?q=%s&p=%d" % (board["board"], words, number), raw=True)
            rows = re.findall(r'jv-job-list-name">\s*<a href="([^"]+)">(.*?)</a>.*?jv-job-list-location">(.*?)</td>', page, re.S)
            fresh = [r for r in rows if r[0] not in seen]
            for path, title, spot in fresh:
                seen.add(path)
                yield {"id": path.rsplit("/", 1)[-1], "title": squash(title), "url": "https://jobs.jobvite.com" + path,
                       "more": "https://jobs.jobvite.com" + path, "places": re.split(r"\s*;\s*", squash(spot))}
            if not fresh:
                break


def jobvite_detail(board, url):
    return page_detail(board, url, 'class="jv-job-detail-description"')


def trinet(board):
    """board is the number and name in the address, such as 27328-retrofete-inc. The list may call an
    office "NYC Corporate"; the posting's own page has the town."""
    page = fetch("https://app.trinethire.com/companies/%s/jobs" % board["board"], raw=True)
    if "job-list" not in page:                # it says "no openings available" in there when there are none
        raise RuntimeError("The board's page has changed")
    for link, title, spot in re.findall(r'<tr class="job".*?<a[^>]* href="([^"]+)"[^>]*>(.*?)</a>.*?<td class="location">(.*?)</td>', page, re.S):
        url = "https://app.trinethire.com" + link
        yield {"id": link.rsplit("/", 1)[-1].split("-")[0], "title": squash(title), "url": url, "more": url, "places": [squash(spot)]}


def trinet_detail(board, url):
    page = fetch(url, raw=True)
    spot = re.search(r'class="map-pin-icon"></span>(.*?)</li>', page, re.S)
    return {"places": [squash(spot[1])] if spot else [], "text": page_text(page, 'class="job-descr')}


def zoho(board):
    """board is the address of the list, such as NAME.zohorecruit.com/jobs/Careers. The page carries all of it as data."""
    found = re.search(r'<input type="hidden" value="([^"]*)" id="jobs">', fetch("https://" + board["board"], raw=True))
    if not found:
        raise RuntimeError("The board's page has changed")
    for j in unpack(html.unescape(found[1])):
        yield {"id": j["id"], "title": j.get("Posting_Title") or j.get("Job_Opening_Name"), "url": "https://%s/%s" % (board["board"], j["id"]),
               "places": ["Remote"] if j.get("Remote_Job") else [", ".join(x for x in (j.get("City"), j.get("State")) if x)],
               "posted": day(j.get("Date_Opened")), "text": j.get("Job_Description"), "abroad": (j.get("Country") or "United States") != "United States"}


def eightfold(board):
    """board: HOST/DOMAIN/KIND. A site has one of two kinds of search, "apply" or "pcsx"; the other answers 403."""
    host, domain, kind = board["board"].split("/")
    path = {"apply": "apply/v2/jobs?domain=%s&num=10&query=%s&start=%d", "pcsx": "pcsx/search?domain=%s&location=&query=%s&start=%d"}[kind]
    seen = set()
    for words in ("intern", "co-op"):
        for start in range(0, 150, 10):
            found = fetch("https://%s/api/%s" % (host, path % (domain, words, start)))
            found = found.get("data") or found
            fresh = [job for job in found.get("positions") or [] if job["id"] not in seen]
            for job in fresh:
                seen.add(job["id"])
                url = "https://%s/careers/job/%s" % (host, job["id"])
                yield {"id": str(job["id"]), "title": job["name"], "url": url, "more": url, "posted": day(job.get("postedTs") or job.get("t_create") or ""),
                       "places": job.get("locations") or [job.get("location") or ""]}
            if not fresh or start + 10 >= (found.get("count") or 0):
                break


def eightfold_detail(board, url):
    # The list has every office. The closing date on the page is filled in by the system.
    return dict(page_detail(board, url), places=[], deadline="", abroad=False)


def neogov(board):
    """governmentjobs.com, where many public agencies post. board: the agency's name in the
    address. The list gives street and town only, so the board says which state it is in."""
    seen = set()
    for words in ("intern", "co-op"):
        page = fetch("https://www.governmentjobs.com/careers/home/index?agency=%s&sort=PositionTitle&isDescendingSort=false&keyword=%s" % (board["board"], words),
                     raw=True, headers={"X-Requested-With": "XMLHttpRequest"})
        if "listing-title" not in page:           # it says "No jobs found" when there are none
            raise RuntimeError("The site's list couldn't be read")
        for row in page.split('<li class="list-item"')[1:]:
            link = re.search(r'<a[^>]*href="(/careers/[^"]+/jobs/(\d+)/[^"]*)"[^>]*>(.*?)</a>', row, re.S)
            spot = re.search(r'class="list-meta">\s*<li>(.*?)</li>', row, re.S)
            if link and link[2] not in seen:
                seen.add(link[2])
                url = "https://www.governmentjobs.com" + link[1]
                yield {"id": link[2], "title": squash(link[3]), "url": url, "more": url, "places": ["%s, %s" % (squash(spot[1]), board["state"])] if spot else []}


def neogov_detail(board, url):
    text = squash(page_text(fetch(url, raw=True), 'id="info"').split('id="details-benefits"')[0])
    dates = [re.search(name + r" (\d+/\d+/\d{4})", text) for name in ("Opening Date", "Closing Date")]
    return {"posted": day(dates[0] and dates[0][1]), "deadline": day(dates[1] and dates[1][1]), "text": text}


def applicantpro(board):
    """board: NAME/ID, where ID is the "domain_id" in the source of https://NAME.applicantpro.com/jobs/.
    isolved Hire is the same system, so there it is NAME.isolvedhire.com/ID."""
    name, number = board["board"].split("/")
    for job in fetch("https://%s/core/jobs/%s?getParams=%%7B%%7D" % (name if "." in name else name + ".applicantpro.com", number))["data"]["jobs"]:
        yield {"id": str(job["id"]), "title": job["title"], "url": job["jobUrl"], "more": job["jobUrl"], "places": [job.get("jobLocation") or ""]}


def applicantpro_detail(board, url):
    """The page of a job that the employer keeps off Indeed has no text in it, so this asks for what its script asks for."""
    page = fetch(url, raw=True)
    if job_posting(page):
        return page_facts(page)
    job = fetch(url.replace("/jobs/", "/core/jobs/%s/" % board["board"].split("/")[1]) + "/job-details")["data"]
    pay = re.search(r'"mdiDollar":"(\d[^"]* per hour)"', page)
    pay = "$" + pay[1] if pay else job.get("payDetails")
    starts, ends = (day((job.get(k) or "").replace("-", " ")) for k in ("startDateRef", "endDateRef"))
    return {"posted": starts, "deadline": "" if job.get("untilFilled") else ends, "places": [],
            "text": (job.get("description") or "") + (" Pay: " + pay if pay else "")}


BOROUGHS = {"New York": "New York City", "Kings": "Brooklyn", "Queens": "Queens", "Bronx": "Bronx", "Richmond": "Staten Island"}


def nystate(board):
    """New York State's own site: one table with every agency's vacancies and the county each is in."""
    page = fetch("https://%s/public/vacancyTable.cfm" % board["board"], raw=True)
    if "<table" not in page:
        raise RuntimeError("The site's list couldn't be read")
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S):
        cells = [squash(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        if len(cells) == 7:
            number, title, _, posted, closes, agency, county = cells
            agency = re.sub(r", (?:State|NYS)$", "", agency).replace("Taxation & Finance", "Taxation and Finance, Department of")
            url = "https://%s/public/vacancyDetailsView.cfm?id=%s" % (board["board"], number)
            yield {"id": number, "title": title, "url": url, "more": url, "posted": day(posted), "deadline": day(closes),
                   "agency": proper(agency), "places": ["%s, NY" % BOROUGHS.get(county, county + " County")]}


def jobsnyc(board):
    """New York City's own site. Its search is closed to programs, but its sitemap lists every
    agency's vacancies, with the title and borough in the link."""
    links = links_in(site_list("https://%s/vacanciessitemap.xml" % board["board"]))
    found = [m for m in (re.fullmatch(r"(https://.+/job/((.+)-in-([a-z-]+?)))-jid-(\d+)", link) for link in links) if m]
    if not found:
        raise RuntimeError("The site's list came back empty")
    times = Counter(m[2] for m in found)
    board["twins"] = {m[0] for m in found if times[m[2]] > 1}
    for m in found:
        borough = {"nyc-all-boros": "New York City", "outside-nyc": ""}.get(m[4], m[4].replace("-", " ").title())
        yield {"id": m[5], "title": words_of(m[3]), "url": m[0], "more": m[0], "guess": True, "places": [borough + ", NY"] if borough else []}


def jobsnyc_detail(board, url):
    page = fetch(url, raw=True)
    info, text = job_posting(page), squash(page_text(page))
    if not info:                                   # a closed posting leaves only its title behind
        raise NothingShown("No longer posted")

    def fact(pattern):
        return (re.search(pattern, text) or ("", ""))[1]
    # Two vacancies can have the same title. The job number, which the city asks for, tells them apart.
    number = fact(r"Job ID (\d+)") if url in board.get("twins", ()) else ""
    return {"title": info["title"] + (" (job %s)" % number if number else ""), "agency": proper(fact(r"Agency: (.+?) Posted on ")),
            "posted": day(fact(r"Posted on (\d+/\d+/\d{4})")), "deadline": fact(r"Posted until (\d{4}-\d\d-\d\d)"),
            # What follows the description is the city's filing: "Category: Finance, Accounting, & Procurement".
            "text": text[max(0, text.find("Salary range:")):].split(" Apply Save Job ID ")[0]}


def usajobs(board):
    """Every federal agency's announcements, from the part of the USAJOBS API that is public. It can be slow.
    "series" says which kinds of job: 0599 is for students in accounting and finance, 1199 in business."""
    since = day(time.time() - 86400)             # our clock can be a day ahead of the closing date's
    for series in board["series"]:
        page = ""
        for _ in range(10):
            got = fetch("%s?PositionSeries=%s&StartPositionCloseDate=%s%s" % (USAJOBS, series, since, page), timeout=60)
            for j in got["data"]:
                number, title = str(j["usajobsControlNumber"]), proper(j["positionTitle"])
                department, agency = (re.sub(r"^(?:Other Agencies|Legislative Branch).*", "", j.get(k) or "") for k in ("hiringDepartmentName", "hiringAgencyName"))
                if not agency or agency.endswith("Office of Inspector General"):          # every department has one of those
                    agency = ", ".join(x for x in (department, agency) if x)
                spots = [(p.get("positionLocationCity"), p.get("positionLocationState") or p.get("positionLocationCountry")) for p in j.get("positionlocations") or []]
                if j["positionOpeningStatus"] == OPEN:
                    yield {"id": number, "title": title + (" (Financial Management)" if (series, title) == ("0599", "Student Trainee") else ""),
                           "url": "https://www.usajobs.gov/job/" + number, "more": number, "agency": agency,
                           "posted": day(j["positionOpenDate"]), "deadline": day(j["positionCloseDate"]), "places": [", ".join(x for x in spot if x) for spot in spots]}
            token = ((got.get("paging") or {}).get("metadata") or {}).get("continuationToken")
            if not token:
                break
            page = "&continuationtoken=" + quote(token, safe="")


def usajobs_detail(board, number):
    facts, texts = (fetch("%s?USAJOBSControlNumbers=%s" % (address, number), timeout=60).get("data") for address in (USAJOBS, USAJOBS + "/announcementtext"))
    if not facts:
        raise NothingShown("No longer listed")
    if facts[0]["positionOpeningStatus"] != OPEN:
        raise Gone("No longer open")
    pay = "$%s - $%s %s. " % (facts[0].get("minimumSalary"), facts[0].get("maximumSalary"), str(facts[0].get("salaryType")).lower())
    return {"text": pay + " ".join(str(texts[0].get(k) or "") for k in ("summary", "majorDutiesList", "requirementsQualifications", "requirementsEducation", "otherInformation")) if texts else pay}


USAJOBS, OPEN = "https://data.usajobs.gov/api/historicjoa", "Accepting applications"


def jobquery(board):
    """Careers sites by AppVault. They offer programs a "Job Query API", described in their
    llms.txt. It leaves out the links to the postings, which are in the sitemap."""
    root, seen = "https://" + board["board"], set()
    links = {unquote(link).rsplit("/", 1)[-1]: link for link in links_in(site_list(root + "/sitemap.xml")) if "/job/" in link}
    for words in ("intern", "co-op"):
        for number in range(1, 6):
            got = fetch("%s/api/mcp/jobs?tool=search_jobs&search=%s&pageSize=100&page=%d" % (root, words, number))
            for j in got["results"]:
                job_id, link = j["requisitionId"], links.get(j["requisitionId"])
                if link and job_id not in seen:
                    seen.add(job_id)
                    yield {"id": job_id, "title": j["title"], "url": link, "more": link, "places": [j.get("location")], "posted": day(j.get("datePosted"))}
            if number * 100 >= (got.get("totalCount") or 0):
                break


def jobquery_detail(board, url):
    # The closing date on the page is always 90 days after the posting, and postings stay up past it.
    return dict(page_detail(board, url), deadline="") if allowed(url) else None


def kpmg(board):
    for number in range(1, 9):
        page = fetch("https://%s/job-search/?keyword=intern&spage=%d" % (board["board"], number), raw=True)
        found = re.findall(r'<div class="search--item[^"]*">\s*<a href="[^"]*jobId=(\d+)"(.*?)(?=<div class="search--item|<nav aria-label="Pagination")', page, re.S)
        early = [(job_id, squash(block)) for job_id, block in found if "Early Career" in block]
        for job_id, text in early:
            # "Early Career Tax <title> 5 Locations <title> Tax | Atlanta, GA; Columbus, OH"
            m = re.search(r" (\d+) Locations? (.+?) \|(?! *(?:Multiple|[^|;]*(?:20\d\d|Intern)))\s*([^|]+?, [A-Z]{2}.*)$", text)
            if m:
                title = m[2]
                for area in ("Audit and Assurance", "Audit", "Tax", "Advisory", "Business Support Services", "Business Services"):
                    title = title[:-len(area) - 1] if title.endswith(" " + area) else title
                yield {"id": job_id, "title": title, "url": "https://%s/jobdetail/?jobId=%s" % (board["board"], job_id),
                       "more": "https://%s/jobdetail/?jobId=%s" % (board["board"], job_id), "places": re.split(r"\s*;\s*", m[3])}
        if len(early) < len(found) or not found:      # interns come first; past them it is experienced roles
            break


def kpmg_detail(board, url):
    """The page's own data names one office and leaves out the graduation dates; the list and the page's text have both."""
    page = fetch(url, raw=True)
    info = job_posting(page)
    return {"title": info.get("title"), "posted": day(info.get("datePosted")), "deadline": last_day(info.get("validThrough")), "text": page_text(page)}


def avature(board):
    """board is HOST/PATH, such as apply.deloitte.com/en_US/careers. "lists" are lists of its own to read to the end, each by the part
    of its address after the question mark. "search" is what to look for there, and "rows" is how many it shows at a time."""
    seen, size = set(), board.get("rows", 10)

    def postings(page):
        rows = re.findall(r'<article class="[^"]*article--result.*?</article>', page, re.S)
        for text in rows:
            link = re.search(r'<a[^>]* href="(https://[^"]+/JobDetail/[^"]+/(\d+))"[^>]*>(.*?)</a>', text, re.S)
            if link and link[2] not in seen:
                seen.add(link[2])
                spots = [squash(x) for x in re.findall(r'<span(?: class="list-item-location")?>(.*?)</span>', text, re.S)]
                yield {"id": link[2], "title": squash(link[3]), "url": link[1], "more": link[1],
                       "partial": "Multiple Locations" in spots,
                       "places": [re.sub(r",? ?United States$", "", p) for p in re.split(r"\s*;\s*", spots[-1])] if spots else []}
        return len(rows)

    for query in board.get("lists", []):
        address, at = "https://%s/SearchJobs?%s" % (board["board"], query), 0
        while address and at < 20 * size:
            page = fetch(address, raw=True)
            yield from postings(page)
            # The page's own link to the next one keeps the list's filter. An address put together here would lose it.
            further = {int(m[2]): html.unescape(m[1]) for m in re.finditer(r'href="(https://[^"]+/SearchJobs[^"]*[?&;]jobOffset=(\d+)[^"]*)"', page)}
            at = min((n for n in further if n > at), default=None)
            address = further.get(at)
    for words in board.get("search", []):
        for offset in range(0, 3 * size, size):
            page = fetch("https://%s/SearchJobs/%s?listFilterMode=1&jobRecordsPerPage=%d&jobOffset=%d" % (board["board"], quote(words), size, offset), raw=True)
            if (yield from postings(page)) < size:
                break


def avature_detail(board, url):
    """The list may say only "Multiple Locations"; the page names them all."""
    page = fetch(url, raw=True)
    info, text = job_posting(page), squash(page_text(page))
    offices = re.search(r"Same job available in \d+ locations(.{0,6000})", text)
    posted = re.search(r"Date Published (?:\w+day, )?(\w+ \d+, 20\d\d)", text)
    pay = re.search(r"Minimum Salary \(USD\) \$ ?([\d.]+) .{0,30}Maximum Salary \(USD\) \$ ?([\d.]+)", text)
    return {"posted": day(info.get("datePosted") or posted and posted[1]), "deadline": last_day(info.get("validThrough")),
            "text": ("$%s - $%s per hour. " % pay.groups() if pay else "") + text,
            "places": re.findall(r"([A-Z][\w.' -]*?, [A-Z][A-Za-z ]+?), United States", offices[1]) if offices else []}


def talnet(board):
    """board is HOST/PATH of a list's feed. The feed has everything but the description, under names that each employer chooses."""
    for entry in re.findall(r"<entry.*?</entry>", fetch("https://" + board["board"], raw=True), re.S):
        head, _, facts = entry.partition("<content")
        facts = {k.strip(): v for k, v in (line.split(":", 1) for line in squash(re.sub(r"<br/>", "|", facts.partition(">")[2])).split("|") if ":" in line)}
        said = lambda *names: next((facts[n] for n in names if facts.get(n)), "")
        link = html.unescape(re.search(r"<id>(.*?)</id>", head, re.S)[1])
        closes = said("Opportunity Closing Date", "Program closing date", "Application Deadline")                  # "1 Mar 2027 11:55 PM EST"
        yield {"id": facts.get("ID") or re.search(r"/opp/(\d+)", link)[1], "title": squash(re.search(r"<title>(.*?)</title>", head, re.S)[1]), "url": link, "more": link,
               "places": said("Location", "City").split(","), "posted": day((re.search(r"<published>(.*?)<", head) or ("", ""))[1]),
               "deadline": (day_before if " 12:00 AM" in closes else day)(" ".join(closes.split()[:3])), "abroad": foreign([said("Program country")])}


def talnet_detail(board, url):
    # The description sits inside a form here, so page_text would drop it.
    return {"text": re.sub(r"<(script|style)\b.*?</\1>", " ", fetch(url, raw=True), flags=re.S | re.I)}


def taleo(board):
    """board is HOST/SECTION/PORTAL, from the address of the careers page and the "portalNo" in it."""
    host, section, portal = board["board"].split("/")
    seen = set()
    for words in ("intern", "internship", "co-op"):
        for number in range(1, 5):
            got = fetch("https://%s/careersection/rest/jobboard/searchjobs?lang=en&portal=%s" % (host, portal), {
                "multilineEnabled": False, "pageNo": number, "sortingSelection": {"sortBySelectionParam": "3", "ascendingSortingOrder": "false"},
                "fieldData": {"fields": {"KEYWORD": words, "LOCATION": ""}, "valid": True},
                "filterSelectionParam": {"searchFilterSelections": []}, "advancedSearchFiltersSelectionParam": {"searchFilterSelections": []}},
                headers={"tz": "GMT-05:00"})
            rows = got.get("requisitionList") or []
            for j in rows:
                if j["contestNo"] not in seen:
                    seen.add(j["contestNo"])
                    # The title comes first. Employers choose the other columns: places like '["Massachusetts-Boston"]',
                    # the day it was posted, or the day it closes.
                    title, *others = j["column"]
                    places = next((json.loads(c) for c in others if str(c).startswith('["')), [])
                    dated = next((day(c) for c in others if day(c)), "")
                    url = "https://%s/careersection/%s/jobdetail.ftl?job=%s&lang=en" % (host, section, j["contestNo"])
                    yield {"id": j["contestNo"], "title": title, "url": url, "more": url, "posted" if dated <= day(time.time()) else "deadline": dated,
                           "places": [", ".join(reversed(p.split("-", 1))) for p in places] or board.get("places", [])}
            if len(rows) < got.get("pagingData", {}).get("pageSize", 25):
                break


def taleo_detail(board, url):
    """The page keeps the posting in a script, as a list of encoded pieces."""
    page = fetch(url, raw=True)
    facts = re.search(r"'descRequisition', \[(.*?)\]\);", page, re.S)
    if not facts:
        raise NothingShown("No longer posted")
    pieces = re.findall(r"'((?:[^'\\]|\\.)*)'", facts[1])
    pay = re.search(r"'([\d.]+)','([\d.]+)','Hourly'", facts[1])
    names = re.findall(r"'reqlistitem\.(\w+)'", (re.search(r"\b_hlid: ?\[(.*?)\]", page) or ("", ""))[1])      # what each piece is
    known = {name: unquote(piece) for name, piece in zip(names, pieces)}
    agency = known.get("organization", "") if ">Agency</span>" in page else ""
    return {"agency": re.sub("^%s " % re.escape(board["name"].split()[-1]), "", agency),        # not "Massachusetts, Massachusetts"
            "posted": day(", ".join(known.get("postingdate", "").split(", ")[:2])),             # "Nov 10, 2026, 12:30:52 PM"
            "text": ("$%s - $%s per hour. " % pay.groups() if pay else "")
                    + " ".join(dict.fromkeys(unquote(p[3:].replace("\\'", "'")) for p in pieces if p.startswith("!*!")))}


def radancy(board):
    """board is HOST/ORG, and "pages" lists the site's own city pages, since
    robots.txt keeps crawlers out of its search."""
    host, org = board["board"].split("/")
    seen = set()
    for place, path in board["pages"].items():
        for number in range(1, 9):
            page = fetch("https://%s/location/%s/%s/%s/4%s" % (host, path.split("/")[0], org, path.split("/")[1], "/%d" % number if number > 1 else ""), raw=True)
            rows = [r for r in re.findall(r'<a[^>]+href="((?:/\w\w)?/job/[^"]+)"[^>]*>(.*?)</a>', page, re.S) if r[0] not in seen]
            for link, text in rows:
                seen.add(link)
                heading = re.search(r"<h[23][^>]*>(.*?)</h[23]>", text, re.S)
                spots = re.search(r'class="job-location[^"]*">(.*?)(?:class="(?:job-date-posted|reference-number)|$)', text, re.S)
                yield {"id": link.rsplit("/", 1)[-1], "title": squash(heading[1] if heading else text), "url": "https://%s%s" % (host, link),
                       "more": "https://%s%s" % (host, link),
                       "places": [p for p in map(squash, re.split(r"</span>|;|\|", spots[1].rpartition("<")[0] or spots[1])) if p] if spots else [place]}
            if not rows:
                break


def sitemap(board):
    """For other careers sites that give programs a list of their job pages. board is
    that list's address. The links have the title in them but not always the town,
    so a posting's own page settles where it is."""
    address = "https://" + board["board"]
    if not allowed(address):
        raise RuntimeError("The site's robots.txt no longer allows reading this list")
    links = links_in(site_list(address))
    if links and all(re.search(r"\.xml(\.gz)?$", link.split("?")[0]) for link in links):         # a list of lists
        parts = ([x for x in links if "job" in x.split("/", 3)[-1].lower()] or links)[:40]
        links = [link for part in parts if allowed(part) for link in links_in(site_list(part))]
    if not links:
        raise RuntimeError("The site's list came back empty")
    jobs = [x for x in links if re.search(r"/(?:jobs?|(?:job-?)?postings?|job-?(?:details?|offers?)|positions?|openings?|vacanc\w+)/", x, re.I)]
    seen = set()
    for link in jobs or [x for x in links if re.search(r"\d{5}", x)]:
        parts = [unquote(p) for p in link.split("?")[0].split("/")[3:] if p]
        slug = next((p for p in reversed(parts) if parse.is_internship(words_of(p))), "")
        number = next((p for p in reversed(parts) if p != slug and re.search(r"\d{3}", p)), slug)
        if slug and number not in seen:
            seen.add(number)
            yield {"id": number, "title": words_of(slug), "url": link, "more": link, "guess": True, "partial": True, "places": []}


def site_list(url):
    """A site's sitemap or feed. A page of another kind, such as "Just a moment...", must not pass for an empty one."""
    text = fetch(url, raw=True)
    if not re.search(r"<(?:\w+:)?(?:urlset|sitemapindex|rss)\b", text):
        raise RuntimeError("The site's list couldn't be read")
    return text


def words_of(slug):
    """'accounting intern' from 'accounting-intern' or 'accounting-intern5001'."""
    return re.sub(r"[-_+]+", " ", re.sub(r"(?<=[a-z])\d{4,}$", "", slug))


def links_in(text):
    return [quote(html.unescape(link), safe="%/:=&?~#+!$,;'@()*[]") for link in re.findall(r"<loc>\s*(?:<!\[CDATA\[)?\s*([^<\s\]]+)", text)]


# Some careers sites list their openings for programs but show the job pages to people only. Where the
# employer has the same postings on Workday, board["workday"] names that job site, HOST/SITE.
NUMBER = re.compile(r"(?<![a-z0-9])(?:[a-z]{1,4}\d{4,}|(?:[a-z]{1,4}-)?\d{5,})(?![a-z0-9])", re.I)


def _on_workday(board, url):
    """The posting's text from Workday, which finds it by the number in its address."""
    site = dict(board, board=board["workday"])
    api, public = _workday_base(site)
    if workday_calls.rest(api) > 0:                           # the other sites don't wait for it
        raise RateLimited("Workday is being left alone for now")
    _workday_rules(site, public)
    board["rules"] = site["rules"]
    number = NUMBER.findall(unquote(url.split("/", 3)[-1]))[-1].upper()
    found = _workday_search(api + "/jobs", {"appliedFacets": {}, "limit": 5, "offset": 0, "searchText": number})
    if found is None:
        raise RateLimited("Workday's search turned us away")
    paths = [j.get("externalPath") or "" for j in found.get("jobPostings") or []]
    path = next((p for p in paths if re.search(r"_%s(-\d+)?$" % re.escape(number), p, re.I)), None)
    if not path:
        raise RuntimeError("Workday doesn't know %s" % number)
    return workday_detail(site, path)


def sitemap_detail(board, url):
    if board.get("workday"):
        return _on_workday(board, url)
    if not allowed(url):
        return None
    page = fetch(url, raw=True)
    detail = page_facts(page)
    # Phenom, which runs many of these sites, also has a block of data with every office in it.
    block = re.search(r'"jobDetail"\s*:\s*(?=\{"status")', page)
    job = (json.JSONDecoder().raw_decode(page, block.end())[0].get("data") or {}).get("job") or {} if block else {}
    offices = [o.get("cityStateCountry") or o.get("cityState") or "" if isinstance(o, dict) else o for o in job.get("multi_location") or []]
    if not detail["title"] and job.get("title"):
        detail = {"title": job["title"], "posted": day(job.get("postedDate")), "places": [job.get("cityStateCountry") or job.get("location") or ""],
                  "text": job.get("description"), "abroad": not re.match(r"US|United States", job.get("country") or "US")}
    if not detail["title"]:
        detail = shown_facts(page, url)
    if len(offices) > 1:
        detail.update(places=offices, abroad=False)           # the standard facts may name only the first
    if not any(detail["places"]):                             # they may name none, and then the address behind "Apply" may
        detail["places"] = [place_from_path(m) for m in re.findall(r"\.myworkday(?:jobs|site)\.com/[^\s\"'<>]*?/job/([^/\s\"'<>]+)/[^/\s\"'<>]+_[\w-]+", page)[:1]]
    if not any(detail["places"]):                             # or the line under the title says "Remote - United States"
        detail["places"] = [text for text, _ in lines_of(page.partition("</h1>")[2][:3000]) if parse.nationwide(text) and parse.REMOTE.search(text)][:1]
    detail["posted"] = day(job.get("postedDate")) or detail["posted"]                 # the standard facts may have a later one
    ends = (day_before if ".myworkday" in str(job.get("applyUrl")) else last_day)(job.get("postingEndDate") or job.get("endDate"))
    if ends and not detail.get("deadline") and not parse.deadline(parse.clean(detail["text"])):
        detail["deadline"] = ends
    if not board.get("dates", True):        # this site fills in the same dates on every page
        detail.update(posted="", deadline="")
    return detail


def shown_facts(page, url):
    """The title and towns a visitor sees, for a job page without the standard facts."""
    address = re.findall(r"\w+", unquote(url).lower())
    for heading in re.finditer(r"<h1\b[^>]*>(.*?)</h1>", page, re.S | re.I):
        title = re.sub(r" Jobs and Careers at .*", "", squash(heading[1]))
        words = re.findall(r"\w+", title.lower())
        if sum(w in address for w in words) * 2 > len(words):
            rest = page_text(page[heading.end():])
            named = [re.sub(r"^Locations?:? ", "", squash(m[2])) for m in
                     re.finditer(r'<(\w+)\b[^>]*class="[^"]*location[^"]*"[^>]*>(.*?)</\1>', rest[:8000], re.S | re.I)]
            posted = re.search(r"\bposted:?(?:<[^>]*>|\s)*(\w{3,9}\.? \d+, \d{4}|\d+/\d+/\d{4})", rest[:8000], re.I) or re.search(r'\bpostedDate\s*=\s*"(\w{3} \d+, \d{4})"', page)
            return {"title": title, "posted": day(posted[1].replace(".", "")) if posted else "", "text": rest,
                    "places": list(dict.fromkeys(p for p in named if re.match(r"(?!City, State)[A-Z][\w .'-]+, *[A-Z]", p)))}
    raise NothingShown("No longer a posting")


# ---------- small firms' own careers pages ----------

rules = {}


def allowed(url):
    """Whether the site's robots.txt lets us read this address. Also keeps to the pause it asks for."""
    root, host = "/".join(url.split("/")[:3]), url.split("/")[2]
    if root not in rules:
        try:
            rules[root] = Robots(fetch(root + "/robots.txt", raw=True))
        except Gone:
            rules[root] = Robots("")
        if rules[root].wait:
            PACE[host], free_at[host] = rules[root].wait, time.monotonic() + rules[root].wait
    return rules[root].allows(url)


INLINE = r"(?:a|b|strong|em|i|u|span|font|small|sup|mark|br|wbr)\b"
NOT_TEXT = re.compile(r"<(head|script|style|noscript|svg|nav|footer)\b.*?</\1>", re.S | re.I)


def lines_of(page):
    """(text, link) for each line of text on a page, with the link it is part of, if any."""
    link = ""
    for piece in re.split(r"<(?!/?%s)[^>]*>" % INLINE, NOT_TEXT.sub(" ", page)):
        inside = re.findall(r'<a\b[^>]*?\bhref="([^"]*)"|<a\b|(</a>)', piece)
        here = next((href for href, _ in inside if href), link)
        if re.search(r"</?a\b", piece):
            last = re.findall(r'<a\b[^>]*>|</a>', piece)[-1]
            link = "" if last == "</a>" else here
        text = squash(piece).replace("\u200b", "").strip()
        if text:
            yield text, html.unescape(here)


def page(board):
    """Looks for internships named on a firm's own careers page: a short line with
    a year in it, or a kind of accounting work. "skip" has undated lines that have
    been there for a long time."""
    home = "https://" + board["board"]
    if not allowed(home):
        raise RuntimeError("The site's robots.txt no longer allows reading this page")
    seen, season = set(), []
    for text, link in lines_of(fetch(home, raw=True)):
        if not link and len(text) < 60 and re.search(parse.SEASON, text, re.I):
            season = parse.seasons(text)                      # "Summer 2027 Internships", above the links to them
        if len(text) > 90 or re.search(r"[.!?:](?:\s|$)", text) or text in seen or text in board.get("skip", ()):
            continue
        dated = re.search(r"\b20\d\d\b(?!-\d)", text)
        if parse.is_internship(text) and (dated or parse.is_match(text, board["kind"]) and not re.search(r"\b(?:internships|programs?)\b", text, re.I)):
            seen.add(text)
            url = urljoin(home, link)
            own = link and url.startswith("https://") and not url.startswith(home + "#")
            yield {"id": re.sub(r"\W+", "-", text.lower()).strip("-"), "title": text, "url": url if own else home, "more": url if own else home, "places": board["places"],
                   "season": season[0] if len(season) == 1 and parse.seasons(text) == season[0].split()[1:] else ""}


def own_page_detail(board, url):
    if url.lower().split("?")[0].endswith((".pdf", ".doc", ".docx")):          # we can only read web pages
        return None
    return page_detail(board, url) if allowed(url) else None


READERS = {f.__name__: f for f in (workday, oracle, greenhouse, lever, ashby, gem, smartrecruiters, successfactors, workable, bamboohr, recruitee, pinpoint, breezy,
                                   clearcompany, teamtailor, paylocity, adp, myjobs, cornerstone, jazzhr, jobvite, trinet, zoho, eightfold, neogov, applicantpro,
                                   nystate, jobsnyc, usajobs, jobquery, kpmg, avature, talnet, taleo, radancy, sitemap, page)}
DETAILS = {"workday": workday_detail, "oracle": oracle_detail, "greenhouse": greenhouse_detail, "smartrecruiters": facts_detail, "successfactors": facts_detail,
           "workable": workable_detail, "bamboohr": bamboohr_detail, "adp": adp_detail, "myjobs": myjobs_detail, "breezy": page_detail, "trinet": trinet_detail,
           "paylocity": paylocity_detail, "jazzhr": jazzhr_detail, "jobvite": jobvite_detail, "eightfold": eightfold_detail, "neogov": neogov_detail,
           "applicantpro": applicantpro_detail, "nystate": page_detail, "jobsnyc": jobsnyc_detail, "usajobs": usajobs_detail,
           "jobquery": jobquery_detail, "kpmg": kpmg_detail, "avature": avature_detail, "sitemap": sitemap_detail,
           "talnet": talnet_detail, "taleo": taleo_detail, "radancy": page_detail, "page": own_page_detail}
