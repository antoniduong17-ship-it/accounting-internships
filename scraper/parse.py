"""Turns raw job-board text into the few facts the site shows.

Everything here is a pure function, so it can be tested without a network.
"""
import html
import re
from datetime import date, timedelta

# ---------- is this an accounting internship? ----------

INTERN = re.compile(
    r"\b(interns?|internships?|co-?ops?|externs?|externships?|summer analyst"
    r"|summer leadership|leadership (?:program|academy)|college aides?|student (?:trainee|cooperative)s?)\b", re.I)      # the last three are New York City's and federal
ACCOUNTING = re.compile(
    r"\b(accounting|accountants?|tax|taxation|audit(?:ing|or|ors)?|assurance|bookkeep\w*|controllers?(?:hip)?"
    r"|sox|internal controls?|financial reporting|accounts (?:payable|receivable)|a/?p[/ ]a/?r|cpa|salt|general ledger|transfer pricing"
    r"|internal revenue agent)\b", re.I)
# Words that count at an accounting firm but would be too broad anywhere else.
FIRM_ONLY = re.compile(
    r"\b(advisory|risk|transactions?|valuations?|forensics?|deals?|outsourc\w*|client accounting|cas|caas"
    r"|due diligence|family office|summer leadership|leadership (?:program|academy))\b", re.I)
TECH = re.compile(r"\b(technology|tech|cyber\w*|software|data|digital|it|ai|erp|crm)\b", re.I)
NOT_ACCOUNTING = re.compile(
    r"\b((?:software|quality|product|security|information|mission|safety|supplier|software quality) assurance"
    r"|(?:process|quality|safety|security|supplier|energy|clinical)(?: \w+)? audit\w*|audit(?:s|ing)? (?:&|and) inspections?"
    r"|assurance (?:engineer|technician)\w*|air traffic|flight controls?|(?:motion|process|quality|network|embedded) control(?:s|ler|lers)"
    r"|human resources|recruit\w*|talent acquisition|marketing|legal|law clerk|software engineer\w*)\b", re.I)
NOT_INTERN = re.compile(
    r"\b(senior|sr\.?|manager|director|supervisor|partner|principal|lead|experienced|vice president|vp|recruiter"
    r"|coordinator|internal audit (?:associate|analyst)|new grad(?:uate)?|full[- ]time (?:associate|analyst|staff)|associate)\b", re.I)
LAW_STUDENT = re.compile(r"\b(?:JD|J\.D\.?|LLM|LL\.M\.?|law)(?!\w)", re.I)      # "Boston - Tax JD - Intern"
REALLY_INTERN = re.compile(r"\b(interns?|internships?|co-?ops?|externs?|externships?|summer leadership|college aides?|student (?:trainee|cooperative)s?)\b", re.I)


FINANCE = re.compile(r"\b(financ(?:e|ial)|fp&a|treasury|payroll|fiscal|budget\w*|fund (?:administration|operations|services))\b", re.I)
NOT_FINANCE = re.compile(
    r"\b(engineer\w*|software|developer|data|quant\w*|sales|marketing|legal|wealth|advis\w+|planning|planner|representative"
    r"|investment bank\w*|institutions|trading|trader|equity research|product|design\w*|mba|ph\.?d)\b", re.I)


def is_internship(title):
    if not INTERN.search(title) or LAW_STUDENT.search(title):
        return False
    if NOT_INTERN.search(title) and not REALLY_INTERN.search(title):
        return False
    return not re.search(r"\b(manager|director|recruiter|coordinator|supervisor|returnship)\b", title, re.I)


def is_match(title, kind):
    """True when a title is an accounting internship. kind is 'firm' or 'company'."""
    title = clean(title)
    if not is_internship(title):
        return False
    # Take the misleading phrases out first: "Software Assurance" goes,
    # but "Tax and Software Assurance" still matches on "Tax".
    rest = NOT_ACCOUNTING.sub(" ", title)
    if kind == "company":              # outside accounting firms, "assurance" means testing products or software
        rest = re.sub(r"\bassurance\b", " ", rest, flags=re.I)
    if ACCOUNTING.search(rest):
        return True
    return kind == "firm" and bool(FIRM_ONLY.search(rest)) and not TECH.search(title)


def topic(title, kind):
    """'accounting'; 'finance' for a finance internship; 'plain' for an accounting
    firm's "Summer 2028 Internship", which doesn't say what in; or ''. The last
    two are only listed when the posting asks for accounting students."""
    if is_match(title, kind):
        return "accounting"
    title = clean(title)
    if not is_internship(title):
        return ""
    if kind == "firm" and not PLAIN.sub("", title):
        return "plain"
    return "finance" if FINANCE.search(title) and not NOT_FINANCE.search(title) else ""


ACCOUNTING_WORK = (r"journal entr(?:y|ies)", r"(?:month|quarter|year)[- ]?end clos\w+|financial close", r"reconcil(?:e|iation)s?", r"general ledger",
                   r"accounts? (?:payable|receivable)", r"accruals?", r"gaap", r"tax (?:returns?|filings?|compliance|provisions?)",
                   r"financial statements?", r"sox|internal controls?", r"fund accounting|net asset values?",
                   r"cost accounting|standard cost\w*|inventory valuations?|purchase price variances?")


def _sentences(text):
    """Plain text in which a line or bullet without a full stop still ends there, unless it is only a few words long."""
    text = html.unescape(html.unescape(str(text or "")))
    ends = r"</?(?:p|li|div|h\d|tr|td|ul|ol)\b[^>]*>|<br[^>]*>"
    lines = [clean(line) for line in (re.split(ends, text, flags=re.I) if re.search(ends, text, re.I) else text.split("\n"))]
    return " ".join(line if re.search(r"[.;:,!?]$", line) else line + (", " if len(line.split()) < 6 else ". ") for line in lines if line)


def wants_accounting(text):
    """True when a description names accounting as something to be studying, or the work is plainly accounting."""
    text = re.sub(r"\b(?:e\.g|i\.e)\.", "such as", _sentences(text), flags=re.I)        # those dots don't end the sentence
    if sum(bool(re.search(r"\b(?:%s)\b" % work, text, re.I)) for work in ACCOUNTING_WORK) >= 3:
        return True
    study = (r"(?:major\w*|degrees?|bachelor\w*|b\.?s\.?|b\.?a\.?|undergrad\w*|stud(?:y|ying|ies|ents?)|pursuing|enrolled|concentrat\w*|coursework"
             r"|disciplines?|fields?|programs?|background|knowledge|courses?|classes)")
    return bool(re.search(r"\b%s\b[^.;!?]{0,160}\baccount(?:ing|ancy)\b|\baccount(?:ing|ancy)\b[^.;!?]{0,90}\b%s\b" % (study, study), text, re.I))


def fields(title):
    """Which kinds of accounting work a title names."""
    title = NOT_ACCOUNTING.sub(" ", clean(title))
    out = []
    if re.search(r"\b(tax|taxation|salt|transfer pricing|internal revenue agent)\b", title, re.I):
        out.append("Tax")
    if re.search(r"\b(audit\w*|assurance|sox|internal controls?)\b", title, re.I):
        out.append("Audit")
    if re.search(r"\b(accounting|accountants?|bookkeep\w*|controllers?(?:hip)?|financial reporting"
                 r"|accounts (?:payable|receivable)|general ledger|cas|caas|outsourc\w*|family office)\b", title, re.I):
        # "Public accounting" in a tax or audit title says who is hiring, not what the work is.
        if not (out and re.search(r"public accounting", title, re.I)):
            out.append("Accounting")
    if re.search(r"\b(advisory|risk|transactions?|valuations?|forensics?|deals?|due diligence)\b", title, re.I):
        out.append("Advisory")
    if not out and FINANCE.search(title):
        out.append("Finance")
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
    found = _seasons(title)
    if not found and description:
        found = _described_seasons(description) or _start_date(description, posted) or (set() if years else _next_summer(title, description, posted, today))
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
        for name, first, last in (("Summer", MAY + "|june", "july|august"), ("Winter", "january", "march|april")):
            for m in re.finditer(months % (first, last), text, re.I):
                if not APPLYING.search(re.split(r"[.;!?]\s", text[max(0, m.start() - 50):m.start()])[-1]):
                    found.add((name, int(m[2])))
    return found if len(found) <= 2 else set()


MAY = "(?-i:May|MAY)"            # the month, not the verb
APPLYING = re.compile(r"\bappl(?:y|ication)|review|interview|recruit|graduat|\bpost|hiring|enrol|deadline", re.I)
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


def _next_summer(title, text, posted, today):
    """A "summer internship" without a year, posted from August to April, is for the summer that comes next."""
    if not posted or posted[5:7] in ("05", "06", "07"):
        return set()
    other = r"\b(?:fall|autumn|spring|winter|semester|january|february|co-?op)\b"
    months = re.search(r"\b(?:%s|june)\s*(?:-|–|to|through)\s*(?:july|august)\b" % MAY, text, re.I)
    named = re.search(r"\bsummer\b[^.;!?]{0,20}\bintern", text, re.I) and not re.search(other, text, re.I)
    if re.search(r"\bsummer\b", title, re.I) or (months or named) and not re.search(other, title, re.I):
        year = int(posted[:4]) + (posted[5:7] > "07")
        if not season_over(["Summer %d" % year], today):          # an old posting that is still up is for a later one
            return {("Summer", year)}
    return set()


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
    "nyc": "NY", "brooklyn": "NY", "queens": "NY", "bronx": "NY", "staten island": "NY", "chicagoland": "IL",
    "braintree": "MA", "waltham": "MA", "needham": "MA", "woburn": "MA", "framingham": "MA", "billerica": "MA", "natick": "MA",
    "wellesley": "MA", "tewksbury": "MA", "chelmsford": "MA", "westborough": "MA", "marlborough": "MA", "worcester": "MA",
}
# What can be in a title that says nothing about the work: "Summer 2028 Internship - Boston, MA".
PLAIN = re.compile(r"\b(?:intern\w*|co-?ops?|winter|spring|summer|fall|autumn|busy season|programs?|positions?|opportunit\w+|openings?|students?"
                   r"|college|campus|paid|part[- ]time|full[- ]time|semester|term|session|and|or|for|the|our|in|%s)\b|,\s*[A-Z]{2}\b|[^a-z]+" % "|".join(re.escape(c) for c in sorted(CITIES, key=len, reverse=True)), re.I)
STATE_AT_END = re.compile(r"^([^,]*?[^,\s–|/:-]) (%s)$" % "|".join(sorted(STATES.values(), key=len, reverse=True)))
REMOTE = re.compile(r"(?:fully |us )?remote|virtual|work from home", re.I)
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
    r"|bangkok|jakarta|kuala lumpur|subang|ho chi minh|hanoi|taipei|seoul|osaka|shenzhen|guangzhou|chengdu|foshan)\b", re.I)


def city_in_title(title, cities=None):
    """('Lansing, MI', 'MI') from 'Audit/Tax Internship Lansing (2027)'."""
    known = dict(CITIES, **{k.lower(): v for k, v in (cities or {}).items()})
    for city in sorted(known, key=len, reverse=True):
        if re.search(r"\b%s\b" % re.escape(city), clean(title), re.I):
            return "%s, %s" % (city.title(), known[city]), known[city]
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
    return found


def place(text, cities=None):
    """('Boston, MA', 'MA') from any of the ways job boards write a location.

    cities maps a board's own bare city names to states, for boards that
    write only 'Wakefield'.
    """
    if cities and clean(text) in cities:
        return "%s, %s" % (clean(text), cities[clean(text)]), cities[clean(text)]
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
JOINER = r"\s*(?:usd|/\s?hr|/\s?hour|per hour|an hour|hourly)?\s*(?:-|–|—|to|and)\s*"
REGION = re.compile(r"\b(%s)\b" % "|".join(re.escape(w) for w in sorted([*STATE_BY_NAME, *CITIES], key=len, reverse=True)), re.I)


def pay(text, states=()):
    """'$30–40/hr', '$62–80k/yr', '$1,850/wk' or '$5,500/mo' when the posting states pay, else ''.
    Many postings give a range for each region; states says which ones are this posting's."""
    text = re.sub(r"\$[\d.,\s$–-]+(?:million|billion|mm\b|bn?\b)", " ", clean(text), flags=re.I)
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
        look(MONEY + r"\s*(?:usd)?\s*(?:(?:/|per|an|a)\s*(?:hr|hour)|hourly)\b")
        look(r"\b(?:hourly|pay rate)\b[^$.]{0,40}" + MONEY)
        look(r"\b(?:rate|pay|wages?|compensation|salary)\s*(?:is|of|:)\s*" + MONEY)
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
        amount = MONEY + r"(?:\s*(?:-|–|—|to|and)\s*" + MONEY + ")?"
        m = (re.search(amount + r"\s*(?:usd)?\s*(?:/|per|an?)\s*%s\b" % unit, text, re.I)
             or re.search(r"(?<!bi[- ])(?<!semi[- ])\b%sly\b(?: [a-z-]+){0,8}:? ?" % unit + amount, text, re.I))
        extra = m and re.search(r"housing|relocat|commut|transit|parking|benefit|allowance|bonus|reimburs|credit", text[max(0, m.start() - 40):m.end() + 40], re.I)
        both = sorted({int(v.replace(",", "")) for v in (m[1], m[4]) if v}) if m else []
        if both and not extra and low <= both[0] and both[-1] <= high:
            return "$%s/%s" % ("–".join("{:,}".format(v) for v in both), short)
    return ""


# ---------- graduation window ----------

WHEN = (r"((?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?|winter|spring|summer|fall)"
        r"(?:\s+of)?,?\s+20(?:2[6-9]|3[01]))")


def graduation(text):
    """'Dec 2027 – Sep 2028', 'Spring 2028' or '2027 – 2029' when the posting says when to graduate, else ''."""
    text = clean(text)
    w = re.search(r"earliest graduation date:?\s*" + WHEN + r".{0,20}?latest graduation date:?\s*" + WHEN, text, re.I)      # KPMG
    if w:
        return "%s – %s" % (_when(w[1]), _when(w[2]))
    for m in re.finditer(r"graduat\w*|degree (?:completion|conferr\w*)", text, re.I):
        chunk = re.split(r"(?<=[a-z)])[.;!?]\s", text[m.start():m.start() + 170])[0]
        w = re.search(WHEN + r"\s*(-|–|—|/|to|and|through|thru|or)\s*" + WHEN, chunk, re.I)
        if w:
            return "%s %s %s" % (_when(w[1]), "or" if w[2].lower() in ("or", "/") else "–", _when(w[3]))
        w = re.search(WHEN + r"\s*(?:or|and)\s*(later|after|beyond)", chunk, re.I) or \
            re.search(r"(?:after|no earlier than|on or after)\s*" + WHEN, chunk, re.I)
        if w:
            return "%s or later" % _when(w[1])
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
    generously, because a "Winter 2027" graduation can be January or December."""
    found, years = re.findall(r"([A-Z][a-z]+) (20\d\d)", window), re.findall(r"20\d\d", window)
    if not found:
        return ["%s-01" % years[0], "%s-12" % years[-1]] if years else []
    (word, year), (word2, year2) = found[0], found[-1]
    return ["%s-%02d" % (year, FIRST[word]), "" if "later" in window else "%s-%02d" % (year2, LAST[word2])]


def gpa(text):
    """'3.0 or higher' or '3.0 preferred' when the posting gives a GPA, else ''."""
    text, needed, liked = clean(text), [], []
    for m in re.finditer(r"\bG\.?P\.?A\b|\bgrade point average\b", text, re.I):
        before = re.split(r"[;•]|\.\s", text[max(0, m.start() - 45):m.start()])[-1]
        after = re.split(r"[;•]|\.\s", text[m.end():m.end() + 70])[0]
        for part in (after, before):
            n = re.search(r"(?<![\d.$])([23]\.\d{1,2})(?![\d.]*\d)", part)
            if n:
                # The words touching the number say whether it is a must: "3.0 (3.5 preferred)" asks for 3.0.
                around = before.split(",")[-1] + " " + part[:n.start()] + " " + re.split(r"[,(\d]", part[n.end():] + (" " + after if part is before else ""))[0]
                (liked if re.search(r"\b(?:prefer\w*|desired|ideally|recommended)\b", around, re.I) else needed).append(n[1])
                break
    for found, words in ((needed, "or higher"), (liked, "preferred")):
        if found:
            lowest = min(found, key=float)
            return "%s %s" % (lowest[:3] if lowest.endswith("0") and len(lowest) == 4 else lowest, words)
    return ""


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
