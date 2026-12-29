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
from urllib.parse import quote

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; internship-list/1.0)", "Accept": "application/json"}
TIMEOUT = 20


class RateLimited(Exception):
    pass


class Gone(Exception):
    """The posting itself no longer exists."""


def fetch(url, body=None):
    data = json.dumps(body).encode() if body is not None else None
    headers = dict(HEADERS, **({"Content-Type": "application/json"} if data else {}))
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data, headers), timeout=TIMEOUT) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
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
# Workday limits requests per caller across every employer it hosts, and
# starts refusing after about 30 in a row. So all Workday calls share one
# queue, with a pause between them and a cap for each run.

class Paused(Exception):
    """This run has used its share of Workday calls."""


class Queue:
    def __init__(self, seconds, calls):
        self.seconds, self.left, self.next, self.lock = seconds, calls, 0.0, threading.Lock()
        self.refused = 0

    def refusal(self):
        """One employer may always refuse; three in a row means it is us."""
        self.refused += 1
        if self.refused >= 3:
            self.left = 0

    def wait(self):
        with self.lock:
            if self.left <= 0:
                raise Paused()
            self.left -= 1
            time.sleep(max(0.0, self.next - time.monotonic()))
            self.next = time.monotonic() + self.seconds


workday_queue = Queue(seconds=2.5, calls=24)
STUDENT = re.compile(r"\bintern(?:s|ships?)?\b|\bco-?op\b|\bstudent|\bcampus|\bearly (?:career|talent)", re.I)
SEASONAL = re.compile(r"\bseasonal|\btemporary", re.I)


def _workday_base(board):
    host, site = board["board"].split("/", 1)
    tenant = board.get("tenant") or host.split(".")[0]
    root = "https://%s.myworkdayjobs.com" % host
    return "%s/wday/cxs/%s/%s" % (root, tenant, site), "%s/%s" % (root, site)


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


def workday(board):
    """Reads board['filter'] if known; otherwise works it out and stores it there."""
    api, public = _workday_base(board)
    firm = board["kind"] == "firm"

    def ask(filters, words, page=0):
        workday_queue.wait()
        answer = fetch(api + "/jobs", {"appliedFacets": filters, "limit": 20, "offset": page * 20, "searchText": words})
        workday_queue.refused = 0
        return answer

    words = "intern" if firm else "accounting intern"
    answers, filters = [], board.get("filter")
    if filters is None:
        first = ask({}, words)
        filters = _workday_filter(first.get("facets"), firm)
        if not filters:
            answers.append(first)
    if filters:
        words = "" if firm else "accounting"
    board["filter"] = filters
    if not answers:
        answers.append(ask(filters, words))
    # Accounting firms are the point of the site, so read further into theirs.
    for page in range(1, 4 if firm and filters else 1):
        if len(answers[-1].get("jobPostings") or []) < 20:
            break
        answers.append(ask(filters, words, page))

    seen = set()
    for answer in answers:
        for j in answer.get("jobPostings") or []:
            path = j.get("externalPath")
            if path and path not in seen:
                seen.add(path)
                yield {"id": path.rsplit("_", 1)[-1], "title": j.get("title"), "url": public + path,
                       "places": [j.get("locationsText")], "posted": days_ago(j.get("postedOn")), "more": path}


def workday_detail(board, path):
    api, _ = _workday_base(board)
    workday_queue.wait()
    info = fetch(api + path).get("jobPostingInfo") or {}
    if info.get("canApply") is False:
        raise Gone("No longer accepting applications")
    country = (info.get("country") or {}).get("descriptor") or ""
    return {"title": info.get("title"), "places": [info.get("location")] + (info.get("additionalLocations") or []),
            "posted": day(info.get("startDate")), "deadline": day(info.get("endDate")),
            "text": info.get("jobDescription"), "abroad": bool(country) and "united states" not in country.lower()}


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
