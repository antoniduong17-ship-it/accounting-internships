"""Readers for the public job-board feeds employers use.

Each reader yields raw jobs as dicts: id, title, url, places, posted, deadline,
text, abroad. None of these feeds needs a key or a login.
"""
import json
import re
import threading
import time
import urllib.error
import urllib.request
from urllib.parse import quote, unquote

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; internship-list/1.0)", "Accept": "application/json"}
TIMEOUT = 20


class RateLimited(Exception):
    pass


class Gone(Exception):
    """The posting itself no longer exists."""


def fetch(url, body=None, raw=False):
    data = json.dumps(body).encode() if body is not None else None
    headers = dict(HEADERS, **({"Content-Type": "application/json"} if data else {}))
    if raw:
        headers["Accept"] = "*/*"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data, headers), timeout=TIMEOUT) as r:
            text = r.read().decode("utf-8", "replace")
            return text if raw else json.loads(text)
    except urllib.error.HTTPError as e:
        if e.code == 429:
            raise RateLimited("Asked us to slow down (429)")
        if e.code in (404, 410):
            raise Gone("Not found (%d)" % e.code)
        raise RuntimeError("Board answered %d" % e.code)


def day(value):
    """YYYY-MM-DD from an ISO string or a millisecond timestamp."""
    if isinstance(value, (int, float)):
        return time.strftime("%Y-%m-%d", time.gmtime(value / 1000))
    m = re.match(r"\d{4}-\d\d-\d\d", str(value or ""))
    return m[0] if m else ""


def days_ago(text):
    """Workday lists say 'Posted 3 Days Ago'; '30+ days' becomes 31 until the posting itself is read."""
    m = re.search(r"(today|yesterday|(\d+)(\+?) days? ago)", str(text or ""), re.I)
    if not m:
        return ""
    days = int(m[2]) + bool(m[3]) if m[2] else int(m[1].lower() == "yesterday")
    return time.strftime("%Y-%m-%d", time.gmtime(time.time() - days * 86400))


# ---------- Workday ----------
# Each Workday site's robots.txt publishes a sitemap of its openings and lets
# crawlers read the job pages, which carry standard JobPosting data. Those are
# what this reads. The search feed behind the page is more complete for very
# large employers but often turns automated callers away; when it does, we
# stop asking it for the rest of the run. All calls share one slow queue.

class Paused(Exception):
    """This run has made its share of Workday calls."""


class Queue:
    def __init__(self, seconds, calls):
        self.seconds, self.left, self.next, self.lock = seconds, calls, 0.0, threading.Lock()
        self.refused = 0            # refusals in a row
        self.search_refused = 0     # refusals by the search feed this run

    def wait(self):
        with self.lock:
            if self.left <= 0:
                raise Paused()
            self.left -= 1
            time.sleep(max(0.0, self.next - time.monotonic()))
            self.next = time.monotonic() + self.seconds

    def refusal(self):
        """One employer may always refuse; three in a row means it is us."""
        self.refused += 1
        if self.refused >= 3:
            self.left = 0


workday_queue = Queue(seconds=2.0, calls=45)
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
    except RateLimited:
        workday_queue.refusal()
        raise
    workday_queue.refused = 0
    return text


def _workday_search(url, body=None):
    """The search feed. None when it is turning us away."""
    if workday_queue.search_refused >= 2:
        return None
    workday_queue.wait()
    try:
        return fetch(url, body)
    except RateLimited:
        workday_queue.search_refused += 1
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
    return "%s, %s" % (m[1].replace("-", " "), m[2]) if m else part.replace("-", " ")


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
        yield {"id": path.rsplit("_", 1)[-1], "title": title_from_path(path), "url": public + path, "guess": True,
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
                       "places": [j.get("locationsText")], "posted": days_ago(j.get("postedOn")), "more": path}
        if len(rows) < 20 or not filters:
            break


def workday_detail(board, path):
    api, public = _workday_base(board)
    page = _workday_read(public + path)
    if re.search(r"postingAvailable:\s*false", page):
        raise Gone("No longer posted")
    found = re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
    if not found:
        raise RuntimeError("The job page has changed")
    info = json.loads(found[1])
    spot = info.get("jobLocation") or {}
    address = (spot[0] if isinstance(spot, list) and spot else spot or {}).get("address") or {}
    country = str(address.get("addressCountry") or "")
    detail = {"title": info.get("title"), "posted": day(info.get("datePosted")), "deadline": day(info.get("validThrough")),
              "text": info.get("description"), "abroad": bool(country) and "united states" not in country.lower() and country != "US",
              "places": [address.get("addressLocality")], "one_place": True}
    # The page names only the main office. The feed has the rest, if it lets us in.
    more = (_workday_search(api + path) or {}).get("jobPostingInfo") if not detail["abroad"] else None
    if more:
        detail.update(places=[more.get("location")] + (more.get("additionalLocations") or []), one_place=False)
    return detail


# ---------- Oracle Recruiting ----------

def oracle(board):
    host, site = board["board"].split("/", 1)
    api = "https://%s/hcmRestApi/resources/latest/" % host
    for offset in range(0, 300, 100):
        got = fetch(api + "recruitingCEJobRequisitions?onlyData=true&expand=requisitionList.secondaryLocations"
                    "&finder=findReqs;siteNumber=%s,facetsList=NONE,limit=100,offset=%d,keyword=%%22Intern%%22,sortBy=POSTING_DATES_DESC"
                    % (quote(site), offset))
        item = (got.get("items") or [{}])[0]
        rows = item.get("requisitionList") or []
        for j in rows:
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


# ---------- boards that send everything in one answer ----------

def greenhouse(board):
    for j in fetch("https://boards-api.greenhouse.io/v1/boards/%s/jobs?content=true" % quote(board["board"])).get("jobs", []):
        yield {"id": str(j["id"]), "title": j.get("title"), "url": j.get("absolute_url"),
               "places": re.split(r"\s*;\s*|\s+\|\s+|\s+or\s+", (j.get("location") or {}).get("name") or ""),
               "posted": day(j.get("first_published") or j.get("updated_at")),
               "deadline": day(j.get("application_deadline")), "text": j.get("content")}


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


def smartrecruiters(board):
    got = fetch("https://api.smartrecruiters.com/v1/companies/%s/postings?q=intern&limit=100" % quote(board["board"]))
    for j in got.get("content", []):
        loc = j.get("location") or {}
        yield {"id": str(j["id"]), "title": j.get("name"), "url": "https://jobs.smartrecruiters.com/%s/%s" % (board["board"], j["id"]),
               "places": ["%s, %s" % (loc.get("city"), loc.get("region"))], "posted": day(j.get("releasedDate")),
               "abroad": (loc.get("country") or "us").lower() != "us"}


def ultipro(board):
    root = "https://%s" % board["board"]
    for skip in range(0, 300, 50):
        got = fetch(root + "/JobBoardView/LoadSearchResults", {
            "opportunitySearch": {"Top": 50, "Skip": skip, "QueryString": "intern", "Filters": [],
                                  "OrderBy": [{"Value": "postedDateDesc", "PropertyName": "PostedDate", "Ascending": False}]},
            "matchCriteria": {"PreferredJobs": [], "Educations": [], "LicenseAndCertifications": [], "Skills": [],
                              "hasNoLicenses": False, "SkippedSkills": []}})
        rows = got.get("opportunities") or []
        for j in rows:
            spots, abroad = [], False
            for loc in j.get("Locations") or []:
                a = loc.get("Address") or {}
                spots.append("%s, %s" % (a.get("City"), (a.get("State") or {}).get("Code")) if a.get("City") and a.get("State") else loc.get("LocalizedName"))
                abroad = ((a.get("Country") or {}).get("Code") or "USA") != "USA"
            yield {"id": j["Id"], "title": j.get("Title"), "url": root + "/OpportunityDetail?opportunityId=" + j["Id"],
                   "places": spots, "posted": day(j.get("PostedDate")), "text": j.get("BriefDescription"), "abroad": abroad}
        if len(rows) < 50:
            break


READERS = {f.__name__: f for f in (workday, oracle, greenhouse, lever, ashby, smartrecruiters, ultipro)}
DETAILS = {"workday": workday_detail, "oracle": oracle_detail}
