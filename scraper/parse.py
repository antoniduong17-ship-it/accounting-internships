"""Turns raw job-board text into the few facts the site shows.

Everything here is a pure function, so it can be tested without a network.
"""
import html
import re
from datetime import date, timedelta

# ---------- is this an accounting internship? ----------

INTERN = re.compile(
    r"\b(interns?|internships?|co[- ]?ops?|externs?|externships?|summer (?:[\w&]+ ){0,2}analysts?|summer students?"
    r"|summer leadership|leadership (?:program|academy)|college aides?|student (?:trainee|cooperative)s?)\b", re.I)      # the last three are New York City's and federal
ACCOUNTING = re.compile(
    r"\b(accounting|accountants?|tax|taxation|audit(?:s|ing|or|ors)?|assurance|bookkeep\w*|controllers?(?:hip)?"
    r"|sox|internal controls?|financial reporting|accounts (?:payable|receivable)|a/?p[/ ]a/?r|cpa|salt|general ledger|transfer pricing"
    r"|internal revenue agent|payroll|w-?2s?|fica)\b", re.I)
# Words that count at an accounting firm but would be too broad anywhere else.
FIRM_ONLY = re.compile(
    r"\b(advisory|risk|transactions?|valuations?|forensics?|deals?|outsourc\w*|client accounting|cas|caas"
    r"|due diligence|family office|unclaimed property|credits (?:&|and) incentives|cost segregation|summer leadership|leadership (?:program|academy))\b", re.I)
TECH = re.compile(r"\b(technology|tech|cyber\w*|software|data|digital|it|ai|erp|crm)\b", re.I)
NOT_ACCOUNTING = re.compile(
    r"\b((?:software|quality|product|security|information|mission|safety|supplier|software quality) assurance"
    r"|(?:process|quality|safety|security|supplier|energy|clinical)(?: \w+)? audit\w*|audit(?:s|ing)? (?:&|and) inspections?"
    r"|assurance (?:engineer|technician)\w*|air traffic|flight controls?|(?:motion|process|quality|network|embedded) control(?:s|ler|lers)|salt lake"
    r"|human resources|recruit\w*|talent acquisition|marketing|legal|law clerk|software engineer\w*)\b", re.I)
NOT_INTERN = re.compile(
    r"\b(senior|sr\.?|manager|director|supervisor|partner|principal|lead|experienced|vice president|vp|recruiter"
    r"|coordinator|internal audit (?:associate|analyst)|new grad(?:uate)?|full[- ]time (?:associate|analyst|staff)|associate)\b", re.I)
LAW_STUDENT = re.compile(r"\b(?:JD|J\.D\.?|LLM|LL\.M\.?|law)(?!\w)", re.I)      # "Boston - Tax JD - Intern"
REALLY_INTERN = re.compile(r"\b(interns?|internships?|co[- ]?ops?|externs?|externships?|summer leadership|summer (?:[\w&]+ ){0,2}analysts?|summer students?|college aides?|student (?:trainee|cooperative)s?)\b", re.I)


FINANCE = re.compile(
    r"\b(financ(?:e|ial)|fp ?&? ?a|treasury|payroll|fiscal|budget\w*|fund (?:administration|operations|services)|shared services|controlling"
    r"|commercial credit|credit (?:admin\w*|analy\w*|risk|review|operations|management)|billing|payables?|receivables?|a/?[pr](?= (?:analyst|clerk|co-?op|intern|specialist))"
    r"|cost (?:analy\w*|control\w*)|royalt(?:y|ies)|(?:order|procure|record)[- ]to[- ](?:cash|pay|report)|(?:external|management|regulatory|sec) reporting|(?:enterprise|entity) risk)\b", re.I)
FINANCE_TOO = re.compile(r"\bfinancial planning (?:(?:&|and) )?analysis\b|\bproduct control(?:s|lers?)?\b", re.I)      # the next list would drop these
SURELY_FINANCE = re.compile(r"\bfinance business partner\w*\b", re.I)          # whatever else the title says
NOT_FINANCE = re.compile(
    r"\b(engineer\w*|software|developer|data|quant\w*|sales|marketing|legal|wealth|advis\w+|planning|planner|representative"
    r"|investment bank\w*|institutions|trading|trader|equity research|product|design\w*|mba|ph\.?d)\b", re.I)


# At an accounting firm these are finance internships too. At a bank they are something else.
FIRM_FINANCE = re.compile(r"\b(corporate finance|investment bank\w*|m&a|restructuring|turnaround)(?!\w)", re.I)


def is_internship(title):
    if not INTERN.search(title) or LAW_STUDENT.search(title):
        return False
    if NOT_INTERN.search(title) and not REALLY_INTERN.search(title):
        return False
    return not re.search(r"\b(manager|director|recruiter|coordinator|supervisor|returnship)\b", title, re.I)


def is_short(title):
    """True for an accounting firm's leadership program, which lasts a few days and isn't an internship."""
    return is_internship(title) and not re.search(r"\b(?:interns?|internships?|co[- ]?ops?|externs?|externships?|analyst|summer students?(?! leadership)|college aides?|student (?:trainee|cooperative)s?)\b", title, re.I)


def is_match(title, kind):
    """True when a title is an accounting internship. kind is 'firm' or 'company'."""
    title = clean(title)
    if not is_internship(title):
        return False
    # Take the misleading phrases out first: "Software Assurance" goes,
    # but "Tax and Software Assurance" still matches on "Tax".
    rest = NOT_ACCOUNTING.sub(" ", title)
    if kind == "company":              # outside accounting firms, "assurance" alone means testing products or software
        rest = re.sub(r"\bassurance\b(?! (?:(?:&|and) )?advisory)", " ", rest, flags=re.I)
    if ACCOUNTING.search(rest):
        return True
    return kind == "firm" and bool(FIRM_ONLY.search(rest)) and not TECH.search(title)


def topic(title, kind, wide=False):
    """'accounting'; 'finance' for a finance internship; 'plain' for a "Summer 2028
    Internship" or "Corporate Internship", which doesn't say what in; or ''. The last
    two are only listed when the posting asks for accounting students. wide is for an
    employer that wants them in internships with other titles too, which are 'plain' then."""
    if is_match(title, kind):
        return "accounting"
    title = clean(title)
    if not is_internship(title):
        return ""
    if not PLAIN.sub("", title if kind == "firm" else GENERAL.sub("", title)):
        return "plain"
    title = FINANCE_TOO.sub("finance", title)
    if SURELY_FINANCE.search(title) or kind == "firm" and FIRM_FINANCE.search(title) or FINANCE.search(title) and not NOT_FINANCE.search(title):
        return "finance"
    return "plain" if wide else ""


def only_names(title, name):
    """Whether a title just says whose internship it is and where: "Summer 2027 FOX Corporation Internship Program - New York, NY".
    That can be in any department, so it counts as one with other titles too (see topic)."""
    own = "(?:corporation|corp|company|inc|llc|group|management)"
    for word in reversed(clean(name).split()):                   # "Graham Capital" is enough of "Graham Capital Management"
        own = "%s(?: %s)?" % (re.escape(word), own)
    rest = re.sub(r"(?:\b(?:at|with) )?(?<!\w)%s(?!\w)" % own, "", clean(title), count=1, flags=re.I)
    return is_internship(title) and not PLAIN.sub("", GENERAL.sub("", re.sub(r"\b(?:%s)\b" % "|".join(STATES), "", rest)))


ACCOUNTING_WORK = (r"journal entr(?:y|ies)", r"(?:month|quarter|year)[- ]?end clos\w+|financial close", r"reconcil(?:e|iation)s?", r"general ledger",
                   r"accounts? (?:payable|receivable)", r"accruals?", r"gaap", r"tax (?:returns?|filings?|compliance|provisions?)",
                   r"financial statements?", r"sox|internal controls?", r"fund accounting|net asset values?",
                   r"cost accounting|standard cost\w*|inventory valuations?|purchase price variances?")


def _sentences(text):
    """Plain text in which a line or bullet without a full stop still ends there, unless it is only a few words long.
    The dots in "U.S." and "i.e." go, because they don't end a sentence."""
    text = html.unescape(html.unescape(str(text or "")))
    text = re.sub(r"\bU\.\s?S\.(?:\s?A\.)?", "US", re.sub(r"\b(?:e\.g|i\.e)\.", "such as", text, flags=re.I))
    ends = r"</?(?:p|li|div|h\d|tr|td|ul|ol)\b[^>]*>|<br[^>]*>"
    lines = [clean(line) for line in (re.split(ends, text, flags=re.I) if re.search(ends, text, re.I) else text.split("\n"))]
    return " ".join(line if re.search(r"[.;:,!?]$", line) else line + (", " if len(line.split()) < 6 else ". ") for line in lines if line)


def _kinds_of_accounting(text):
    return sum(bool(re.search(r"\b(?:%s)\b" % words, text, re.I)) for words in ACCOUNTING_WORK)


def wants_accounting(text):
    """True when a description names accounting as something to be studying, or the work is plainly accounting."""
    text = _sentences(text)
    if _kinds_of_accounting(text) >= 3:
        return True
    if re.search(r"\baccounting (?:experience|projects?|tasks?|entries|close|records)\b", text, re.I):
        return True
    study = (r"(?:major\w*|degrees?|bachelor\w*|b\.?s\.?|b\.?a\.?|undergrad\w*|stud(?:y|ying|ies|ents?)|pursuing|enrolled|concentrat\w*|coursework"
             r"|disciplines?|fields?|programs?|background|knowledge|courses?|classes)")
    return bool(re.search(r"\b%s\b[^.;!?]{0,160}\baccount(?:ing|ancy)\b|\baccount(?:ing|ancy)\b[^.;!?]{0,90}\b%s\b" % (study, study), text, re.I))


TAX_WORK = re.compile(r"\btax:|\btax (?:returns?|preparation|planning|engagements?|team|department|function|intern)\b|\btax and/?or audit\b|\btransfer pricing\b", re.I)
AUDIT_WORK = re.compile(r"\baudit:|\baudit (?:engagements?|procedures|fieldwork|work ?papers?)\b|\baudits? of\b", re.I)


def work(text, topic):
    """Which kinds of accounting work a description is about, for a title that doesn't say."""
    text = _sentences(text)
    out = ["Tax"] if TAX_WORK.search(text) else []
    if topic != "finance":
        return out + (["Audit"] if AUDIT_WORK.search(text) else [])
    if _kinds_of_accounting(text) >= 3 or re.search(r"\baccounting (?:experience|projects?|tasks?|entries|close|records)\b", text, re.I):
        out.append("Accounting")
    return out


def fields(title, kind="company", described=(), wide=False):
    """Which kinds of accounting work a title names. described is what the text says, for a title that is less clear."""
    other = topic(title, kind, wide) in ("finance", "plain")
    title = NOT_ACCOUNTING.sub(" ", clean(title))
    out = []
    if re.search(r"\b(tax|taxation|salt|transfer pricing|internal revenue agent|unclaimed property|credits (?:&|and) incentives|cost segregation)\b", title, re.I):
        out.append("Tax")
    if re.search(r"\b(audit\w*|assurance|sox|internal controls?)\b", title, re.I):
        out.append("Audit")
    if re.search(r"\b(accounting|accountants?|bookkeep\w*|controllers?(?:hip)?|financial reporting"
                 r"|accounts (?:payable|receivable)|general ledger|cas|caas|outsourc\w*|family office)\b", title, re.I):
        # "Public accounting" in a tax or audit title says who is hiring, not what the work is.
        if not (out and re.search(r"public accounting", title, re.I)):
            out.append("Accounting")
    # A company's own risk team doesn't advise anyone.
    if re.search(r"\b(advisory|transactions?|valuations?|forensics?|deals?|due diligence%s)\b" % ("|risk|disputes?|litigation" if kind == "firm" else ""), title, re.I):
        out.append("Advisory")
    if not out and other and (kind == "company" or FINANCE.search(title) or FIRM_FINANCE.search(title)):
        return [*described, "Finance"]
    if kind == "firm" and described and not set(out) - {"Accounting"}:
        return [*described, *out]
    if out and re.search(r"\bfinance\b", title, re.I):
        out.append("Finance")
    return out or ["Accounting"]


# ---------- text ----------

SPLIT = re.compile(r"(?<=\d)(?:</?(?:span|font|strong|b|em|i)\b[^>]*>)+(?=\d)", re.I)          # "August 2</span><span>7" is August 27


def clean(text):
    """Plain single-line text from possibly escaped HTML."""
    text = SPLIT.sub("", html.unescape(html.unescape(str(text or ""))))
    text = re.sub(r"<(?:br|/p|/li|/div|/h\d)[^<>]*>", " \n ", text, flags=re.I)
    text = re.sub(r"<[^<>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def bounded(page):
    """A description without what would keep the searches below busy for minutes. Real ones have less than
    15,000 letters, but somebody may paste a picture into one, or a whole website."""
    page = re.sub(r"[^\s<>\"']{300,}", " ", str(page or "")[:300000])
    text = clean(page)
    return page if len(text) < 40000 else text[:40000]


# ---------- season ----------

SEASON = r"(winter|spring|summer|fall|autumn)"
ORDER = {"Winter": 0, "Spring": 1, "Summer": 2, "Fall": 3}
LAST_MONTH = {"Winter": 4, "Spring": 6, "Summer": 9, "Fall": 12}


def _seasons(text):
    found = set()
    year = r"(?:20(\d\d)|['’](\d\d)|FY(\d\d))"
    names = SEASON + r"(?:\s*(?:/|&|,|and|or|-|–)\s*" + SEASON + r")?"
    for m in re.finditer(names + r"(?:\s+(?:tax|audit|assurance|busy season|intern\w*|co-?op|term|semester|of))*\s*[-–,(]?\s*" + year, text, re.I):
        y = 2000 + int(m[3] or m[4] or m[5])
        found.update((s.title().replace("Autumn", "Fall"), y) for s in (m[1], m[2]) if s)
    for m in re.finditer(year + r"(?:\s+(?:tax|audit|assurance|accounting|us|guardian))?\s*[-–,]?\s*" + names, text, re.I):
        # In "Summer 2027 Winter 2028", 2027 belongs to the word before it.
        before = text[max(0, m.start() - 12):m.start()]
        if re.search(SEASON + r"\s*$", before, re.I):
            continue
        y = 2000 + int(m[1] or m[2] or m[3])
        found.update((s.title().replace("Autumn", "Fall"), y) for s in (m[4], m[5]) if s)
    for m in re.finditer(r"\bbusy season\s*[-–,(]?\s*" + year + "|" + year + r"\s+busy season\b", text, re.I):
        if not re.search(SEASON + r"\s*$", text[max(0, m.start() - 12):m.start()], re.I):
            found.add(("Winter", 2000 + int(next(filter(None, m.groups())))))
    return found


MAY = "(?-i:May|MAY)"            # the month, not the verb
RANGES = (("Summer", MAY + "|june", "july|august"), ("Winter", "january", "march|april"),
          ("Spring", "january", MAY + "|june"), ("Fall", "july|august|september", "november|december"))
APPLYING = re.compile(r"\bappl(?:y|ication)|review|interview|recruit|graduat|\bpost|hiring|enrol|deadline", re.I)


def _months(text):
    """The season of "June 1 - August 14, 2027" or "July through December 2027"."""
    found = set()
    for name, first, last in RANGES:
        for m in re.finditer(r"\b(%s)\b[^.;]{0,24}?(?:-|–|—|\bto\b|\bthrough\b|\buntil\b|\band\b)\s*(?:the end of |early|mid|late)?[- ]?(?:%s)\b[^.;]{0,8}?(20\d\d)"
                             % (first, last), text, re.I):
            if not APPLYING.search(re.split(r"[.;!?]\s", text[max(0, m.start() - 50):m.start()])[-1]):
                found.add((name, int(m[2])))
    return found


def _early(text):
    """"Winter 2026-2027" and "2026/27 Spring" are both in 2027."""
    def later(m):
        first, second = m["first"], m["second"]
        return m[0].replace(m["both"], "20" + second) if int(second) == int(first) + 1 else m[0]
    both, word = r"(?P<both>\b20(?P<first>\d\d)\s*[-–/]\s*(?:20)?(?P<second>\d\d)\b)", r"\b(?:winter|spring)\b"
    return re.sub(both + r"[^\d.;]{0,20}" + word, later, re.sub(word + r"[^\d.;]{0,20}" + both, later, text, flags=re.I), flags=re.I)


def seasons(title, description="", posted="", today=None):
    """['Summer 2027', 'Winter 2028'], or ['2027'] when only a year is given."""
    title, description = _early(clean(title)), _early(clean(description))
    years = sorted(set(re.findall(r"\b20(?:2[5-9]|3\d)\b", title)))
    words = {w.title().replace("Autumn", "Fall") for w in re.findall(r"\b" + SEASON + r"\b", title, re.I)}
    month = None if re.search(r"\bgrad", title, re.I) else re.search(r"\b(%s)\s+(20\d\d)\b" % "|".join(STARTS), title, re.I)
    found = _seasons(title) or _months(title)
    if not found and len(years) == 1 and words:                # "2027 NextGen Summer Internship"
        found = {(w, int(years[0])) for w in words}
    if not found and month:                                    # "Finance Intern - January 2027"
        found = {(STARTS[month[1].lower()], int(month[2]))}
    if not found and description:
        found = _described_seasons(description) or _start_date(description, posted) or _some_summer(title, description, years, posted, today) or _next_one(title, description, years, posted, today)
    if found:
        return ["%s %d" % s for s in sorted(found, key=lambda s: (s[1], ORDER[s[0]]))]
    return years[:2]


def _described_seasons(text):
    """The season a description gives, when it is clear about it."""
    found = set()
    for m in re.finditer("(?:" + SEASON + r"(?:\s+of)?|busy season),?\s+20\d\d", text, re.I):
        before = re.split(r"[.;!?]\s", text[max(0, m.start() - 70):m.start()])[-1]
        around = before + re.split(r"[.;!?]", text[m.start():m.end() + 25])[0]
        # Nor is it the season when the job may "continue through summer 2027", or when "we will be in touch with details".
        if not (re.search(r"graduat|degree|class of|complet|full[- ]time|start date|\bin touch|\bdetails\b|\bcontact", around, re.I)
                or re.search(r"\b(?:continu\w*|exten[ds]\w*)\b[^,]{0,30}$|\bas of (?:the )?$|\bby (?:the )?$", before, re.I)):
            found |= _seasons(re.sub(r"\s+of\s+", " ", m[0]))
    found = found or _months(text)
    return found if len(found) <= 2 else set()


STARTS = {"january": "Spring", "february": "Spring", "may": "Summer", "june": "Summer", "july": "Summer", "august": "Fall", "september": "Fall"}


def _start_date(text, posted=""):
    """The season of 'The start date will be Thursday, June 3, 2027'. A date soon after the posting's own is when applying starts."""
    soon = (date.fromisoformat(posted) + timedelta(days=21)).isoformat() if posted else ""
    for m in re.finditer(r"\b(?:start|begin|commenc|duration|runs?\b)[^.;!?]{0,90}?\b(%s)\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(20\d\d)" % "|".join(STARTS), text, re.I):
        sentence = re.split(r"[.;!?:]\s", text[max(0, m.start() - 80):m.start()])[-1] + m[0]
        if "%s-%02d-%02d" % (m[3], MONTHS[m[1][:3].lower()], int(m[2])) > soon and not APPLYING.search(sentence) and not re.search(
                r"\bfiscal|full[- ]time (?:role|position|job|offer|employment|associate|staff|hire)", sentence, re.I):
            return {(STARTS[m[1].lower()], int(m[3]))}
    return set()


def _some_summer(title, text, years, posted, today):
    """A "summer internship" without a year is for the year in the title or, when it
    was posted from August to April, for the summer that comes next."""
    text = GRADUATING.sub(" ", text)
    other = r"\b(?:fall|autumn|spring|winter|semester|january|february|co-?op)\b"
    if len(years) == 1 and not re.search(other.replace("semester|", ""), title + " " + text, re.I) and re.search(
            r"\bsummer\b(?! 20)[^.;!?]{0,20}\b(?:intern|program)|\bintern\w* this summer\b|\b(?:%s|june)\b[^.;!?]{0,12}(?:-|–|\bto\b|\bthrough\b|\buntil\b)\s*(?:august|september)\b" % MAY, text, re.I):
        return {("Summer", int(years[0]))}
    if years or not posted or posted[5:7] in ("05", "06", "07"):
        return set()
    months = re.search(r"\b(?:%s|june)(?: \d\d?(?:st|nd|rd|th)?)?\s*(?:-|–|to|through)\s*(?:july|august)\b" % MAY, text, re.I)
    named = re.search(r"\bsummer\b[^.;!?]{0,20}\bintern", text, re.I) and not re.search(other, text, re.I)
    if re.search(r"\bsummer\b", title, re.I) or (months or named) and not re.search(other, title, re.I):
        year = int(posted[:4]) + (posted[5:7] > "07")
        if not season_over(["Summer %d" % year], today):          # an old posting that is still up is for a later one
            return {("Summer", year)}
    return set()


def _next_one(title, text, years, posted, today):
    """The "2027 Summer Student Program" that a description names, or a "Winter Intern" without a year, which is for the
    winter after it was posted. Neither counts when it is over already."""
    named = {(m[2].title().replace("Autumn", "Fall"), int(m[1])) for m in re.finditer(
        r"\b(20\d\d) " + SEASON + r" (?:[\w-]+ ){0,2}(?:intern\w*|programs?|analysts?|co-?ops?)\b", text, re.I) if not years or m[1] in years}
    words = {w.title().replace("Autumn", "Fall") for w in re.findall(r"\b" + SEASON + r"\b", title, re.I)}
    if not named and not years and posted and len(words) == 1:
        word, year, month = *words, int(posted[:4]), int(posted[5:7])
        if word != "Summer" and (month > 7) != (word == "Fall"):
            named = {(word, year + (month > 7))}
    return named if len(named) == 1 and not season_over(["%s %d" % s for s in named], today) else set()


def season_over(names, today=None):
    """True when every season a posting names has already finished."""
    today = today or date.today()
    if not names:
        return False
    for name in names:
        parts = name.split()
        year, month = int(parts[-1]), LAST_MONTH[parts[0]] if len(parts) == 2 else 12
        if (year, month) >= (today.year, today.month):
            return False
    return True


STALE_DAYS = 180


def stale(job, today=None):
    """True for a posting that has been up for half a year and names neither a closing date nor a season
    that is still ahead, so that nothing in it says it is still meant (stale in data.js)."""
    today = today or date.today()
    if not job.get("posted") or job.get("deadline"):
        return False
    return (today - date.fromisoformat(job["posted"])).days > STALE_DAYS and (not job.get("seasons") or season_over(job["seasons"], today))


# ---------- places ----------

STATES = dict(zip(
    "AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY PR".split(),
    ("Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|District of Columbia|Florida|Georgia|Hawaii|Idaho|Illinois|Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts|Michigan|Minnesota|Mississippi|Missouri|Montana|Nebraska|Nevada|New Hampshire|New Jersey|New Mexico|New York|North Carolina|North Dakota|Ohio|Oklahoma|Oregon|Pennsylvania|Rhode Island|South Carolina|South Dakota|Tennessee|Texas|Utah|Vermont|Virginia|Washington|West Virginia|Wisconsin|Wyoming|Puerto Rico").split("|")))
STATE_BY_NAME = {v.lower(): k for k, v in STATES.items()}
CITIES = {
    "atlanta": "GA", "austin": "TX", "baltimore": "MD", "birmingham": "AL", "boston": "MA", "charlotte": "NC",
    "chicago": "IL", "cincinnati": "OH", "cleveland": "OH", "dallas": "TX", "denver": "CO", "detroit": "MI",
    "fort lauderdale": "FL", "ft lauderdale": "FL", "ft. lauderdale": "FL", "fort worth": "TX", "grand rapids": "MI",
    "hartford": "CT", "houston": "TX", "indianapolis": "IN", "irvine": "CA", "jacksonville": "FL", "las vegas": "NV",
    "los angeles": "CA", "louisville": "KY", "mclean": "VA", "memphis": "TN", "miami": "FL", "milwaukee": "WI",
    "minneapolis": "MN", "nashville": "TN", "new orleans": "LA", "new york city": "NY", "new york": "NY",
    "oklahoma city": "OK", "omaha": "NE", "orlando": "FL", "overland park": "KS", "philadelphia": "PA",
    "phoenix": "AZ", "pittsburgh": "PA", "raleigh": "NC", "richmond": "VA", "sacramento": "CA",
    "salt lake city": "UT", "san antonio": "TX", "san diego": "CA", "san francisco": "CA", "san jose": "CA",
    "schenectady": "NY", "scottsdale": "AZ", "seattle": "WA", "st. louis": "MO", "st louis": "MO", "stamford": "CT", "tampa": "FL",
    "tulsa": "OK", "washington dc": "DC", "washington d.c.": "DC", "walnut creek": "CA", "century city": "CA",
    "washington": "DC", "west palm beach": "FL", "providence": "RI", "manhattan": "NY", "long island": "NY", "melville": "NY",
    "nyc": "NY", "brooklyn": "NY", "queens": "NY", "bronx": "NY", "staten island": "NY", "chicagoland": "IL",
    "braintree": "MA", "waltham": "MA", "needham": "MA", "woburn": "MA", "framingham": "MA", "billerica": "MA", "natick": "MA",
    "wellesley": "MA", "tewksbury": "MA", "chelmsford": "MA", "westborough": "MA", "marlborough": "MA", "worcester": "MA",
    "bethesda": "MD",
}
# What can be in a title that says nothing about the work: "Summer 2028 Internship - Boston, MA".
PLAIN = re.compile(r"\b(?:intern\w*|co[- ]?ops?|winter|spring|summer|fall|autumn|busy season|programs?|positions?|opportunit\w+|openings?|students?"
                   r"|college|campus|paid|part[- ]time|full[- ]time|hybrid|on-?site|in[- ]person|semester|term|session|and|or|for|the|our|in|%s)\b|,\s*[A-Z]{2}\b|[^a-z]+" % "|".join(re.escape(c) for c in sorted(CITIES, key=len, reverse=True)), re.I)
# And what a company may call an internship that can be in any department.
GENERAL = re.compile(r"\b(?:business|corporate|functions?|general|graduate|headquarters|hq|nyc|operations|summer analyst|undergraduate|us)\b", re.I)
STATE_AT_END = re.compile(r"^([^,]*?[^,\s–|/:-]) (%s)$" % "|".join(sorted(STATES.values(), key=len, reverse=True)))
REMOTE = re.compile(r"\b(?:(?:fully |us )?remote|virtual|work[ -]?(?:from|at|@)[ -]?home)\b", re.I)
US = re.compile(r"\b(united states(?: of america)?|usa|u\.s\.a?\.?|us)\b", re.I)
COUNTRY = r"(?:USA?|United States(?: of America)?)"
OFFICE = r"(?:(?:corporate|main|home|head|regional|branch) )?(?:office|hq|headquarters|campus)"
ANYWHERE = re.compile(r"(?:\d+|multiple|various|several|all|many) (?:us )?(?:locations?|offices?|cities)|(?:hybrid|on-?site|in[- ](?:office|person))(?: work)?|" + OFFICE, re.I)
ABROAD = re.compile(
    r"\b(canada|ontario|quebec|québec|alberta|british columbia|manitoba|saskatchewan|nova scotia|new brunswick|toronto|montreal|calgary|vancouver|winnipeg"
    r"|united kingdom|(?<!new )england|scotland|london|ireland|dublin|india|bangalore|bengaluru|hyderabad|mumbai|pune|gurgaon|chennai|noida"
    r"|philippines|manila|mexico(?! city, mo)|brazil|germany|france|spain|italy|poland|netherlands|belgium|switzerland|luxembourg|austria|sweden|denmark|norway"
    r"|china|shanghai|beijing|hong kong|singapore|malaysia|japan|tokyo|korea|taiwan|thailand|vietnam|indonesia|australia|sydney|melbourne|new zealand"
    r"|paris|amsterdam|berlin|munich|frankfurt|zurich|geneva|madrid|barcelona|milan|stockholm|copenhagen|warsaw|prague|budapest|abu dhabi|riyadh|tel aviv|s[aã]o paulo|bogot[aá]|montevideo"
    r"|israel|uae|dubai|saudi arabia|south africa|egypt|nigeria|kenya|cayman islands|bermuda|costa rica|colombia|argentina|chile|hungary|romania|czech\w*|portugal|turkey|pakistan"
    r"|peru|ecuador|guatemala|greece|finland|bulgaria|serbia|ukraine|qatar|kuwait|morocco|ghana|bangladesh|sri lanka|krak[oó]w|wroc[lł]aw|belfast|mississauga|monterrey|guadalajara"
    r"|bangkok|jakarta|kuala lumpur|subang|ho chi minh|hanoi|taipei|seoul|osaka|shenzhen|guangzhou|chengdu|foshan"
    r"|milano|torino|firenze|m[uü]nchen|k[oö]ln|zürich|gen[eè]ve|lausanne|wien|praha|lisboa|warszawa|brussels|bruxelles|københavn)\b", re.I)


def _own(name, where):
    """A place that a board's own list explains: ("Wakefield", "MA"), or ("Central Library", "Brooklyn, NY") for a building."""
    return (where, where[-2:]) if "," in where else ("%s, %s" % (name, where), where)


def city_in_title(title, cities=None):
    """('Lansing, MI', 'MI') from 'Audit/Tax Internship Lansing (2027)'."""
    known = dict(CITIES, **{k.lower(): v for k, v in (cities or {}).items()})
    for city in sorted(known, key=len, reverse=True):
        if re.search(r"\b%s\b" % re.escape(city), clean(title), re.I):
            return _own(city.title(), known[city])
    return "", ""


def places_in(text):
    """The places in a text that may list several: ['McLean, VA', 'New York, NY'] from
    'McLean, VA, New York, NY' and ['Chicago', 'New York', 'Remote'] from 'Chicago, New York or Remote'."""
    plain = re.sub(r"\s*\((?:hybrid|remote|on-?site|in[- ]office|flexible)[^)]*\)", "", clean(text), flags=re.I)
    plain = re.sub(r"\s*\(([A-Z]{2})\)", r", \1", plain)                      # "San Francisco (CA)"
    found = []                                         # [city, state] each
    for bit in re.split(r"\s*[;•·|/,]\s*(?:or\s+|and\s+|&\s*)?|\s+(?:or|and|&)\s+", plain, flags=re.I):
        state = bit if bit in STATES else STATE_BY_NAME.get(bit.lower(), "")
        last, both = found[-1] if found else None, re.match(r"(.+) ([A-Z]{2})$", bit)
        if not bit or US.fullmatch(bit) or bit[0].isdigit():                  # "United States", "168 Nagle Ave."
            continue
        # "New York" is the state after Brooklyn or Albany, but a city of its own after Chicago or London.
        own = bit.lower() in CITIES and last and (CITIES.get(last[0].lower(), state) != state or ABROAD.fullmatch(last[0]) or REMOTE.fullmatch(last[0]))
        if state and last and not last[1] and not own:
            last[1] = state
        elif both and both[2] in STATES:                                       # "Chicago IL"
            found.append([both[1], both[2]])
        elif state and bit.lower() not in CITIES:
            found.append(["", state])
        else:
            found.append([bit, ""])
    known = [f for f in found if f[1] or f[0].lower() in CITIES or ABROAD.fullmatch(f[0]) or REMOTE.fullmatch(f[0])]
    return [", ".join(x for x in f if x) for f in known] if len(known) > 1 else [text]


def offices(text):
    """The offices a description lets an intern work from, when it lists several:
    "Ability to commute to our North Bethesda, MD; Waltham, MA; or Lexington, KY office"."""
    found = []
    for m in re.finditer(r"\b(?:commut\w*|report\w*|based|located|work\w*|on-?site|in[- ]person|hybrid)\s+(?:to|in|at|from|out of)\s+(?:any |either |one )?(?:of )?our\s+([^.!?]{4,160}?)\s+offices?\b",
                         clean(text), re.I):
        several = places_in(m[1])
        found += [p for p in several if len(several) > 1 and p not in found]
    # "Primary Location of Employment: Houston, TX, Princeton, NJ, Lehi UT, Boston MA"
    for m in re.finditer(r"\b(?i:locations?(?: of employment)?|offices) ?: ?((?:[A-Z][\w.'-]*(?: [A-Z][\w.'-]*){0,2},? [A-Z]{2}\b[\s,;|/]*){2,})", clean(text)):
        found += [p for p in places_in(m[1].strip(" ,;|/")) if p not in found]
    return found


def office(text):
    """The one office that a description puts the job in: 'New Jersey' from "This position is in-person based out of our New Jersey office"."""
    for m in re.finditer(r"\b(?:based|located|on-?site|in[- ]person)\s+(?:out of|in|at|from)\s+our\s+([A-Z][^.!?;:]{2,40}?)\s+(?:offices?|headquarters|hq)\b", clean(text)):
        if len(places_in(m[1])) == 1 and place(m[1])[1] not in ("", "XX"):
            return place(m[1])[0]
    return ""


def location(text):
    """'New York City, NY' from a description's own "LOCATION: New York City, NY", for a list that names no place."""
    m = re.search(r"\blocation: ?((?-i:[A-Z][\w.'-]*(?: [A-Z][\w.'-]*){0,2}, [A-Z]{2}\b))", clean(text), re.I)
    return m[1] if m else ""


def place(text, cities=None):
    """('Boston, MA', 'MA') from any of the ways job boards write a location.

    cities maps a board's own bare city names to states, for boards that
    write only 'Wakefield', and its buildings to towns.
    """
    if cities and clean(text) in cities:
        return _own(clean(text), cities[clean(text)])
    text = re.sub(r"\b([A-Z]{2}) \d{5}(?:-\d{4})?\b", r"\1", clean(text))                  # "New York, NY 10001"
    text = re.sub(r"^(?:remote/)?(?:hybrid|on-?site|in[- ]office)\s*[-–:/]\s*(?=\w)", "", text, flags=re.I)     # "Hybrid - New York, NY"
    inside = re.search(r"^(.*?)\s*\(([^)]*)\)\s*$", text)
    if inside and _state_in(inside[2]) and not _state_in(inside[1]) and inside[1].lower() not in CITIES:      # "Example HQ (New York, NY)"
        text = inside[2]
    elif inside:
        text = inside[1]
    text = re.sub(r"^new york\s*[-–]\s*(?=.*\b(?:ave(?:nue)?|st(?:reet)?|plaza|square|broadway|tower|floor|penn|midtown|downtown|hudson|wall|park)\b).*$", "New York, NY", text, flags=re.I)
    text = re.sub(r"^(?:greater|metro(?:politan)?)\s+(?=[A-Z])|\s+(?:metro(?:politan)?(?: area)?|area|region)$", "", text, flags=re.I)   # "Greater Boston Area"
    text = re.sub(r"^%s\s+[-–:]\s+|(?:\s+[-–])?\s+%s$" % (OFFICE, OFFICE), "", text, flags=re.I)       # "Office - New York", "Bronx NY Office"
    if not re.match(r"US [A-Z]{2} ", text):
        text = re.sub(r"^%s\s+(?=[A-Z])|(?<=\w)\s+%s$" % (COUNTRY, COUNTRY), "", text)    # "US New York, NY", "Waltham Massachusetts USA"
    m = re.match(r"([A-Z]{2}) (NYC|[A-Z][a-z][A-Za-z.' -]*?)(?: - .*)?$", text)
    if m and m[1] in STATES and not ANYWHERE.fullmatch(text):                                                             # "FL Lakeland - 117 N. Massachusetts"
        text = "%s, %s" % (m[2], m[1])
    text = STATE_AT_END.sub(r"\1, \2", text) if text not in STATES.values() else text      # "Braintree Massachusetts"
    text = re.sub(r"^([^,]+?)\s+([A-Z]{2})\s+(USA?)$", r"\1, \2, \3", text)      # "Chicago IL USA"
    text = re.sub(r"^USA?\s+([A-Z]{2})\s+(.+)$", r"\2, \1", text)                    # "US TX Austin"
    text = re.sub(r"^USA?-[A-Z]+\s+(.+?)\s+([A-Z]{2})-.*$", r"\1, \2", text)       # "USA-CORP Westmont IL-Westmont - 700 Oakmont"
    if not text or ANYWHERE.fullmatch(text):
        return "", ""
    if re.search(r"\bnew mexico\b", text, re.I) is None and ABROAD.search(text) and not _state_in(text):
        return text, "XX"
    state = _state_in(text)
    if REMOTE.search(text):
        return ("Remote, " + state if state else "Remote"), state
    city = _city_in(text, state)
    if not state and city.lower() in CITIES:
        state = CITIES[city.lower()]
    if not state:                                                # a board's own "Cambridge Office" or "Branch | Newton"
        for own in sorted(cities or {}, key=len, reverse=True):
            if re.search(r"\b%s\b" % re.escape(own), text):
                return _own(own, cities[own])
    if city and state:
        return "%s, %s" % (city, state), state
    if state:
        return STATES[state], state
    return ("United States" if US.fullmatch(text) else text), ""


def state_in_title(title):
    """'OH' from 'Tax Intern - Winter 2028 - Akron/Canton, OH'."""
    m = re.search(r",\s*([A-Z]{2})\b\)?\s*$", clean(title))
    return m[1] if m and m[1] in STATES else ""


def _parts(text):
    """The pieces of a place, without street addresses and suite numbers."""
    pieces = re.split(r"\s*[,;|/>_•·]\s*|\s+[-–]\s+|(?<=\b[A-Z]{2})-|-(?=[A-Z]{2}\b)|(?<=USA)-|(?<=US)-", text)
    return [p.strip() for p in pieces if p.strip() and not re.match(r"\s*\d", p)]


def _state_in(text):
    parts = _parts(text)
    for p in parts:
        if p in STATES and not (p == "IN" and len(parts) == 1):
            return p
    # The state normally follows the city, so look from the end:
    # "New York, New York" and "Washington, District of Columbia" both work.
    for p in reversed(parts):
        if p.lower() in STATE_BY_NAME and not (len(parts) == 1 and p.lower() in CITIES):
            return STATE_BY_NAME[p.lower()]
    m = re.search(r"\b([A-Z]{2})(?:\s+\d{5}(?:-\d{4})?)?(?:,?\s+(?:USA?|United States.*))?$", text) \
        or re.search(r"[a-z]\s+([A-Z]{2})\s+\d+\b", text)                                # "New York NY 1250 Broadway"
    if m and m[1] in STATES:
        return m[1]
    return ""


def _city_in(text, state):
    """The city: one we know in that state if there is one, else the piece next to the state."""
    parts, names = _parts(text), []
    mark = next((i for i, p in enumerate(parts) if p == state or STATE_BY_NAME.get(p.lower()) == state and i), 0) if state else 0
    for i, p in enumerate(parts):
        low = p.lower()
        if p in STATES or US.fullmatch(p) or ANYWHERE.fullmatch(p) or low.endswith(" county"):
            continue
        if state and STATE_BY_NAME.get(low) == state and parts.count(p) == 1:
            # "New York" on its own is the city; "Texas, Dallas" is state then city.
            if not (low in CITIES and all(q == p or q in STATES or US.fullmatch(q) or STATE_BY_NAME.get(q.lower()) or ANYWHERE.fullmatch(q) for q in parts)):
                continue
        p = re.sub(r"\s+%s$" % OFFICE, "", p, flags=re.I)
        p = re.sub(r"\s+(?:[A-Z]{2}(?:\s+\d{5})?|%s\b.*)$" % (state or "$"), "", p)      # "Boston MA Parcel B Laboratory"
        p = re.sub(r"[\s-]+\d+\s.*$", "", p)              # "New York City-66 Hudson Blvd", "Cambridge 320 Bent Street"
        if p.split("-")[0].strip().lower() in CITIES:      # "Chicago-Riverside Plaza"
            p = p.split("-")[0].strip()
        elif not state:                                    # "Denver Tech Center", "IL03 Chicago Monroe St"
            m = re.search(r"(?<!new )(?<!west )(?<!east )(?<!north )\b(boston|chicago|new york)\b", low)
            p = next((c.title() for c in CITIES if low.startswith(c + " ")), m[1].title() if m else p)
        after_country = i == mark + 1 and (mark == 0 or US.fullmatch(parts[mark - 1]))      # "Client Site - USA - MA - Waltham"
        names.append((0 if CITIES.get(p.lower()) == state or not state and p.lower() in CITIES else 1 if i == mark - 1 or after_country else 2, abs(i - mark), p))
    if not names:
        return ""
    p = min(names)[2]
    return p.title() if p.isupper() or p.islower() else p


# ---------- pay ----------

MONEY = r"\$\s?(\d{1,3}(?:,\d{3})+|\d{1,6})(?:\.(\d{1,2}))?\s*(k\b)?"
JOINER = r"\s*(?:usd|/\s?hr|/\s?(?:per )?hour|per hour|an hour|hourly)?\s*(?:-|–|—|to|and)\s*"
UNPAID = re.compile(r"(?<!not an )\bunpaid (?:[\w-]+ ){0,3}(?:intern(?:ship)?|co-?op|externship|position|opportunity|role|program|event)\b"
                    r"|\b(?:intern(?:ship)?|co-?op|externship|position|opportunity|role|program|event) is (?:an? )?unpaid\b"
                    r"|\b(?:our|these|all) (?:[\w-]+ )?internships are unpaid\b|\bfrom \$0 to \$0\b(?![.,]\d)", re.I)
REGION = re.compile(r"\b(%s)\b" % "|".join(re.escape(w) for w in sorted([*STATE_BY_NAME, *CITIES], key=len, reverse=True)), re.I)


def pay(text, states=()):
    """'$30–40/hr', '$62–80k/yr', '$1,850/wk', '$5,500/mo' or 'Unpaid' when the posting states pay, else ''.
    Many postings give a range for each region; states says which ones are this posting's."""
    text = re.sub(r"\$[\d.,\s$–-]+(?:million|billion|mm\b|bn?\b)", " ", clean(text), flags=re.I)
    text = re.sub(r"\b((?:pay|salary|wage|hourly|compensation) (?:rate|range): ?)(\d\d\.\d\d ?(?:-|–|—|to) ?)(\d\d\.\d\d)\b", r"\1$\2$\3", text, flags=re.I)      # "Pay Range: 20.70 - 25.30"
    ours, general, covered = ([], []), ([], []), set()             # hourly and yearly amounts

    def add(into, whole, cents, k):
        v = float(whole.replace(",", "") + "." + (cents or "0")) * (1000 if k else 1)
        if 12 <= v <= 90:
            into[0].append(v)
        elif 30000 <= v <= 160000:
            into[1].append(v)

    def look(pattern):
        end = 0
        for m in re.finditer(pattern, text, re.I):
            # "Illinois Range: $36 - $40 Ohio Range: $33 - $37": the words since the last amount say where it applies.
            before, end = re.split(r"[.;!?]\s", text[max(end, m.start() - 200):m.start()])[-1], m.end()
            where = {STATE_BY_NAME.get(w.lower()) or CITIES[w.lower()] for w in REGION.findall(before)}
            if where and states and not where & set(states):
                continue
            into = ours if where and states else general
            covered.update(where)
            if len(m.groups()) > 3:
                add(into, m[1], m[2], m[3] or (m[6] if int(m[1].replace(",", "")) > 90 else None))
                add(into, m[4], m[5], m[6])
            else:
                add(into, m[1], m[2], m[3])

    # In "$25/hour and 40 hours a week" the second number isn't money.
    look(MONEY + JOINER + r"(?:usd\s*)?" + MONEY.replace(r"\$\s?", r"\$?\s?") + r"(?!\.?\d|\s*(?:(?:-|–|to)\s*\d+\s*)?(?:hours|hrs)\b|[- ]?hour (?:work ?)?weeks?\b)")
    if not any(ours + general):
        look(MONEY + r"\s*(?:usd)?\s*(?:(?:/|per|an|a|/\s?per)\s*(?:hr|hour)|hourly)\b")
        look(r"\b(?:hourly|pay rate)\b[^$.]{0,40}" + MONEY)
        look(r"\b(?:rate|pay|wages?|compensation|salary)\s*(?:is|of|:)\s*" + MONEY)
        look(MONEY + r"(?=[^$]{0,200}\bpay type: ?hourly\b)")
    hourly, yearly = ours if any(ours) and covered >= set(states) else (ours[0] + general[0], ours[1] + general[1])

    def show(v):
        return "%.2f" % v if v % 1 else "%d" % v

    if hourly:
        a, b = min(hourly), max(hourly)
        if a == b and re.search(r"\bmaximum\b[^$.]{0,30}\$ ?%s\b" % show(a), text, re.I) and not re.search(r"\bminimum\b[^$.]{0,30}\$", text, re.I):
            return "Up to $%s/hr" % show(a)
        return "$%s/hr" % show(a) if a == b else "$%s–%s/hr" % (show(a), show(b))
    if yearly:
        a, b = round(min(yearly) / 1000), round(max(yearly) / 1000)
        return "$%dk/yr" % a if a == b else "$%d–%dk/yr" % (a, b)
    for unit, short, low, high in (("week", "wk", 400, 4000), ("month", "mo", 1600, 16000)):
        amount = MONEY + r"(?:\s*(?:-|–|—|to|and)\s*" + MONEY.replace(r"\$\s?", r"(?:\$\s?|(?=\d,?\d{3}\b))") + ")?"          # "$1,000-2,000"
        m = (re.search(amount + r"\s*(?:usd)?\s*(?:/|per|an?)\s*%s\b" % unit, text, re.I)
             or re.search(r"(?<!bi[- ])(?<!semi[- ])\b%sly\b(?: [a-z-]+){0,8}:? ?" % unit + amount, text, re.I))
        extra = m and re.search(r"housing|relocat|commut|transit|parking|benefit|allowance|bonus|reimburs|credit", text[max(0, m.start() - 40):m.end() + 40], re.I)
        both = sorted({int(v.replace(",", "")) for v in (m[1], m[4]) if v}) if m else []
        if both and not extra and low <= both[0] and both[-1] <= high:
            return "$%s/%s" % ("–".join("{:,}".format(v) for v in both), short)
    return "Unpaid" if UNPAID.search(text) else ""


# ---------- graduation window ----------

WHEN = (r"((?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?|winter|spring|summer|fall)"
        r"(?:\s+of)?,?\s+20(?:2[6-9]|3[01]))")


# The dates in a text that are about graduating, such as "Spring 2028 graduate".
GRADUATING = re.compile(r"\b(?:graduat\w*|degree)\b[^.;!?]{0,90}?" + WHEN + r"(?:\s*(?:-|–|—|to|and|or|through)\s*" + WHEN + ")?|" + WHEN + r"\s+graduat\w*", re.I)


def graduation(text):
    """'Dec 2027 – Sep 2028', 'Spring 2028', '2027 – 2029', 'Jun 2029 or earlier' or '2027 or later'
    when the posting says when to graduate, else ''."""
    text = clean(text)
    w = re.search(r"earliest graduation date:?\s*" + WHEN + r".{0,20}?latest graduation date:?\s*" + WHEN, text, re.I)      # KPMG
    if w:
        return "%s – %s" % (_when(w[1]), _when(w[2]))
    for m in re.finditer(r"graduat\w*|degree (?:completion|conferr\w*)", text, re.I):
        chunk, before = re.split(r"(?<=[a-z)])[.;!?]\s", text[m.start():m.start() + 170])[0], text[max(0, m.start() - 30):m.start()]
        w = re.search(WHEN + r"\s*(-|–|—|/|to|and|through|thru|or)\s*" + WHEN, chunk, re.I)
        if w:
            more = re.match(r"(?:\s*(?:,|&|\band\b|\bor\b))+\s*(?:between |from )?" + WHEN + r"\s*(?:-|–|—|to|and|through|thru)\s*" + WHEN, chunk[w.end():], re.I)      # "December 2027 – June 2028 and December 2028 – June 2029"
            return "%s %s %s" % (_when(w[1]), "or" if w[2].lower() in ("or", "/") and not more else "–", _when(more[2] if more else w[3]))
        w = re.search(r"(?:" + WHEN + r"|\b(20[23]\d))(?:\s*(?:or|and)\s*(?:later|after|beyond)|,? at the earliest)\b", chunk, re.I) or \
            re.search(r"(?:after|no earlier than|on or after)\s*(?:" + WHEN + r"|(20[23]\d)\b)", chunk, re.I)
        if w:
            return "%s or later" % (_when(w[1]) if w[1] else w[2])
        w = re.search(WHEN + r"(?:\s*(?:or|and) (?:earlier|sooner|before|prior)|,? at the latest)\b", chunk, re.I) or not re.search(r"\bif (?:you(?: are|['’]re)? )?$", before, re.I) and \
            re.match(r"graduat(?:e|ing|ion)(?: date)?(?: of| is)? (?:by|before|prior to|on or before|no later than)(?: the end of)? " + WHEN, chunk, re.I)
        if w:
            return "%s or earlier" % _when(w[1])
        w = re.search(WHEN + r"\s+$", before, re.I)               # "Spring 2028 graduate at", but not "Summer 2027 Graduate Intern"
        if w and re.match(r"graduat(?:ion|es)\b|graduate(?: (?:at|from|of|with|in|who|or)\b|[,.;)])", chunk, re.I):
            return _when(w[1])
        years = sorted(set(re.findall(r"\bgraduating(?: in)? (20[23]\d)\b", chunk, re.I)))
        if len(years) > 1:                                        # "junior (graduating 2029) or senior (graduating 2028)"
            return "%s – %s" % (years[0], years[-1])
        w = re.match(r"graduat(?:e|ing|ion)(?: date)?:?(?: (?:is|in|of|expected))*\s*(?:" + WHEN + r"|(20[23]\d)(?:(?:,\s*20[23]\d)*,?\s*(?:-|–|—|/|to|and|or)\s*(20[23]\d))?(?![\d/]))", chunk, re.I)
        if w:
            return _when(w[1]) if w[1] else w[2] + (" – " + w[3] if w[3] else "")
    return ""


def _when(text):
    word, year = re.sub(r"\bof\b|[.,]", " ", text, flags=re.I).split()
    return "%s %s" % (word.title() if word.lower() in ("winter", "spring", "summer", "fall") else word[:3].title(), year)


FIRST = dict({m: i + 1 for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split())}, Winter=1, Spring=3, Summer=6, Fall=9)
LAST = dict(FIRST, Winter=12, Spring=6, Summer=9, Fall=12)


def graduation_range(window):
    """['2027-12', '2028-09'] from 'Dec 2027 – Sep 2028'. An open end is ''. Seasons are read
    generously, because a "Winter 2027" graduation can be January or December. In "Winter 2027
    or Spring 2028" it is December: students, not people who finished a year before."""
    found, years = re.findall(r"([A-Z][a-z]+) (20\d\d)", window), re.findall(r"20\d\d", window)
    if not years:
        return []
    (word, year), (word2, year2) = (found[0], found[-1]) if found else (("Jan", years[0]), ("Dec", years[-1]))
    first = 12 if word == "Winter" and int(year2) == int(year) + 1 else FIRST[word]
    return ["" if "earlier" in window else "%s-%02d" % (year, first), "" if "later" in window else "%s-%02d" % (year2, LAST[word2])]


# The heading of a list of qualifications, and whether they are only wishes.
QUALIFICATIONS = re.compile(r"(?:^|[.,:;!?])\s*(?:our |the )?(?:(preferred|desired|nice[- ]to[- ]have|bonus)|minimum|basic|required|essential)\b(?: [\w&/-]+){0,4}(?= ?[.,:])", re.I)


def gpa(text):
    """'3.0 or higher' or '3.0 preferred' when the posting gives a GPA, else ''."""
    text, needed, liked = _sentences(text), [], []
    for m in re.finditer(r"\bG\.?P\.?A\b|\bgrade point average\b", text, re.I):
        before = re.split(r"[;•]|\.\s", text[max(0, m.start() - 45):m.start()])[-1]
        after = re.split(r"[;•]|\.\s", text[m.end():m.end() + 70])[0]
        for part in (after, before):
            n = re.search(r"(?<![\d.$])([23]\.\d{1,2})(?![\d.]*\d)", part)
            if n:
                # The words touching the number say whether it is a must: "3.0 (3.5 preferred)" asks for 3.0.
                around = before.split(",")[-1] + " " + part[:n.start()] + " " + re.split(r"[,(\d]", part[n.end():] + (" " + after if part is before else ""))[0]
                wishes = ["", *(h[1] for h in QUALIFICATIONS.finditer(text[:m.start()]))][-1] and not re.search(r"\b(?:must|required)\b", around, re.I)
                (liked if wishes or re.search(r"\b(?:prefer\w*|desired|ideally|recommended|typically|usually|generally|on average)\b", around, re.I) else needed).append(n[1])
                break
    for found, words in ((needed, "or higher"), (liked, "preferred")):
        if found:
            lowest = min(found, key=float)
            return "%s %s" % (lowest[:3] if lowest.endswith("0") and len(lowest) == 4 else lowest, words)
    return ""


# ---------- what else a student wants to know ----------

NUMBERS = {w: i + 1 for i, w in enumerate("one two three four five".split())}
PRESENT = r"(?:on-?site|in[- ]person|in[- ]office|(?:in|at|from) (?:the|our|their|its|an?|your)\b[^.;]{0,40}?\boffices?)"
DAYS = r"\b([1-5]|one|two|three|four|five)(?: ?(?:-|–|to) ?([1-5]|two|three|four|five))? (?:full )?days?"


AT_HOME = re.compile(
    r"\b(?:role|position|intern(?:ship)?|co-?op|placement|job|opportunity|program)s?\b (?:is|are|will be) (?:an? )?(?:fully |100% |entirely |completely )?(?:remote|virtual)(?=\s*(?:[.,;:!()–-]|and\b|for\b|with\b|$)|"
    r" (?:role|position|internship|program|opportunity)\b)(?!-)|\b(?:fully|100%|entirely|completely) remote,? (?:\w+ )?(?:role|position|internship|co-?op|program|opportunity)\b"
    r"|\bthis (?:is|will be) an? (?:(?:fully|100%|paid|full-time|part-time|temporary|summer),? ){0,3}remote,? (?:\w+ )?(?:role|position|internship|co-?op|program|opportunity|job)\b|#LI-Remote\b", re.I)


def setting(text):
    """'On-site', '3 days in the office', 'Hybrid' or 'Remote' when a description says where the work is done, else ''."""
    text = _sentences(text)
    days = [m for pattern in (DAYS + r" (?:a|per|each)? ?week\b[^.;]{0,25}?\b" + PRESENT, PRESENT + r"\b[^.;]{0,70}?" + DAYS.replace("days?", "days?(?: ?(?:a|per|each) ?| ?/ ?)week") + r"\b",
                              DAYS + r" in (?:the )?office\b", DAYS + r"/week,? " + PRESENT)
            for m in re.finditer(pattern, text, re.I) if not re.search(r"\b(?:remote\w*|home|some|select|may)\b", m[0], re.I)]
    if days:
        m = min(days, key=lambda m: m.start())
        low, high = (NUMBERS.get((n or "").lower()) or int(n or 0) for n in m.groups())
        if low == 5:
            return "On-site"
        return "%s day%s in the office" % ("%d–%d" % (low, high) if high else low, "" if low == 1 and not high else "s")
    said = re.search(r"\b(?:format|(?:work|remote|location) (?:arrangement|model|type|setting|format)|workplace(?: type)?):? (on-?site|in[- ]person|fully remote|remote)\b(?![\w /,-]*\bhybrid)", text, re.I)
    if AT_HOME.search(text) or said and "remote" in said[1].lower():
        return "Remote"
    if re.search(r"#LI-Hybrid\b", text, re.I) or any(
            re.search(r"\bhybrid\b", said, re.I) and not re.search(r"\b(?:remote (?:and|or) hybrid|hybrid (?:and|or) remote|some|may be|select|cloud|vehicles?)\b", said, re.I) for said in re.split(r"[.!?]", text)):
        return "Hybrid"
    if re.search(r"#LI-Onsite\b|\b(?:role|position|internship|job)\b (?:is|will be) (?:fully |100% )?(?:on-?site|in[- ]person)\b"
                 r"|\bthis is an? (?:fully |100% )?(?:on-?site|in[- ]person) (?:role|position|internship|job)\b|\bfully (?:on-?site|in[- ]person)\b(?! may)", text, re.I) and not re.search(
            r"\bsome\b[^.]{0,60}\bfully in-person", text, re.I) or said:
        return "On-site"
    return ""


def anywhere(text):
    """Whether it can be done from home, wherever in the country that is, in the posting's own words."""
    return bool(re.search(r"\b(?:remote(?:ly)?|work(?:ing)?|based|live|living|located|location|reside)\b[^.;]{0,60}\banywhere (?:in|within|across) the (?:contiguous |continental )?(?:U\.? ?S\.?(?: ?A\b)?(?!\w)|United States|country\b)", _sentences(text), re.I))


NATIONWIDE = re.compile(
    r"(?=.*(?:\b(?:united states|usa?|nationwide)\b|\bu\.s\.))(?:[\s,;:/|()–—-]|\bu\.s\.(?:a\.)?|\b(?:united states(?: of america)?|usa?|nationwide|(?:fully |100% )?remote(?:ly)?|virtual"
    r"|work[ -]?(?:from|at|@)[ -]?home|home|office|based|any ?where|any|locations?|states?|city|in|within|the|all|only|employees?|workers?|positions?|flexible)\b)+", re.I)


def nationwide(place):
    """Whether a list's own place names the whole country and nothing smaller, such as "US - Remote (Any Location)" or "United States"."""
    return bool(NATIONWIDE.fullmatch(clean(place)))


_IN_THE_US = r"(?:any|(?:the )?(?:contiguous |continental )?(?:U\.? ?S\b|USA\b|United States))"
TIED = re.compile(
    r"\b(?:resid\w+|live|living|located|based|hir(?:e|es|ing)|remote\w*|available|open|eligible)\b.{0,80}\b(?:following|these|those|approved|eligible|certain|select(?:ed)?|specific|listed) (?:U\.?S\.? |\w+ )?"
    r"(?:states|locations|cities|areas|regions)\b|\b(?:approved|eligible|listed) states\b"
    r"|\bcommut(?:able|e|ing)\b|\b(?:\d+|an?)[ -]?(?:miles?|hours?|minutes?)\b.{0,30}\b(?:from|of|to) (?:the|our|an?|one of)\b.{0,30}\b(?:office|headquarters|location|campus|site)\b"
    r"|\b(?:must|should|only|required to|needs? to|have to|candidates?|applicants?|residents?|open to|preference)\b.{0,60}\b(?:resid(?:e|es|ing|ents?)|live|living|located|based)\b.{0,30}\b(?:in|within|near|of) (?!" + _IN_THE_US + ")", re.I)


def tied(text):
    """Whether a remote job is only for people in some states or near an office after all. What it pays in which state doesn't count."""
    return any(TIED.search(s) and not re.search(r"\b(?:pay|paid|salary|compensation|wages?|range|rate|benefits)\b|\$", s, re.I) for s in re.split(r"(?<=[.;!?])\s+|\n+", _sentences(text)))


_N = r"(\d\d?(?:\.\d+)?)"
_RANGE = _N + r"(?: ?(?:-|–|to) ?" + _N + r")?"
WEEKLY = re.compile(
    r"(?<![\d./$])" + _RANGE + r"\+?(?: ?(?:hours|hrs)(?: (?:a|per|each) |/)week\b| ?(?:hours|hrs) weekly\b|[- ]hours?[- ]per[- ]week\b|[- ]hour (?:work[- ]?)?week\b)"
    r"|\bhours per week:? " + _RANGE + r"(?![\d.]| ?(?:hours|hrs))|\bmon(?:day)?s?\b[^.;()]{0,30}\(~?" + _RANGE + r" (?:hours|hrs)\)", re.I)
FULL_TIME = re.compile(
    r"\bfull[- ]time,? (?:(?:paid|summer|winter|spring|fall|temporary|seasonal|hourly|in-person|on-?site|hybrid|\d+[- ]week),? ){0,3}(?:internships?|interns?|co-?ops?|schedule)\b"
    r"|\b(?:internships?|co-?ops?|interns|programs?|schedule|(?:job|employment|time|position) type|assignment category)\b:?,? (?:(?:is|are|will be|work) )?(?:an? )?(?:(?:paid|seasonal|temporary|summer),? )*"
    r"full[- ]time\b(?! (?:offers?|employ|opportunit|hires?|associates?|positions?|roles?|jobs?|staff|conversion|analyst))", re.I)
PART_TIME = re.compile(r"\bpart[- ]time (?:\w+ )?(?:intern(?:ship)?|co-?op|position|role|job)\b|\b(?:employment|time|position|job) type:?,? part[- ]time\b", re.I)
NOT_HOURS = re.compile(r"\bbenefit|\beligib|\bovertime\b|\b(?:exceed|more than|beyond)\b", re.I)         # about something other than the internship's own hours


def hours(text):
    """'20 hours a week', '20–40 hours a week', '20+ hours a week', 'Full-time', 'Part-time', 'Full-time or part-time' or 'Year-round', else ''."""
    text = re.sub(r"(\d) 1/2(?= (?:hours|hrs))", r"\1.5", _sentences(text))
    if re.search(r"\byear[- ]round (?:[\w-]+ ){0,2}(?:intern|co-?op|position|role)|\b(?:intern\w*|program)\b[^.;]{0,80}\b(?:up to|for) (?:one|a|1) (?:full )?year\b", text, re.I):
        return "Year-round"
    exact, bounds, span = {}, {}, lambda said: float(said.split("–")[-1]) - float(said.split("–")[0])
    for m in WEEKLY.finditer(text):
        before, low, *more = text[max(0, m.start() - 60):m.start()], *(n for n in m.groups() if n)
        high = more[0] if more else low
        if NOT_HOURS.search(before + text[m.end():m.end() + 40]) or not 8 <= float(low) <= float(high) <= 60:
            continue
        bound = re.search(r"\b(?:(at least|minimum(?: of)?|no (?:less|fewer) than)|up to)(?: approximately)? ?$", before, re.I) if low == high else None
        (bounds if bound else exact)[(low + "+" if bound[1] else "Up to " + low) if bound else low if low == high else low + "–" + high] = float(low)
    if exact and (len(exact) == 1 or all(low < 30 for low in exact.values())):
        return max(exact, key=span) + " hours a week"          # "20" in a table and "10 to 20" in the text: the range says more
    if not exact and len(bounds) == 1:
        return next(iter(bounds)) + " hours a week"
    full, part = (any(not NOT_HOURS.search(text[max(0, m.start() - 60):m.end() + 40]) for m in kind.finditer(text)) for kind in (FULL_TIME, PART_TIME))
    if exact:                                                  # different hours at different times
        return ""
    if re.search(r"\bfull[- ]time (?:or|and|/|&) part[- ]time\b|\bpart[- ]time (?:or|and|/|&) full[- ]time\b|\bfull[- ]time: [^:]{0,80}\bpart[- ]time: ", text, re.I):
        return "Full-time or part-time"
    if part and not re.search(r"\bfull[- ]time\b|\b(?:for|to) part[- ]time roles\b", text, re.I):
        return "Part-time"
    return "Full-time" if full and not re.search(r"\bpart[- ]time\b", text, re.I) else ""


def visa(text):
    """'US citizens only', 'US citizens and permanent residents only' or 'No visa sponsorship' when a description says so, else ''."""
    said = re.findall(r"[^.!?;]+", _sentences(text))
    for s in said:
        if re.search(r"\b(?:must|require[sd]?|required to|only)\b", s, re.I) and re.search(r"\b(?:US|United States) citizen", s, re.I) and not re.search(
                r"\bor (?:otherwise |be |are |legally )*(?:authori[sz]|eligib|permitted)|\bvisa holders?\b|\bprefer|\bnational origin|\bnot (?:required|necessary)", s, re.I):
            return "US citizens and permanent residents only" if re.search(r"\bpermanent resident|\bgreen card", s, re.I) else "US citizens only"
    refused = r"\b(?:not?|unable|without|cannot|nor)\b|n['’]t\b"
    lasting = r"\b(?:indefinite|permanent|unrestricted) (?:right|authori[sz]ation|eligibility) to work\b|\bpermanently authori[sz]ed to work\b|\bauthori[sz]\w+ to work\b[^,]{0,40}\b(?:indefinitely|permanently|(?:indefinite|permanent|unrestricted) basis)\b"
    return "No visa sponsorship" if any(re.search(r"\bsponsor(?:ship|ing)?\b", s, re.I) and re.search(refused, s, re.I) or re.search(lasting, s, re.I) for s in said) else ""


YEARS = r"(freshm[ae]n|sophomores?|juniors?|seniors?)"
NTH = {"first": "first-year", "1st": "first-year", "second": "sophomore", "2nd": "sophomore", "third": "junior", "3rd": "junior", "fourth": "senior", "4th": "senior"}
STUDYING = re.compile(r"\b(?:pursu|enrol|working to|in progress|in the process|progress to|completing|candidates? for|students?\b|undergraduates?\b|freshm|sophomore|juniors?\b|rising\b|class of|expected|anticipated|graduating)", re.I)


def standing(text):
    """'Rising senior', 'Junior or senior', 'Sophomore or above', '90 credits or more' or 'Graduates' when only some may apply, else ''."""
    whole = _sentences(text)
    one = lambda word: {"freshmen": "freshman"}.get(word.lower(), re.sub(r"s$", "", word.lower()))
    for text in (re.sub(r"\s*\([^()]*\)", "", whole), whole):                   # "rising junior (graduating 2029) or senior"
        for pattern in (r"\b(?P<rising>rising) " + YEARS + r"(?: ?(?:/|or|and|and/or) ?(?:an? )?(?:rising )?" + YEARS + r")?\b",
                        r"\b" + YEARS + r" ?(?:/|or|and|and/or) ?(?:an? )?" + YEARS + r"\b(?! (?:level|staff|courses|colleagues|leaders|management))",
                        r"\b(?:must be|currently|are) an? (?:undergraduate |college )?" + YEARS + r"\b(?: in (?:college|university)|,| standing| working| pursuing)"):
            for m in re.finditer(pattern, text, re.I):
                sentence = re.split(r"[.!?;]\s", text[max(0, m.start() - 90):m.start()])[-1] + re.split(r"[.!?;]", text[m.start():m.end() + 60])[0]
                if re.match(r" (?:do|also) qualify\b", text[m.end():], re.I):        # "two years of college (rising juniors do qualify)"
                    continue
                if re.search(r"\bmust\b", sentence, re.I) or not re.search(r"\bprefer|\bideal|\bcolleagues|\bbetween senior", sentence, re.I):
                    rising, names = "rising" in m.groupdict(), [one(w) for w in m.groups() if w and w.lower() != "rising"]
                    if not rising and re.match(r"\)?,? or (?:an? )?graduate\b", text[m.end():], re.I):
                        return "%s or above" % names[0].capitalize()
                    return ("rising " if rising else "").capitalize() + (" or ".join(names) if rising else " or ".join(names).capitalize())
        m = re.search(r"\b(sophomore|junior) (?:standing|status) or (?:higher|above)\b|\b(?:at least|(?:at a )?minimum(?: of)?),? (?:an? )?(sophomore|junior) (?:standing|status)\b|\b(sophomore|junior)s? (?:and|or) (?:above|higher)\b", text, re.I)
        if m:
            return "%s or above" % next(filter(None, m.groups())).capitalize()
    m = re.search(r"\ban? (sophomore|junior|senior) or (?:an? )?(?:recent |new |college )+graduate\b", whole, re.I)
    if m:
        return "%s or recent graduate" % m[1].capitalize()
    m = re.search(r"(?<!prefer)\b(in|entering) (?:(?:your|their|the) )?(%s)(?:[- ]year)?(?: or |/)(%s)[- ]year\b(?= (?:at an?|in|of) (?!the (?:job|role))|[.,;)]| (?:student|undergrad))" % ("|".join(NTH), "|".join(NTH)), whole, re.I)
    if m and not re.search(r"\bprefer\w*\b[^.;]{0,20}$", whole[max(0, m.start() - 30):m.start()], re.I):      # "In 1st or 2nd year at a 4-year institution"
        return ("rising " * (m[1].lower() == "entering") + "%s or %s" % (NTH[m[2].lower()], NTH[m[3].lower()])).capitalize()
    if not STUDYING.search(whole) and re.search(r"\b(?:at a minimum|must have|have (?:earned|completed))\b[^.;]{0,30}\b(?:bachelor|master)\S* degree\b|\b(?:bachelor|master)\S* degree\b[^.;]{0,60}\b(?:is )?required\b", whole, re.I):
        return "Graduates"
    m = re.search(r"\b(\d\d\d?)\+? (?:or more )?(?:(?:semester|college|total|earned) )*credits?(?: hours)?(?: or more)? (?:completed|earned)\b"
                  r"|\b(?:completed|completion of|earned)(?: a minimum of| at least)? (\d\d\d?)\+? (?:or more )?(?:(?:semester|college|total|earned) )*credits?\b", whole, re.I)
    credits = int(m[1] or m[2]) if m else 0
    return "%d credits or more" % credits if 30 <= credits <= 120 and not re.search(r"^[^.;]{0,30}\b(?:accounting|by|before)\b", whole[m.end():m.end() + 40], re.I) else ""


# ---------- deadline ----------

MONTHS = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
DAY = r"((?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*)\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(20\d\d)|(\d{1,2})/(\d{1,2})/(20\d\d|\d\d)\b"
DUE = (r"(?:applications?\b[^.;]{0,70}?\b(?:due|by|deadline|clos\w+|until|before|through)|apply\b[^.;]{0,25}?\b(?:by|before|no later than)"
       r"|deadline(?: to apply| for applications?)?|(?:posting|requisition|window)\b[^.;]{0,40}?\bclos\w+)\b[^.;]{0,30}?")


def _days(text):
    """Every full date in a text, as YYYY-MM-DD."""
    for m in re.finditer(DAY, text, re.I):
        try:
            yield (date(int(m[3]), MONTHS[m[1][:3].lower()], int(m[2])) if m[1] else date(int(m[6]) % 100 + 2000, int(m[4]), int(m[5]))).isoformat()
        except ValueError:
            pass


def deadline(text):
    """YYYY-MM-DD when a description says when applications close, else ''. The last date counts when there
    are several, and one that is only for priority doesn't close anything."""
    text, found = clean(text), []
    for m in re.finditer(DUE + "(?:" + DAY + ")", text, re.I):
        after = re.split(r"[.;!?](?:\s|$)", text[m.end():m.end() + 80])[0]
        sentence = re.split(r"[.;!?]\s", text[max(0, m.start() - 60):m.start()])[-1] + m[0] + after
        if not re.search(r"\bpriority\b|\b(?:first|full|early|best) consideration|\breview\w*\b[^.;]{0,30}\bbeg[iau]n", sentence, re.I):
            found += _days(m[0] + (after if re.search(r"\bexten(?:ded|sion)\b", sentence, re.I) else ""))
    return max(found, default="")
