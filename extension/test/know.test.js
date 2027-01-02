// Run with: node extension/test/know.test.js   (or with jsc, after know.js and where.js)
if (typeof require === "function") { require("../know.js"); require("../where.js"); }
const K = globalThis.aiKnow, { covers, goesOn } = globalThis.aiWhere, bad = [];
let n = 0;
const is = (what, got, want) => { n++; if (JSON.stringify(got) !== JSON.stringify(want)) bad.push(`${what}\n    got  ${JSON.stringify(got)}\n    want ${JSON.stringify(want)}`); };
const SAM = { first: "Sam", last: "Example", email: "sam@example.edu", phone: "(617) 555-0142", street: "12 Test Street", city: "Quincy", state: "MA", zip: "02169", linkedin: "https://www.linkedin.com/in/sam-example", site: "", school: "Bridgewater State University", degree: "Bachelor of Science", major: "Accounting", minor: "", began: "2025-09", grad: "2099-05", gpa: "3.6", year: "Sophomore", start: "2099-06-14", until: "2099-08-20", pay: "", heard: "Company website", work: "yes", sponsor: "no", adult: "yes", before: "no", move: "yes", self: "decline", answers: [{ q: "Why accounting?", a: "I like it when numbers agree." }, { q: "Why do you want to work here?", a: "[employer] gives interns real work." }] };

// ---------- what a label asks for ----------
const ASKS = {
  first: ["First Name*", "Legal First Name", "Given Name(s)", "First name (as it appears on your ID)", "FIRST NAME (required)"],
  last: ["Last Name ✱", "Family Name", "Surname", "Legal Last Name"],
  full: ["Name", "Full name✱", "Your Name (required)", "Full Legal Name", "First and Last Name", "Applicant Name", "Candidate's full name"],
  preferred: ["Preferred First Name", "Preferred Name", "Nickname"],
  email: ["Email", "E-mail Address*", "Confirm your email", "Email address", "Personal Email"],
  phone: ["Phone", "Phone Number*", "Mobile", "Cell Phone", "Telephone", "Home Phone", "Mobile phone number"],
  phonetype: ["Phone Device Type", "Phone Type", "Type of phone"],
  code: ["Country Phone Code", "Country Code", "Dialing code", "Phone country code"],
  street: ["Address", "Address Line 1", "Street Address", "Home address", "Street", "Mailing Address"],
  city: ["City", "City*", "Town", "City/Town"], state: ["State", "State/Province", "Province", "State or Province", "State*"], zip: ["ZIP Code", "Zip", "Postal Code", "ZIP/Postal Code"],
  country: ["Country", "Country/Region", "Country of residence"], where: ["City, State", "Current location", "Location (City)", "Where are you currently located?", "Where do you live?", "City and State"],
  linkedin: ["LinkedIn Profile", "LinkedIn URL", "Linked In"], site: ["Website", "Portfolio", "Personal website", "Other website"],
  school: ["School", "School or University", "University/College", "College or University Name", "Which university do you attend?", "School Name"],
  degree: ["Degree", "Degree Type", "Level of education", "What degree are you pursuing?"], major: ["Major", "Field of Study", "Discipline", "Major(s)", "Area of study", "Major/Minor"], minor: ["Minor"],
  gpa: ["GPA", "Cumulative GPA", "Overall GPA", "GPA (on a 4.0 scale)", "What is your current GPA?", "Overall Result (GPA)", "G.P.A."],
  grad: ["Expected Graduation Date", "Graduation Date", "Graduation year", "When do you expect to graduate?", "Anticipated graduation month", "What is your expected graduation date (month/year)?", "Degree completion date", "Graduation"],
  year: ["Class standing", "Year in school", "Current class level", "Academic standing", "What year are you in?"],
  finished: ["Degree Completed?", "Did you graduate?", "Graduated?", "Have you completed your degree?", "Degree received?"],
  enrolled: ["Are you currently enrolled in an accredited university?", "Are you currently pursuing a bachelor's degree in accounting?", "Are you a full-time student?"],
  start: ["Available start date", "When can you start?", "Date available", "Earliest start date", "Start date", "What date are you available to start work?", "Availability date"],
  until: ["Available until", "Last day of availability", "End date"].slice(0, 2),
  pay: ["Desired salary", "Salary expectations", "Expected hourly rate", "What are your compensation expectations?", "Desired pay rate"],
  heard: ["How did you hear about us?", "How did you hear about this job?*", "Source", "How did you first learn about this opportunity?", "Where did you hear about this position?", "Referral source"],
  work: ["Are you legally authorized to work in the United States?", "Are you authorized to work in the US?", "Do you have the legal right to work in the U.S.?", "Work Authorization", "Are you eligible to work in the United States?", "Are you currently authorized to work lawfully in the United States for any employer?"],
  sponsor: ["Will you now or in the future require sponsorship for employment visa status (e.g., H-1B visa status)?", "Do you require visa sponsorship?", "Will you require sponsorship to continue working in the US?"],
  free: ["Are you authorized to work in the U.S. without sponsorship?", "Are you legally authorized to work in the United States without the need for employer sponsorship, now or in the future?", "Can you work in the US without requiring visa sponsorship?"],
  adult: ["Are you at least 18 years of age?", "Are you 18 years or older?", "Are you over the age of 18?", "Are you of legal working age?", "I confirm that I am at least 18 years of age."],
  before: ["Have you previously worked for Example & Co?", "Have you ever been employed by Example & Co or an affiliate?", "Are you a former employee?", "Have you worked here before?", "Are you currently employed by Example & Co?", "Have you previously been employed with us?"],
  move: ["Are you willing to relocate?", "Would you consider relocating for this role?"],
  self: ["Gender", "Race", "Race/Ethnicity", "Are you Hispanic/Latino?", "Veteran Status", "Disability Status", "Please identify your race", "Are you a protected veteran?", "Sexual orientation"],
  within: ["Will you graduate between December 2098 and June 2099?", "Are you graduating in Spring 2099?"], above: ["Is your GPA 3.0 or higher?", "Do you have a minimum GPA of 3.2?"],
  position: ["Position applying for", "Position Applied For*", "Desired position", "Position", "What position are you applying for?"],
  letter: ["Cover Letter", "Cover letter (optional)"], resume: ["Resume/CV", "Resume*", "CV", "Upload your resume"], transcript: ["Unofficial transcript", "Transcript"],
};
for (const [key, labels] of Object.entries(ASKS)) for (const l of labels) is(`asks: ${l}`, K.asks(l), key);
// These are for the person: nothing may be put in.
for (const l of ["Social Security Number", "Date of Birth", "Signature", "Driver's license number", "Today's Date", "Date", "Have you ever been convicted of a felony?", "Do you have any relatives working here?", "Referred by", "Name of employee who referred you", "Reference name", "Supervisor phone", "Emergency contact name", "Company name", "Middle Name", "Suffix", "Address Line 2", "County", "GitHub", "Alternate phone", "What is your citizenship status?", "Are you on F-1 OPT?", "Pronouns",
  "Highest level of education completed", "High school name", "Major GPA", "GPA scale", "Password", "Please leave this field blank", "Are you willing to work overtime?", "Are you able to work on-site during the dates above?", "Extension", "Twitter", "Are you subject to a non-compete agreement?", "Do you need an accommodation?",
  "If yes, what type of visa do you need sponsorship for?", "If you answered yes, when did you work here?", "If you selected “Other”, please tell us more", "If your school is not listed, enter it here", "School location", "University city", "Company phone number", "Employer name",
  "If employed here previously: start and end dates of employment and reason for leaving?", "Applicant note: this form is used to evaluate your qualifications. I have read and understand the above statement", "I certify that I am authorized to work in the United States", "Dates of employment"]) is(`for the person: ${l}`, K.asks(l), "");
for (const l of ["Anything else?", "How many credits will you have?", "Which office do you prefer?", "Why do you want to work here?", "Have you applied here before?", "Describe a time you led a team"]) is(`no rule: ${l}`, K.asks(l) || "", "");

is("a question that only begins with if", K.asks("If you believe you belong to any of the categories of protected veterans, please indicate by selecting the appropriate option."), "self"); is("races", K.asks("Select the races you identify with."), "self");
is("which school", [K.asks("What university are you attending?"), K.asks("Which college do you attend?")], ["school", "school"]); is("a note to the team", K.asks("Message to the hiring team"), "letter");

// ---------- which option ----------
const pick = (key, options, me = SAM, label = "") => { const i = K.choose(key, options, me, label); return i < 0 ? null : options[i]; };
const YN = ["Select...", "Yes", "No"];
is("may work", pick("work", YN), "Yes"); is("no sponsor", pick("sponsor", YN), "No"); is("both at once", pick("free", YN), "Yes"); is("both at once, needs one", pick("free", YN, { ...SAM, sponsor: "yes" }), "No"); is("nothing said, nothing picked", pick("work", YN, { ...SAM, work: "" }), null);
is("two kinds of yes", pick("work", ["Yes, I am a U.S. citizen", "Yes, with sponsorship", "No"]), null); is("long no", pick("sponsor", ["I will require sponsorship", "I will not require sponsorship"]), "I will not require sponsorship"); is("long yes", pick("sponsor", ["I will require sponsorship", "I will not require sponsorship"], { ...SAM, sponsor: "yes" }), "I will require sponsorship");
is("status list", pick("work", ["U.S. Citizen", "Permanent resident", "F-1 student"]), null); is("any employer", pick("work", ["Authorized to work for any employer", "Authorized to work for present employer only", "Require sponsorship"]), "Authorized to work for any employer");
is("may work, in other words", pick("work", ["I am authorized to work in the country in which this job will be performed", "I will require visa sponsorship to work in the country in which this job will be performed"]), "I am authorized to work in the country in which this job will be performed"); is("may work, but only for now", pick("work", ["I am authorized to work on a student visa", "I will require sponsorship"]), null);
is("postcode with its town", pick("zip", ["02169, Quincy, Norfolk, MA", "02170, Quincy, Norfolk, MA"]), "02169, Quincy, Norfolk, MA"); is("postcode of two towns", pick("zip", ["02169, Braintree, Norfolk, MA", "02169, Quincy, Norfolk, MA"]), "02169, Quincy, Norfolk, MA"); is("another postcode", pick("zip", ["02184, Braintree, Norfolk, MA"]), null);
is("town of another state", pick("city", ["Quincy, Adams, IL", "Quincy, Grant, WA"]), null); is("town with its county", pick("city", ["Quincy, Adams, IL", "Quincy, Norfolk, MA"]), "Quincy, Norfolk, MA"); is("town alone", pick("city", ["Boston", "Quincy"]), "Quincy");
is("never worked there", pick("before", ["I have worked here before", "I have never worked here"]), "I have never worked here");
is("state by name", pick("state", ["Alabama", "Maine", "Massachusetts", "Michigan"]), "Massachusetts"); is("state by letters", pick("state", ["AL", "MA", "ME"]), "MA"); is("state both", pick("state", ["MD - Maryland", "MA - Massachusetts"]), "MA - Massachusetts"); is("state in brackets", pick("state", ["Massachusetts (MA)", "Maine (ME)"]), "Massachusetts (MA)"); is("state with country", pick("state", ["US-MA", "US-ME"]), "US-MA"); is("West Virginia isn't Virginia", pick("state", ["West Virginia", "Virginia"], { ...SAM, state: "VA" }), "Virginia"); is("Arkansas isn't Kansas", pick("state", ["Arkansas", "Kansas"], { ...SAM, state: "KS" }), "Kansas");
is("country", pick("country", ["Afghanistan", "United Kingdom", "United States Minor Outlying Islands", "United States of America"]), "United States of America"); is("country short", pick("country", ["UK", "US"]), "US"); is("phone code", pick("code", ["Canada (+1)", "United States of America (+1)", "Uruguay (+598)"]), "United States of America (+1)"); is("phone type", pick("phonetype", ["Home", "Mobile", "Work"]), "Mobile");
is("degree exact", pick("degree", ["Associate's Degree", "Bachelor of Arts", "Bachelor of Science", "Master of Science"]), "Bachelor of Science"); is("degree general", pick("degree", ["High School", "Associate's Degree", "Bachelor's Degree", "Master's Degree"]), "Bachelor's Degree"); is("degree letters", pick("degree", ["BA", "BS", "MBA"]), "BS"); is("degree Workday", pick("degree", ["Associates", "Bachelors", "Masters", "PhD"]), "Bachelors"); is("degree unclear", pick("degree", ["Bachelors, in progress", "Bachelors, completed"]), null); is("degree not there", pick("degree", ["High school", "Other"]), null);
is("graduation range", pick("grad", ["Before December 2098", "December 2098 - June 2099", "July 2099 - November 2099", "December 2099 or later"]), "December 2098 - June 2099"); is("graduation season", pick("grad", ["Fall 2098", "Spring 2099", "Fall 2099"]), "Spring 2099"); is("graduation month", pick("grad", ["Month", ..."January February March April May June July August September October November December".split(" ")]), "May"); is("graduation year", pick("grad", ["2097", "2098", "2099", "2100"]), "2099"); is("month by number", pick("grad", ["01", "02", "03", "04", "05", "06", "07", "08", "09", "10", "11", "12"]), "05"); is("out of range", pick("grad", ["May 2097", "May 2098"]), null); is("or later", pick("grad", ["2097", "2098 or later"]), "2098 or later"); is("May or June", pick("grad", ["Dec 2098", "May/June 2099", "Aug 2099"]), "May/June 2099");
is("GPA range", pick("gpa", ["Below 3.0", "3.0 - 3.49", "3.5 - 4.0"]), "3.5 - 4.0"); is("GPA above", pick("gpa", ["Under 3.0", "3.0+", "3.5+"]), "3.5+"); is("GPA lower", pick("gpa", ["Below 3.0", "3.0 - 3.49", "3.5 - 4.0"], { ...SAM, gpa: "2.9" }), "Below 3.0");
is("class", pick("year", ["Freshman", "Sophomore", "Junior", "Senior"]), "Sophomore"); is("class by number", pick("year", ["1st year", "2nd year", "3rd year"]), "2nd year"); is("class year as a number", pick("year", ["2097", "2098", "2099"]), "2099"); is("first-year", pick("year", ["Freshman", "Sophomore"], { ...SAM, year: "First-year" }), "Freshman");
is("school", pick("school", ["Boston College", "Bridgewater State University"]), "Bridgewater State University"); is("school with more", pick("school", ["Bridgewater College", "Bridgewater State University (MA)"]), "Bridgewater State University (MA)"); is("school with a dash", pick("school", ["University of Massachusetts - Amherst", "University of Massachusetts - Boston"], { ...SAM, school: "University of Massachusetts Boston" }), "University of Massachusetts - Boston"); is("school not there", pick("school", ["Boston College", "Other"]), null);
is("major", pick("major", ["Accounting & Finance", "Accounting", "Actuarial Science"]), "Accounting"); is("major, two of them", pick("major", ["Accounting", "Finance"], { ...SAM, major: "Accounting and Finance" }), "Accounting");
is("decline", pick("self", ["Male", "Female", "I don't wish to answer"]), "I don't wish to answer"); is("decline, other words", pick("self", ["Yes", "No", "Decline To Self Identify"]), "Decline To Self Identify"); is("decline, veteran", pick("self", ["I identify as one or more of the classifications of a protected veteran", "I am not a protected veteran", "I prefer not to say"]), "I prefer not to say"); is("disability form", pick("self", ["Yes, I have a disability, or have had one in the past", "No, I do not have a disability and have not had one in the past", "I do not want to answer"]), "I do not want to answer"); is("not without your word", pick("self", ["Male", "Female", "I don't wish to answer"], { ...SAM, self: "" }), null);
is("website", pick("heard", ["LinkedIn", "Company Website", "Friend"]), "Company Website"); is("careers page", pick("heard", ["LinkedIn", "Our careers page", "University career site"]), "Our careers page"); is("heard elsewhere", pick("heard", ["LinkedIn", "Friend"]), null); is("heard on LinkedIn", pick("heard", ["Indeed", "LinkedIn", "Friend"], { ...SAM, heard: "LinkedIn" }), "LinkedIn");
is("town", pick("where", ["Quincy, Illinois, United States", "Quincy, Massachusetts, United States"]), "Quincy, Massachusetts, United States"); is("town short", pick("where", ["Quincy, IL, USA", "Quincy, MA, USA"]), "Quincy, MA, USA");
is("graduates in time", pick("within", ["Yes", "No"], SAM, "Will you graduate between December 2098 and June 2099?"), "Yes"); is("a no is yours to say", pick("within", ["Yes", "No"], SAM, "Will you graduate in December 2098?"), null); is("GPA high enough", pick("above", ["Yes", "No"], SAM, "Is your GPA 3.0 or higher?"), "Yes"); is("GPA too low", pick("above", ["Yes", "No"], SAM, "Is your GPA 3.7 or higher?"), null);
is("enrolled", pick("enrolled", ["Yes", "No"], SAM, "Are you currently enrolled in a bachelor's program in Accounting?"), "Yes"); is("another subject", pick("enrolled", ["Yes", "No"], SAM, "Are you currently pursuing a degree in Finance?"), null); is("another degree", pick("enrolled", ["Yes", "No"], SAM, "Are you currently enrolled in a master's program?"), null);
is("first day by month", pick("start", ["May 2099", "June 2099", "July 2099"]), "June 2099"); is("first day, only ranges", pick("start", ["Summer 2099", "Fall 2099"]), null);

// ---------- dates and text ----------
is("date field", K.dated("2099-06-14", "", "date"), "2099-06-14"); is("month field", K.dated("2099-05", "", "month"), "2099-05"); is("US date", K.dated("2099-06-14", "MM/DD/YYYY"), "06/14/2099"); is("dashes", K.dated("2099-06-14", "mm-dd-yyyy"), "06-14-2099"); is("month and year", K.dated("2099-05", "MM/YYYY"), "05/2099"); is("words", K.dated("2099-06-14", "When can you start?"), "June 14, 2099"); is("month in words", K.dated("2099-05", "Expected graduation (month/year)"), "May 2099"); is("year alone", K.dated("2099-05", "Graduation year"), "2099"); is("month alone", K.dated("2099-05", "Graduation month"), "May"); is("a box for the year", K.dated("2099-05", "YYYY To"), "2099"); is("day first: not for us", K.dated("2099-06-14", "DD/MM/YYYY"), "");
is("whole name", K.write("full", SAM), "Sam Example"); is("town and state", K.write("where", SAM), "Quincy, MA"); is("school address for school", K.write("email", SAM, "School email"), "sam@example.edu"); is("not as a personal one", K.write("email", SAM, "Personal email"), ""); is("nor a personal one for school", K.write("email", { ...SAM, email: "sam@example.com" }, "University email address"), ""); is("class year as text", K.write("year", SAM, "Class year"), ""); is("class standing as text", K.write("year", SAM, "Class standing"), "Sophomore");
is("the month a date shows", ["06/14/2099", "06/2099", "2099-06-14", "2099-06", "June 14, 2099", "June 2099", "14 06 99", "", "soon"].map(K.monthIn), [[2099, 6], [2099, 6], [2099, 6], [2099, 6], [2099, 6], [2099, 6], null, null, null]);

// ---------- is it about this employer, and is there an answer? ----------
is("worked for this employer", ["Have you ever worked for us?", "Have you previously been employed by Example & Co?", "Are you a former employee of our company?", "Have you ever been employed by the federal government?", "Have you ever worked for a competitor of Big Bank?"].map(q => K.aboutThem(q, "Example & Co")), [true, true, true, false, false]);
is("boxes about a disability", K.isSelf(["Yes, I have a disability, or have had one in the past", "No, I do not have a disability and have not had one in the past", "I do not want to answer"]), true); is("boxes about programs", K.isSelf(["Excel", "QuickBooks", "None of these"]), false); is("boxes that say no more than that", K.isSelf(["Yes", "No", "I do not want to answer"]), false);
is("no answer, no list", ["major", "minor", "country", "free", "enrolled", "year", "where", "self"].map(k => K.can(k, { ...SAM, minor: "", major: "" })), [false, false, true, true, true, true, true, true]); is("nothing entered", ["school", "work", "free", "where", "year", "self", "heard"].map(k => K.can(k, {})), [false, false, false, false, false, false, false]);

// ---------- own words ----------
is("same question", K.own("Why accounting?", SAM.answers), "I like it when numbers agree."); is("same subject", K.own("Why did you choose accounting as your major?", SAM.answers), "I like it when numbers agree."); is("why here", K.own("Why are you interested in this internship?", SAM.answers), "[employer] gives interns real work."); is("why here, with the field named", K.own("Why are you interested in the tax internship at our firm?", SAM.answers), "[employer] gives interns real work."); is("something else", K.own("Describe a time you led a team", SAM.answers), null); is("choices want the same question", K.own("Why are you interested in this internship?", SAM.answers, true), null);
// ---------- names of fields ----------
is("name of an input", [K.byName("firstName"), K.byName("job_application[last_name]"), K.byName("candidate-email"), K.byName("phoneNumber"), K.byName("question_123"), K.byName("address.line1")], ["first", "last", "email", "phone", null, "street"]); is("autocomplete", [K.token("section-a shipping given-name"), K.token("off"), K.token("postal-code")], ["first", null, "zip"]);
is("nothing chosen yet", ["Select...", "Select One", "-- Please select --", "", "Choose an option", "Yes"].map(K.isEmpty), [true, true, true, true, true, false]);

is("does a list say nothing yet", ["— Make a Selection —", "Make a selection", "None Selected"].map(K.isEmpty), [true, true, true]);
is("not the same as finished", ["Highest level of education completed", "Did you graduate from high school?", "Have you completed the online assessment?", "Have you earned a bachelor's degree?"].map(t => K.asks(t) === "finished"), [false, false, false, false]);
is("still studying", [pick("finished", ["YES", "NO", "In Progress"]), pick("finished", ["Yes", "No"]), pick("finished", ["Yes", "No"], { ...SAM, grad: "" }), pick("finished", ["Yes", "No"], { ...SAM, grad: "2020-05" })], ["In Progress", "No", null, "Yes"]); is("finished, as text", K.write("finished", SAM, "", "text"), "No");
is("a month in two digits", [K.dated("2028-05", "mm"), K.dated("2028-05", "month"), K.dated("2028-05", "year")], ["05", "May", "2028"]);

is("where you are", ["Where are you currently located?", "What state do you reside in?", "In which state do you currently live?"].map(t => K.asks(t)), ["where", "state", "state"]);
is("where you are, from a list", [pick("where", ["United States of America", "Other (International)"]), pick("where", ["Not a current US resident", "Alabama", "Massachusetts", "New York"]), pick("where", ["Afghanistan", "Albania", "Algeria", "Andorra", "Canada", "Mexico", "United Kingdom", "United States", "Vietnam"])], ["United States of America", "Massachusetts", "United States"]);
is("your legal name", ["What is your legal first name?", "Legal Last Name", "Full legal name"].map(t => K.asks(t)), ["first", "last", "full"]);
for (const t of ["If you were referred, please enter your referrer's first and last name", "First and last name of your advisor", "Legal representative last name", "Phone number of your previous employer", "Who can we call if we can't reach you? Phone", "Name of your academic advisor", "Spouse's phone number", "In case of an emergency, who should we call? Phone number"]) is("someone else: " + t, K.asks(t), "");

// ---------- working in the office ----------
const BOSTON = { company: "Example & Co", places: ["Boston, MA"] }, YES_NO = ["Yes", "No"];
for (const t of ["Are you able to commute to our Boston office?", "This internship requires working from the office five days per week. Can you meet this requirement?", "We ask everyone to come in 4 days per week. Are you available to come into the office 4 days per week?",
  "This role is based out of our Boston, MA office since we operate in a hybrid model. You will need to be within a commutable distance to the office. Are you comfortable with this requirement?", "Are you comfortable working on-site 5 days a week at this job's location?", "Are you willing to work from Example's office three days a week, Monday through Wednesday?"])
  is("in the office: " + t, [K.asks(t), K.there(t, BOSTON), pick("office", YES_NO, { ...SAM, office: "yes" }, t), pick("office", YES_NO, SAM, t)], ["office", true, "Yes", null]);
for (const t of ["Are you able to commute to our Dallas office?", "Are you willing to work on-site in Seattle, WA?", "Our Boston and Denver offices work on a hybrid schedule. Are you able to follow it?"]) is("in another place: " + t, [K.asks(t), K.there(t, BOSTON)], ["office", false]);
is("people in the question, and headquarters", [K.there("Managers and supervisors work from our Boston office. Are you able to work on-site?", BOSTON), K.there("Our HQ is in Boston, Massachusetts. Are you able to work on-site?", BOSTON), K.there("Managers work from our Dallas office. Are you able to work on-site?", BOSTON)], [true, true, false]);
is("no place, no posting", [K.there("Are you able to work on-site?", null), K.there("Are you able to work in our Boston office?", null)], [true, false]);
for (const [o, want] of [[["Yes, no restriction.", "Yes, but I will need sponsorship in the future.", "No, I need sponsorship now."], 0], [["Yes, I am authorized to work in this country for any employer", "No, I am not authorized to work in this country for any employer", "I am authorized to work in this country for my present employer only"], 0], [["U.S. Citizen or U.S. Permanent Resident (Green Card Holder)", "H-1B Visa", "F-1 Student Visa (OPT/CPT)", "Not currently authorized to work in the U.S."], -1]]) is("allowed to work, in full sentences: " + o[0], [K.choose("work", o, { ...SAM, work: "yes", sponsor: "no" }, ""), K.choose("work", o, { ...SAM, work: "yes", sponsor: "" }, ""), K.choose("work", o, { ...SAM, work: "yes", sponsor: "yes" }, "")], [want, -1, -1]);
is("other names of a place", [K.there("Are you able to work from our NYC office?", { company: "Example", places: ["New York, NY"] }), K.there("Can you work in our New York City office?", { company: "Example", places: ["New York, NY"] }), K.there("Can you work in our NYC office?", BOSTON)], [true, true, false]);
for (const t of ["Are you unable to work on-site?", "Are you able to work on-site for 12 weeks?", "Are you able to work in the office 40 hours a week?", "Are you able to be onsite from June to August 2027?", "Relocation assistance isn't offered. Are you able to work on-site 5 days a week?", "Are you able to work in the office without an accommodation?", "Are you able to work on-site and lift 25 pounds?",
  "Do you reside within commuting distance of the office?", "Are you available to work on-site at a client's office?", "Would you be able to work in the office if you were offered a full-time job?", "Is there anything that would keep you from working in the office?", "How many days a week can you be in the office?", "Are you unable to relocate?", "Are you not legally authorized to work in the United States?"])
  is("another condition: " + t, [K.asks(t) || ""], [""]);
is("how you heard of it", [pick("heard", ["LinkedIn", "Indeed", "Example Careers Page", "Other"], { ...SAM, heard: "Company website", employer: "Example & Co" }), pick("heard", ["LinkedIn", "Indeed", "Other"], { ...SAM, heard: "Company website" }), pick("heard", ["LinkedIn", "Other job board", "Indeed"], { ...SAM, heard: "Company website" }), pick("heard", ["LinkedIn", "Other"], { ...SAM, heard: "" }), pick("heard", ["LinkedIn", "Other"], { ...SAM, heard: "LinkedIn" })], ["Example Careers Page", "Other", null, null, "LinkedIn"]);

// ---------- boxes that belong to the answer before them ----------
is("after which answer", ["If yes, please explain", "If so, please list dates", "If you answered “Yes” to the question above, when?", "If \"yes', what is their name?", "If no, why not?", "If you selected other, please specify which one", "If “Other”, which?", "If \"Employee Referral\" was selected for \"How did you hear about this job?\" please type the name", "If not, please explain", "If no longer a student, when did you leave?", "If other than English, which language?", "If you have a portfolio, link it", "Please explain"].map(K.depends),
  ["yes", "yes", "yes", "yes", "no", "other", "other", "employee referral", "", "", "", "", ""]);
is("ruled out", [["yes", "No"], ["yes", "No, never"], ["yes", "Yes"], ["yes", ""], ["yes", "Prefer not to say"], ["no", "Yes"], ["no", "No"], ["other", "State University"], ["other", "Other"], ["other", "Other (not listed)"], ["employee referral", "LinkedIn"], ["employee referral", "Employee Referral"], ["employee referral", "Other"], ["", "No"]].map(x => K.ruledOut(...x)),
  [true, true, false, false, false, true, false, true, false, false, true, false, false, false]);

// ---------- questions with a catch ----------
// Taken from real forms and from a review of this filler. Each of them looks like one that it knows, and "Yes" would agree to something, sign something, or not be true.
const CATCH = `Do you authorize us to contact your current employer?
Do you give us authorization to contact your current employer?
Authorization to release employment information
Do you understand that employment is at will and that either party has the right to end employment at any time?
Do you agree that the company has the right to monitor your work computer?
I am at least 18 years old and agree to a background check
I am 18 years of age or older and I consent to a drug test
Are you 18 years of age or older and do you agree to the Terms of Service?
Are you under 18 years of age?
Is anyone in your household under 18 years of age?
Have you been convicted after the age of 18?
Are you subject to any agreement that would restrict your right to work for a competitor?
Do you have any restrictions on your right to work in the US?
Have you ever been denied the right to work in the United States?
Does your work authorization expire?
Are you authorized to work in Canada?
Are you legally authorized to work in the United Kingdom?
Are you authorized to work in the Netherlands?
Do you have the right to work in Singapore?
Are you authorized to work overtime?
Are you eligible for rehire at a former employer?
Are you legally authorized to work in the U.S.? Will you require sponsorship?
Do you have a parent or legal guardian currently employed at Example & Co?
Have you ever been employed by, or are you related to anyone at, Example & Co?
Does your mother or father currently work at our firm?
Do you, or anyone in your household, currently work for a client of our firm?
I certify that my resume is accurate
May we keep your resume on file for other positions?
Did you mention your university grades and expected graduation month on your CV?
Are you willing to relocate, and do you waive reimbursement?
Are you able to work on-site without a relocation stipend?
Would you relocate at your own expense?
By typing my legal name below, I certify that my answers are true
Your full name as it appears above
If different from your legal name, what is your preferred name?
Email (please use your school address)
Reference's phone number
Advisor email
What is your hometown?`.split("\n");
for (const q of CATCH) is(`for the person: ${q}`, K.asks(q) || "", "");
// These only look like "Have you worked here before?" and "Are you enrolled?".
for (const q of ["Have you previously applied to Example & Co?", "Do you know any current or former employees of Example & Co?", "Are you currently employed by a client of our firm?", "Do you work for a competitor or partner of Example & Co?", "Are you pursuing a PhD?"]) is(`another question: ${q}`, K.asks(q) || "", "");
for (const [q, key] of [["What is your full legal name?", "full"], ["Degree and major", "major"], ["Which year are you in?", "year"], ["CGPA", "gpa"], ["City, State, Zip Code", "where"], ["US state of residence", "state"], ["Highest degree (achieved OR in progress)", "degree"], ["What is the latest date that you could complete the internship?", "until"], ["Internship start and end date", "stay"],
  ["Projected graduation month and year", "grad"], ["When will you complete your degree?", "grad"], ["Are you authorized to work in the United States and do not require sponsorship?", "free"], ["Will you need us to commence an immigration case in order to employ you?", "sponsor"], ["Will you be at least 18 by June 2099?", "adult"], ["Do you identify as transgender?", "self"]]) is(`asks: ${q}`, K.asks(q), key);
is("where, with the ZIP code", K.write("where", SAM, "City, State, Zip Code"), "Quincy, MA 02169"); is("where, with the country", [K.write("where", SAM, "Include your city, region, and country, so that employers can manage your application."), K.write("where", { ...SAM, city: "" }, "City, State, Country"), K.write("where", SAM, "Across the country")], ["Quincy, MA, United States", "MA", "Quincy, MA, United States"]); is("degree with major", K.write("major", SAM, "Degree and major"), `${SAM.degree} in ${SAM.major}`); is("both days", K.write("stay", { ...SAM, start: "2099-06-14", until: "2099-08-20" }, "Internship start and end date"), "June 14, 2099 to August 20, 2099");
is("only a way to decline", [pick("self", ["Yes", "No", "I do not wish to answer"]), pick("self", ["I do not identify as transgender", "I identify as transgender", "Prefer not to say"]), pick("self", ["Yes", "No"])], ["I do not wish to answer", "Prefer not to say", null]);
is("a list of two places", [pick("where", ["United States", "Other"]), pick("state", ["Massachusetts", "Outside the U.S."])], ["United States", "Massachusetts"]); is("May/June", pick("grad", ["December 2098", "May/June 2099", "May 2100"], { ...SAM, grad: "2099-05" }), "May/June 2099");
is("enrolled where and until when", [["Are you a recent graduate or currently enrolled in an undergraduate program?"], ["Are you a current student at Some Other University?"], ["Will you be enrolled in a degree program from September 2098 onwards?"], ["Will you be enrolled in a degree program from September 2099 onwards?"]].map(([q]) => pick("enrolled", ["Yes", "No"], { ...SAM, grad: "2099-05" }, q)), ["Yes", null, "Yes", null]);

// ---------- an answer for one employer, and the next one's form ----------
for (const [text, company, want] of [
  ["Harbor Tax LLP is my first choice. I like Harbor's small teams, and Harbor Tax is close to home.", "Harbor Tax LLP", "[employer] is my first choice. I like [employer]'s small teams, and [employer] is close to home."],
  ["At CRA (Charles River Associates) people ask questions.", "CRA (Charles River Associates)", "At [employer] people ask questions."],
  ["State Street is in Boston, in the state I grew up in.", "State Street Corporation", "[employer] is in Boston, in the state I grew up in."],
  ["I grew up near New York. The Department of Finance does work that matters.", "City of New York, Department of Finance", "I grew up near New York. The [employer] does work that matters."],
  ["Wei, Wei & Co is in Queens.", "Wei, Wei & Co", "[employer] is in Queens."], ["[employer] gives interns real work.", "Employer Services Inc.", "[employer] gives interns real work."], ["I want to work here.", "", "I want to work here."],
]) is(`without the name: ${company}`, K.nameless(text, company), want);
is("does the page name the employer", [["Harbor Tax LLP", { text: "Apply to Harbor Tax", title: "Careers" }], ["Harbor Tax LLP", { text: "Apply now", title: "Jobs", url: "https://harbortax.example.com/a" }], ["Harbor Tax LLP", { text: "Summit Audit Group", title: "Summit", url: "https://summit.example.com/a" }], ["First Bank", { text: "We are the first", title: "The bank job", url: "https://jobs.example.com/" }], ["", { text: "x" }]].map(([c, page]) => K.speaksOf(c, page)), [true, true, false, false, false]);

// ---------- which posting does an address belong to? ----------
const WD = "https://example.wd5.myworkdayjobs.com/en-US/External/job/Boston-MA/Tax-Intern_R1234", GH = "https://job-boards.greenhouse.io/example/jobs/4567890", ADP = "https://workforcenow.adp.com/mascsr/default/mdf/recruitment/recruitment.html?cid=aaaa-1&ccId=19000101_000001&jobId=500100&lang=en_US";
for (const [a, b, want] of [
  [WD, WD + "/apply/applyManually", true], [WD, WD.replace("/en-US", "") + "?source=x", true], [WD, WD.replace("Tax-Intern_R1234", "Audit-Intern_R1299"), false], [WD, WD.replace("example.", "another."), false],
  [GH, "https://boards.greenhouse.io/embed/job_app?for=example&token=4567890", true], [GH, "https://job-boards.greenhouse.io/another/jobs/1111111?gh_src=4567890", false], [GH, "https://job-boards.greenhouse.io/another/jobs/1111111#4567890", false], [GH, "https://evil.example.com/example/jobs/4567890", false],
  ["https://www.example.com/careers/role?gh_jid=4567890", "https://boards.greenhouse.io/embed/job_app?for=example&token=4567890", true], ["https://www.example.com/careers/role?gh_jid=4567890", "https://boards.greenhouse.io/embed/job_app?for=another&token=1111111&x=4567890", false], ["https://www.example.com/careers/role?gh_jid=4567890", "https://www.example.com/careers/role?gh_jid=1111111", false],
  [ADP, ADP.replace("&lang=en_US", ""), true], [ADP, ADP.replace("aaaa-1", "bbbb-2").replace("500100", "777777") + "&note=aaaa-1,500100", false],
  ["https://jobs.lever.co/example/1a2b3c4d-5e6f", "https://jobs.lever.co/example/1a2b3c4d-5e6f/apply", true], ["https://jobs.lever.co/example/1a2b3c4d-5e6f", "https://jobs.lever.co/example/9f8e7d6c-5b4a/apply", false],
  ["https://apply.workable.com/j/AB12CD34EF", "https://apply.workable.com/example/j/AB12CD34EF/apply/", true], ["https://recruiting.paylocity.com/Recruiting/Jobs/Details/4581028", "https://recruiting.paylocity.com/Recruiting/Jobs/Apply/4581028", true],
  ["https://careers-example.icims.com/jobs/1234/tax-intern-summer-2099/job", "https://careers-example.icims.com/jobs/1234/tax-intern-summer-2099/login?in_iframe=1", true], ["https://careers-example.icims.com/jobs/1234/tax-intern-summer-2099/job", "https://careers-example.icims.com/jobs/1299/tax-intern-summer-2099/job", false],
  ["https://jobs.dayforcehcm.com/en-US/example/CANDIDATEPORTAL/jobs/12816", "https://jobs.dayforcehcm.com/en-US/example/CANDIDATEPORTAL/jobs/12816/apply", true], ["https://jobs.dayforcehcm.com/en-US/example/CANDIDATEPORTAL/jobs/12816", "https://jobs.dayforcehcm.com/en-US/another/CANDIDATEPORTAL/jobs/12816", false],
  ["https://jobs.jobvite.com/example/job/oAbCdEfG", "https://jobs.jobvite.com/example/job/oAbCdEfG/apply", true], ["https://www.example.com/careers", "https://www.example.com/careers", true], ["https://www.example.com/careers", "https://www.example.com/careers/another-job", false], ["https://example.taleo.net/careersection/2/jobdetail.ftl?job=18991&lang=en", "https://example.taleo.net/careersection/2/jobdetail.ftl?job=19002", false],
  ["not an address", "https://www.example.com/", false],
]) is(`covers ${a} -> ${b}`, covers(a, b), want);
for (const [a, b, want] of [
  [WD, "https://example.wd5.myworkdayjobs.com/External/login", true], [WD, "https://example.wd5.myworkdayjobs.com/External/job/Boston-MA/Audit-Intern_R1299/apply", false], [WD, "https://another.wd5.myworkdayjobs.com/External/login", false],
  ["https://jobs.smartrecruiters.com/Example/74399900001-tax-intern", "https://jobs.smartrecruiters.com/oneclick-ui/company/Example/publication/1a2b-3c4d", true], ["https://jobs.smartrecruiters.com/Example/74399900001-tax-intern", "https://jobs.smartrecruiters.com/oneclick-ui/company/Another/publication/1a2b-3c4d", false],
  [ADP, "https://workforcenow.adp.com/mascsr/default/mdf/recruitment/apply.html?cid=aaaa-1", true], [ADP, "https://workforcenow.adp.com/mascsr/default/mdf/recruitment/apply.html?cid=bbbb-2", false], [ADP, "https://workforcenow.adp.com/mascsr/default/mdf/recruitment/apply.html", false], [ADP, ADP.replace("500100", "500101"), false],
  [GH, "https://job-boards.greenhouse.io/example/jobs/1111111", false], ["https://jobs.lever.co/example/1a2b3c4d-5e6f/apply", "https://jobs.lever.co/another/thanks", false], ["https://example.avature.net/careers/JobDetail/Tax-Intern/15248", "https://example.avature.net/careers/Register?jobId=15248", true], ["https://example.avature.net/careers/JobDetail/Tax-Intern/15248", "https://example.avature.net/careers/JobDetail/Audit-Intern/15299", false],
  ["https://careers.example.com/apply?job=5", "https://careers.example.com/thank-you", true], ["https://careers.example.com/apply?job=5", "https://careers.example.com/apply?job=6", false],
]) is(`goes on ${a} -> ${b}`, goesOn(a, b), want);

const text = `${n - bad.length} of ${n} right` + bad.map(b => "\n  " + b).join("");
(typeof console !== "undefined" ? console.log : print)(text);
if (bad.length && typeof process !== "undefined") process.exit(1);
