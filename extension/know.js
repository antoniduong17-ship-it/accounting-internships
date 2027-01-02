// What a field asks for, and which answer fits. Nothing in here touches the page, so that the tests can run it by itself.
globalThis.aiKnow ??= (() => {
  const squeeze = s => String(s ?? "").replace(/[\u200b\u00ad]/g, "").replace(/\s+/g, " ").trim();
  // A label as the rules below read it: small letters, without the star or the word that says it is required.
  const plain = s => squeeze(squeeze(s).toLowerCase().replace(/[’‘`]/g, "'").replace(/[*✱＊•]/g, " ").replace(/\((required|optional|if (any|applicable)|must be completed)\)|\b(is )?required\.?$|\boptional$/g, " ")).replace(/[\s:.]+$/, "");

  // ---------- what it asks ----------
  // The first rule that fits decides. "" means: not for a program, the person answers that.
  // "Can you be in the office four days a week?" One answer settles these, unless the question also asks for dates, hours, a move or the like.
  const OFFICE = "(on.?site|in.?(the |an? |our )?office|in.?person|hybrid|commut|office location|(from|to|into) (the |an? |our )?(\\S+ ){0,4}offices?\\b|at the office)";
  const OFFICE_AND = /relocat|stipend|housing|own (expense|cost)|\bweeks\b|\d.?week\b|months?\b|\bterm\b|duration|\bdates?\b|\b(january|february|march|april|may|june|july|august|september|october|november|december)\b|\b20\d\d\b|hours|full program|overtime|travel|weekend|evening|remote|reside|\b(live|local|living)\b|understand|i confirm|busy season|client|offered a|after the|\bcar\b|driv|licen[cs]e|vaccin|lift|pounds|\bif\b|without|\bnot\b|n't\b|keep you|conflict|concern|issue|reason/;
  const RULES = [
    ["", /leave (this|it)?.{0,20}(blank|empty)|(do not|don't) (fill|enter|complete)|are you (a )?(human|robot)|honey ?pot/],
    ["", /\bi declare\b|^by (typing|signing|entering|checking|clicking|submitting|selecting)\b|\bif (it is |it's )?(different|other than)\b|\breferences\b|home ?town|where (are|were) you (from|born|raised)/],
    ["", /\bprint(ed)? name|\bname\b.{0,30}\b(typed|(as it )?appears above|to (confirm|sign))\b|\bname\b.{0,20}\bto confirm\b/],
    ["letter", /cover ?letter|letter of (interest|motivation|intent)|motivation letter|(message|note) to (the |our |your )?(hiring|recruit)/],
    ["transcript", /transcript/],
    ["resume", /\bresum[eé]\b|résumé|curriculum vitae|\bcv\b/],
    ["adult", /\b1[68]\b.{0,25}(year|age|older)|(age|older|least|over).{0,15}\b1[68]\b|legal(ly)? (working |of )?age/, /\b(and|or|but) (?!(older|over|above|up|greater|more)\b)|selective service/],
    ["", /\bi (have read|confirm|declare)\b|reasons? for leaving|dates? of (your )?employment|employment dates/],
    // Numbers that are nobody else's business, signatures, and what one should think about before answering.
    ["self", /\bage (group|range|bracket)\b/],
    ["", /social security|\bssn\b|birth|\b(your|current) age\b|^age$|driver|licen[cs]e|passport|captcha|password|(verification|security|one.?time|access) code|credit (card|score|history|check)|\bbank|account number|signature|\bsign(ed|ing)?\b(?!.{0,8}up)|initials|today'?s date|date signed|^date$/],
    ["", /relative|family member|related to|spouse|conflict of interest|compet(e|ition) (agreement|clause)|non.?(compete|solicit)|convict|felon|misdemeanor|crim(e|inal)|background (check|investigation)|drug (test|screen)|terminat|discharged|asked to resign|accommodation|restrictive covenant|independence/],
    ["", /\b(referred|referral|refer(ring)?)\b.{0,30}\b(by|name|employee|from|person|code|who)\b|name of (the )?(employee|person|referr)|who referred|employee (name|referral)/],
    // May they work here, and do they need help with a visa? A question that asks for both at once has its own answer.
    ["free", /(authori[sz]ed|eligible|able|right|permitted|legally|work).{0,90}without.{0,45}(sponsor|visa|restriction)|without.{0,30}sponsor|(authori[sz]ed|eligible|permitted|right to work).{0,120}\b(not|n't|never|no)\b.{0,60}sponsor|authori[sz]ed.{0,90}\bnow and in the future\b/],
    ["", /(authori[sz]ed|eligible|permitted|right to work|work authori[sz]ation)\b.{0,120}\b(and|or|but)\b.{0,60}\b(require|need|sponsor)/],      // two questions in one
    ["sponsor", /\b(requir|need|necessitat|seek|want|depend)\w*\b.{0,90}(sponsor|immigration case)|sponsor(ship|ed|ing)?\b.{0,60}\b(requir|need|necessary|now or)|^(visa |immigration |employment |work )*sponsorship( status| information)?$/],
    ["", /sponsor/],
    ["", /\bvisa\b|h-?1b|\bopt\b|\bcpt\b|citizen|immigration|green card|permanent resident|export control|u\.?s\.? person/],
    ["work", /\b(authori[sz]ed|eligible|permitted|entitled|allowed|legally able|able to legally|right|permission|authori[sz]ation|eligibility) (to |for )(be )?(lawfully |legally |currently )?(work(?! (overtime|at a|from|on|nights|weekends))|employ)|\blegally (work|be employed)\b|\bwork (authori[sz]ation|eligib)|employment (authori[sz]ation|eligib)|right to work/, /\b(and|or|but) (do|are|will|have|can|able|willing|not|if)\b|work.?study/],
    ["before", /(ever|previous(ly)?|current(ly)?|former(ly)?|past|prior|already|once).{0,60}\b(work(ed|ing)?|employ(ed|ee|ment)?|intern(ed)?)\b.{0,60}\b(for|by|at|with|here|us|of)\b|\b(work|employ|intern)(ed)? .{0,50}\b(before|previously|in the past)\b|^have you (worked|interned|been employed) (at|for|with|by)\b|(current|former|previous) (employee|intern)\b/, /experience|authori|sponsor|accounting|industry|how (many|long)|school|student|university|salary|compensation|position|title|why|reason|enrolled|\bappl(y|ied|ying|ication)|interview|\bknow\b|\banyone\b|client|customer|competitor|vendor|supplier|auditor|government/],
    ["move", /relocat/, /assistance|package|reimburse|stipend|own (expense|cost)/],
    ["", /pronoun/],
    ["self", /religio|gender|\bsex\b|\braces?\b|racial|ethnic|hispanic|latin[oax]|veteran|military|armed forces|disabilit|disabled|sexual orientation|transgender|lgbt|identify as/],
    ["position", /\b(position|job|role|internship)\b.{0,24}\b(apply|applied|desired|of interest|interested in|seeking)|\b(apply(ing)?|applied|interested in|desired)\b.{0,24}\b(position|job|role|internship)\b|^(position|job title)$/, /why|how|hear|salary|pay|start|when|current|previous|before|qualif|experience|willing|relocat|what (interests|attracts)|^(are|do|have|will|would|did|can) you/],
    ["office", new RegExp(`${OFFICE}.*\\b(can|could|will|would|are|do) you\\b.{0,50}\\b(able|willing|comfortable|available|meet|commit|work|follow|okay?)\\b|^(can|could|will|would|are|do) you\\b.{0,60}\\b(able|willing|comfortable|available|commit|work|come|commute|follow|okay?)\\b.{0,90}${OFFICE}|please confirm (that )?you (can|are able to|will) (work|come|commute).{0,30}${OFFICE}`)],
    ["", /(travel|commut|overtime|weekend|on.?site|in.?(the )?office|in.?person|hybrid|busy season|hours per week).{0,80}/, /when|how did/],
    ["school", /^(what|which) (school|university|college)( or (university|college|school))? (are|do|did|were) you\b/, /when|year|date/],
    ["", /\b(school|university|college|institution|campus|employer|company|work|job)('s)? (location|city|state|country|address|phone|zip)\b|location of (the |your )?(school|university|college)/],
    // School comes before dates and places, because "School start date" and "University city" are about the school.
    ["", /high school|secondary school|\bged\b/],
    ["", /^scale|\bg\.?p\.?a\.? scale|grading scale|^out of|(major|accounting|core).{0,12}\bg\.?p\.?a\b|\bg\.?p\.?a\b.{0,12}(major|in accounting)/],
    ["gpa", /\bc?\.?g\.?p\.?a\.?\b|grade point|overall result|cumulative (average|grade)/, /minimum|at least|above|higher/],
    ["grad", /(?<!under)graduat(e|ing|ion).{0,40}(date|year|month|when|semester|term|quarter|time|expected|anticipated)|(date|year|month|when|expected|anticipated|projected|estimated|planned).{0,40}(?<!under)graduat|^graduat(ion|ing)$|degree (completion|conferr|conferral|date)|(completion|conferral) date|(when|what year|which year)\b.{0,40}\b(complet|finish|receiv|earn|obtain)(e|ed|ing)?\b.{0,30}\b(degree|program|studies|university|college)/, /high school|first|undergrad.*master|\b(mba|ph\.?d|master'?s?|juris)\b.{0,20}(program|degree|graduat)|potential|^are you\b.*\b(student|enrolled)\b|^(?!.*graduat).*\b(internship|co-?op|latest)\b/],
    ["degree", /(highest|current|level).{0,40}(degree|education).{0,40}(in progress|in process|pursuing|working (on|towards?)|enrolled|expected|anticipated)/],
    ["enrolled", /(currently|presently|actively|now).{0,25}(enrolled|attend|pursuing|a student|studying|in school|in college)|^will you (still )?(remain|be|continue to be) (still )?(enrolled|an? (active |current |full.?time )?student|in school|in college)|^will you (be )?(return(ing)?|go(ing)? back) to (school|college|university|campus)|are you (an? )?(enrolled|student|current student|undergraduate|college student|full.?time student)/, /what|which|where|name of|\byear\b|when\b|\b(university|school|college|institution) (that )?you\b/],
    ["year", /(class|academic|school|current|college|undergraduate|grade) (standing|year|level|status)|year (in|of) (school|college|university|study|program)|(what|which) year are you|class of study|(academic|student) (classification|status)/, /as of|will you be|next|rising|during|at the time|by the|upcoming|summer|fall|spring|graduat|start|attended/],
    ["minor", /\bminor\b/, /major/],
    ["major", /\bmajors?\b|field of study|fields? of study|discipline|concentration|(area|course|program) of study|degree (program|subject)|specialization/, /gpa|minimum|credits/],
    ["finished", /^(is )?(your |the )?(degree|education|studies) (complete|completed|conferred|received|earned|awarded|obtained|finished)\??$|^((did|have) you (already )?)?graduated?( (from|with) .{0,40})?\??$|^(did|have) you (already )?(complete|finish|receive|earn|obtain)d? (your|this|the) (bachelor'?s? |undergraduate |college )?(degree|studies|education)\??$/, /high school|diploma|\bged\b/],
    ["", /(degree|education).{0,30}(complet|attain|earned|obtained|achieved|received)|(complet|attain|earned|obtained|achieved|received|highest).{0,30}(degree|education)/],
    ["degree", /\bdegree\b|level of education|education level|(degree|qualification) type|qualification/, /do you (have|hold)|when|date/],
    ["school", /\b(school|university|college|institution|alma mater|campus)\b/, /date|year|city|state\b.{0,12}$|location|club|organi|activit|email|address|country|phone|contact|visit|event|fair|recruit|hear|business school\?|housing|source/],
    // When, and for how much.
    ["stay", /\b(start|begin)(ning|ing)?\b.{0,24}(\band\b|\bto\b|[-–\/]|\bthrough\b).{0,16}\b(end|finish)(ing)?\b|(dates? of|dates? for|your|what) (your )?availab(ility|le) dates?|what dates\b.{0,40}\bavailab|availability\b.{0,40}\bdates\b|^availab(ility|le) dates$/, /hours|days per|weekend|time of day/],
    ["until", /(available|availability).{0,20}(until|through|till|end)|(last|end|final) (day|date)|until (when|what)|when (do|must|will) you.{0,20}(end|finish|leave|return)|latest.{0,30}\b(date|day|end)\b/],
    ["start", /\b(start(ing)?|begin(ning)?|available|availability|earliest|join|commence)\b.{0,40}\b(date|day|when|work(ing)?|start|begin|from|on|month|year)\b|\b(date|day|when|earliest|soon)\b.{0,40}\b(start|begin|available|availability|join|commence)\b|^(start|availability|date available|available|from)$/, /season|semester|program|which (term|internship)|hours|days|schedule/],
    ["pay", /salary|compensation|\bpay\b.{0,15}(rate|expect|range|require|desire)|(desired|expected|hourly|minimum|requested|target).{0,12}(pay|rate|wage)|\bwages?\b|remuneration/, /current|previous|last|history|ending|starting|agree|acknowledge|understand/],
    ["heard", /how (did|have) you (first )?(hear|find|learn|discover|come|become|get)|where (did|have) you (first )?(hear|find|see|learn|discover)|(referral|application|candidate|applicant|job|recruit(ing|ment)|lead|hiring)('s)? source|^source$|^source\b.{0,20}$|hear about|how were you introduced/, /which|specif|other|please (list|name|provide|enter)|if you|name/],
    // Who they are.
    ["", /(reference|supervisor|manager|advis[oe]r|professor|faculty|coach|counsel(l)?or|teacher|mentor|emergency|guardian|parent|spouse|partner|representative|relative|roommate|colleague|employer|company|recruiter|contact person|friend)('s)?\b.{0,20}(name|phone|e-?mail|number|address|contact|title)|(name|phone|e-?mail|address|title|number) of (your |the |an? )?((last|previous|current|former|most recent|academic|faculty|campus) )*(reference|supervisor|manager|advis[oe]r|professor|counsel(l)?or|representative|relative|employer|company|last|previous|current)\b|\breferr(er|al|ed)\b.{0,60}(name|phone|e-?mail)|(name|phone|e-?mail)\b.{0,40}\breferr(er|al|ed)\b|\bemergency\b|(can ?not|can'?t|unable to) reach you/],
    ["", /middle|maiden|\bsuffix\b|\bprefix\b|salutation|^title$|^mr|other names|also known|former name|previous name|alias|pronounc|phonetic|local (given|family|first|last)/],
    ["preferred", /(preferred|chosen|nick) ?(first )?name|nickname|goes by|prefer to be called|like to be called/],
    ["first", /\b(first|given|fore) ?names?\b|^first$|^legal first/, /last|family|sur|and/],
    ["last", /\b(last|family|sur) ?names?\b|^last$|^surname/, /first|given/],
    ["full", /^(what is |what's |please (enter|provide|type) )?(your |full |legal |complete |applicant('s)? |candidate('s)? |student('s)? |my )*(full |legal |complete )?name( \(.{0,40}\)|,? as .{0,40})?\??$|first (name )?(and|&|\/|,) ?last( name)?|first,? (middle,? )?(and )?last/],
    ["", /(alternate|alternative|secondary|other|second|additional|work|business|office)\b.{0,8}(e-?mail|phone|number)|\bfax\b|e-?mail (me|updates|notif|alert|type|preference)|best time|okay to (call|text)|may we (call|text|contact)|text message|preferred (method|contact|language)/],
    ["email", /e-?mail/],
    ["phonetype", /(phone|number|device).{0,10}\btype\b|type of (phone|device)|phone device/],
    ["code", /(country|phone|calling|dial(ing|ling)?|international).{0,14}\bcodes?\b|country.{0,8}(phone|calling)/, /postal|zip/],
    ["", /\bext(ension)?\b/],
    ["phone", /phone|\bmobile\b|\bcell(ular)?\b|^tel(ephone)?\b|contact number/],
    ["linkedin", /linked ?-?in/],
    ["", /git ?hub|twitter|facebook|instagram|stack ?overflow|behance|dribbble|tiktok|\bx\.com|youtube/],
    ["site", /\bweb ?site\b|portfolio|personal (site|page|url)|\bblog\b|^(url|link)s?$|other (link|url)/],
    ["where", /(city|town)\b.{0,6}(,|and|&|\/) ?(state|country|province)|(current |your |home |present )?location( \(city\))?$|where (are|do) you (currently |now |presently )?(located|live|based|reside|living|residing)|(city|place|town) of residence|current (city|residence)|based in$/, /prefer|desired|office|interested|which|job|applying|willing/],
    ["", /(line|address) ?(2|two|3|three|4)\b|\bapt\b|apartment|\bsuite\b|\bunit\b|county|neighbou?rhood|p\.?o\.? box/],
    ["zip", /\bzip\b|postal|post ?code/],
    ["city", /\bcity\b|\btown\b|municipality|suburb|locality/, /prefer|desired|office|interested|which|willing/],
    ["country", /\bcountry\b/, /other than|outside|from which|code/],
    ["state", /^((home|current|your|us|u\.s\.?|mailing|permanent|address) )?(state|province|region)\b|state ?(\/|or|,) ?(province|region|territory)|province|state of residence|(which|what) (u\.?s\.? )?state (do|are) you/, /united states/],
    ["street", /\b(street|mailing|home|permanent|current|residential|postal|physical|present)?\b ?\baddress\b( ?line)?( ?(1|one))?( \(.{0,30}\))?$|^(street|address)\b|street (name|number)/, /web|url|ip |same|different|lived|how long/],
  ];
  const YES_NO_KEYS = new Set("work sponsor free adult before move office enrolled finished self".split(" "));
  const NAMED = new Set("school degree major minor position year street city state zip country where first last full preferred email phone resume transcript letter pay grad began gpa".split(" "));
  // What agrees, allows, signs or admits something is for the person alone, whatever else is in it: "I am 18 or older and agree to a background check".
  const OATH = /\b(agree(ing)?|consent(ing)?|acknowledg(e|ing|e?ment)|accept|certify(ing)?|attest(ing)?|swear|waive|hereby|understand)\b|\bi (do )?affirm\b|\b(authori[sz]e|allow|release)\b|\bpermission\b(?! to work\b)|\b(may|can|could|are|should) we\b/;
  const OPEN = /^(why|what|how|describe|tell|explain|share|when|where|which|who|in \d+)\b/, WHO = new Set("first last full preferred email phone street city state zip where country linkedin site school degree major gpa grad".split(" "));
  // A yes or no about your own standing holds only for the plain question. These words turn it into another one.
  const KIN = /\b(household|mother|father|parents?|guardian|brother|sister|siblings?|child(ren)?|sons?|daughters?|husband|wife|spouse|partner|friends?|relatives?|family|any(one|body)|some(one|body))\b/;
  const TWIST = /\b(under|below|younger|less than|a minor|since|until|after|convict\w*|arrest\w*|denied|refused|revoked|expir\w*|renew\w*|temporary|prevent\w*|prohibit\w*|barred|bound|dismissed|disciplin\w*|fired|terminated|laid off|contact|overtime|rehire|expense|reimburs\w*|repay\w*|based on|subject to|non.?compete|drug|background)\b|(?<!\bwithout\b.{0,40})\b(restrict|limit)/;
  const ANOTHER = /^(are|is|do|does|did|have|has|will|would|can|could|were|was|may)\b(?!(,? (now|currently|also|both|either))*,? (you|i)\b)/;      // "Does your father work here?"
  const NOT_ABLE = /\b(unable|unwilling|uncomfortable|unavailable|ineligible|not (be )?(currently |legally )?(able|willing|comfortable|available|authori[sz]ed|eligible|permitted))\b/;      // "Are you unable to relocate?"
  const twisted = (key, t) => key !== "self" && (KIN.test(t) || NOT_ABLE.test(t)) || !/^(enrolled|finished|self|sponsor)$/.test(key) && (TWIST.test(key === "office" ? t.replace(/\bsince\b/g, "") : t) || ANOTHER.test(t)) || key === "sponsor" && /\b(denied|refused|revoked|ever been|referred)\b/.test(t);
  const ABROAD = /\b(united kingdom|u\.?k|great britain|england|scotland|ireland|canada|netherlands|germany|france|spain|italy|poland|switzerland|sweden|denmark|norway|belgium|austria|portugal|european union|e\.?u|europe|india|singapore|hong kong|china|japan|korea|taiwan|australia|new zealand|mexico|brazil|israel|dubai|u\.?a\.?e|emirates|south africa)\b/i, HERE = /\b(United States|U\.S|USA?|America)\b/;
  // "If yes, what type?" belongs to the answer before it.
  const FOLLOWS = /^if (yes|so|no)\b|^if (you )?(selected|chose|choose|answered|checked|marked|other|["“'])|^if .{0,40}\b(not listed|isn't listed|not (on|in) the list|other)\b/;
  // Long labels explain themselves, before or after they ask. So the sentence with the question mark decides, and two different questions in one are for the person.
  const SENTENCE = /(?<=[.!?:])(?<!\b[A-Za-z]\.)(?<!\b(?:[Ii]nc|[Cc]o|[Ll]td|[Cc]orp|[Nn]o|[Ss]t|[Dd]r|[Mm]rs?|[Mm]s|vs)\.)\s+(?=[A-Z"“(])/;
  function asks(text) {
    const whole = squeeze(text);
    if (!plain(whole)) return null;
    if (FOLLOWS.test(plain(whole))) return "";
    const keys = [...new Set(whole.split(SENTENCE).filter(x => x.includes("?") && !FOLLOWS.test(plain(x))).map(one).filter(k => k !== null))];
    const key = keys.length > 1 ? "" : keys.length ? keys[0] : one(whole);
    return key === "office" && OFFICE_AND.test(plain(whole)) ? "" : key;
  }
  function one(text) {
    const t = plain(text);
    // "Will you graduate between December 2028 and June 2029?", "Is your GPA 3.0 or higher?": the other answers settle these.
    if (/^(are|will|do|does|is|have|did)\b/.test(t) && !/high school/.test(t)) { if (/(?<!under)graduat/.test(t) && span(t)) return "within"; if (/\bg\.?p\.?a\b/.test(t) && grades(t)) return "above"; }
    if (!OPEN.test(t) && OATH.test(t)) {                     // "Phone. By giving it you agree to …" still asks for the phone
      const head = plain(t.split(/[.(;:]|\s[-–—]\s/)[0]), key = head !== t && head && !OATH.test(head) ? one(head) : "";
      return WHO.has(key) ? key : "";
    }
    const yesno = /^(are|is|am|do|does|did|will|would|can|could|have|has)\b/.test(t) && !/\b(provide|share|tell|list|enter|specify|indicate)\b/.test(t);      // such a question wants a yes or a no, and not the name of a school
    for (const [key, yes, no] of RULES) if (yes.test(t) && !(no && no.test(t)) && !(yesno && (NAMED.has(key) || /^(start|until|stay)$/.test(key) && !/\b(start|begin|when|date|earliest)\b/.test(t)))) return /^(work|sponsor|free)$/.test(key) && ABROAD.test(t) && !HERE.test(text) || YES_NO_KEYS.has(key) && twisted(key, t) ? "" : YES_NO_KEYS.has(key) && (/^if (not|applicable|the answer)\b/.test(t) || key !== "self" && /^if you\b/.test(t)) ? "" : key;
    return null;
  }
  // What browsers themselves call the fields, and what programmers do. Only for fields whose label says nothing.
  const TOKENS = { "given-name": "first", "family-name": "last", name: "full", email: "email", tel: "phone", "tel-national": "phone", "street-address": "street", "address-line1": "street", "address-level2": "city", "address-level1": "state", "postal-code": "zip", country: "country", "country-name": "country", "tel-country-code": "code" };
  const token = text => TOKENS[String(text || "").toLowerCase().split(/\s+/).filter(t => !/^(section-.*|shipping|billing|home|work|mobile|webauthn)$/.test(t)).pop()] || null;
  const NAMES = [["first", /^(f|first|given|fore)[ _-]?name$/], ["last", /^(l|last|family|sur)[ _-]?name$/], ["email", /^(e-?mail([ _-]?address)?|user[ _-]?email)$/], ["phone", /^((cell|mobile|tele)?[ _-]?phone([ _-]?number)?|tel|mobile)$/], ["city", /^(city|town)$/], ["zip", /^(zip|postal|post)[ _-]?(code)?$/], ["state", /^(state|region|province)$/], ["street", /^(street|address)[ _-]?(line)?[ _-]?1?$/], ["linkedin", /linked[ _-]?in/]];
  function byName(text) {
    const t = squeeze(String(text || "").replace(/([a-z])([A-Z])/g, "$1 $2").toLowerCase().replace(/[\[\]._:-]+/g, " ").replace(/\b(input|field|text|txt|candidate|applicant|applications?|job|form|user|your|legal|systemfield|contact|personal|profile|\d+)\b/g, " ").replace(/_/g, " "));
    for (const [key, is] of NAMES) if (is.test(t)) return key;
    return null;
  }

  // ---------- dates ----------
  const MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"], SEASONS = { spring: [0, 5], summer: [5, 7], fall: [8, 11], autumn: [8, 11], winter: [11, 11] };
  const monthOf = w => MONTHS.findIndex(m => w.length > 2 && m.startsWith(w.replace(/\.$/, "").slice(0, 3)) && (m.startsWith(w.replace(/\.$/, "")) || w.startsWith("sept")));
  const two = n => String(n).padStart(2, "0");
  // The months an answer covers, counted from year 0: "May 2028", "Dec 2028 - June 2029", "Spring 2029", "2029 or later".
  function span(text) {
    const t = plain(text).replace(/[–—]/g, "-"), found = [];
    for (const m of t.matchAll(/(?:\b([a-z]{3,9})\.?,?(?: ?(?:\/|-|to|or|and|through) ?([a-z]{3,9})\.?,?)? ?(?:of )?)?\b(20\d\d)\b|\b(\d{1,2}) ?[\/.-] ?(20\d\d)\b/g)) {
      if (m[5]) { found.push([m[5] * 12 + +m[4] - 1, m[5] * 12 + +m[4] - 1]); continue; }
      const year = m[3] * 12, part = w => { if (!w) return null; const i = monthOf(w); return i >= 0 ? [i, i] : SEASONS[w] || null; }, a = part(m[1]), b = part(m[2]);
      if (a && b) found.push([year + a[0] - (a[0] > b[1] ? 12 : 0), year + b[1]]); else if (a || b) found.push([year + (a || b)[0], year + (a || b)[1]]); else found.push([year, year + 11]);
    }
    if (!found.length) return null;
    const from = Math.min(...found.map(f => f[0])), to = Math.max(...found.map(f => f[1]));
    if (/\b(or|and) (later|after|beyond)|^(after|later than)|\blater$|onwards?|\+$|beyond/.test(t)) return [/^(after|later than)/.test(t) ? to + 1 : from, Infinity];
    if (/\b(or|and) (earlier|before|prior)|^(before|prior to|earlier than)|earlier$/.test(t)) return [-Infinity, /^(before|prior to|earlier than)/.test(t) ? from - 1 : to];
    return [from, to];
  }
  // A date the way the field wants it. hint is its placeholder or label; full says that it takes a whole date and not only month and year.
  function dated(value, hint = "", type = "text") {
    const [y, m, d] = String(value).split("-"), h = hint.toLowerCase(), day = d || "01";
    if (type === "date") return `${y}-${m}-${day}`;
    if (type === "month") return `${y}-${m}`;
    if (/^mm?$/.test(h)) return m;
    if (/yyyy-mm-dd/.test(h)) return `${y}-${m}-${day}`;
    if (/dd ?[\/.-] ?mm/.test(h)) return "";
    if (/mm?-dd?-yy/.test(h)) return `${m}-${day}-${y}`;
    if (/mm? ?[\/-] ?dd? ?[\/-] ?yy/.test(h) || /\d\d?\/\d\d?\/\d{4}/.test(h)) return `${m}/${day}/${y}`;
    if (/mm? ?[\/-] ?yyyy/.test(h)) return `${m}/${y}`;
    if (/\byyyy\b/.test(h) && !/\bmm?\b/.test(h) || /\byear\b/.test(h) && !/month|date/.test(h)) return y;
    const name = MONTHS[m - 1].replace(/^./, c => c.toUpperCase());
    if (/\bmonth\b/.test(h) && !/year|date/.test(h)) return name;
    return d ? `${name} ${Number(d)}, ${y}` : `${name} ${y}`;
  }

  // The month that a date shows, as [year, month], if it says so clearly.
  function monthIn(text) {
    const t = plain(text), m = /^(20\d\d)[-\/.](\d\d?)\b/.exec(t); if (m) return [+m[1], +m[2]];
    const n = /^(\d\d?) ?[\/.-] ?(?:\d\d? ?[\/.-] ?)?(20\d\d)$/.exec(t); if (n) return [+n[2], +n[1]];
    const w = /^([a-z]{3,9})\.? (?:\d\d?(?:st|nd|rd|th)?,? )?(20\d\d)$/.exec(t), i = w ? monthOf(w[1]) : -1; return i >= 0 ? [+w[2], i + 1] : null;
  }

  // ---------- which of the offered answers ----------
  const STATES = { AL: "alabama", AK: "alaska", AZ: "arizona", AR: "arkansas", CA: "california", CO: "colorado", CT: "connecticut", DE: "delaware", DC: "district of columbia", FL: "florida", GA: "georgia", HI: "hawaii", ID: "idaho", IL: "illinois", IN: "indiana", IA: "iowa", KS: "kansas", KY: "kentucky", LA: "louisiana", ME: "maine", MD: "maryland", MA: "massachusetts", MI: "michigan", MN: "minnesota", MS: "mississippi", MO: "missouri", MT: "montana", NE: "nebraska", NV: "nevada", NH: "new hampshire", NJ: "new jersey", NM: "new mexico", NY: "new york", NC: "north carolina", ND: "north dakota", OH: "ohio", OK: "oklahoma", OR: "oregon", PA: "pennsylvania", RI: "rhode island", SC: "south carolina", SD: "south dakota", TN: "tennessee", TX: "texas", UT: "utah", VT: "vermont", VA: "virginia", WA: "washington", WV: "west virginia", WI: "wisconsin", WY: "wyoming" };
  const ANY = { bachelor: [/^bachelor'?s?'?( degree)?( \(.*\))?$/, /bachelor/, /^undergraduate( degree)?$|(4|four).?year/], associate: [/associate/, /(2|two).?year/], master: [/^master'?s?'?( degree)?( \(.*\))?$/, /master/] };
  const DEGREES = {
    "Bachelor of Science": [/bachelor.{0,7}\bscience\b(?!.*(business|engineering|nursing|computer))/, /^b\.? ?s\.?c?\.?(?![a-z])(?!.*(business|nursing))/, ...ANY.bachelor], "Bachelor of Arts": [/bachelor.{0,7}\barts\b/, /^b\.? ?a\.?(?![a-z])/, ...ANY.bachelor],
    "Bachelor of Business Administration": [/bachelor.{0,7}business/, /^b\.?b\.?a\b/, ...ANY.bachelor], "Associate degree": ANY.associate, "Master of Science": [/master.{0,7}\bscience\b/, /^m\.? ?s\.?c?\.?(?![a-z])/, ...ANY.master],
    "Master of Business Administration": [/business administration|m\.?b\.?a\b/, ...ANY.master], "Master of Accounting": [/master.{0,7}account/, /^m\.?acc|^msa\b/, ...ANY.master],
  };
  const CLASSES = { "first-year": /fresh|first|\b1st/, freshman: /fresh|first|\b1st/, sophomore: /soph|second|\b2nd/, junior: /junior|third|\b3rd/, senior: /senior|fourth|\b4th/ };
  const DECLINE = /\b(not|don't|dont|rather not)\b.{0,22}\b(answer|say|disclose|identify|specify|respond|provide|state|share|self|report|declare|indicate)\b(?!.{0,3}\b(as|with)\b)|declin|prefer not|rather not|choose not|not (disclosed|specified|declared|stated|disclose)|no answer|undisclosed/;      // but "I do not identify as …" is an answer
  const isSelf = names => { const all = names.map(plain); return all.some(t => DECLINE.test(t)) && /disabilit|veteran|hispanic|latino|\b(fe)?male\b|\bwom[ae]n\b/.test(all.join(" ")); };
  const NO = /^(no|n|false)\b(?! (answer|preference))|^i('m| am| do| have|'ve| will)? ?(not|never)\b|^(i )?(don't|haven't|won't)\b|\b(not|n't|never) .{0,14}(require|need|authorized|work|employ)/, YES = /^(yes|y|true)\b|^i (am|do|have|will|can|currently)\b/;
  // One and only one: two answers that both begin with "Yes" mean different things, and only the person knows which is right.
  const only = (texts, is) => { const at = texts.map((t, i) => is(t) ? i : -1).filter(i => i >= 0); return at.length === 1 ? at[0] : -1; };
  function yesNo(texts, want) {
    const exact = texts.indexOf(want); if (exact >= 0) return exact;
    return only(texts, t => want === "no" ? NO.test(t) && !DECLINE.test(t) : YES.test(t) && !NO.test(t));
  }
  const narrowest = (texts, read, holds) => { let best = -1, size = Infinity; texts.forEach((t, i) => { const s = read(t); if (s && holds(s) && (best < 0 || s[1] - s[0] < size)) { best = i; size = s[1] - s[0]; } }); return best; };
  function grades(t) {
    const n = (t.match(/\d(?:\.\d+)?/g) || []).map(Number).filter(x => x <= 5); if (!n.length) return null;
    if (/\+|above|higher|or more|at least|greater|over|minimum/.test(t)) return [n[0], 5];
    if (/below|less|under|lower/.test(t)) return [0, n[0] - .001];
    return n.length > 1 ? [Math.min(...n), Math.max(...n)] : null;
  }
  const bare = t => ` ${plain(t).replace(/&/g, " and ").replace(/[^a-z0-9]+/g, " ").trim()} `.replace(/^ the /, " ");
  // The option that is this name, or else the shortest one that holds it.
  function inside(texts, name) {
    const t = bare(name), all = texts.map(bare), exact = t.trim() ? all.indexOf(t) : -1;
    if (exact >= 0 || !t.trim()) return exact;
    return all.reduce((best, x, i) => x.includes(t) && (best < 0 || x.length < all[best].length) ? i : best, -1);
  }
  const isState = (t, code) => { const name = STATES[code], c = code.toLowerCase(), all = bare(t); return all.trim() === c || (all.includes(` ${name} `) || new RegExp(`^ (us|usa) ${c} $`).test(all)) && !all.replace(` ${name} `, " ").split(" ").some(w => w && !["us", "usa", "united", "states", "of", "america", c].includes(w)); };
  const isEmpty = text => /^[-–—. ]*((please )?(select|choose|pick)\b.*|none selected|not selected|no selection|make a selection.*|month|day|year|mm|dd|yyyy|yy)?[-–—. ]*$/.test(plain(text));

  // Is there an answer at all? If not, no list has to be opened for it.
  const NEEDS = { free: ["work", "sponsor"], enrolled: ["grad"], finished: ["grad"], within: ["grad"], above: ["gpa"], where: ["city"], address: ["street"], stay: ["until"], year: ["year", "grad"], country: null, code: null, phonetype: null };
  const can = (key, me) => key in NEEDS ? !NEEDS[key] || NEEDS[key].some(k => me[k]) : Boolean(me[key]);
  // Which of the texts answers the question? -1 when none does for sure.
  function choose(key, options, me, label = "") {
    const texts = options.map(plain), years = texts.filter(t => !isEmpty(t)).every(t => /^(19|20)\d\d$/.test(t));
    switch (key) {
      case "work": { const at = me.work ? yesNo(texts, me.work) : -1; if (at >= 0 || me.work !== "yes" || me.sponsor !== "no") return at; const free = only(texts, t => !/^no\b|\bnot (currently |legally )*authori/.test(t) && /any employer|without (restriction|sponsor)|\bno restrictions?\b|(do|will) not (require|need)/.test(t)); return free >= 0 ? free : only(texts, t => /\bauthori[sz]ed to work\b/.test(t) && !/\b(not|n't|require|need|visa|temporar|student|opt|cpt|h-?1b|ead|future|limited)\b|sponsor/.test(t)); }
      case "sponsor": { if (!me.sponsor) return -1; const at = yesNo(texts, me.sponsor); return at >= 0 ? at : only(texts, t => /require|need|sponsor/.test(t) && (me.sponsor === "no") === /\b(not|n't|never|without|no)\b/.test(t)); }
      case "free": return me.sponsor === "yes" || me.work === "no" ? yesNo(texts, "no") : me.sponsor === "no" && me.work === "yes" ? yesNo(texts, "yes") : -1;
      case "move": return me.move && texts.some(t => /^(yes|no)\b/.test(t)) ? yesNo(texts, me.move) : -1;
      case "office": return me.office === "yes" && texts.some(t => /^yes\b/.test(t)) ? yesNo(texts, "yes") : -1;
      case "adult": return me.adult === "yes" || me.adult === "no" && /\b18\b/.test(label) && !/\bby\b|when|time|start/i.test(label) ? yesNo(texts, me.adult) : -1;
      case "before": return me[key] ? yesNo(texts, me[key]) : -1;
      case "enrolled": return studying(me) && suits(plain(label), me) && here(label, me) ? yesNo(texts, "yes") : -1;
      case "finished": { if (!/^20\d\d-\d\d$/.test(me.grad || "")) return -1; if (!studying(me)) return yesNo(texts, "yes"); const at = only(texts, t => /^(in progress|in process|currently (enrolled|attending|pursuing)|pursuing|ongoing|not yet|still (enrolled|attending))/.test(t)); return at >= 0 ? at : yesNo(texts, "no"); }
      case "self": return me.self === "decline" ? texts.findIndex(t => DECLINE.test(t)) : -1;
      case "state": return STATES[me.state] ? texts.findIndex(t => isState(t, me.state)) : -1;
      case "within": { const s = span(label), [y, m] = (me.grad || "0-0").split("-").map(Number), at = y * 12 + m - 1; return s && y && s[0] <= at && at <= s[1] ? yesNo(texts, "yes") : -1; }      // a "no" would rule you out, so you say it yourself
      case "above": { const s = grades(plain(label)), n = Number(me.gpa); return s && n && s[0] <= n && n <= s[1] ? yesNo(texts, "yes") : -1; }
      case "country": return texts.findIndex(t => /^(the )?(united states( of america)?|u\.?s\.?a?\.?)( \(?(usa?|\+?1|u\.s\.a?\.?)\)?)?$|^us ?[-–] ?united states|^united states/.test(t) && !/minor|outlying|virgin/.test(t));
      case "code": return texts.findIndex(t => /united states.{0,20}\+? ?1\b|^\+? ?1$|^(us|usa) ?\(?\+? ?1\)?|^\+1 .*(united|us)|\+1.{0,4}united states/.test(t) && !/minor|outlying|virgin/.test(t));
      case "phonetype": { const at = texts.findIndex(t => /mobile|cell/.test(t)); return at; }
      case "degree": { for (const is of DEGREES[me.degree] || []) { const some = texts.map((t, i) => is.test(t) ? i : -1).filter(i => i >= 0); if (some.length === 1 || some.length && is === DEGREES[me.degree][0]) return some[0]; } return -1; }
      case "grad": case "began": case "start": case "until": {
        const v = me[key]; if (!v) return -1;
        const [y, m, d] = v.split("-").map(Number), month = y * 12 + m - 1, real = texts.filter(t => !isEmpty(t));
        if (years) return texts.indexOf(String(y));
        if (real.length >= 12 && real.length <= 13 && real.every(t => monthOf(t) >= 0 || /^\d{1,2}$/.test(t) || /^\d{1,2} ?[-–] ?[a-z]/.test(t))) return texts.findIndex(t => monthOf(t) === m - 1 || Number.parseInt(t, 10) === m);
        if (real.length > 27 && real.length < 33 && real.every(t => /^\d{1,2}$/.test(t))) return d ? texts.findIndex(t => Number(t) === d) : -1;
        const named = t => (t.match(/[a-z]{3,9}/g) || []).map(monthOf).filter(i => i >= 0);
        if (key === "grad" && real.length && real.every(t => named(t).length && !/\d/.test(t))) return only(texts, t => named(t).includes(m - 1));
        if (key === "start" || key === "until") return narrowest(texts, span, s => s[0] === s[1] && s[0] === month);      // for a first day only the very month will do
        return narrowest(texts, span, s => s[0] <= month && month <= s[1]);
      }
      case "gpa": { const n = Number(me.gpa); if (!n) return -1; const exact = texts.findIndex(t => Number(t) === n); return exact >= 0 ? exact : narrowest(texts, grades, s => s[0] <= n && n <= s[1]); }
      case "year": { if (years) return me.grad ? texts.indexOf(me.grad.slice(0, 4)) : -1; const is = CLASSES[plain(me.year)]; return is ? only(texts, t => is.test(t) && !/graduate (student|school)|master|phd/.test(t)) : -1; }
      case "major": { const at = inside(texts, me.major); return at >= 0 ? at : inside(texts, (me.major || "").split(/ (?:and|&|with) |[,\/]/)[0]); }
      case "city": { const at = choose("where", options, me); if (at >= 0) return at; const i = inside(texts, me.city); return i >= 0 && texts[i].includes(",") && me.state ? -1 : i; }      // a town of that name in another state is not yours
      case "zip": { const zip = (me.zip || "").slice(0, 5), all = zip ? texts.map((t, i) => t.startsWith(zip) ? i : -1).filter(i => i >= 0) : [], city = all.find(i => bare(texts[i]).includes(bare(me.city))); return city ?? (all.length === 1 ? all[0] : -1); }
      case "minor": case "school": return inside(texts, me[key]);
      case "where": { const us = (texts.length < 8 || texts.some(t => /^(canada|united kingdom|mexico|germany|india)$/.test(t))) && !texts.some(t => t.includes(",")) ? texts.findIndex(t => /^(the )?united states( of america)?$|^u\.?s\.?a?\.?$/.test(t)) : -1; if (us >= 0 && me.state) return us; const name = STATES[me.state] || "", city = plain(me.city), is = t => !me.state || t.includes(name) || new RegExp(`\\b${me.state.toLowerCase()}\\b`).test(t); if (!city) return -1; const at = texts.findIndex(t => t.startsWith(city + ",") && is(t)); if (at >= 0) return at; const near = texts.findIndex(t => t.startsWith(city) && is(t)); return near >= 0 || !me.state ? near : texts.findIndex(t => t === name || t === me.state.toLowerCase()); }      // some lists have only states
      case "heard": { const at = inside(texts, me.heard); if (at >= 0 || !me.heard) return at; const its = /site|career/i.test(me.heard) ? texts.findIndex(t => (/\b(company|corporate|our|careers?|firm|employer)\b.{0,16}\b(web ?site|page|site|portal)|^web ?site$/.test(t) || me.employer && /\b(web ?site|careers? (page|site))$/.test(t) && aboutThem(t, me.employer)) && !/university|school|college|campus|student/.test(t)) : -1; return its >= 0 ? its : texts.findIndex(t => /^other\b(?!.*(job|web|board|site|employee|person|school))/.test(t)); }      // what you said isn't among them, so "Other" is true
      default: return -1;
    }
  }
  // "Are you pursuing a bachelor's degree in accounting or finance?" is a yes only for that degree and that subject.
  const suits = (t, me) => (!/master|\bmba\b|ph\.?d|doctor|law school|graduate (degree|program|student|school)/.test(t.replace(/undergraduate/g, "")) || /bachelor|undergraduate/.test(t) || /^Master/.test(me.degree)) && (!/\b(degree|major(ing)?|program) in\b|accounting|finance|business/.test(t) || Boolean(me.major) && bare(t).includes(bare((me.major || "").split(/ (?:and|&|with) |[,\/]/)[0])));
  // "Are you enrolled at Example University?" is about that one, and "… during the internship" about those months.
  function here(label, me) {
    const named = /\b(?:at|in) (?:the )?((?:[A-Z][\w&.'’-]*,? )+(?:University|College|Institute)\b|University of [A-Z]\w+(?: [A-Z]\w+)*)/.exec(squeeze(label)), school = bare(me.school).trim(), other = named ? bare(named[1]).trim() : "";
    if (other && !(school && (school.includes(other) || other.includes(school)))) return false;
    const then = span(label), [y, m] = (me.grad || "0-0").split("-").map(Number), grad = y * 12 + m - 1;      // "… in fall 2027", "… from September 2027 onwards"
    if (then && /\b(in|from|for|until|through|during|by|as of|after)\b/i.test(label)) return grad >= (Number.isFinite(then[1]) ? then[1] : then[0]);
    return !/\b(during|throughout|duration|at the time of)\b/i.test(label) || Boolean(me.until || me.start) && me.grad > (me.until || me.start).slice(0, 7);
  }
  const studying = me => /^20\d\d-\d\d$/.test(me.grad || "") && me.grad >= new Date().toISOString().slice(0, 7);

  // ---------- what to type ----------
  const YES_NO = { yes: "Yes", no: "No" };
  function write(key, me, hint, type) {
    switch (key) {
      case "full": return [me.first, me.last].filter(Boolean).join(" ");
      case "preferred": return me.first;
      case "where": return [me.city, [me.state, /\bzip|postal/i.test(hint) && me.zip].filter(Boolean).join(" "), /\bcountry\b/i.test(hint) && me.city && "United States"].filter(Boolean).join(", ");
      case "major": return me.degree && me.major && /\bdegree ?(and|&|\/|,|\+)|(and|&|\/|,|\+) ?degree\b(?! (program|subject))/i.test(hint) ? `${me.degree} in ${me.major}` : me.major || "";
      case "stay": return me.start && me.until ? `${dated(me.start)} to ${dated(me.until)}` : "";
      case "country": return me.state || me.city ? "United States" : "";
      case "code": return "+1";
      case "phonetype": return "Mobile";
      case "grad": case "began": case "start": case "until": return me[key] ? dated(me[key], hint, type) : "";
      case "work": case "sponsor": case "adult": case "before": case "move": case "office": return me[key] === "no" && /\bn\/?a\b/i.test(hint) ? "N/A" : YES_NO[me[key]] || "";
      case "free": return me.sponsor === "yes" || me.work === "no" ? "No" : me.sponsor === "no" && me.work === "yes" ? "Yes" : "";
      case "enrolled": return studying(me) && suits(plain(hint), me) && here(hint, me) ? "Yes" : "";
      case "finished": return !/^20\d\d-\d\d$/.test(me.grad || "") ? "" : studying(me) ? "No" : "Yes";
      case "within": case "above": case "self": case "letter": case "resume": case "transcript": return "";
      case "year": return /standing|level|status|classification/i.test(hint) ? me.year : "";                    // "Class year" can also mean 2029
      case "email": { const own = /\bpersonal\b|\bnon\W{0,2}(edu|school|university|college)|\b(no|not|other than)\b.{0,20}(\.edu|school|university|college)/i.test(hint), school = !own && /(school|university|college|student|\.edu)/i.test(hint), edu = /\.edu$/i.test(me.email || ""); return own && edu || school && !edu ? "" : me.email; }
      case "address": return [me.street, me.city, [me.state, me.zip].filter(Boolean).join(" ")].filter(Boolean).join(", ");
      default: return me[key] || "";
    }
  }
  // What to type into a list that searches.
  const search = (key, me) => ({ state: (STATES[me.state] || "").replace(/\b[a-z]/g, c => c.toUpperCase()), country: "United States", code: "United States", where: me.city, degree: (me.degree || "").split(" ")[0], heard: me.heard, school: me.school, major: me.major, minor: me.minor, city: me.city, zip: me.zip }[key] || "");

  // ---------- in their own words ----------
  const MEANS = [["field", /^(?!.*\b(engineer(ing)?|software|infrastructure|technology|data|marketing|sales|legal|law|design|human resources|trading|research|medicine|operations)\b).*why.*\b(accounting|audit(ing)?|tax(ation)?|finance|major|career|profession|field)\b(?!.*\b(here|us|our|firm|company)\b)/], ["here", /\bwhy\b.*\b(work|join|apply|interest(ed)?|want|choose|chose|excite[sd]?|position|role|company|firm|internship|us|here)\b|what (interests|attracts|excites|draws|motivates) you|interest(ed)? (in )?(this|our|the|working|joining)/], ["self", /\b(about|introduce|describe|summari[sz]e) (yourself|you)\b|who are you/], ["team", /\bteam|collaborat/], ["problem", /problem|challenge|obstacle|difficult/], ["strength", /strength/], ["weakness", /weakness/], ["lead", /leader|\bled\b/], ["mistake", /mistake|fail/]];
  const meaning = t => (MEANS.find(([, is]) => is.test(t)) || [null])[0];
  const SMALL = new Set("a an the of to in on at for and or is are was were be been do does did you your yours i me my we us our this that these those it its with as by from have has had will would can could should please what which who how when where if any not".split(" "));
  const stem = w => w.replace(/(ing|ed|es|s|ion)$/, "");
  const words = t => new Set(plain(t).split(/[^a-z0-9+#]+/).filter(w => w.length > 1 && !SMALL.has(w)).map(stem));
  const alike = (a, b) => { const x = words(a), y = words(b), both = [...x].filter(w => y.has(w)).length; return x.size && y.size ? both / (x.size + y.size - both) : 0; };
  // The kept answer whose question comes closest. For a choice it has to be nearly the same question, for a text the same subject is enough.
  function own(question, answers, strict) {
    const t = plain(question), same = meaning(t);
    let best = null, most = strict ? .8 : .5;
    for (const x of answers || []) { if (!x.q || !x.a) continue; const q = plain(x.q), n = q === t ? 2 : !strict && same && meaning(q) === same ? 1 : alike(q, t); if (n > most) { best = x.a; most = n; } }
    return best;
  }
  // "Have you worked for us before?" is about this employer. "Have you worked for the government?" is not.
  const LEGAL = new Set("work sponsor free adult before move office enrolled finished within above".split(" "));      // statements about yourself, that you should read once more
  // Does a page speak of this employer? Its whole name in the text, or the first word of it that says something in the title or the address.
  const TAIL = /( (and|inc|incorporated|llc|llp|lp|ltd|limited|plc|pc|pllc|corp|corporation|co|company|companies|group|holdings|usa|us|the))+$/, COMMON = new Set("the and for inc llc llp ltd corp group company first new american national united general international global boston chicago york massachusetts bank university college city state public capital financial management services partners department office".split(" "));
  function speaksOf(company, { text = "", title = "", url = "" }) {
    const name = bare((company || "").split(/, | \(/)[0]).trim(), whole = name.replace(TAIL, "") || name, first = name.split(" ").find(w => w.length > 2 && !COMMON.has(w));
    if (!whole) return false;
    if (`${bare(title)}${bare(text)}`.includes(` ${whole} `)) return true;
    let host = ""; try { const u = new URL(url); host = decodeURIComponent(u.hostname + u.pathname).toLowerCase(); } catch { /* no address */ }
    return Boolean(first) && (bare(title).includes(` ${first} `) || host.split(/[^a-z0-9]+/).some(w => w === first || first.length > 3 && w.startsWith(first)));
  }
  // An answer that you gave to one employer, made ready for the next: wherever it says the name, in full or the way people shorten it, it says [employer].
  const LEGALS = /[\s,]+(and|&|inc|incorporated|llc|llp|l\.l\.[cp]|lp|ltd|limited|plc|pc|p\.c|pllc|corp|corporation|co|company|companies|group|holdings|usa|us|of|the)\.?,?$/i, PLACES = /^(new (york|england|jersey)( (city|state))?|city of .*|(commonwealth|state) of .*|united (states|kingdom)|north america)$/i;
  function nameless(text, company) {
    const found = new Set(), add = name => { while (LEGALS.test(name)) name = name.replace(LEGALS, ""); if (name.length > 1 && !PLACES.test(name) && (/ /.test(name) || /^[A-Z0-9&]+$/.test(name) || name.length > 3 && !COMMON.has(name.toLowerCase()))) found.add(name); };
    for (const whole of (company || "").split(/\s*[()]\s*/).map(squeeze).filter(Boolean)) {
      const words = whole.replace(/,(?= )/g, "").split(" "), capital = words.filter(w => /^[A-Z]/.test(w) && !LEGALS.test(" " + w));
      found.add(whole); add(whole);
      for (const part of whole.split(", ")) if (/department|office|agency|authority|commission|division|board|fund\b/i.test(part)) add(part);
      for (let n = words.length - 1; n > 1; n--) add(words.slice(0, n).join(" "));
      if (/^[A-Z]/.test(words[0])) add(words[0]);
      if (capital.length > 2) found.add(capital.map(w => w[0]).join(""));
    }
    for (const name of [...found].sort((a, b) => b.length - a.length)) text = text.replace(new RegExp(`(?<![\\w[])${name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(?![\\w\\]])`, / /.test(name) ? "gi" : "g"), "[employer]");
    return text.replace(/\[employer\]( ?\(?\[employer\]\)?)+/g, "[employer]").replace(/\[employer\],? ((&|and) co\b\.?|(inc|llc|llp|ltd|corp)\b\.?)/gi, "[employer]");
  }
  const aboutThem = (label, company) => { const t = plain(label), name = bare(company || "").trim().split(" ").find(w => w.length > 2 && !/^(the|and|inc|llc|llp|corp|group|company)$/.test(w)); return /\b(us|our|ours|here|(this|the|its|any) (company|firm|employer|organi[sz]ation|bank|agency|affiliate|subsidiar)\w*)\b/.test(t) || Boolean(name) && bare(t).includes(` ${name} `); };
  // "Can you come to our Boston office three days a week?" Your answer holds for the places of the posting, and not for another one that the question names.
  const ORDINARY = /^((mon|tues|wednes|thurs|fri|satur|sun)days?|the|our|a|an|and|or|of|this|please|are|is|will|can|do|hq|headquarters?|offices?|hybrid|on-?site|onsite|in-?office|in-?person|internships?|interns?|co-?ops?|programs?|roles?|summer|fall|winter|spring|work|workplace|environment|schedule|policy|yes|no|i|we|you|employees?|note|early|careers?|team|company|managers?|supervisors?|hr)$/;
  function there(label, job) {
    const places = ((job && job.places) || []).join(" ").toLowerCase(), ours = new Set(`${places} ${/\bny\b|new york/.test(places) ? "new york city ny nyc manhattan" : ""} ${Object.keys(STATES).filter(s => places.includes(", " + s.toLowerCase())).map(s => STATES[s]).join(" ")} ${bare(job ? job.company : "")}`.split(/[^a-z0-9]+/));
    const named = squeeze(label).split(/(?<=[.!?:;])\s+/).flatMap(s => s.replace(/^\W*\S+/, "").match(/(?<![\w.])[A-Z][\w.'’-]*/g) || []).map(w => w.toLowerCase().replace(/[.'’-]+$|['’]s$/g, "")).filter(w => !ORDINARY.test(w));
    return named.every(w => w.split(/[^a-z0-9]+/).every(x => ours.has(x)));
  }
  // "If yes, please explain", "If you selected Other, which one?": such a box matters only after a certain answer to the question before it. This says after which.
  function depends(label) {
    const t = squeeze(label).replace(/[“”]/g, '"').replace(/[’‘]/g, "'").toLowerCase(), named = /^if ["'](.{2,40}?)["'] (?:was|is) (?:selected|chosen|checked)\b/.exec(t); if (named) return named[1];
    const m = /^if (?:you )?(?:(?:have )?(?:selected|chose|chosen|answered|responded|said|checked|marked|picked) )?["']?(yes|no|other|so)["']?(?![\w'])(?! (?:than|longer|one)\b)/.exec(t);
    return m ? m[1] === "so" ? "yes" : m[1] : "";
  }
  const ruledOut = (on, answer) => { const a = plain(answer); return Boolean(on && a) && (on === "yes" ? NO.test(a) && !YES.test(a) : on === "no" ? YES.test(a) && !NO.test(a) : !a.includes(on) && !/other|not listed|none|n\/a/.test(a)); };
  return { can, there, depends, ruledOut, monthIn, LEGAL, speaksOf, nameless, aboutThem, isSelf, squeeze, plain, asks, token, byName, span, dated, choose, write, search, own, meaning, isEmpty, two, YES, NO };
})();
