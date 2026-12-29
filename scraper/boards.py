"""Readers for the public job boards employers use.

Each reader yields raw jobs as dicts: id, title, url, places, posted, deadline,
text, abroad. A job that has "more" also has a page of its own, which the
matching function in DETAILS reads. "partial" means it may have more offices
than the ones named. None of these needs a key or a login, and each keeps to
what the site's robots.txt allows.
"""
import gzip
import html
import json
import re
import threading
import time
import urllib.error
import urllib.request
from email.utils import parsedate_to_datetime
from urllib.parse import quote, unquote, urljoin
from urllib.robotparser import RobotFileParser

import near
import parse

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; internship-list/1.0)", "Accept": "application/json",
           "Accept-Encoding": "gzip"}
TIMEOUT = 20
PACE = {"api.lever.co": 1, "cohnreznick.tal.net": 10}      # seconds between calls, where a robots.txt asks for a pause
free_at, turns = {}, threading.Lock()


class RateLimited(Exception):
    """The board asked us to slow down. "after" is how many seconds it asked for, if it said."""
    after = 0


class Gone(Exception):
    """The posting itself no longer exists."""


def take_turn(host):
    """Wait for the next moment this host may be called again."""
    with turns:
        at = max(time.monotonic(), free_at.get(host, 0.0))
        free_at[host] = at + PACE[host]
    time.sleep(max(0.0, at - time.monotonic()))


def fetch(url, body=None, raw=False, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    headers = dict(HEADERS, **dict(headers or {}, **({"Content-Type": "application/json"} if data else {})))
    if raw:
        headers["Accept"] = "*/*"
    host = url.split("/")[2]
    for last_try in (False, True):
        if host in PACE:
            take_turn(host)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data, headers), timeout=TIMEOUT) as r:
                body = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    body = gzip.decompress(body)
                text = body.decode("utf-8", "replace")
                return text if raw else json.loads(text)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                error = RateLimited("Asked us to slow down (429)")
                after = e.headers.get("Retry-After") or ""
                error.after = int(after) if after.isdigit() else 0
                raise error
            if e.code in (404, 410):
                raise Gone("Not found (%d)" % e.code)
            if e.code < 500 or last_try:
                raise RuntimeError("Board answered %d" % e.code)
            time.sleep(2)               # a passing server error is worth one more try


def day(value):
    """YYYY-MM-DD from an ISO string, a timestamp, 'Dec 1, 2026', '1 Dec 2026' or '12/1/2026'."""
    if isinstance(value, (int, float)):
        return time.strftime("%Y-%m-%d", time.gmtime(value / 1000 if value > 10 ** 11 else value))
    value = str(value or "").strip()
    m = re.match(r"\d{4}-\d\d-\d\d", value)
    if m:
        return m[0]
    value = re.sub(r"^\w{3} (\w{3} \d\d) [\d:]+ \w+ (\d{4})$", r"\1, \2", value)       # "Thu Dec 24 02:00:00 UTC 2026"
    for form in ("%b %d, %Y", "%B %d, %Y", "%d %b %Y", "%m/%d/%Y"):
        try:
            return time.strftime("%Y-%m-%d", time.strptime(value, form))
        except ValueError:
            pass
    return ""


def days_ago(text):
    """Workday lists say 'Posted 3 Days Ago'; '30+ days' becomes 31 until the posting itself is read."""
    m = re.search(r"(today|yesterday|(\d+)(\+?) days? ago)", str(text or ""), re.I)
    if not m:
        return ""
    days = int(m[2]) + bool(m[3]) if m[2] else int(m[1].lower() == "yesterday")
    return time.strftime("%Y-%m-%d", time.gmtime(time.time() - days * 86400))


# ---------- job pages ----------

def job_posting(page):
    """The JobPosting facts many job pages carry for search engines, or {}."""
    for m in re.finditer(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", page, re.S | re.I):
        try:
            found = json.loads(m[1], strict=False)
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
    return re.sub(r"<(script|style|noscript|svg|nav|footer|form)\b.*?</\1>", " ", page, flags=re.S | re.I)


def page_detail(board, url, start=None):
    """Works for any system whose job pages are ordinary web pages."""
    page = fetch(url, raw=True)
    info = job_posting(page)
    spots = info.get("jobLocation") or []
    places = []
    for spot in spots if isinstance(spots, list) else [spots]:
        address = (spot or {}).get("address") or {}
        places.append(address if isinstance(address, str)
                      else ", ".join(address[k] for k in ("addressLocality", "addressRegion") if isinstance(address.get(k), str)))
    return {"title": info.get("title"), "posted": day(info.get("datePosted")), "deadline": day(info.get("validThrough")),
            "places": [p for p in places if p], "text": info.get("description") or page_text(page, start)}


def squash(text):
    """One line of plain text from a piece of a page."""
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text))).strip()


# ---------- Workday ----------
# Each Workday site's robots.txt publishes a sitemap of its openings and lets
# crawlers read the job pages, which carry standard JobPosting data. Those are
# what this reads. The search feed behind the page is more complete for very
# large employers but often turns automated callers away; when it does, we
# stop asking it for the rest of the run. All calls share one slow queue.

class Paused(Exception):
    """This run has made its share of Workday calls."""


class Queue:
    """Spaces the calls out, and rests when Workday says we are going too fast."""
    def __init__(self, seconds, calls, rests=0, rest=75):
        self.seconds, self.left, self.rests, self.rest = seconds, calls, rests, rest
        self.next, self.until, self.lock = 0.0, float("inf"), threading.Lock()
        self.refused = 0            # refusals in a row
        self.search_refused = 0     # refusals by the search feed this run

    def wait(self):
        with self.lock:
            if self.left <= 0 or self.next > self.until or time.monotonic() > self.until:
                raise Paused()
            self.left -= 1
            time.sleep(max(0.0, self.next - time.monotonic()))
            self.next = time.monotonic() + self.seconds

    def refusal(self, after=0):
        """One employer may always refuse; two in a row means it is us, so rest,
        or stop until the next run once we are out of rests."""
        self.refused += 1
        if self.refused >= 2:
            if self.rests:
                self.rests -= 1
                self.next = time.monotonic() + max(self.rest, after)
            else:
                self.left = 0


workday_queue = Queue(seconds=4.0, calls=50, rests=3)
SITEMAP_FULL = 100          # a sitemap this long has probably been cut off
STUDENT = re.compile(r"\bintern(?:s|ships?)?\b|\bco-?op\b|\bstudent|\bcampus|\bearly (?:career|talent)", re.I)
SEASONAL = re.compile(r"\bseasonal|\btemporary", re.I)


def _workday_base(board):
    host, site = board["board"].split("/", 1)
    tenant = board.get("tenant") or host.split(".")[0]
    root = "https://%s.myworkdayjobs.com" % host
    return "%s/wday/cxs/%s/%s" % (root, tenant, site), "%s/%s" % (root, site)


def _workday_read(url):
    workday_queue.wait()
    try:
        text = fetch(url, raw=True)
    except RateLimited as e:
        workday_queue.refusal(e.after)
        raise
    workday_queue.refused = 0
    return text


def _workday_search(url, body=None):
    """The search feed. None when it has nothing for us or is turning us away."""
    if workday_queue.search_refused >= 2:
        return None
    workday_queue.wait()
    try:
        return fetch(url, body)
    except RateLimited:
        workday_queue.search_refused += 1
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

    # "/job/Boston-MA/Tax-Intern_R1", or "/job/Tax-Intern_R1" when no place is given
    everything = re.findall(r"<loc>\s*([^<\s]+)", _workday_read(public + "/siteMap.xml"))
    links = [link for link in everything if "/job/" in link]
    for link in links:
        path = "/job/" + link.split("/job/", 1)[1]
        seen.add(path.rsplit("_", 1)[-1])
        bits = path.split("/")[2:]
        yield {"id": path.rsplit("_", 1)[-1], "title": title_from_path(path), "url": public + path, "guess": True, "partial": True,
               "places": [place_from_path(bits[0])] if len(bits) > 1 else [], "more": path}
    board["cut_off"] = len(everything) == SITEMAP_FULL
    if not board["cut_off"]:
        return

    words = "intern" if firm else "accounting intern"
    answer = _workday_search(api + "/jobs", {"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": words})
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
    return {"title": more.get("title"), "posted": day(more.get("startDate")), "deadline": day(more.get("endDate")),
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
    country = str(address.get("addressCountry") or "")
    return {"title": info.get("title"), "posted": day(info.get("datePosted")), "deadline": day(info.get("validThrough")),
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
            rows = (got.get("items") or [{}])[0].get("requisitionList") or []
            for j in rows:
                if j["Id"] not in seen:
                    seen.add(j["Id"])
                    yield {"id": str(j["Id"]), "title": j.get("Title"),
                           "url": "https://%s/hcmUI/CandidateExperience/en/sites/%s/job/%s" % (host, site, j["Id"]),
                           "places": [j.get("PrimaryLocation")] + [s.get("Name") for s in j.get("secondaryLocations") or []],
                           "posted": day(j.get("PostedDate")), "more": str(j["Id"]),
                           "abroad": (j.get("PrimaryLocationCountry") or "US") != "US"}
            if len(rows) < 100:
                break


def oracle_detail(board, job_id):
    host, site = board["board"].split("/", 1)
    got = fetch("https://%s/hcmRestApi/resources/latest/recruitingCEJobRequisitionDetails?expand=all&onlyData=true"
                "&finder=ById;Id=%%22%s%%22,siteNumber=%s" % (host, quote(job_id), quote(site)))
    items = got.get("items") or []
    if not items:
        raise Gone("No longer listed")
    j = items[0]
    text = " ".join(str(j.get(k) or "") for k in ("ExternalDescriptionStr", "ExternalResponsibilitiesStr", "ExternalQualificationsStr", "CorporateDescriptionStr"))
    extra = " ".join("%s: %s" % (f.get("Prompt"), f.get("Value")) for f in j.get("requisitionFlexFields") or [])
    return {"deadline": day(j.get("ExternalPostedEndDate")), "text": text + " " + extra}


# ---------- systems with a public list ----------

def greenhouse(board):
    for j in fetch("https://boards-api.greenhouse.io/v1/boards/%s/jobs" % quote(board["board"])).get("jobs", []):
        yield {"id": str(j["id"]), "title": j.get("title"), "url": j.get("absolute_url"), "more": str(j["id"]),
               "places": re.split(r"\s*;\s*|\s+\|\s+|\s+or\s+", (j.get("location") or {}).get("name") or ""),
               "posted": day(j.get("first_published") or j.get("updated_at")), "deadline": day(j.get("application_deadline"))}


def greenhouse_detail(board, job_id):
    j = fetch("https://boards-api.greenhouse.io/v1/boards/%s/jobs/%s?pay_transparency=true" % (quote(board["board"]), job_id))
    pay = " ".join("$%.2f - $%.2f." % (r["min_cents"] / 100, r["max_cents"] / 100) for r in j.get("pay_input_ranges") or []
                   if r.get("currency_type") == "USD" and r.get("min_cents") and r.get("max_cents"))
    return {"deadline": day(j.get("application_deadline")), "text": "%s %s" % (pay, html.unescape(j.get("content") or ""))}


def lever(board):
    for j in fetch("https://api.lever.co/v0/postings/%s?mode=json" % quote(board["board"])):
        c = j.get("categories") or {}
        text = " ".join([j.get("descriptionPlain") or "", j.get("additionalPlain") or ""]
                        + [x.get("content") or "" for x in j.get("lists") or []])
        r = j.get("salaryRange") or {}
        if r.get("min") and "hour" in str(r.get("interval")):
            text = "$%s - $%s per hour. " % (r["min"], r.get("max") or r["min"]) + text
        yield {"id": j["id"], "title": j.get("text"), "url": j.get("hostedUrl"),
               "places": c.get("allLocations") or [c.get("location")], "posted": day(j.get("createdAt")), "text": text,
               "abroad": (j.get("country") or "US") != "US"}


def ashby(board):
    for j in fetch("https://api.ashbyhq.com/posting-api/job-board/%s?includeCompensation=true" % quote(board["board"])).get("jobs", []):
        yield {"id": j["id"], "title": j.get("title"), "url": j.get("jobUrl"),
               "places": [j.get("location")] + [s.get("location") for s in j.get("secondaryLocations") or []],
               "posted": day(j.get("publishedAt")),
               "text": "%s %s" % ((j.get("compensation") or {}).get("compensationTierSummary") or "", j.get("descriptionPlain") or "")}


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
               "posted": day(j.get("published_at")), "deadline": day(j.get("close_at")),
               "places": ["Remote"] if j.get("remote") else ["%s, %s" % (p.get("city"), p.get("state_code")) for p in spots],
               "text": "%s %s" % (j.get("description") or "", j.get("requirements") or ""),
               "abroad": bool(spots) and all(p.get("country_code") != "US" for p in spots)}


def pinpoint(board):
    for j in fetch("https://%s.pinpointhq.com/postings.json" % board["board"]).get("data") or []:
        spot = j.get("location") or {}
        yield {"id": str(j["id"]), "title": j.get("title"), "url": j.get("url"), "deadline": day(j.get("deadline_at")),
               "places": ["%s, %s" % (spot.get("city"), spot.get("province"))],
               "text": " ".join(str(j.get(k) or "") for k in ("compensation", "description", "key_responsibilities", "skills_knowledge_expertise"))}


def breezy(board):
    for j in fetch("https://%s.breezy.hr/json" % board["board"]):
        spots = j.get("locations") or [j.get("location") or {}]
        yield {"id": j["id"], "title": j.get("name"), "url": j.get("url"), "more": j.get("url"), "posted": day(j.get("published_date")),
               "places": ["Remote" if p.get("is_remote") else p.get("name") for p in spots],
               "abroad": all(((p.get("country") or {}).get("id") or "US") != "US" for p in spots)}


def clearcompany(board):
    """board is the id in the address of the firm's feed."""
    for j in fetch("https://careers-api.clearcompany.com/v1/" + board["board"]).get("results") or []:
        spots = j.get("locations") or []
        yield {"id": j["id"], "title": j.get("positionTitle"), "url": re.sub(r"/apply$", "", j.get("applyLink") or ""), "text": j.get("description"),
               "places": ["%s, %s" % (p.get("city"), p.get("subdivision")) for p in spots] or [j.get("location")],
               "abroad": bool(spots) and all(p.get("country") != "US" for p in spots)}


def teamtailor(board):
    for item in re.findall(r"<item>.*?</item>", fetch("https://%s/jobs.rss" % board["board"], raw=True), re.S):
        fact = {k: html.unescape(v) for k, v in re.findall(r"<(title|link|guid|pubDate|description)>(.*?)</\1>", item, re.S)}
        yield {"id": fact["guid"], "title": fact["title"], "url": fact["link"], "text": fact.get("description"),
               "posted": parsedate_to_datetime(fact["pubDate"]).date().isoformat(),
               "places": re.findall(r"<tt:name>(.*?)</tt:name>", item), "abroad": "<tt:country>" in item and "United States</tt:country>" not in item}


def paylocity(board):
    page = fetch("https://recruiting.paylocity.com/recruiting/jobs/All/" + board["board"], raw=True)
    found = re.search(r"window\.pageData\s*=\s*(\{.*?\});?\s*</script>", page, re.S)
    if not found:
        raise RuntimeError("The board's page has changed")
    for j in json.loads(found[1]).get("Jobs") or []:
        spot = j.get("JobLocation") or {}
        town = ", ".join(x for x in (spot.get("City"), spot.get("State")) if x) or spot.get("Metro") or j.get("LocationName")
        url = "https://recruiting.paylocity.com/Recruiting/Jobs/Details/%s" % j["JobId"]
        yield {"id": str(j["JobId"]), "title": j.get("JobTitle"), "url": url, "more": url, "posted": day(j.get("PublishedDate")),
               "places": ["Remote"] if j.get("IsRemote") else [town], "abroad": (spot.get("Country") or "USA") != "USA"}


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

    page = fetch("%s/%s?search=intern" % (root, board["board"]), raw=True)
    groups = page.split("<section data-qty=")[1:]
    for group in groups:
        town = squash(re.search(r"<h3[^>]*>(.*?)</h3>", group, re.S)[1])
        yield from rows(group, town)
        more = re.search(r'data-more="([^"]+)" href="\?search=intern&amp;page=0&amp;(location=[^"]+)"', group)
        if more and near.area(near.settle(parse.place(town)[0])):
            yield from pages(0, "%s?search=intern&page=%%d&%s" % (more[1], more[2].replace("%", "%%")), town)
    if not groups:
        first = list(rows(page))              # none when the employer designed its own page
        yield from first
        yield from pages(1 if first else 0, "/%s/api/more?search=intern&page=%%d" % board["board"])


def facts_detail(board, url):
    """For systems whose job pages keep the facts in itemprop tags."""
    page = fetch(url, raw=True)
    found = re.findall(r'<meta itemprop="(\w+)" content="([^"]*)"', page)
    fact, title = dict(found), re.search(r'<(h1|span)\b[^>]*itemprop="title"[^>]*>(.*?)</\1>', page, re.S)
    towns, states = ([html.unescape(v) for k, v in found if k == name] for name in ("addressLocality", "addressRegion"))
    pay = "$%s - $%s per %s. " % (fact["minValue"], fact.get("maxValue") or fact["minValue"], fact.get("unitText", "").lower()) if fact.get("minValue") else ""
    return {"title": squash(title[2]) if title else "", "posted": day(fact.get("datePosted")), "places": ["%s, %s" % p for p in zip(towns, states)],
            "abroad": fact.get("addressCountry", "US") not in ("US", "United States"), "text": pay + page_text(page, 'itemprop="description"')}


def successfactors(board):
    """board is the careers site's address. Its sitemap lists every opening by a link
    that runs the town, title, state and zip code together."""
    for link in re.findall(r"<loc>\s*([^<\s]+/job/[^<\s]+/\d+)/?\s*</loc>", fetch("https://%s/sitemap.xml" % board["board"], raw=True)):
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
    for number in range(8):
        page = fetch("https://jobs.jobvite.com/%s/search?q=intern&p=%d" % (board["board"], number), raw=True)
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
    return {"title": info.get("title"), "posted": day(info.get("datePosted")), "deadline": day(info.get("validThrough")), "text": page_text(page)}


def avature(board):
    """board is HOST/PATH, such as apply.deloitte.com/en_US/careers. "search"
    lists what to look for there, and "rows" is how many it shows at a time."""
    seen, size = set(), board.get("rows", 10)
    for words in board["search"]:
        for offset in range(0, 3 * size, size):
            page = fetch("https://%s/SearchJobs/%s?listFilterMode=1&jobRecordsPerPage=%d&jobOffset=%d" % (board["board"], quote(words), size, offset), raw=True)
            rows = re.findall(r'<article class="[^"]*article--result.*?</article>', page, re.S)
            for text in rows:
                link = re.search(r'<a[^>]* href="(https://[^"]+/JobDetail/[^"]+/(\d+))"[^>]*>(.*?)</a>', text, re.S)
                if link and link[2] not in seen:
                    seen.add(link[2])
                    spots = [squash(x) for x in re.findall(r'<span(?: class="list-item-location")?>(.*?)</span>', text, re.S)]
                    yield {"id": link[2], "title": squash(link[3]), "url": link[1], "more": link[1],
                           "partial": "Multiple Locations" in spots,
                           "places": [re.sub(r",? ?United States$", "", p) for p in re.split(r"\s*;\s*", spots[-1])] if spots else []}
            if len(rows) < size:
                break


def avature_detail(board, url):
    """The list may say only "Multiple Locations"; the page names them all."""
    page = fetch(url, raw=True)
    info, text = job_posting(page), squash(page_text(page))
    offices = re.search(r"Same job available in \d+ locations(.{0,6000})", text)
    posted = re.search(r"Date Published (?:\w+day, )?(\w+ \d+, 20\d\d)", text)
    pay = re.search(r"Minimum Salary \(USD\) \$ ?([\d.]+) .{0,30}Maximum Salary \(USD\) \$ ?([\d.]+)", text)
    return {"posted": day(info.get("datePosted") or posted and posted[1]), "deadline": day(info.get("validThrough")),
            "text": ("$%s - $%s per hour. " % pay.groups() if pay else "") + text,
            "places": re.findall(r"([A-Z][\w.' -]*?, [A-Z][A-Za-z ]+?), United States", offices[1]) if offices else []}


def talnet(board):
    """board is HOST/PATH of a list's feed. The feed has everything but the description."""
    for entry in re.findall(r"<entry.*?</entry>", fetch("https://" + board["board"], raw=True), re.S):
        head, _, facts = entry.partition("<content")
        facts = {k.strip(): v for k, v in (line.split(":", 1) for line in squash(re.sub(r"<br/>", "|", facts.partition(">")[2])).split("|") if ":" in line)}
        link = html.unescape(re.search(r"<id>(.*?)</id>", head, re.S)[1])
        yield {"id": facts["ID"], "title": squash(re.search(r"<title>(.*?)</title>", head, re.S)[1]), "url": link, "more": link,
               "places": facts.get("Location", "").split(","), "posted": day((re.search(r"<published>(.*?)<", head) or ("", ""))[1]),
               "deadline": day(" ".join(facts.get("Opportunity Closing Date", "").split()[:3]))}


def talnet_detail(board, url):
    # The description sits inside a form here, so page_text would drop it.
    return {"text": re.sub(r"<(script|style)\b.*?</\1>", " ", fetch(url, raw=True), flags=re.S | re.I)}


def taleo(board):
    """board is HOST/SECTION/PORTAL, from the address of the careers page and the "portalNo" in it."""
    host, section, portal = board["board"].split("/")
    seen = set()
    for words in ("intern", "co-op"):
        for number in range(1, 5):
            got = fetch("https://%s/careersection/rest/jobboard/searchjobs?lang=en&portal=%s" % (host, portal), {
                "multilineEnabled": False, "pageNo": number, "sortingSelection": {"sortBySelectionParam": "3", "ascendingSortingOrder": "false"},
                "fieldData": {"fields": {"KEYWORD": words, "LOCATION": ""}, "valid": True},
                "filterSelectionParam": {"searchFilterSelections": []}, "advancedSearchFiltersSelectionParam": {"searchFilterSelections": []}},
                headers={"tz": "GMT-05:00"})
            rows = got.get("requisitionList") or []
            for j in rows:
                title, places, posted = (j.get("column") or [])[:3]
                if j["contestNo"] not in seen:
                    seen.add(j["contestNo"])
                    url = "https://%s/careersection/%s/jobdetail.ftl?job=%s&lang=en" % (host, section, j["contestNo"])
                    yield {"id": j["contestNo"], "title": title, "url": url, "more": url, "posted": day(posted),
                           # "Massachusetts-Boston"
                           "places": [", ".join(reversed(p.split("-", 1))) for p in json.loads(places)]}
            if len(rows) < got.get("pagingData", {}).get("pageSize", 25):
                break


def taleo_detail(board, url):
    """The page keeps the posting in a script, as a list of encoded pieces."""
    facts = re.search(r"'descRequisition', \[(.*?)\]\);", fetch(url, raw=True), re.S)
    if not facts:
        raise Gone("No longer posted")
    pieces = re.findall(r"'((?:[^'\\]|\\.)*)'", facts[1])
    pay = re.search(r"'([\d.]+)','([\d.]+)','Hourly'", facts[1])
    return {"text": ("$%s - $%s per hour. " % pay.groups() if pay else "")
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


# ---------- small firms' own careers pages ----------

rules = {}


def allowed(url):
    """Whether the site's robots.txt lets us read this address. Also keeps to the pause it asks for."""
    root, host = "/".join(url.split("/")[:3]), url.split("/")[2]
    if root not in rules:
        book = RobotFileParser()
        try:
            book.parse(fetch(root + "/robots.txt", raw=True).splitlines())
        except Gone:
            book.parse([])
        wait = book.crawl_delay("internship-list")
        if wait:
            PACE[host], free_at[host] = wait, time.monotonic() + wait
        rules[root] = book
    return rules[root].can_fetch("internship-list", url)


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
    seen = set()
    for text, link in lines_of(fetch(home, raw=True)):
        if len(text) > 90 or re.search(r"[.!?:](?:\s|$)", text) or text in seen or text in board.get("skip", ()):
            continue
        dated = re.search(r"\b20\d\d\b(?!-\d)", text)
        if parse.is_internship(text) and (dated or parse.is_match(text, board["kind"]) and not re.search(r"\b(?:internships|programs?)\b", text, re.I)):
            seen.add(text)
            url = urljoin(home, link)
            own = link and url.startswith("https://") and not url.startswith(home + "#")
            yield {"id": re.sub(r"\W+", "-", text.lower()).strip("-"), "title": text, "url": url if own else home, "more": url if own else home, "places": board["places"]}


def own_page_detail(board, url):
    if url.lower().split("?")[0].endswith((".pdf", ".doc", ".docx")):          # we can only read web pages
        return None
    return page_detail(board, url) if allowed(url) else None


READERS = {f.__name__: f for f in (workday, oracle, greenhouse, lever, ashby, smartrecruiters, successfactors, workable, bamboohr, recruitee, pinpoint, breezy,
                                   clearcompany, teamtailor, paylocity, adp, jazzhr, jobvite, kpmg, avature, talnet, taleo, radancy, page)}
DETAILS = {"workday": workday_detail, "oracle": oracle_detail, "greenhouse": greenhouse_detail, "smartrecruiters": facts_detail, "successfactors": facts_detail,
           "workable": workable_detail, "bamboohr": bamboohr_detail, "adp": adp_detail, "breezy": page_detail,
           "paylocity": page_detail, "jazzhr": jazzhr_detail, "jobvite": jobvite_detail, "kpmg": kpmg_detail, "avature": avature_detail,
           "talnet": talnet_detail, "taleo": taleo_detail, "radancy": page_detail, "page": own_page_detail}
