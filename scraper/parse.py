"""Turns raw job-board text into the few facts the site shows.

Everything here is a pure function, so it can be tested without a network.
"""
import html
import re
from datetime import date

# ---------- is this an accounting internship? ----------

INTERN = re.compile(
    r"\b(interns?|internships?|co-?ops?|externs?|externships?|summer analyst"
    r"|summer leadership|leadership (?:program|academy))\b", re.I)
ACCOUNTING = re.compile(
    r"\b(accounting|accountants?|tax|taxation|audit(?:ing|or|ors)?|assurance|bookkeep\w*|controllers?(?:hip)?"
    r"|sox|financial reporting|accounts (?:payable|receivable)|cpa|salt|general ledger)\b", re.I)
# Words that count at an accounting firm but would be too broad anywhere else.
FIRM_ONLY = re.compile(
    r"\b(advisory|risk|transactions?|valuations?|forensics?|deals?|outsourc\w*|client accounting|cas|caas"
    r"|family office|summer leadership|leadership (?:program|academy))\b", re.I)
TECH = re.compile(r"\b(technology|tech|cyber\w*|software|data|digital|it|ai|erp|crm)\b", re.I)
NOT_ACCOUNTING = re.compile(
    r"\b((?:software|quality|product|security|information|mission|safety|supplier|software quality) assurance"
    r"|(?:process|quality|safety|security|supplier|energy|clinical)(?: \w+)? audit\w*"
    r"|assurance (?:engineer|technician)\w*|air traffic|flight controls?|(?:motion|process|quality|network|embedded) control(?:s|ler|lers)"
    r"|human resources|recruit\w*|talent acquisition|marketing|legal|law clerk|software engineer\w*)\b", re.I)
NOT_INTERN = re.compile(
    r"\b(senior|sr\.?|manager|director|supervisor|partner|principal|lead|experienced|vice president|vp|recruiter"
    r"|coordinator|internal audit (?:associate|analyst)|new grad(?:uate)?|full[- ]time (?:associate|analyst|staff)|associate)\b", re.I)
LAW_STUDENT = re.compile(r"\b(?:JD|J\.D\.?|LLM|LL\.M\.?|law)(?!\w)", re.I)      # "Boston - Tax JD - Intern"
REALLY_INTERN = re.compile(r"\b(interns?|internships?|co-?ops?|externs?|externships?|summer leadership)\b", re.I)


def is_match(title, kind):
    """True when a title is an accounting internship. kind is 'firm' or 'company'."""
    title = clean(title)
    if not INTERN.search(title):
        return False
    if NOT_INTERN.search(title) and not REALLY_INTERN.search(title):
        return False
    if re.search(r"\b(manager|director|recruiter|coordinator|supervisor|returnship)\b", title, re.I):
        return False
    if LAW_STUDENT.search(title):
        return False
    # Take the misleading phrases out first: "Software Assurance" goes,
    # but "Tax and Software Assurance" still matches on "Tax".
    rest = NOT_ACCOUNTING.sub(" ", title)
    if kind == "company":              # outside accounting firms, "assurance" means testing products or software
        rest = re.sub(r"\bassurance\b", " ", rest, flags=re.I)
    if ACCOUNTING.search(rest):
        return True
    return kind == "firm" and bool(FIRM_ONLY.search(rest)) and not TECH.search(title)


def fields(title):
    """Which kinds of accounting work a title names."""
    title = NOT_ACCOUNTING.sub(" ", clean(title))
    out = []
    if re.search(r"\b(tax|taxation|salt)\b", title, re.I):
        out.append("Tax")
    if re.search(r"\b(audit\w*|assurance|sox)\b", title, re.I):
        out.append("Audit")
    if re.search(r"\b(accounting|accountants?|bookkeep\w*|controllers?(?:hip)?|financial reporting"
                 r"|accounts (?:payable|receivable)|general ledger|cas|caas|outsourc\w*|family office)\b", title, re.I):
        # "Public accounting" in a tax or audit title says who is hiring, not what the work is.
        if not (out and re.search(r"public accounting", title, re.I)):
            out.append("Accounting")
    if re.search(r"\b(advisory|risk|transactions?|valuations?|forensics?|deals?)\b", title, re.I):
        out.append("Advisory")
    return out or ["Accounting"]


# ---------- text ----------

def clean(text):
    """Plain single-line text from possibly escaped HTML."""
    text = html.unescape(html.unescape(str(text or "")))
    text = re.sub(r"<(?:br|/p|/li|/div|/h\d)[^>]*>", " \n ", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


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
    return found


def seasons(title, description=""):
    """['Summer 2027', 'Winter 2028'], or ['2027'] when only a year is given."""
    title = clean(title)
    found = _seasons(title)
    if not found and description:
        found = _described_seasons(clean(description))
    years = sorted(set(re.findall(r"\b20(?:2[5-9]|3\d)\b", title)))
    words = {w.title().replace("Autumn", "Fall") for w in re.findall(r"\b" + SEASON + r"\b", title, re.I)}
    if not _seasons(title) and len(years) == 1 and words:      # "2027 NextGen Summer Internship"
        found = {(w, int(years[0])) for w in words}
    if found:
        return ["%s %d" % s for s in sorted(found, key=lambda s: (s[1], ORDER[s[0]]))]
    return years[:2]


def _described_seasons(text):
    """The season a description gives, when it is clear about it."""
    found = set()
    for m in re.finditer(SEASON + r"(?:\s+of)?,?\s+20\d\d", text, re.I):
        before = re.split(r"[.;!?]\s", text[max(0, m.start() - 70):m.start()])[-1]
        around = before + re.split(r"[.;!?]", text[m.start():m.end() + 25])[0]
        if not re.search(r"graduat|degree|class of|complet|full[- ]time|start date", around, re.I):
            found |= _seasons(re.sub(r"\s+of\s+", " ", m[0]))
    if not found:
        months = r"\b(%s)\b[^.;]{0,24}?(?:-|–|—|\bto\b|\bthrough\b|\buntil\b|\band\b)\s*(?:early|mid|late)?[- ]?(?:%s)\b[^.;]{0,8}?(20\d\d)"
        for name, first, last in (("Summer", "may|june", "july|august"), ("Winter", "january", "march|april")):
            for m in re.finditer(months % (first, last), text, re.I):
                found.add((name, int(m[2])))
    return found if len(found) <= 2 else set()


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
}
US = re.compile(r"\b(united states(?: of america)?|usa|u\.s\.a?\.?|us)\b", re.I)
ABROAD = re.compile(
    r"\b(canada|ontario|quebec|québec|alberta|british columbia|manitoba|saskatchewan|nova scotia|new brunswick|toronto|montreal|calgary|vancouver|winnipeg"
    r"|united kingdom|england|scotland|london|ireland|dublin|india|bangalore|bengaluru|hyderabad|mumbai|pune|gurgaon|chennai|noida"
    r"|philippines|manila|mexico(?! city, mo)|brazil|germany|france|spain|italy|poland|netherlands|belgium|switzerland|luxembourg|austria|sweden|denmark|norway"
    r"|china|shanghai|beijing|hong kong|singapore|malaysia|japan|tokyo|korea|taiwan|thailand|vietnam|indonesia|australia|sydney|melbourne|new zealand"
    r"|israel|uae|dubai|saudi arabia|south africa|egypt|nigeria|kenya|cayman islands|bermuda|costa rica|colombia|argentina|chile|hungary|romania|czech\w*|portugal|turkey|pakistan)\b", re.I)


def city_in_title(title, cities=None):
    """('Lansing, MI', 'MI') from 'Audit/Tax Internship Lansing (2027)'."""
    known = dict(CITIES, **{k.lower(): v for k, v in (cities or {}).items()})
    for city in sorted(known, key=len, reverse=True):
        if re.search(r"\b%s\b" % re.escape(city), clean(title), re.I):
            return "%s, %s" % (city.title(), known[city]), known[city]
    return "", ""


def place(text, cities=None):
    """('Boston, MA', 'MA') from any of the ways job boards write a location.

    cities maps a board's own bare city names to states, for boards that
    write only 'Wakefield'.
    """
    if cities and clean(text) in cities:
        return "%s, %s" % (clean(text), cities[clean(text)]), cities[clean(text)]
    raw = clean(text)
    text = re.sub(r"\s*\([^)]*\)\s*$", "", raw)
    text = re.sub(r"^([^,]+?)\s+([A-Z]{2})\s+(USA?)$", r"\1, \2, \3", text)      # "Chicago IL USA"
    text = re.sub(r"^USA?\s+([A-Z]{2})\s+(.+)$", r"\2, \1", text)                    # "US TX Austin"
    text = re.sub(r"^USA?-[A-Z]+\s+(.+?)\s+([A-Z]{2})-.*$", r"\1, \2", text)       # "USA-CORP Westmont IL-Westmont - 700 Oakmont"
    if not text or re.fullmatch(r"\d+ locations?", text, re.I):
        return "", ""
    if re.search(r"\bnew mexico\b", text, re.I) is None and ABROAD.search(text) and not _state_in(text):
        return text, "XX"
    state = _state_in(text)
    if re.search(r"\b(remote|virtual|work from home)\b", text, re.I):
        return ("Remote, " + state if state else "Remote"), state
    city = _city_in(text, state)
    if not state and city.lower() in CITIES:
        state = CITIES[city.lower()]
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
    return [p.strip() for p in re.split(r"\s*[,;|/>_]\s*|\s+[-–]\s+|(?<=\b[A-Z]{2})-|-(?=[A-Z]{2}\b)|(?<=USA)-|(?<=US)-", text) if p.strip()]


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
    m = re.search(r"\b([A-Z]{2})(?:\s+\d{5}(?:-\d{4})?)?(?:,?\s+(?:USA?|United States.*))?$", text)
    if m and m[1] in STATES:
        return m[1]
    return ""


def _city_in(text, state):
    skip_state = True
    for p in _parts(text):
        low = p.lower()
        if p in STATES or US.fullmatch(p) or re.fullmatch(r"\d+", p):
            continue
        if state and STATE_BY_NAME.get(low) == state and skip_state and _parts(text).count(p) == 1:
            # "New York" on its own is the city; "Texas, Dallas" is state then city.
            if not (low in CITIES and all(q == p or q in STATES or US.fullmatch(q) or STATE_BY_NAME.get(q.lower()) for q in _parts(text))):
                continue
        p = re.sub(r"\s+(?:office|hq|headquarters|campus)$", "", p, flags=re.I)
        p = re.sub(r"\s+[A-Z]{2}(?:\s+\d{5})?$", "", p)
        p = re.sub(r"\s*-\s*\d+\s.*$", "", p)            # "New York City-66 Hudson Blvd"
        if p.split("-")[0].strip().lower() in CITIES:      # "Chicago-Riverside Plaza"
            p = p.split("-")[0].strip()
        elif not state:                                    # "Denver Tech Center"
            p = next((c.title() for c in CITIES if low.startswith(c + " ")), p)
        return p.title() if p.isupper() or p.islower() else p
    return ""


# ---------- pay ----------

MONEY = r"\$\s?(\d{1,3}(?:,\d{3})+|\d{1,6})(?:\.(\d{1,2}))?\s*(k\b)?"


def pay(text):
    """'$30–40/hr' or '$62–80k/yr' when the posting states pay, else ''."""
    text = clean(text)
    hourly, yearly = [], []

    def add(whole, cents, k):
        v = float(whole.replace(",", "") + "." + (cents or "0")) * (1000 if k else 1)
        if 12 <= v <= 90:
            hourly.append(v)
        elif 30000 <= v <= 160000:
            yearly.append(v)

    joiner = r"\s*(?:usd|/\s?hr|/\s?hour|per hour|an hour|hourly)?\s*(?:-|–|—|to|and)\s*"
    text = re.sub(r"\$[\d.,\s$–-]+(?:million|billion|mm\b|bn?\b)", " ", text, flags=re.I)
    for m in re.finditer(MONEY + joiner + r"(?:usd\s*)?" + MONEY.replace(r"\$\s?", r"\$?\s?"), text, re.I):
        add(m[1], m[2], m[3] or (m[6] if int(m[1].replace(",", "")) > 90 else None))
        add(m[4], m[5], m[6])
    if not hourly and not yearly:
        for m in re.finditer(MONEY + r"\s*(?:usd)?\s*(?:/|per|an|a)\s*(?:hr|hour)\b", text, re.I):
            add(m[1], m[2], m[3])
        for m in re.finditer(r"\bhourly\b[^$.]{0,40}" + MONEY, text, re.I):
            add(m[1], m[2], m[3])

    def show(v):
        return "%.2f" % v if v % 1 else "%d" % v

    if hourly:
        a, b = min(hourly), max(hourly)
        return "$%s/hr" % show(a) if a == b else "$%s–%s/hr" % (show(a), show(b))
    if yearly:
        a, b = round(min(yearly) / 1000), round(max(yearly) / 1000)
        return "$%dk/yr" % a if a == b else "$%d–%dk/yr" % (a, b)
    return ""


# ---------- graduation window ----------

WHEN = (r"((?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?|winter|spring|summer|fall)"
        r"(?:\s+of)?,?\s+20(?:2[6-9]|3[01]))")


def graduation(text):
    """'Dec 2027 – Sep 2028' when the posting states a graduation window, else ''."""
    text = clean(text)
    for m in re.finditer(r"graduat\w*|degree (?:completion|conferr\w*)", text, re.I):
        chunk = re.split(r"(?<=[a-z)])[.;!?]\s", text[m.start():m.start() + 170])[0]
        w = re.search(WHEN + r"\s*(-|–|—|to|and|through|thru|or)\s*" + WHEN, chunk, re.I)
        if w:
            return "%s %s %s" % (_when(w[1]), "or" if w[2].lower() == "or" else "–", _when(w[3]))
        w = re.search(WHEN + r"\s*(?:or|and)\s*(later|after|beyond)", chunk, re.I) or \
            re.search(r"(?:after|no earlier than|on or after)\s*" + WHEN, chunk, re.I)
        if w:
            return "%s or later" % _when(w[1])
    return ""


def _when(text):
    word, year = re.sub(r"\bof\b|[.,]", " ", text, flags=re.I).split()
    return "%s %s" % (word.title() if word.lower() in ("winter", "spring", "summer", "fall") else word[:3].title(), year)


# ---------- deadline ----------

MONTHS = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
DAY = r"((?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*)\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(20\d\d)|(\d{1,2})/(\d{1,2})/(20\d\d|\d\d)\b"
DUE = (r"(?:applications?\b[^.;]{0,70}?\b(?:due|by|deadline|clos\w+|until|before|through)|apply\b[^.;]{0,25}?\b(?:by|before|no later than)"
       r"|deadline(?: to apply| for applications?)?|(?:posting|requisition|window)\b[^.;]{0,40}?\bclos\w+)\b[^.;]{0,30}?")


def deadline(text):
    """YYYY-MM-DD when a description says when applications close, else ''."""
    m = re.search(DUE + "(?:" + DAY + ")", clean(text), re.I)
    if not m:
        return ""
    try:
        if m[1]:
            return date(int(m[3]), MONTHS[m[1][:3].lower()], int(m[2])).isoformat()
        return date(int(m[6]) % 100 + 2000, int(m[4]), int(m[5])).isoformat()
    except ValueError:
        return ""
