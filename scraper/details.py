"""What a posting says about the job itself, so that a student can judge it without opening it.

details(page) has an entry for each thing the description is clear about, and nothing for the rest: a wrong
fact is worse than a missing one. Like parse.py, this is all pure functions, tested without a network.
"""
import calendar
import html
import re
from datetime import date, timedelta

import parse

# ---------- the description, line by line ----------

BLOCK = re.compile(r"(</?(?:p|li|div|h[1-6]|tr|td|th|ul|ol|table|section|dt|dd|dl)\b[^>]*>|<br[^>]*>)", re.I)
BOLD = re.compile(r"<(b|strong)\b[^>]*>(.*?)</\1>", re.S | re.I)
DOT = r"[•·▪●◦○■❖➢➤►✓✔−*]"
MONTH = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|%s|June?|July?|Aug(?:ust)?|Sept?(?:ember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\b\.?" % parse.MAY
VERBS = """accrue accumulate act address adjust administer advise aggregate aid allocate amortize analyse analyze answer apply arrange assemble assess assist attend audit automate balance bill book budget build calculate capture carry
categorize check clarify classify clean close code collaborate collect communicate compare compile complete compute conduct confirm connect consider consolidate construct consult contribute control convert coordinate
correct count create customize deliver design determine develop digitize distribute document draft drive edit encumber engage enhance ensure enter establish estimate evaluate examine execute explore extract
facilitate file finalize focus follow forecast formulate forward gather generate handle help identify implement improve index input inspect integrate interact interpret interview inventory investigate issue join keep lead learn leverage liaise
link load locate log maintain manage map match measure meet migrate model modify monitor negotiate observe obtain optimize order organize oversee own participate partner pay perform plan populate post prepare present
print prioritize process produce propose provide publish pull reclassify recommend reconcile record refine report request research resolve respond retrieve review revise roll run scan schedule score search serve set shadow sort
standardize streamline study submit substantiate summarize support synthesize tabulate take test tie trace track train transfer transform translate troubleshoot understand update upload uphold use utilize validate value verify
visualize work write""".split()
TWICE = {"run", "plan", "submit", "map", "scan", "transfer", "set", "log"}               # "running"


def _forms(verb):
    """'preparing' and 'prepares' for 'prepare'."""
    ing = verb + verb[-1] if verb in TWICE else verb[:-1] if re.search(r"[^eoy]e$", verb) else verb
    return re.sub(r"i$", "y", ing) + "ing", re.sub(r"([^aeiou])y$", r"\1ie", verb) + ("es" if re.search(r"(?:s|x|z|ch|sh)$", verb) else "s")


BASE = {form: verb for verb in VERBS for form in (verb, *_forms(verb))}
VERB = "(?:%s)" % "|".join(sorted((v.capitalize() for v in BASE), key=len, reverse=True))
NAMES = "qualifications|requirements|responsibilities|skills|duties|competencies"
TITLE = (r"(?:[A-Z][\w'’/]+ (?:(?:[A-Z][\w'’/]+|&|and|of|the|or) ){0,4})?(?:Qualifications|Requirements|Responsibilities|RESPONSIBILITIES|QUALIFICATIONS|REQUIREMENTS|Skills|Duties|Competencies)"
         r"|(?:Job|Position|Role|Program) (?:Description|Overview|Summary)|(?:Additional|General) Information|(?:Required|Preferred|Minimum|Desired) (?:[A-Z][a-z]+ (?:and|&) )?(?:Knowledge|Experiences?|Education)")


def _split(text):
    """The lines of a text that arrives as one long one, as from Workday's public pages."""
    text = re.sub(r"(?:^|\s)(?:%s|[-–](?!\s+(?:%s)))\s+(?=[A-Z(\"“$])" % (DOT, MONTH), "\n\x04", text)
    text = re.sub(r"(?<=[a-z0-9)%”\"][.!?:;]) (?=[A-Z“\"])|(?<=[A-Z]{3}:) (?=[A-Z])| (?=Weeks? \d+(?: ?[-–] ?\d+)?: )", "\n", text)
    text = re.sub(r"(?<=[a-z0-9).]) ((?:%s)\b)(?! of\b)" % TITLE, r"\n\1", text)
    text = re.sub(r"(?<=\n)(%s) (?=[A-Z])" % TITLE, r"\1:\n", text)
    text = re.sub(r"(?<![\w-])((?:\(?[a-z0-9]\S*[^\s.:;,!?-]|\S+\))) (?=%s(?:,| [a-z0-9($]| [A-Z]{2}| U\.S))" % VERB, r"\1\n", text)          # "...our reporting process Assisting with key data"
    text = re.sub(r"(?<=\n)((?:(?!%s\b)[A-Z(][\w&/)]* ){1,8})(?=%s (?:[a-z]+|the)\b)" % (VERB, VERB), r"\1\n", text)          # "Accounting Assist with the..."
    text = re.sub(r"(?<=[a-z)]) (?=(?:Assist|Perform|Prepar|Maintain|Conduct|Develop|Complet|Participat|Ensur|Gather|Compil|Coordinat|Communicat|Collaborat|Contribut|Evaluat|Organiz|Reconcil|Analyz)(?:e|s|es|ing)? [a-z])", "\n", text)          # "...from the Internal Revenue Service Assists in..."
    text = re.sub(r"(\s(?!(?:with|the|of|in|for|to|and|or|by|our|an?|from|at|on)\b)[a-z(][\w/-]*\)?) (?=(?:(?:Tax|Audit|Assurance|Accounting|Financial|Consulting|Compliance|Advisory|Reporting|Planning|Research|Analysis|Special|Projects|Other|Additional|General|Client|Services?|Finance)(?: (?:&|and))?(?: |(?=\n|$))){2,4}(?=\n|$)"
                  r"|(?:[A-Z][\w/-]*(?: (?:&|and|of))?(?: |(?=:))){1,5}:(?=\n|$))", r"\1\n", text)          # "...with income tax provisions Tax Consulting", "...draft accounting memos Financial Close & Analysis:"
    return re.sub(r"(?<=[a-z)]) (?=(?:We|You|Our|This|Intern candidates|Applicants|Candidates) [a-z]+)", "\n", text).split("\n")


def lines(page):
    """[(kind, text)] with "#" for a heading, "-" for a bullet and "" for any other line."""
    page = parse.SPLIT.sub("", html.unescape(html.unescape(str(page or ""))))
    page = re.sub(r"<(script|style)\b.*?</\1>|<!--.*?-->", " ", page, flags=re.S | re.I)
    kind, out = "", []
    for bit in BLOCK.split(page) if BLOCK.search(page) else page.split("\n"):
        if BLOCK.fullmatch(bit):
            tag = bit.strip("</> ").split()[0].lower()
            if tag == "li" or tag[0] == "h":
                kind = "" if bit[1] == "/" else "-" if tag == "li" else "#"
            continue
        text = re.sub(r"\s+", " ", re.sub(r"<[^<>]+>", " ", BOLD.sub("\x02\\2\x03", bit))).strip()
        head = kind != "-" and re.match(r"\x02([^\x02\x03]{3,120}?)\x03 ?(:?)\s*(?=[^\x02\x03]*\w)", text)
        if head and (head[2] or head[1].rstrip().endswith(":")):                         # "<b>What you'll do:</b> Help with..."
            out.append(("#", head[1].strip().rstrip(":") + ":"))
            text = text[head.end():]
        whole = kind != "-" and "\x02" in text and not re.search(r"\w", re.sub(r"\x02[^\x03]*\x03", "", text))
        text = re.sub(r" ([,.;:])", r"\1", re.sub(r"\s*[\x02\x03]\s*", " ", text)).strip()
        for part in _split(text) if len(text) > 900 or re.search(r"\w[^\w]* %s " % DOT, text) else [text]:
            dot = re.match(r"\x04|(?:%s|[-–—]|o(?= [A-Z]))\s*(?=[\w(\"“$])" % DOT, part)
            part = part[dot.end():] if dot else part
            if re.search(r"\w", part):
                out.append(("-" if dot or kind == "-" else "#" if whole or kind == "#" else "", part.strip()))
    # A short line right above a list introduces it.
    return [("#" if not k and i + 1 < len(out) and out[i + 1][0] == "-" and len(t.split()) < 11 and not re.search(r"[.!?]$", t) else k, t) for i, (k, t) in enumerate(out)]


# ---------- what the intern would do ----------

# A heading above a list of duties, words that make it something else, and headings that end the list.
DUTIES = re.compile(
    r"\b(?:responsibilit(?:y|ies)|dut(?:y|ies)|accountabilities|essential functions|job functions|assignments|key projects|day[- ]to[- ]day|day in the life|responsible for the following"
    r"|what (?:you|the intern|interns|will you)(?:['’]ll| will| can expect to| may| would)?(?: be| get to| likely)? (?:do|doing|take on|work(?:ing)? on|own|contribute|experience|accomplish|be responsible for|responsible for)"
    r"|what (?:your|a|the) (?:typical )?(?:summer|internship|day|week) (?:\w+ )?looks? like|(?:your|the) (?:role|contributions?|work)|how you(?:['’]ll| will| can) (?:contribute|make an impact|spend your time|help|add value))\b"
    r"|\byour (?:responsibilities|work|role|experience|tasks|day)\b[^:]{0,40}\binclude|\b(?:you(?:['’]ll| will| may| might| can)|interns?\b[^:]{0,60} (?:will|may|might|can)|(?:role|position) will)\b[^:]*:$", re.I)
NOT_DUTIES = re.compile(
    r"\b(?:supervisory|other duties|gain|learn\w*|have:|bring|need(?! to\b)|need to be|be considered|must|should|share|possess|choose|successful|describe|recruiter|receive|enjoy|offer\w*|benefits?|physical)\b", re.I)
OVER = re.compile(
    r"\b(?:qualif\w+|require\w*|skills?|experiences?|education|eligib\w+|candidates?|profile|expect\w*|look(?:ing)? for|seek\w*|bring|need|who|about|why|benefits?|perks?|compensation|pay|salary|offers?"
    r"|gain|learn\w*|objectives?|deliverables?|travel|physical|environment|location|schedule|equal|eeo|accommodations?|apply|applications?|hiring|supervisory|licen[sc]es?|certif\w+|software|competenc\w+|qualities"
    r"|attributes|values|culture|disclaimer|information|reminders|other duties|relocation|reports? to|department|company|overview|summary|team|next|process|bonus|preferred|minimum|basic|success\w*|authorization|have"
    r"|details|features|highlights|terms|follow|share|statement|notice|privacy|cookies?|internship|what|how|where|when|our)\b", re.I)


def _about(kind, text, on=False):
    """What a heading is about: "duties", "" when it is something else and None when it doesn't say or isn't one."""
    if not (kind == "#" or text.endswith(":") or re.fullmatch(r"(?:(?:the|your|key|job|minimum|preferred|required|basic|position|intern|our|what|we|you|you['’]ll) )*(?:%s|role|offer|bring|need|do|benefits)[.?]?" % NAMES, text, re.I)):
        return None
    last = re.split(r"[.!?]\s+(?=[A-Z])", text)[-1]
    if DUTIES.search(last) and not NOT_DUTIES.search(last):
        return "duties"
    if on and not kind and len(text) > 90:                       # a lead-in between the duties, not a heading
        return None
    if not on and re.fullmatch(r"what (?:(?:you|interns?) can|to) expect(?: to do)?\W*", last, re.I):          # what you do, or what you get: the lines below tell
        return None
    return "" if OVER.search(last) or len(last.split()) > 6 else None


LEAD = re.compile(
    r"^(?:(?:as|in|under|during|throughout|with|using|working (?:\w+ )?(?:with|under|alongside|as|on)|at|on|through)\b[^,:]{3,110}, (?=(?:you|the|our|an?|this|interns?|%s)\b))?(?:(?:and|or|also|then) )*"
    r"(?:(?:(?:the|your|our|key|this|these|its|job|primary|specific) )*(?:work|projects?|duties|tasks|responsibilities|assignments|experience|role|position|internship|this)(?: (?:may|will|can|would|could|might))?(?: also)? (?:includes?|entails?|involves?):? "
    r"|(?:you(?:['’]ll| will| may| can| would| might| are)?|(?:the |our |an? |this |each )?(?:[\w&/-]+ ){0,5}?(?:interns?|candidate|incumbent|individual|person|student|position|role|co-?op|analyst) (?:will|may|can|would|is expected to|are expected to|is responsible for)"
    r"|(?:(?:our|the|all) )?(?:[A-Z][\w&/-]* ){0,4}[Ii]nterns(?= (?:%s)\b)) )?"
    r"(?:(?:will|may|also|be|then|primarily|directly|actively|have (?:the|an) opportunity|opportunity|get|able|expected|asked|involved in|exposed to|responsible for|to) )*" % ("|".join(VERBS), "|".join(VERBS)), re.I)
NOUNS = {"preparation": "prepare", "reconciliation": "reconcile", "completion": "complete", "maintenance": "maintain", "creation": "create"}            # "Preparation of tax returns"
# What makes a line worth showing: accounting work, then any office work. And what doesn't: lines that would fit any job.
CLEAR = re.compile(
    r"\btax (?:returns?|filings?|provisions?|research|compliance|forms?|notices?|credits?|extensions?|workpapers?|memos?|documents?|preparation|planning|issues|audits?|calculations?)|\breconcil\w+|\bjournal|\bledgers?\b|\b(?:month|quarter|year)[- ]?end\b"
    r"|\bclos(?:e|ing) (?:process|procedures|activities|the books|entries)|\bfinancial (?:statements?|reports?|reporting|models?|modeling|analys[ei]s|data)\b|\bwork ?papers?\b|\bworking papers?\b|\binvoic\w+|\bpayables?\b|\breceivables?\b|\bpayroll\b"
    r"|\baccruals?\b|\bfixed assets?\b|\btrial balances?\b|\baudit(?:s|ing)?\b|\bcontrols?\b|\bSOX\b|\bbudget\w*|\bforecast\w*|\bvarianc\w+|\bvaluations?\b|\bappraisals?\b|\b1099s?\b|\bexpense reports?\b|\binventor(?:y|ies)\b|\bbank\b|\bcash\b|\bbilling"
    r"|\brevenue\b|\bdue diligence\b|\bcost segregation\b|\bcapital accounts?\b|\btransfer pricing\b|\bGAAP\b|\bstandard costs?|\bpayments?\b|\bNAV\b|\binvestor report\w*|\btechnical memo\w*|\brisk assessments?\b|(?<!key )(?<!client )\baccounts?\b(?! manage| for | present)", re.I)
OFFICE = re.compile(
    r"\breport(?:s|ing)?\b|\banaly[sz]\w+|\bdata\b|\bspreadsheets?\b|\bexcel\b|\bdashboards?\b|\bdocument\w*|\brecords?\b|\bfinancial\b|\btax\w*|\baccounting\b|\bresearch\b|\bpresentations?\b|\bschedules?\b|\bcompliance\b|\brisks?\b"
    r"|\bmodels?\b|\bcalculations?\b|\bcontracts?\b|\bmemo\w*|\bfilings?\b|\bsummar(?:y|ies)\b|\bfindings\b|\bfunds?\b|\bfiles?\b|\bcurrency\b|\btrad(?:es?|ing)\b|\btransactions?\b|\binformation\b|\bmaterials\b", re.I)
SOFT = {"assist", "support", "help", "participate", "aid", "contribute", "work", "focus"}
VAGUE = {"collaborate", "communicate", "attend", "learn", "join", "engage", "interact", "understand", "uphold", "shadow", "explore", "observe", "partner", "meet", "liaise", "take", "keep", "act", "serve", "lead"}
FILLER = re.compile(
    r"\b(?:other|additional|miscellaneous|special|various|ad[- ]?hoc|assigned|relevant|diverse)\b[^,;]{0,30}\b(?:duties|tasks|projects|functions|requests|assignments|responsibilities|work)\b|\bteam (?:meetings?|members?|player)\b"
    r"|\bmeetings?\b|\byour (?:own |\w+, )?(?:knowledge|skills|career|network|understanding|\w* ?acumen|teamwork|work|findings|learnings)\b|\brelationships?\b|\bexposure\b|\bhands-on\b|\bday[- ]to[- ]day (?:responsibilities|operations|activities|tasks|work|client)\b|\bculture\b|\bvalues\b|\bprofessional (?:development|growth)\b"
    r"|\bevents?\b|\bnetwork\w*\b|\bcommunity\b|\bcross-functional\b|\bfeedback\b|\bsupervisor\b(?! review)|\bfoundation\b|\bcareers?\b|\bunderstanding\b|\bclient service\b|\binterns\b|\binterviews?\b|\bhackathon\b|\bclassroom\b|\byour contributions\b|\bskills\b|\bcritical thinking\b|\bvariety of (?:\w+ )?(?:engagements|projects|assignments|clients|tasks|deliverables)\b|\bfinancial health\b", re.I)
NEVER = re.compile(
    r"[!?]|\b(?:degree|bachelor|gpa|abilit(?:y|ies)|proficien\w*|years? of|enrolled|pursuing|majoring|must|preferred|familiar\w*|willing\w*|eligib\w+|authori[sz]ed|exciting|amazing|passion\w*|world-class|fun|lunch\w*|volunteer\w*|mentor\w*|gain|we|would|instill|coursework|resumes?|application process|(?:your|the|this) application(?! of))\b|^apply (?:for|to|now|by|online)\b|^[\w-]+ (?:it|them|us|this|these|\+)(?!\w)"
    r"|\bexperience (?:in|with|working)\b|\bknowledge (?:of|in)\b|https?:|www\.|@|^\w+(?: [A-Z][\w&]+)* (?:is|are|was|were|has|have|will|provides?)\b", re.I)
LOOSE = r"(?:and|or|with|to|of|for|the|an?|in|on|by|as|at|that|which|from|into|under|within|including|such|other|various|their|our|its|your|is|are|be|may|will|any|all|both|each|related|appropriate|limited|able|how|not|no)"
HALF = re.compile(r"\b(?:%s|federal|state|local|individual|corporate|partnership|internal|external|financial|operational|monthly|quarterly|annual|domestic|international|foreign|general|weekly|daily|economic|technical|legal|regulatory|accurate"
                  r"|timely|key|new|relevant|current|necessary|various|client|business|(?:to|and|or|,) (?:%s)|(?!(?:accounting|reporting|testing|planning|billing|budgeting|forecasting|modeling|processing|training|bookkeeping|filing)\b)\w+ing|(?<!are )(?<!is )(?<!be )(?!(?:exc|proc|n|f|s|sp)eed\b)\w+(?:ed|itten)|(?!(?:supp|fami|assemb|rep|anoma)ly\b)\w+ly|(?!(?:pay|receiv|deliver|vari|t)able\b)\w+(?:[ai]ble|ous|ful|ical|(?<!profess)ional))$" % (LOOSE, "|".join(VERBS)), re.I)
# "Preparing entries and reviewing accounts": verbs that can't be anything else, for the second half.
SURE = {f: v for v in """address analyze assess assist build calculate carry collaborate collect communicate compile complete conduct contribute coordinate create design develop draft enhance ensure evaluate examine execute facilitate
gather generate help identify implement improve interpret investigate maintain make manage obtain organize participate perform post prepare present provide recommend reconcile research resolve respond review streamline summarize support
synthesize track update validate verify""".split() for f in _forms(v)}
# Where a long line can end, and where it can when there is nothing better.
ENDS = (r",? (?:which|that|including|such as|where|while|who|(?<!how )(?<!help )(?<!necessary )(?<!required )(?<!used )(?<!order )(?<!opportunities )(?<!opportunity )to (?:%s)|in (?:accordance|order|support|compliance|preparation|partnership|collaboration|conjunction|coordination|connection)"
        r"|as (?:well|part|it|they|needed|defined|directed)|using|based on|by \w+ing|through|across|when|so|throughout|prior to|related to|within|with the goal|under|required|used|and (?=(?:%s)\b(?! of\b))|(?<=s )and (?=\w+s (?:for|in|with|on|by)\b))\b|, " % ("|".join(VERBS), "|".join(form for form in BASE if form == BASE[form] or form[-3:] == "ing")),
        r"(?<!work)(?<!assist)(?<!ing)(?<!ly) (?:for|from|with|on|in|at|during|between|alongside) |(?<=s) and (?!\w+ (?:of|for|to|in|on|with|by)\b)")

# "The preparation, review, and delivery of tax returns", "fiduciary and gift and other tax returns": the last word belongs to the whole list, so it can't end before.
ALONE = re.compile(r"(?:, |\b(?:and|or|of|for|in|on|with|to|the|by|from|as|an?|their|its|all|%s) )[\w/-]*[^\Ws]$" % "|".join(BASE))
COMMON = re.compile(r"(?:,(?: [\w&/-]+,)*(?: [\w&/-]+)?)? (?:and|or) (?!more\b)([\w&/-]+) (?!(?:for|in|on|with|to|by|from|as|at|that|which|and|or|across|within|through)\b)(\w+)")
PAPER = r"(?!supporting (?:doc\w+|schedules?|materials|evidence|information|work ?papers|details?|data|records)\b)"          # not a verb there
NOUNLIKE = set("audit balance bill book budget control count design document draft file focus forecast issue load map match measure model order partner plan post process record report request research review schedule search serve study support test track train transfer update work".split())


def _short(text, most=110):
    """A line cut at a natural point, or "" when there is none."""
    text = re.sub(r"\s*\((?:e\.?g|i\.?e|such as|including|for example|ex\b)[^()]*\)|,? as[- ](?:needed|required|assigned|requested|necessary|directed)\b.*|,? as well as (?:various |any )?other\b.*", "", text)
    if len(text) > most:
        text = re.sub(r"\s*\([^()]*\)", "", text)
    text = re.split(r"\s[–—-]+\s|;|(?<=[a-z)])(?<!\bvs)\.\s", text)[0].strip(" .,;:")
    if len(text) > most:                                         # "in the preparation and review of" says the same as "in preparing and reviewing"
        text = re.sub(r"\b(in|with) (?:the )?preparation and review of\b", r"\1 preparing and reviewing", text)
    if len(text) <= most:
        return re.sub(r"^([^,]{8,}), (?=(?:%s) )(?!.*(?:,| and ))" % "|".join(VERBS), lambda m: m[1] + ", and " * (" and " in m[1]) or m[1] + " and ", text)
    found = []
    for least in (45, 24):
        for ends in ENDS:
            for spot in reversed([m.start() for m in re.finditer(ends, text) if least <= m.start() <= most]):
                part, left = text[:spot].strip(" ,"), text[spot:]
                if HALF.search(part) or part.count("(") != part.count(")"):
                    continue
                common = COMMON.match(left)
                if common and ALONE.search(part) and (common[1].lower() not in {*BASE, "find"} or common[1] in NOUNLIKE and not re.match(r"(?:the|an?|their|all|any|its)$", common[2])):
                    continue
                part = re.sub(r"(?<=.{24}),? and (?:work|collaborate|liaise|communicate|coordinate) with\b[^,]*$", "", part)
                first, _, last = part.rpartition(", ")
                if first and ends is ENDS[1] and re.match(r"(?!including)\w+ing\b", last):
                    continue
                if first and re.match(r",(?: \w| and| or)| and ", left) and not (re.match(PAPER + DOING, last) and not re.search(r"\b" + DOING, first)) and not re.search(r"\b(?:and|or)\b|^(?:including|such as|with|for|by|to|which|using)\b", last):
                    part = first + " and " + last                        # the list goes on, but this part of it reads as a whole
                elif first and last.split()[0] in VERBS:
                    part = first + ("," if re.search(r",| and ", first) else "") + " and " + last
                part = re.sub(r"(?<=.{24}), which (?:(?! and |,).)*$", "", part)
                if len(part) <= most and (CLEAR.search(part) or OFFICE.search(part)):
                    return part
                found.append(part)
    return next((part for part in found if len(part) <= most), "")


DOING = "(?:%s)" % "|".join(f for f in BASE if re.search(r"(?<!budget)(?<!plann)(?<!process)(?<!report)(?<!bill)(?<!forecast)(?<!model)(?<!test)(?<!audit)(?<!schedul)ing$", f))


def _duty(text):
    """(line, worth) for one duty: "Preparing bank reconciliations." is ("Prepare bank reconciliations", 3)."""
    if text.rstrip().endswith(":"):
        return "", 0
    text = re.sub(r"^[A-Z][^:.]{2,60}: (?=(?:%s|%s|You|The|As)\b)" % (VERB, "|".join(VERBS)), "", text.strip(" .,;:"))
    text = re.sub(r"\b(\w+) and state and local\b", r"\1, state and local", re.sub(r" & ", " and ", LEAD.sub("", text, 1)).replace("FP A ", "FP&A "))
    text = re.sub(r", (\w+), and \1\b", r" and \1", re.sub(r"\bour\b(?! (?:own|interns))", "the", text))              # "designing, developing, and developing reports"
    first = re.match(r"[\w-]+", text)
    titled = first and not re.search(r" (?!(?:and|the|with|from|into|for)\b)[a-z]{3,}", text)          # "Model and Solutions", though "Perform Financial Underwriting in Argus" is a duty
    if not first or titled and (first[0].lower() in NOUNLIKE or first[0].lower() not in BASE or re.search(r"(?<!ssist)ing$", first[0])) or re.match(r"\S+(?: \S+)?: ", text) or NEVER.search(text) or re.search(r"(?:,|\b%s)$" % LOOSE, text, re.I):
        return "", 0
    word, rest = first[0].lower(), text[first.end():]
    if word in NOUNS and rest.startswith(" of "):
        word, rest = NOUNS[word], rest[3:]
    elif word in BASE:
        form = "ing" if word.endswith("ing") else "s" if word != BASE[word] else ""
        more = form and re.match(r"(?:, \w+)*,? (?:and|or|and/or) (\w+)\b(?! (?:%s)$)" % LOOSE, rest)
        if more and more[1] in BASE and more[1] != BASE[more[1]]:                         # "Preparing, posting and reviewing"
            rest = re.sub(r"\w+", lambda m: BASE.get(m[0], m[0]), more[0]) + rest[more.end():]
            if re.match(r"(?:, \w+)*, \w+ing\b", rest):
                return "", 0
        # Not in "assisting with closing the books and maintaining records", nor in "preparing reports, ensuring they are right".
        was, end = rest, form or "ing"
        if not re.match(r" (?:with|in|on|by|to|of|for|from|as) \w+ing\b", rest):
            for verb in reversed(list(re.finditer(r"(,? (?:and|or) |, )(?:\w+ly )?%s(\w+%s)(?= \w)" % (PAPER, end), rest))):
                sure = SURE.get(verb[2]) or form and re.match(r" (?:the|an?|their|all|any|this|its)\b", rest[verb.end():]) and BASE.get(verb[2])
                listed = verb[1] != ", " or form and re.search(r"\band (?:\w+ly )?\w+%s\b" % end, was[verb.end():])
                if sure and listed and not re.search(r"\b(?:by|in|with|of|for|on|to|through|including|such as|like|while|when|that|which|who) (?:[\w-]+ )?\w+%s\b" % end if form else r"[ -]%s\b" % DOING, was[:verb.start()]):
                    rest = rest[:verb.start(2)] + sure + rest[verb.end(2):]
        word = BASE[word]
    elif not CLEAR.search(text) or len(text.split()) > 12 or re.match(r"\w+ed\b|(?:an?|the|this|these|your|all|any|strong|excellent|good|basic knowledge|working|experience|exposure|opportunit\w+|greater|interest\w*|competitive|understanding|full-time|part-time|paid|receive|earn|enjoy|get|be|become|have|make|see)\b", text, re.I) or re.search(
            r"\b(?:is|are|was|were|has|have|will|can|may)\b", text):
        return "", 0
    line = _short(word + rest)
    if len(line) < 11 or " " not in line:
        return "", 0
    clear, office = len({m[0].lower() for m in CLEAR.finditer(line)}), bool(OFFICE.search(line))
    worth = 2 * min(2, clear) + office - (not clear and not office) + (word in BASE and word not in SOFT and word not in VAGUE) - 3 * bool(FILLER.search(line)) - bool(re.search(r"\bas (?:needed|requested|required|assigned)\b", text))
    if word in VAGUE:                                            # though "partner with Inventory to reconcile price variances" says something
        worth -= 2 if re.search(r" to (?!%s)(?:%s)\b" % ("|".join(VAGUE), "|".join(VERBS)), line) else 4
    return line[0].upper() + line[1:], worth


def _same(one, other):
    """Do two lines say nearly the same?"""
    one, other = ({w.rstrip("s") for w in re.findall(r"[a-z]{4,}", t.lower())} for t in (one, other))
    return len(one & other) > max(2, 0.6 * min(len(one), len(other)))


def _best(texts):
    """The two to four most telling of these duties, in their own order."""
    found, best, seen = [], [], set()
    for text in texts:
        for said in re.split(r"(?<=[a-z)])[.;] (?=[A-Z])", text):
            line, worth = _duty(said)
            if line and line not in [f[2] for f in found]:
                found.append((worth, -len(found), line))
    found.sort(reverse=True)
    for fresh, least, most in (True, 2, 4), (False, 1, 3), (False, -1, 2 * bool(found and found[0][0] > 0)):        # first those that add something new
        for worth, spot, line in found:
            words = {m[0].lower() for m in CLEAR.finditer(line)}
            if worth >= least and len(best) < most and not (fresh and words and words <= seen) and not any(line == other or _same(line, other) for _, other in best):
                best.append((-spot, line))
                seen |= words
    return [line for _, line in sorted(best)] if len(best) > 1 else []


SUBJECT = re.compile(r"\b(?:you(?:['’]ll| will| may)|(?:the|our|an?|this|all|each)? ?(?:[\w&/-]+ ){0,5}?(?:interns?|position|role|incumbent) (?:will|may|can)|(?:this|duties|work|responsibilities) (?:will |may )?includes?|as you)\b", re.I)


def _unfold(text):
    """The duties inside one sentence: "...such as preparing tax returns, drafting memos, and attending meetings"."""
    bits = re.split(r"(?<!ing)(?:,(?: and| or)?| and) (?=%s\b)" % DOING, text)
    start = re.search(r"(?:^|\b(?:in|by|with|includes?|including|such as|like) )(?=%s\b)" % DOING, bits[0], re.I)
    bits = ([bits[0][start.end():]] if start else []) + bits[1:]
    return bits if len(bits) > 1 else [text]


def does(rows):
    """Two to four of the posting's own duties."""
    on, ours, duties, lists, plain, prose, last = False, 0, [], [[]], [[]], [], ("", "")
    for kind, text in rows:
        about = _about(kind, text, on)
        verb = re.match(r"[A-Z]\w+", text)
        verb = verb and verb[0].lower() in BASE and not text.startswith("Reports to")
        if about is not None:
            on, ours = about == "duties", 0
        elif kind == "#":                                        # "Finance" above one team's part of the list
            ours = bool(re.match(r"(?:\w+ )?(?:finance|accounting|tax|audit)\b", text, re.I))
        elif on and not (kind == "-" and text[0].islower() and last[0] == "-" and last[1][-1:].isalpha() and last[1][0].isupper()):      # a bullet broken in two
            duties.append((text, ours))
        # Without such a heading: three lines in a row that start with a verb (and name accounting work, if they have no bullets), or what "you will" do in the text.
        if verb and kind == "-" and (lists[-1] or last[0] != "#" or _about(*last) != "") or verb and not kind and re.match(r"\w+[a-rt-z]s ", text):
            lists[-1].append(text)
        elif lists[-1] and (kind == "#" or kind == "-" and text[0].isupper()):
            lists.append([])
        if verb and not kind:
            plain[-1].append(text)
        elif plain[-1]:
            plain.append([])
        if kind == "" or kind == "-" and re.match(r"(?:You|As an? \w*\s?[Ii]ntern, you|(?:The|Our|An?)? ?[Ii]nterns?) will ", text):
            for said in re.split(r"(?<=[a-z)])[.;] (?=[A-Z])", text):
                spots = [m.end() for m in SUBJECT.finditer(said)] + [None]
                prose += [bit for spot, stop in zip(spots, spots[1:]) for bit in _unfold(said[spot:stop].strip())]
        last = kind, text
    said, found = [text for text, _ in duties], []
    for texts in [[text for text, ours in duties if ours], said] + [run for run in lists if len(run) > 2] + [run for run in plain if len(run) > 2 and sum(bool(CLEAR.search(text)) for text in run) > 1] + [[bit for text in said for bit in _unfold(text)] + prose]:
        best = _best(texts)
        if sum(bool(CLEAR.search(line) or OFFICE.search(line)) for line in best) > 1:            # the first list with real work in it, or else the first
            return best
        found = found or best
    # "Take initiative, begin with small assignments, and deliver workpapers on time": when nothing else is found, the later parts may say more.
    return found or _best([part for text in said for part in re.split(r",(?: and| or)? (?=(?:%s)\b(?! and\b|,))" % "|".join(VERBS), text) if len(part.split()) > 3])


# ---------- the other facts, sentence by sentence ----------

def _told(rows):
    """[(what introduces it, sentence)]: "Resume" in a list means something only below "Please submit the following". A heading itself is ("#", heading)."""
    out, head, lead, sub = [], "", "", ""
    for kind, text in rows:
        said = [bit[at:at + 1500] for bit in re.split(r"(?<!e\.g)(?<!i\.e)(?:(?<=[a-z0-9)%\"”’\]*][.!?;])|(?<=[a-z0-9)%\"”’\]][.!?]\*)) (?=[A-Z“\"(*])", text) for at in range(0, len(bit), 1500)]          # no sentence is that long
        out += [("#" if kind == "#" and not text.endswith(".") else re.sub(r"\s+", " ", " ".join((head, lead, sub)) if kind == "-" else head).strip(), bit) for bit in said]
        if kind == "-":
            sub = text if text.endswith(":") else sub
        else:
            head, lead, sub = (text, "", "") if kind or text.endswith(":") else (head, said[-1] if re.search(r"\b(?:following|below)\b", said[-1], re.I) else "", "")
    return out


PAPERS = {
    "Resume": r"r[eé]sum[eé]s?|CVs?|curriculum vitae", "Cover letter": r"cover(?:ing)? letters?|letters? of (?:interest|intent)|statement of interest", "Transcript": r"transcripts?",
    "References": r"(?:(?:professional|academic|work|personal|supervisor|two|three|2|3|list of) )+references|letters? of (?:recommendation|reference)", "Writing sample": r"writing samples?"}
ASKED = r"(?:submit\w*|upload\w*|attach\w*|includ\w+|provid\w+|send\w*|e-?mail\w*|forward\w*|requir\w+|need|apply(?:ing)? (?:with|by)|accompanied by|along with|following (?:materials|documents|information)|application materials)"
NOT_ASKED = re.compile(
    r"\bunsolicited|(?<!who )\bdo not (?:submit|send|e-?mail|attach)\b|\bagenc(?:y|ies)\b|\bheadhunter|\bstaffing\b|\bsearch firms?\b|\bthird[- ]part|\bworkshop|\bresume (?:review|writing|building|help|support|prep)|\?$|\bif (?:you are |you're )?(?:hired|selected)|\bupon (?:hire|offer|request)"
    r"|\bfinalists?\b|\baccommodation|\bstrengthen|\bbuild(?:s|ing)? your\b", re.I)


def send(told):
    """["Resume", "Cover letter (optional)"], when the posting asks for them."""
    found = {}
    for head, said in told:
        if NOT_ASKED.search(said):
            continue
        end = 0
        for m in re.finditer("|".join(r"(?P<p%d>\b(?:%s)\b)" % (i, p) for i, p in enumerate(PAPERS.values())), said, re.I):
            before, around = said[max(0, m.start() - 110):m.start()], said[end:m.end()] + re.split(r"[,;]| and ", said[m.end():m.end() + 45])[0]
            end = m.end()
            if re.search(r"\b(?:beyond|on|from|in) (?:your |the )?$", before, re.I) or "intent" in m[0].lower() and not re.search(r"\b(?:submit|send|upload|attach|e-?mail|apply)", before, re.I):          # a deal has a letter of intent too
                continue
            if (re.search(r"\b%s\b" % ASKED, before, re.I) or re.match(r"[\w ()]{0,30} (?:is|are|must be|should) (?:\w+ )?(?:required|submitted|attached|included|briefly|address\w*|describe|explain)\b", said[m.end():], re.I)
                    or re.match(r"(?:an? |your |updated |current |copy of |college |official |unofficial |completed |professional )*$", said[:m.start()], re.I) and re.search(r"\b%s\b" % ASKED, head, re.I)):
                name = list(PAPERS)[int(m.lastgroup[1:])]
                found[name] = found.get(name, True) and bool(re.search(r"\boptional\b|\bif you (?:like|wish|want|have one)\b|\bnot (?:required|mandatory|necessary)\b|\bencouraged but\b|\bwelcome but\b", around, re.I))
    return [name + " (optional)" * found[name] for name in PAPERS if name in found]


NUMBER = {w: i + 1 for i, w in enumerate("one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen".split())}
COUNT = r"(\d{1,2}|%s)" % "|".join(NUMBER)
LASTS = re.compile(
    r"\b(?:(at least|minimum of|up to|approximately|about) )?%s(?: ?\(\d+\))?(?: ?(?:-|–|to|or) ?%s)?(?: |-|–)?(?:(?:consecutive|full|calendar|straight|action-packed)(?: |-))?(week|month|year|day)s?\b(?! (?:ago|old|prior|before|after|notice|from)\b)" % (COUNT, COUNT), re.I)
PROGRAM = r"\b(?:intern\w*|programs?|co-?ops?|assignment|duration|term|rotation|engagement|long project|(?:work )?experience)\b"
NOT_LONG = re.compile(
    r"\b(?:leave|vacation|pto|time off|holidays?|applications?|appl(?:y|ied)|interview\w*|notice|hear back|within|past|previous|prior|extension|additional|longer than|first|every|appointment|benefits|rotational)\b|\bof (?:\w+ )?(?:training|orientation)\b"
    r"|\bexperience (?:in|with|working)\b|\b(?:of|relevant|related|work) experience (?:required|preferred|in)\b|\byears? of (?:\w+ ){0,3}experience", re.I)


def length(told):
    """"10 weeks", "8–10 weeks", "At least 8 weeks": how long the program lasts."""
    found = {}
    for head, said in told:
        for m in LASTS.finditer(said) if not re.search(r"\bexten(?:d|sion)", said, re.I) else ():
            word, low, high, unit = m.groups()
            low, high = (NUMBER.get((n or "").lower()) or int(n or 0) for n in (low, high))
            near = said[max(0, m.start() - 70):m.start()], said[m.end():m.end() + 60]
            if (re.search(r"\bper ?$|\$ ?$|/ ?$", near[0], re.I) or re.match(r" ?(?:per|/|an?) (?:week|month)|[^.;]{0,12}\bper week", near[1]) or NOT_LONG.search(re.split(r"[,;(]", near[0])[-1] + m[0] + re.split(r"[,;.)]", near[1])[0])
                    or high and high <= low or unit.lower() == "day" and not 40 < low < 200 or unit.lower() == "year" and max(low, high) > 1 or unit.lower() != "day" and low * {"week": 7, "month": 30, "year": 365}[unit.lower()] < 21):
                continue
            if re.search(PROGRAM + r"[^.;]*$", near[0], re.I) or re.match(r"(?:[ ,-]+[\w'’&/-]+){0,6}?[ ,-]+" + PROGRAM[2:], near[1], re.I) or re.search(r"\b(?:program|internship|co-?op) (?:length|dates|term|duration|details)|\bduration\b", head, re.I) or re.search(
                    r"\b(?:course of|spend|lasts?|lasting|commit to)\b[^.;]{0,40}$", near[0], re.I) or re.search(r"\bover $", near[0], re.I) and re.match(r",? you", near[1]):
                word = (word or "").lower()
                found["%s%d%s %s%s" % ("Up to " if word == "up to" else "At least " if word in ("at least", "minimum of") else "", low, "–%d" % high if high else "", unit.lower(), "s" * (max(low, high) > 1))] = 1
    return list(found)[0] if len(found) == 1 else ""


MONTHS = "January February March April May June July August September October November December".split()
WHEN = (r"(?:(early|mid(?:dle)?|late|(?:the )?(?:end|beginning|start|middle) of)(?: in| of)?[ –-]*)?(?:(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day,? )?(%s)(?: ?(\d{1,2})(?:st|nd|rd|th)?(?![\d:]))?(?:(?:,? |,)(?:of )?(20\d\d))?" % MONTH)
TO = r"\s*(?:-|–|—|\bto\b|\bthrough\b|\bthru\b|\buntil\b|\btill\b|(?:\band |, )(?:will )?(?:ends?|ending|concludes?|concluding|finish(?:es)?|runs? (?:through|until))(?: on| in)?)\s*"
RUNS = re.compile(r"\b(?:intern\w*|programs?|co-?ops?|dates?|duration|term|period|availab\w+|assignment|semester|season|summer|winter|spring|fall|runs?|length|commit\w*|full[- ]time|start\w*|begin\w*|hours|weeks?)\b", re.I)
NOT_RUNS = re.compile(
    r"\bappl(?:y|ied|ying|ications?)\b(?! is for an? )|\bdeadline|\breview|\binterview|\boffers?\b|\bgraduat|\bdegrees?\b|\bposted\b|\bpublish|\baccept|\brecruit|\bselection\b|\btimeline\b|\bfiscal\b|\bholiday|\benrol|\bmatriculat|\bdue\b|\bas of\b", re.I)


NOW = "Right away"
AT_ONCE = re.compile(r"\bimmediate start\b|\bstart(?:s|ing)?(?: date)?(?: is)?[ |:–-]{1,4}(?:immediate(?:ly)?|asap|right away|as soon as possible)\b", re.I)


def _day(found, end=False):
    """("mid", "May", None, None) is "mid May"; with a second date, "late May or early June"."""
    part, month, day = found[0] or "", next(m for m in MONTHS if m[:3].lower() == found[1][:3].lower()), int(found[2] or 0)
    part = "early" if re.search("early|beginning|start", part, re.I) else "mid" if re.search("mid", part, re.I) else "late" if part and not (end and "end" in part.lower()) else ""
    return ("%s %d" % (month[:3], day) if 0 < day < 32 else (part + " " + month).strip()) + (" or " + _day(found[4:]) if len(found) > 4 and found[5] else "")


def _count(found, year):
    return 360 * int(found[3] or year) + 30 * [m[:3].lower() for m in MONTHS].index(found[1][:3].lower()) + int(found[2] or 15)


def dates(told):
    """"Jun 1 – Aug 7", "Early June – mid August", "From Jun 1": when the program runs, never when to apply."""
    spans, begins, starts, ends, asked = {}, {}, {}, {}, []
    either = WHEN + r"(?:\s*(?:/|\bor\b)\s*" + WHEN + ")?"
    for head, said in told:
        said = re.sub(r"\b(1[0-2]|0?[1-9])/([0-3]?\d)/(?:20)?(\d\d)\b", lambda m: "%s %s, 20%s" % (MONTHS[int(m[1]) - 1], m[2], m[3]), said)
        said = re.sub(r"^(?:please )?(?:note|read)\b[^:]{0,40}: ", "", said, count=1, flags=re.I)
        asked += [m.lower() for m in re.findall(r"\b(winter|spring|summer|fall) 20\d\d\b", said, re.I)]
        whole = head[-90:] + " | " + said
        if NOT_RUNS.search(said) or NOT_RUNS.search(head[-90:]) and not re.search(r"\bprogram|\bintern", said, re.I) or not RUNS.search(whole):
            continue
        for m in re.finditer(r"(?<![/\w])" + either + TO + WHEN, said, re.I):
            one, two = m.groups()[:8], m.groups()[8:]
            year = one[3] or two[3] or one[7] or 2000
            lasts = _count(two, year) - _count(one, year)
            if 20 < (lasts if one[3] and two[3] else lasts % 360) < 370:
                season, span = re.findall(r"\b(winter|spring|summer|fall)\b", said[:m.start()], re.I), _day(one) + " – " + _day(two, True)
                spans[span], begins[span] = season[-1].lower() if season else "", _count(one, 2000) % 360
        for word, into in ((r"\b(?:start(?:s|ing)?|begin(?:s|ning)?|commenc(?:es?|ing))\b", starts), (r"\b(?:end(?:s|ing)?|conclud(?:es?|ing)|finish(?:es|ing)?)\b", ends)):
            m = re.search(word + r"(?:(?!\b(?:end|conclud|until|through|before|after|by)|[.;]).){0,90}?(?<!\w)" + either, whole, re.I)
            if m:
                into[_day(m.groups())] = 1
    if len(spans) > 1:                                           # winter's and summer's dates in a posting for one of them
        spans = {span: 1 for span, season in spans.items() if season and asked.count(season) > max([asked.count(a) for a in asked if a != season] or [0])} or spans
    for span in list(spans):                                     # "June – August" and "Jun 7 – Aug 13" are the same summer
        if len(spans) > 1 and not re.search(r"\d", span) and any(re.search(r"\d", x) and begins[x] // 30 == begins[span] // 30 for x in spans):
            spans.pop(span)
    for days in starts, ends:                                    # "June" and "June 7" are the same start
        for day in list(days):
            if len(days) > 1 and not re.search(r"\d", day) and any(re.search(r"\d", d) and re.search(r"\b" + d[:3], day) for d in days):
                days.pop(day)
    found, both = list(spans)[0] if len(spans) == 1 else "", sorted(spans, key=begins.get)
    if len(both) == 2 and begins[both[1]] - begins[both[0]] < 50:        # two groups: "from dates in May until August and June until September"
        found = " or ".join(both)
    if not found and len(starts) == 1:
        found = "%s – %s" % (list(starts)[0], list(ends)[0]) if len(ends) == 1 and not spans else "From " + list(starts)[0]
    if len(spans) == len(starts) == 1:                           # "June – August", and elsewhere "starts on June 7"
        begin, end = found.split(" – ")
        first, exact = list(starts)[0], lambda day: 2 * bool(re.search(r"\d", day)) or " " in day
        if " or " not in begin + first and exact(first) > exact(begin) and any(m[:3] in begin and m[:3] in first for m in MONTHS):
            found = first + " – " + end
    if not spans and not starts and any(AT_ONCE.search(head[-90:] + " | " + said) for head, said in told):
        found = NOW
    return found[:1].upper() + found[1:]


# The months in which a season's jobs start, with the co-ops from July to December in the fall.
SEASON = {"winter": (1, 3), "spring": (1, 4), "summer": (5, 7), "fall": (7, 10), "": (1, 12)}
SAID = re.compile(r"(?:\b(early|mid|late)[ -])?\b(%s)(?: (\d{1,2})(?!\d))?(?:,? (20\d\d))?|(?<=\bor )(\d{1,2})(?!\d)|(–|\bto\b)" % MONTH, re.I)


def starts(said, seasons, seen, title=""):
    """When it can start, by its dates ("Jun 7 – Jul 30 or Jun 21 – Aug 13"), its title ("May 2027 Leadership Program") or its seasons: ["2027-06-07", "2027-06-21"].
    What it leaves open is the first and the last day that it can be: "early June" is "2027-06-01/2027-06-09", and "Summer 2027" without
    any dates "2027-05-01/2027-07-31". seen is a day when the posting was up, for one that names no year or wants someone right away."""
    if said == NOW:
        return [seen + "/" + (date.fromisoformat(seen) + timedelta(60)).isoformat()]
    out, parts, named = [], [[]], [(m[1] or "").lower() and (m[1].lower(), int(m[2])) or ("", int(m[2])) for m in (re.fullmatch(r"(?:([A-Z][a-z]+) )?(20\d\d)", s) for s in seasons) if m]
    said = said or "".join(m[0] for m in re.finditer(r"\b%s 20\d\d\b" % MONTH, title)) * (not re.search(r"\bgrad|\bappl|\bdeadline|\bclass of", title, re.I))
    for part, month, day, year, other, to in SAID.findall(said):
        if to:
            parts.append([])
        elif other:                                              # "May 17 or 24"
            parts[-1] += [("", parts[-1][-1][1], int(other), parts[-1][-1][3])] if parts[-1] else []
        else:
            parts[-1].append((part.lower(), [m[:3].lower() for m in MONTHS].index(month[:3].lower()) + 1, int(day or 0), int(year or 0)))
    for n, group in enumerate(parts):
        after = parts[n + 1][0] if n + 1 < len(parts) and parts[n + 1] else None
        for part, month, day, year in group if n == 0 else group[1:] if after else []:      # between two dashes the first one ends what came before
            if not year and after and after[3]:
                year = after[3] - (after[1] < month)
            if not year:
                year = next((y for s, y in named if SEASON.get(s, (1, 12))[0] <= month <= SEASON.get(s, (1, 12))[1] + 1), named[0][1] if named else 0)
            if not year:
                year = int(seen[:4]) + ("%02d" % month < seen[5:7])
            last = calendar.monthrange(year, month)[1]
            first, last = (day, day) if 0 < day <= last else {"early": (1, 9), "mid": (10, 20), "late": (21, last)}.get(part, (1, last))
            out.append("%d-%02d-%02d" % (year, month, first) + ("/%d-%02d-%02d" % (year, month, last) if last > first else ""))
    if not out:
        out = ["%d-%02d-01/%d-%02d-%02d" % (y, a, y, b, calendar.monthrange(y, b)[1]) for (a, b), y in ((SEASON[s], y) for s, y in named if s in SEASON)]
    return sorted(set(out))


def within(days, room):
    """Whether the first days that one page gives (as starts has them) fit into what another one leaves open."""
    return bool(days) and all(any(r[:10] <= d[:10] and d[-10:] <= r[-10:] for r in room or []) for d in days)


# Programs, each with how it is written; "excel", "word", "access" and "outlook" are also plain words.
CODE = r"(?:Python|SQL|SAS|Stata|STATA|SPSS|MATLAB|Matlab|VBA|Tableau|Julia)"
ERP = r"(?:SAP|Oracle|Net ?[Ss]uite|NETSUITE|People[Ss]oft|QuickBooks|Dynamics|Sage|Xero|ERPs?|Coupa|Concur|BlackLine|Hyperion)"
NEXT = r"(?:\)?,? ?(?:and/or |and |or |& |/ ?|\()?(?:other |the |similar )?(?:Microsoft |MS |Oracle )?)"
TOOLS = [(name, re.compile(regex)) for name, regex in (
    ("Excel", r"\b(?:Excel|EXCEL)\b(?! (?:in (?:an?|the|this|your|our)|at|as)\b)|(?i:\b(?:microsoft|ms) excel\b|\bexcel (?:based|spreadsheets?|skills|models?|modeling|formulas|functions)\b)"),
    ("Google Sheets", r"(?i:\bgoogle sheets\b)"),
    ("PowerPoint", r"(?i:\bpower ?point\b)"),
    ("Word", r"\bWord\b(?! of\b)|(?i:\b(?:microsoft|ms) word\b|\bexcel, word\b|\bword,? (?:and )?(?:excel|power ?point)\b)"), ("Outlook", r"\bOutlook\b(?! (?:for|on|is)\b)"), ("Access", r"\bAccess\b(?! (?:to|for|is|our|your|and (?!Excel|Word|Outlook|Power))\b)"),
    ("Power BI", r"(?i:\bpower ?bi\b)"), ("Tableau", r"\bTableau\b"), ("Alteryx", r"(?i:\balteryx\b)"), ("SQL", r"\bSQL\b"), ("Python", r"\bPython\b"), ("VBA", r"\bVBA\b"),
    ("R", r"\b%s%s\bR\b(?!&)|\bR\b%s%s\b" % (CODE, NEXT, NEXT, CODE)), ("SAS", r"\bSAS\b"), ("Stata", r"\b(?:Stata|STATA)\b"), ("MATLAB", r"(?i:\bmatlab\b)"), ("SPSS", r"\bSPSS\b"),
    ("Snowflake", r"\bSnowflake\b"), ("Databricks", r"\bDatabricks\b"), ("Looker", r"\bLooker\b"), ("Superset", r"\bSuperset\b"), ("Power Automate", r"\bPower Automate\b"), ("Power Query", r"\bPower Query\b"), ("UiPath", r"\bUi ?Path\b"),
    ("QuickBooks", r"(?i:\bquick ?books\b)"), ("NetSuite", r"(?i:\bnet ?suite\b)"), ("SAP", r"\bSAP\b(?! (?:as|SuccessFactors))"), ("Oracle", r"\bOracle\b(?! (?:Hyperion|NetSuite))"), ("PeopleSoft", r"(?i:\bpeople ?soft\b)"),
    ("Workday", r"\bWorkday (?:Financials?|ERP|Finance|Accounting)\b|\b%s%s\bWorkday\b|\bWorkday\b%s%s\b" % (ERP, NEXT, NEXT, ERP)), ("JD Edwards", r"(?i:\bJ\.?D\.? edwards\b)|\bJDE\b"), ("Microsoft Dynamics", r"\b(?:Microsoft|MS) Dynamics\b|\bDynamics (?:365|GP|NAV)\b"),
    ("Sage", r"\bSage (?:Intacct|50|100|300)\b|\b%s%s\bSage\b" % (ERP, NEXT)), ("Xero", r"\bXero\b"), ("Yardi", r"(?i:\byardi\b)"), ("ADP", r"\b(?:using|with|in|through|on) ADP\b|\bADP (?:Workforce|Run)\b"),
    ("Hyperion", r"(?i:\bhyperion\b)"), ("Anaplan", r"(?i:\banaplan\b)"), ("Adaptive Planning", r"\bAdaptive (?:Planning|Insights)\b|\bWorkday Adaptive\b"), ("BlackLine", r"\bBlack[Ll]ine\b"), ("FloQast", r"(?i:\bfloqast\b)"), ("Workiva", r"\bWorkiva\b"),
    ("Coupa", r"\bCoupa\b"), ("Concur", r"\bConcur\b(?! with)"), ("Expensify", r"\bExpensify\b"), ("Salesforce", r"\bSalesforce\b"),
    ("CCH", r"\bCCH\b|(?i:\bpro ?system\b)"), ("UltraTax", r"(?i:\bultra ?tax\b)"), ("Lacerte", r"(?i:\blacerte\b)"), ("ProSeries", r"\bPro ?Series\b"), ("GoSystem", r"(?i:\bgo ?system\b)"), ("OneSource", r"(?i:\bone ?source\b(?= (?:tax|income|provision)|[,/)]))"), ("Corptax", r"(?i:\bcorptax\b)"),
    ("Bloomberg", r"\bBloomberg (?:[Tt]erminal|L\.?P)|\b(?:Fact[Ss]et|Capital IQ|CapIQ|Excel)%s\bBloomberg\b|\bBloomberg\b%s(?:Fact[Ss]et|Capital IQ|CapIQ|Excel)\b" % (NEXT, NEXT)), ("FactSet", r"(?i:\bfactset\b)"), ("Capital IQ", r"\b(?:Capital IQ|CapIQ)\b"), ("PitchBook", r"(?i:\bpitchbook\b)"),
    ("Argus", r"\b(?:Argus|ARGUS)\b"), ("CoStar", r"(?i:\bcostar\b)"), ("SharePoint", r"(?i:\bshare ?point\b)"), ("Visio", r"\bVisio\b"), ("Smartsheet", r"(?i:\bsmart ?sheets?\b)"), ("Adobe Acrobat", r"\bAcrobat\b"),
    ("Google Workspace", r"\bGoogle (?:Workspace|Suite|Docs)\b|\bG[- ]?Suite\b"), ("Microsoft Office", r"(?i:\b(?:microsoft|ms) office\b|\bmicrosoft 365\b|\boffice (?:suite|365)\b)"))]
SITE = re.compile(r"\bcookies?\b|\bservice provider\b|\bpowered by\b|\bjavascript\b", re.I)


def tools(told):
    """The programs it names; Microsoft Office only when none of its parts is named."""
    said = "\n".join(said for _, said in told if not SITE.search(said))
    office = "\n".join(said for head, said in told if re.search(r"\bexcel\b|power ?point|\boffice\b|microsoft|\bms\b|\bG?[Mm]ail\b", head + " " + said, re.I))        # "Word" and "Access" only next to their kind
    found = [name for name, regex in TOOLS if regex.search(office if name in ("Word", "Outlook", "Access") else said)]
    parts = {"Microsoft Office": {"Excel", "Word", "PowerPoint", "Outlook", "Access", "SharePoint"}, "Google Workspace": {"Google Sheets"}}
    return [name for name in found if not parts.get(name, set()) & set(found)]


MAJORS = [(name, re.compile(r"\b(?:%s)" % regex, re.I)) for name, regex in (
    ("Accounting", r"account(?:ing|ancy)\b(?! (?:information|firm|experience|principles|standards|role))"), ("Finance", r"financ(?:e|ial (?:management|engineering))\b"), ("Economics", r"econ(?:omics)?\b"),
    ("Business", r"business\b(?! (?:(?:data |and data )?analytics|law|development|or data analytics))"), ("International business", r"international business\b"), ("Mathematics", r"math(?:ematics)?\b"), ("Statistics", r"statistics\b"), ("Actuarial science", r"actuarial (?:science|studies|mathematics)\b"),
    ("Data analytics", r"data (?:(?:and |& |or business )?analy(?:tics|sis)|science)\b|(?<=, )analytics\b"), ("Business analytics", r"(?:data or )?business analytics\b"), ("Information systems", r"(?:information (?:systems|technology|management|science)|MIS)\b"), ("Information security", r"(?:information|cyber) ?security\b"),
    ("Computer science", r"(?:computer (?:engineering/)?(?:science|engineering)|software engineering)\b"), ("Engineering", r"(?<!financial )(?<!software )(?<!computer )engineering\b"), ("Taxation", r"tax(?:ation)?\b(?! (?:season|software|return|law|concept|experience))"),
    ("Management", r"(?:(?<=, )|(?<=\bor )|(?<=\band )|(?<=\bin )|(?<=\bof ))management\b(?! information)"), ("Risk management", r"risk management\b"), ("Supply chain", r"supply chain\b"), ("Real estate", r"real estate\b"), ("Public administration", r"public administration\b"), ("Public policy", r"public policy\b"))]
# Where the fields of study are listed, the same with coursework for when no degree is named, and what comes after the list.
STUDY = re.compile(
    r"\b(?:degrees?|majors?|minors?|programs?|bachelor\S*|master\S*|concentrat\w+|emphasis|focus|fields? of study|(?:areas?|courses?) of (?:study|interest)|students?|enrolled|B\.?[SA]\.?)(?: or (?:higher|\w+))?(?: \(\w+\))?(?:, preferably)? ?(?:in\b|of\b|for\b|:|–|-(?= )|\((?!\w+\))|(?:and|or) (?=\w+ related)|includ\w+(?: and not limited to| but (?:is |are )?not limited to)?|are\b)"
    r"|\bmajoring(?: in)?\b|\bstudying\b|\bfields such as\b|\bpursuing (?=(?:an? )?(?:account|financ|econ|business))", re.I)
COURSES = re.compile(r"\b(?:coursework|courses|background)(?: or [\w ]+?)? in\b", re.I)
AFTER = re.compile(
    r"\bwith (?!an? (?:concentration|major|focus|emphasis)|(?:junior|senior))|\bwho\b|;|(?<!e\.g)(?<!i\.e)\.(?= |$)|(?<!-)\brelated (?:field|area|discipline|degree|program|stud|major)\w*\b(?! \(|,? (?:such as|including|like)\b)|\bsimilar\b|\bor equivalent|\bgraduat(?:ion|ing|es?)\b|\bexpected\b|\bGPA\b|\band (?:an?|have|at|on track|expected|be|is)\b|\bexperience\b|\binterest", re.I)
SCHOOL = re.compile(r",? (?:from|at) an? (?:[\w-]+ ){0,3}(?:college|university|institution|school)(?: (?:or|/) (?:college|university))?\b|\bEmployment is conditioned upon continuance as a student.*", re.I)      # the second is every New York City college aide's


def majors(told):
    """The fields of study it names, at most five, accounting and finance before the rest."""
    found = {}
    for regex in STUDY, COURSES:
        for n, (head, said) in enumerate(told):
            before = re.search(r"([^.;:]{3,90}) (?:majors?|degrees?|program at an? (?:\w+ )?(?:college|university))\b(?! (?:in|of|for)\b)", said, re.I) if regex is STUDY else None        # "Finance, Accounting or Economics major"
            said = SCHOOL.sub("", said)
            lists = [said[m.end():] for m in regex.finditer(said)]
            if regex is STUDY and len(said.split()) < 9 and re.search(r"\b(?:degree|major|field|stud)\w*\b.*:$", head, re.I):
                lists.append(said)
            for listed in [AFTER.split(listed)[0] for listed in lists] + ([before[1]] if before and any(major.search(before[1][-45:]) for _, major in MAJORS) else []):
                for name, major in MAJORS:
                    spot = major.search(listed)
                    if spot:
                        found.setdefault(name, 1000 * n + spot.start())
        if found:
            break
    first = sorted(found, key=lambda name: (name not in ("Accounting", "Finance"), found[name]))[:5]
    return [name for name, _ in MAJORS if name in first]


# Accounting subjects, from the most telling to the most general.
TOPICS = [(name, re.compile(regex, re.I)) for name, regex in (
    ("Tax returns", r"\btax (?:returns?|preparation|filings?)\b(?! (?:submissions|software))|\bprepar\w+ (?:[\w-]+,? ){0,6}returns\b"),
    ("Tax provision", r"\btax provisions?\b|\bprovision[- ](?:process\w*|tie-?outs?|support)|\bASC 740\b"),
    ("Tax research", r"\btax(?:[- ]related| technical| planning and| preparation and| compliance and)? research\b|\bresearch\w*\b(?! and development)[^.;]{0,60}\btax (?:questions?|issues?|laws?|topics?|matters|rules|regulations|positions?|treatment)\b"),
    ("Reconciliations", r"\breconcil\w+"),
    ("Journal entries", r"\bjournal (?:entr(?:y|ies)|vouchers?)\b|\b(?:accounting|account|amortization|adjusting|preparing) entries\b"),
    ("Month-end close", r"\b(?:month|quarter|period)(?:/[\w-]+)?[- ]end\b(?! (?:payout|portfolio))|\b(?:monthly|quarterly|annual|financial|accounting|year[- ]end) clos(?:e|es|ing)\b|\bclos(?:e|ing) (?:process\w*|procedures|activities|cycles?|the books)\b"),
    ("Internal audit", r"(?<!external and )\binternal audit(?:s|ing)?\b(?! support)"),
    ("Audit testing", r"\baudit (?:testing|tests|fieldwork|field work|evidence)\b|\baudit procedures (?:executed|performed)|\b(?:perform|execut|conduct|complet)\w*[^.;]{0,30}\baudit procedures\b|\btest(?:s|ing)? (?:of |SOX )?(?:IT |client |internal |key )*controls?\b"
                      r"|\bcontrols? testing\b|\bsubstantive (?:tests?|testing|procedures)\b|\bSOX\)?(?: compliance)? testing\b|\bdetailed testing\b"),
    ("Auditing", r"\baudit client\b|\baudits, reviews\b|\baudit(?: and/or tax)? engagements?\b|\b(?:perform|conduct)\w*[^.;]{0,40}\baudits\b|\bfinancial (?:statement )?audits?\b"),
    ("Tax audits", r"\btax audits?\b|\baudits of (?:the )?taxpayers\b"),
    ("Internal controls", r"\b(?:internal|financial) (?:accounting |financial )?controls?\b|\bcontrol (?:testing|environments?|evaluation|deficienc\w+|gaps|design|narratives|documentation|matri\w+)\b|\btest(?:s|ing)? (?:of )?(?:client |key )?controls\b"),
    ("SOX", r"(?-i:\bSOX\b)|\bSarbanes"),
    ("Accounts payable", r"\baccounts?[- ]payables?\b|(?-i:\bA/?P\b)"), ("Accounts receivable", r"\breceivables?\b|(?-i:\bA/?R\b)"), ("General ledger", r"\bgeneral[- ]ledgers?\b|(?-i:\bG/?L\b)|\bsub-?ledgers?\b|\bledger activities\b"),
    ("Financial statements", r"\bfinancial statements?\b|\bincome statements?\b|\bbalance sheets?(?: and\b| analysis|,)"),
    ("Variance analysis", r"\bvariance (?:analy\w+|reports?|reporting)\b|\bflux(?:uation)? analysis\b|\bbudget[- ](?:to|vs\.?|versus)[- ]actuals?\b"
                          r"|\b(?=[^.;]*\b(?:financial|budgets?|actuals|revenues?|expenses?|data|results)\b)(?:analy[sz]\w*|explain\w*|flag\w*|document|identif\w+|investigat\w*|highlight\w*)\b[^.;]{0,70}(?<!price )\bvariances\b"),
    ("Budgeting", r"(?<!within )(?<!on )(?<!under )\bbudget(?:s|ing)?\b(?! guidelines)"), ("Forecasting", r"\bforecast(?:s|ing)?\b|\b(?:cash flow|financial) projections\b"),
    ("Financial modeling", r"\b(?:financial|valuation|forecast|cash flow|DCF|LBO)(?:,? (?:and )?\w+,?){0,3} model(?:s|ing|ling)?\b"), ("Valuation", r"\b(?<!inventory )valuations?\b(?! (?:advisory|comparison))|\bappraisals?\b"),
    ("Transfer pricing", r"\btransfer pricing\b"), ("Tax credits", r"\btax (?:credits?|incentives?)\b"), ("Cost segregation", r"\bcost segregation\b"), ("Tax planning", r"\btax (?:advice and |preparation and )?planning\b"),
    ("State and local tax", r"\bstate(?:,? and|,| &) local\b(?=[^.;]{0,35}\b(?:tax\w*|compliance))(?! (?:law|retirement|pay))|(?-i:\bSALT\b)|\bstate (?:income )?tax (?:apportionment|returns?|notices)"),
    ("International tax", r"\binternational tax"), ("Sales and use tax", r"\bsales (?:and|&|/|or) use\b|\bsales tax\b"), ("Property tax", r"\bproperty tax"), ("Tax compliance", r"\btax compliance\b"), ("1099s", r"\b1099\w*"),
    ("Fund accounting", r"\bfund accounting\b|\bcapital calls?\b|\bfund-(?:level|related)\b"), ("Cost accounting", r"\bcost accounting\b|\b(?:standard|product|job|inventory|project)[- ]cost(?:s|ing)?\b(?! (?:are|were|is)\b)|\bcost (?:analysis|analytics|tracking|allocations?)\b"),
    ("Inventory accounting", r"\binventory (?:accounting|valuation|reconciliations?|costing|counts?)\b"), ("Project accounting", r"\b(?:project|construction) accounting\b"), ("Revenue recognition", r"\brevenue (?:recognition|accounting)\b|\bASC 606\b"),
    ("Lease accounting", r"\blease accounting\b|\bASC 842\b"), ("Accruals", r"\baccru(?:als?|ed)\b"), ("Fixed assets", r"\bfixed[- ]assets?\b|\bdepreciation\b"), ("Payroll", r"(?<!property, and )\bpayroll\b"), ("Bookkeeping", r"\bbook-?keeping\b"), ("Invoicing", r"\binvoic(?:e|es|ing)\b|\bbillings?\b"),
    ("Expense reports", r"\bexpense reports?\b|\bT&E\b"), ("Consolidation", r"\bconsolidations?\b"), ("Intercompany transactions", r"\binter-?company\b"), ("Grants", r"(?<!stock )(?<!equity )\b(?:grants|grant (?:accounting|reporting|management|compliance|budgets?|funds|funding))\b"), ("Due diligence", r"\bdue diligence\b"),
    ("Forensic accounting", r"\bforensic accounting\b|\bfraud investigations?\b|\b(?:allegations|patterns) of fraud\b"), ("Risk assessment", r"\brisk(?: identification and)? assessments?\b|\bassess\w* (?:[\w-]+ ){0,2}risks?\b"),
    ("Audit support", r"\baudit (?:support|readiness|requests)\b|\bannual (?:[\w()]+ ){0,5}audits?\b|\b(?:support|assist|aid)\w*[^.;]{0,50}\baudits\b"), ("Workpapers", r"\bwork(?:ing)?[- ]?papers?\b"),
    ("Treasury", r"\btreasury\b|\bcash[- ]management\b|\bliquidity management\b"), ("Cash flow", r"\bcash flows?\b"), ("Financial planning", r"\bFP ?& ?A\b|\bfinancial planning\b"), ("GAAP", r"\bGAAP\b|\bgenerally accepted accounting"), ("IFRS", r"\bIFRS\b"),
    ("Technical accounting", r"\btechnical accounting\b|\baccounting research\b|\bresearch\w*\b[^.;]{0,60}\baccounting (?:standards|guidance|issues|policies)\b"), ("Financial reporting", r"\bfinancial reports?\b|\bfinancial reporting\b|\b(?:SEC|regulatory) reporting\b"),
    ("Financial analysis", r"\bfinancial (?:reporting and |statement )?analys[ei]s\b|\banaly[sz](?:e|es|ing) (?:and \w+ )?(?:historical )?financial\b|\banalyses of (?:\w+ )*financial\b"),
    ("Data analysis", r"\bdata (?:and )?analy(?:sis|tics?)\b|\banaly[sz](?:e|es|ing) (?!and data)(?:(?!financial)[\w-]+,? ){0,4}?data(?:sets?)?\b|\banalysis of (?:(?!financial)\w+ ){0,3}data\b"))]
# What the company or another team does, and the people the intern works with.
THEIRS = re.compile(r"^(?:(?:more )?about (?!the (?:role|job|position|opportunity|internship|program|team)|this|you)|who we are|get to know us|similar jobs|(?:technology|marketing|investor|strategic planning|human resources|sales(?! (?:and|&) use))\b)", re.I)
SERVICES = re.compile(r"\bofferings\b|\bprovides?\b[^.;]{0,80}\bservices\b|\b(?:practice|firm) provides\b|\bfull spectrum\b", re.I)
WITH = re.compile(r"(?:\b(?:collaborat\w+|coordinat\w+|partner\w*|liais\w+|interact\w*) (?:\w+ )?(?:with|across)\b|(?-i:\b[Ww]ork(?:s|ing)? (?:\w+ )?with (?=[A-Z]))).*?(?= to | on | in | while|[.;]|$)|\bteams? (?:like|such as)\b.*?(?= to | on | while|[.;]|$)|\breports? to\b.*?(?=[,.;]|$)", re.I)
WANTED = re.compile(r"\b(?:qualif\w+|requirements?|skills?|bring|education|nice to have|preferred|plus|you have|you should|need)\b", re.I)


def topics(told):
    """The accounting subjects it names, at most eight: the work before what one should know, and what comes up most first."""
    found = {}
    for head, said in told:
        if not THEIRS.search(head) and not SERVICES.search(said):
            said = WITH.sub("", said)
            for name, topic in TOPICS:
                if topic.search(said) and not (name == "Data analysis" and (re.search(r"\b(?:degree|major\w*|minor|bachelor\S*|master\S*)\b", said, re.I) or sum(bool(major.search(said)) for _, major in MAJORS) > 2)):
                    found[name] = found.get(name, 0) + (1 if WANTED.search(head) else 10)
    for more, less in (("Internal audit", "Audit testing", "Tax audits"), ("Auditing", "Audit support")), (("Auditing",), ("Audit support",)):          # the second say nothing more than the first
        if set(more) & set(found):
            found = {name: n for name, n in found.items() if name not in less}
    return [name for name, _ in sorted(TOPICS, key=lambda topic: -found.get(topic[0], 0)) if name in found][:8]


CPA = re.compile(
    r"\bCPA\b[- ](?:exam(?:ination)? )?(?:eligib|candida)|\b150[- ](?:college |academic )?(?:semester |credit |quarter )?(?:hours?|credits?|units)\b"
    r"|\b(?:sit for|on track|pursu\w+|obtain\w*|working towards?|intent\w*|intend\w*|goal|eligib\w+|requirements? (?:for|of)|educational requirements|qualif\w+|desire|plan(?:s|ning)? to|progress towards?)\b[^.;]{0,100}\bCPA\b(?! firm| practice)"
    r"|\bCPA (?:exam )?(?:eligibility|requirements|track|licens\w+ (?:is )?(?:required|preferred))", re.I)
NOT_CPA = re.compile(r"\b(?:reimburs\w*|bonus|assistance|sponsor\w*|support for|we offer|benefits?|paid)\b|\bcertification interest\b", re.I)


def cpa(told):
    """True when it wants people who are on the way to the CPA, not just because a CPA firm wrote it."""
    return any(CPA.search(said.replace("Certified Public Accountant (CPA)", "CPA")) and not NOT_CPA.search(said) for _, said in told)


NO = r"\b(?:not|no|none|never|unavailable|cannot|without|nor|own housing|unable|isn['’]t|won['’]t|don['’]t|doesn['’]t)\b"
PERKS = (
    ("Can lead to a full-time offer", r"\bfull[- ]?time\b[^.;]{0,30}\b(?:offers?|employment|positions?|roles?|opportunit\w+|conversion|job|hires?)\b|\bjoin (?:our|the) (?:team|firm|company) full[- ]?time\b|\breturn offers?\b|\bconvert\w*\b[^.;]{0,60}\bfull[- ]?time\b",
     r"\b(?:offer(?:s|ed)?|potential\w*|possib\w+|future|lead(?:s|ing)? to|convert\w*|conversion|return|path\w*|pipeline|consider\w*|perform|opportunity (?:to|for)|following|upon|after)\b"),
    ("Housing help", r"\bhousing\b", r"\bhousing (?:assistance|stipend|support|allowance|subsid\w+|(?:is |will be )?(?:provided|available|covered|included|offered))|\b(?:corporate|company|free|subsidi[sz]ed|company-paid|furnished|intern|provided?|provides|offers?) housing\b|\b(?:assist|assistance|help|support) (?:with |for |finding |in finding )?housing\b|\brelocation\b.*\bhousing, "),
    ("Relocation help", r"\brelocat\w+\b", r"\brelocation (?:assistance|stipend|support|allowance|package|bonus|help|(?:is |will be )?(?:provided|available|covered|offered))|\b(?:assist|assistance|help|support|stipend) (?:with |for )?(?:\w+,? (?:and )?){0,5}relocat|\brelocation: \w*assistance is (?:available|offered|provided)|\brelocation\b[^.;]{0,20}\bexpenses\b"),
    ("CPA exam help", r"\bCPA\b", r"\bintern[^.;]*\bCPA (?:exam|review|study|prep)\w*[^.;]{0,40}\b(?:reimburs\w+|assist\w*|support|bonus|fees?|materials|covered|paid)\b|\bintern[^.;]*\b(?:reimburs\w+|assist\w*|support|bonus|fees?|materials|becker)\b[^.;]{0,40}\bCPA (?:exam|review|study|prep|licen[cs]|certif)"),
    ("College credit possible", r"\bcredits?\b", r"\b(?:college|academic|class|course|school|university|internship) credit\b(?! hours?)|\b(?:earn|receiv|contribut|possib)\w*[^.;]{0,30} (?:academic|college|course|class|school) credits\b|\bfor (?:class |course )?credit\b[^.;]{0,30}\b(?:school|university|college)"))
NOT_PERK = re.compile(r"\bpermanent roles\b|\bcredit (?:card|risk|union)\b|\bcredits? required\b|\bauthori[sz]ation\b|\bsponsor", re.I)


def perks(told):
    """What interns get besides pay, never what the posting says they don't get."""
    found = {}
    for head, said in told:
        whole = (head + " " + said) if head.endswith(":") and len(head) < 80 else said
        for name, about, sure in PERKS:
            if name in ("Housing help", "Relocation help") and re.search(r"\b(?:when|where) applicable\b|\b401\(?k\b|\bparental leave\b|\bdental\b", said, re.I):          # what the staff gets
                continue
            if head != "#" and re.search(about, whole, re.I) and re.search(sure, whole, re.I) and not NOT_PERK.search(said):
                no = re.search(NO, re.sub(r"\b(?:not (?:an? )?|no )guarantee\w*", "", said), re.I)
                found[name] = not no and found.get(name, True)
    return [name for name, _, _ in PERKS if found.get(name)]


INBOX = re.compile(r"(?<![\w.@+-])([\w.+-]+@[\w-]+(?:\.[\w-]+)+)", re.A)
SHARED = re.compile(r"career|jobs?\b|jobs?[@._-]|recruit|talent|campus|intern|(?<![a-z])(?:hr(?![a-z])|human|early|apply)|application|hiring|staffing|college|university|student|employment|resume|^info@", re.I)          # not chr.smith@ or shuman@
OTHER_USE = re.compile(
    r"accommodat|accessib|disabilit|\bADA\b|\bassistance (?:applying|completing|with (?:the|your) application)|\bfraud|\bscam|\bphish|\bimpersonat|\blegitima|\bsuspicious|\bemail domain|\bthird part|\bprivacy|\bpersonal (?:data|information)|\bGDPR|\bCCPA|equal opportunity|\bEEO"
    r"|affirmative action|\bveteran|\bdiscriminat|\bharass|\bagenc(?:y|ies)\b|\bvendor|\breport an? (?:issue|concern)|\bunsubscribe", re.I)


def write(rows):
    """A shared inbox the posting gives for questions or applications, never one for accommodations or fraud, never a person's."""
    for i, (_, text) in enumerate(rows):
        for m in INBOX.finditer(text):
            around = " ".join(t for _, t in rows[max(0, i - 1):i]) + " " + text
            if SHARED.search(m[1].split("@")[0] + "@") and not OTHER_USE.search(around + " " + m[1].split("@")[0]) and re.search(r"\b(?:questions?|contact|apply|applications?|send|submit|e-?mail|inquir\w+|resumes?|information)\b", around, re.I):
                return m[1].rstrip(".")
    return ""


WISH = re.compile(r"\bprefer\w*|\bplus\b|\bnot (?:required|necessary|needed)\b|\bdesired\b|\bnice to have\b|\bideal\w*|\bbonus\b|\bhelpful\b|\basset\b|\bexcept\w*", re.I)
NAMED = r"((?:[A-Z][\w'’-]*\w(?:,? (?:or|and) (?=[A-Z])|,? (?=[A-Z]))?)+)"          # "Boston, Chelsea, Revere or Winthrop"
WHOSE = (
    ("students at ", re.compile(r"\b(?:enrolled (?:at|in)|students? (?:at|of|from)) ((?:an? |the )?(?!U\.?S|(?:American|Accredited|United|Four|Undergraduate|Bachelor|Master)\b)(?:[A-Z][\w.&'’-]+ )+(?:[Uu]niversity|[Cc]ollege)\b|(?:the )?University of " + NAMED[1:-1] + ")")),
    ("people who live in ", re.compile(r"\bresidents? of (?:the )?(?:(?:cit(?:y|ies)|towns?|state|county|commonwealth) of )?(?!U\.?S|United)" + NAMED)),
    ("", re.compile(r"\bonly (?:open|available) to (?:current )?((?:under)?graduate students)\b")))


def only(told):
    """"Only for people who live in Boston, Chelsea, Revere or Winthrop", when most students can't apply at all."""
    for head, said in told:
        who = []
        for words, regex in WHOSE:
            m = regex.search(said)
            before = head + " " + said[:m.start() + 5] if m else ""
            if re.search(r"\b(?:must|only|exclusively|limited to|restricted to)\b[^.;]*$", before, re.I) and not re.search(r"\b(?:if|notice|privacy|provide|pay|salary)\b", before, re.I) and not WISH.search(said):
                who.append(words + m[1])
        if who:
            return "Only for " + " or ".join(who)
    return ""


NEEDS = [(name, re.compile(regex, re.I)) for name, regex in (
    ("Driver's license", r"\bdriver['’]?s?['’]? licen[sc]e\b"),
    ("Maybe a car", r"\b(?:car|vehicle) (?:may|might) be (?:required|needed|necessary)\b"),
    ("Your own computer", r"\bmust have (?:an? |your |their )?(?:own|personal) (?:computer|laptop)\b"),
    ("Graduation within a year of the internship", r"\bgraduat\w+\b[^.;]{0,20}\bwithin (?:one|1|a) year of (?:the |your |this )?internship\b"))]
TONGUE = re.compile(r"\b(?:bilingual|fluen\w+|native|proficien\w+)\b[^.;]{0,40}?\b(Japanese|Spanish|Chinese|Mandarin|Cantonese|Korean|French|German|Portuguese|Italian|Russian|Polish|Arabic|Hebrew)\b", re.I)
COURSE = re.compile(r"\b(?:complet\w+|taken|passed)\b[^.;]{0,30}?(?:\b(one|two|three|four) |\b(?:introductory|basic|foundational|entry-level|[12]00[- ][^.;]{0,12}level) )(?:[\w-]+ ){0,2}?accounting (?:courses?|classes)\b|\bcompleted (?:an? )?(intermediate accounting)\b", re.I)


def needs(told):
    """["Driver's license"]: what one must have besides the studies, never what is only liked."""
    found, last = [], ""
    for head, said in told:
        if not WISH.search(said) and not (WISH.search(head) and head != "#"):
            found += [name for name, regex in NEEDS if regex.search(said)]
            way = re.search(r".{0,80}\b(?:reliable|own) (?:means of |form of )?transportation\b.{0,40}", said, re.I)
            if way:                                              # "Travel to assigned client locations is required", then "reliable transportation to those locations"
                found.append("A way to get to clients" if re.search(r"\bclients?\b", way[0] + (last if " those " in way[0] else ""), re.I) else "A way to get to work")
            tongue, course = TONGUE.search(said), COURSE.search(said)
            if tongue:
                found.append("Fluent " + tongue[1].capitalize())
            if course:
                found.append("Intermediate accounting" if course[2] else "%s accounting course%s" % (course[1].capitalize(), "s" * (course[1].lower() != "one")) if course[1] else "Introductory accounting courses")
        last = said
    return sorted(set(found), key=found.index)


KEYS = "does", "send", "length", "dates", "tools", "topics", "majors", "cpa", "perks", "write", "only", "needs"


def details(page):
    """{"does": [...], "send": [...], "length": "10 weeks", ...}, with only what the posting is clear about."""
    rows = lines(page)
    told = _told(rows)
    out = {"does": does(rows), "send": send(told), "length": length(told), "dates": dates(told), "tools": tools(told), "topics": topics(told), "majors": majors(told), "cpa": cpa(told), "perks": perks(told), "write": write(rows),
           "only": only(told), "needs": needs(told)}
    return {k: v for k, v in out.items() if v}
