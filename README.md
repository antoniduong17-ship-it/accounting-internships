# Accounting internships

Open tax, audit and accounting internships around Boston and in New York City and Chicago, on one page: where they are, what the work is, whether you fit, and whom to write to. It reads employers' own job boards, and every posting links to the employer's page.

**Open it: https://antoniduong17-ship-it.github.io/accounting-internships/**

GitHub Actions checks for new postings about every 10 minutes and republishes the page. There is no server, no database and no API key.

## What the page does

- **A map** of Greater Boston, New York City and Chicago with the openings on it. Pick your Massachusetts town, and it draws the train trip to each office and says how long it takes.
- **Every posting opened up:** pay next to similar jobs and for the whole internship, dates, duties, what to send, and questions to expect in the interview.
- **One opening after the other.** Open one and go on with the arrows, or with J and K on a keyboard: S saves it, A marks it as applied, H hides it, O opens the posting. The page remembers which ones you have opened, so next time you can go through the others only.
- **A first day of your own.** Under "Filters", say from when you can work. What surely starts earlier then leaves the list, and the rest comes in the order of its first day, with what doesn't give one marked as such. For those there is a message that asks for it.
- **A match check.** Enter your graduation date and GPA, or choose your resume and the page reads them from it. It then shows which postings you fit, which of the skills they name your resume lacks, and what a program reads in your resume.
- **Application forms that fill themselves in.** You enter your answers once and keep your resume and transcript with them. [The form filler](#the-form-filler) puts them into the employers' forms, and you check them and press Submit. Without it, a click copies each answer.
- **A cover letter for each posting,** from a draft that takes what it can from the posting and your details and marks what only you can say. It is saved as a PDF.
- **Your list:** saved and applied postings, stages, notes, and a reminder to follow up. It downloads as a spreadsheet or a calendar, and a link carries it to another browser.
- **People to write to:** addresses that employers publish for applicants, links to their recruiters' pages, small firms to ask, student events, and messages to start from.
- **A guide for after you apply:** what comes next at each employer, with a link to where it says so, where to look an employer up, how to find a person and their real address, how a coffee chat goes, and what to do about an offer, a no or silence.
- **Your contacts:** the people you met or wrote to. My list reminds you to write once more, to say thank you and to stay in touch.
- **An answer when nothing is open.** Search for a firm that has no internship posted, and the page says when it usually starts taking applications, with a reminder for your calendar and the address to write to. All the dates are under "Meet people", "Opening dates".
- **What today is about,** at the top of the page: what is new since your last visit, what closes soon, and whom to write to.
- **It opens at once,** also without a connection, and you can install it as an app.
- **Updates** as feeds and as calendars of closing dates, and [every new posting on Discord](#alerts-on-discord) for whoever runs the site.

Your details, your answers and files, your list, your contacts and which openings you have opened stay in your browser. The page sends them nowhere, and there is nothing to sign up for.

## The form filler

The folder `extension/` is a small extension for Chrome, Edge, Brave and other browsers made from Chromium, on a computer. To install it:

1. On the page, open **Your details**, then **Answers and files for application forms**. Choose your resume, and enter what it doesn't say. Under "Let forms fill themselves in" is the download. Open the file, so that you have a folder.
2. Go to `chrome://extensions` and turn on **Developer mode** at the upper right.
3. Choose **Load unpacked** and pick the folder. Then load the page again.

On a posting, press **Open and fill in**. As soon as its application form is there, the form filler puts in what it knows and attaches your files. A small window at the lower right lists what is left for you, which answers to read once more, and everything that went in. Once you have sent the application, it notes that on the page and takes you to the next opening that you have saved. On an employer's own site, click its button in the toolbar once the form is open.

**You press Submit, not the form filler.** Job boards such as LinkedIn forbid programs that apply on their own, some application systems are reported to turn such applications away, and a wrong answer is hard to take back once it is sent. So it also

- presses no other button that goes on, agrees or sends. The only ones it does press are "Add" and "Save" (or "Update") for your school, because some forms show or keep those fields only then;
- ticks no box that agrees to something or says that all of it is true, and signs nothing;
- leaves questions to you that only you should answer, such as those about relatives at the firm, a criminal record, agreements with an employer, your date of birth or your Social Security number;
- says nothing about gender, race, disability or service in the military, unless you chose "I don't wish to answer" for all of them;
- changes nothing that you have entered yourself, and touches no field that can't be seen;
- never goes around a check for robots, and creates no account for you.

**It starts only where you ask for it:** on the posting that you opened with "Open and fill in", on the later pages of an application that has begun, and after a click on "Fill in this form" or on its button in the toolbar. The address decides, and not what a page says of itself. So a frame that nobody sees gets nothing, and neither does a page that lays our button under something else to catch a click. A cover letter goes only to the employer that it is for, and not at all while it still has a [blank].

It is at home on 25 application systems. It was tried out

- on real forms: 17 on Greenhouse, and one each on Lever, Jobvite, Workable and Paylocity. That was done with made-up answers and without files, and the browser stopped everything that would have sent something. No employer received an application;
- on rebuilt forms of these systems, files included, and of Workday, Ashby, Oracle, ADP, iCIMS, SmartRecruiters and Dayforce. Most of those want an account or a check for robots before they show the form, so it has never seen the real ones;
- on the questions of 154 real Greenhouse forms.

The other systems it treats like any form it doesn't know, so look more closely there.

**Where your answers are:** in your browser, once with the page and once in the extension. They go from there into the form in front of you, and nowhere else. But some forms pass a file on to the employer as soon as it is chosen, before you press Submit. "Clear all of it", at the end of your answers, clears both copies. The extension's own is also under **Options**, with a right click on its button. A browser keeps what belongs to a page by its web address, so any other page that is ever published under the same `github.io` name could read the page's copy. Keep that name for pages that you trust.

`know.js` decides what a question asks and which answer fits, `fields.js` finds the fields and fills them in, `form.js` is the small window, `where.js` tells which posting an address belongs to, `background.js` keeps your answers, and `site.js` links it to the page. `node extension/test/know.test.js` runs the questions, answers and addresses in `extension/test` through the rules. The workflow packs the folder into `form-filler.zip` each time it publishes the page.

## What it covers

| Area | What counts |
| --- | --- |
| Boston area | Massachusetts towns within 30 miles of downtown Boston, in a straight line |
| Rest of Massachusetts | Every other Massachusetts town |
| New York City | The five boroughs |
| Chicago | The city, not its suburbs |

It lists internships and co-ops whose title says tax, audit or accounting, and at accounting firms also advisory work and leadership programs. Two other kinds are listed only when the posting asks for accounting students, or describes work such as journal entries, reconciliations and month-end close: finance internships, and general ones such as "Summer 2028 Internship" or "Corporate Internship". New York City's "college aides" and the federal government's "student trainees" count as interns.

Work that is done from home is listed when the employer's office is in one of these areas. It has a group of its own and shows whatever area you choose. So is work that can be done from anywhere in the U.S., when the posting says that in so many words, or when its place is only "Remote, United States" and nothing in it ties the job to certain states or an office. One that is just called remote, or names only a suburb of New York City or Chicago, is left out.

A posting that has been up for three months says so. One that has been up for more than six, and names neither a closing date nor a season that is still ahead, goes under "Probably stale" at the end of the list.

## How it works

1. `scraper/scrape.py` reads the boards listed in `scraper/boards.json`, using the readers in `scraper/boards.py`.
2. `scraper/parse.py` picks out the season, pay, closing date, GPA, graduation window, class year, hours, days in the office and visa rules where the posting gives them. When pay differs by region, it takes the figure for the office nearby. The closing date is the last day to apply. Workday takes a posting down as its end date begins, so for Workday that is the day before. `scraper/details.py` adds what the job itself is like: two to four of the posting's own duties, when it can start and how long it runs, what to send, the software and accounting subjects it names, and who alone may apply. What a posting isn't clear about is left out.
3. `scraper/near.py` works out which area each office is in. `site/towns.json` has the position and train lines of every Massachusetts town, from the US Census Bureau and the MBTA.
4. The list goes to `site/data/jobs.json`. The workflow commits that file only when it changes, then publishes the `site` folder to GitHub Pages.
5. `scraper/feeds.py` writes the feeds (`new-all.xml`, `new-ma.xml`, `new-nyc.xml`, `new-chicago.xml`) and the calendars of closing dates (`closing-all.ics` and so on) into `site/data/` for each area.

The page is plain HTML, CSS and JavaScript modules in `site/js/`, without a framework or a build step. `app.js` puts it together. Its files are loaded with `?v=dev`, which the workflow replaces with a code made from their contents, so that nobody gets an old script with a new page. `sw.js` keeps the page and its list in the browser, shows them at once the next time, and fetches the newest version behind it. `apply.js` holds the answers, files and cover letters, `resume.js` reads a resume (PDF, Word or text), and `pdf.js` writes a letter as a PDF, all of it in the browser.

If a board can't be read, its last known postings stay up for two weeks, and the page says when it was last read. A list that is suddenly empty is only believed after two hours.

## How often each employer is checked

| Employers | How often |
| --- | --- |
| Accounting firms, and companies with something open nearby | Every run, about 10 minutes apart |
| Other companies, and employers whose own website is read | About once an hour |
| Small firms' own careers pages | Every 3 hours |
| Employers on Workday | A group each run, so a full round takes several hours. Accounting firms and companies with something open nearby come up more often |

A run stops reading after six minutes, so that one slow site can't hold up the page. Employers it didn't get to go first in the next one.

Workday hosts about a fifth of the employers and has to be read slowly, so it has a job of its own in the workflow. The script reads the sitemaps Workday publishes for crawlers and the job pages themselves, one every four seconds.

Workday spreads employers over several data centers, and the busiest ones often refuse GitHub's machines. A data center that refuses is left alone for a while, longer each time, and employers in the others are read in the meantime. The log of each `workday` job says how that went.

A Workday sitemap lists at most 100 postings, which seem to be the newest. For larger employers the script also asks the search behind the job page, but that often refuses. Then the log says "newest only", and an older posting can be missed until the search answers. Many of these employers also list every opening on a careers site of their own, and then that site is read instead.

What each run learns is kept in `scraper/state/`, which lives in the Actions cache and not in git. If the cache is lost, the next runs start again from the published list.

GitHub starts scheduled runs when it has room and often skips them. So each run also waits ten minutes and, if nothing newer has started, starts the next one itself. The wait is a timer on the `next-check` environment, so no machine sits idle. To stop the updates, open the Actions tab, choose **Update postings**, then **Disable workflow** in the menu.

## Alerts on Discord

`scraper/alerts.py` can tell a Discord channel about every new posting that fits one filter. Each has a message of its own, sent right after the update that found it, with the employer, the place, the kind of work, the season and the pay, whom it is for, and buttons to the posting and to its details on the page. A posting whose text can't be read yet waits up to 12 hours for it, because only the text says when it starts and who can apply. A posting that takes applications only from a later day gets a second message on that day. In the evening come reminders:

- one for each posting that closes within three days,
- one for each firm that has announced its opening day, the evening before,
- and at the start of a month, one that names the firms that usually open then.

Once a posting has closed, the messages about it are taken down, so what is left in the channel is open. It has to be off the list for two hours first, because now and then an employer's list loses one for an hour. One that comes back gets a new message, without a sound. The message about a firm's opening day goes a week after that day, and the one about a month when the month is over. With a first day of your own in the filter, messages about what surely starts earlier are taken down too, also those that were sent before you chose it.

Three settings steer it. They are in the repository's Settings, under Secrets and variables, Actions:

| Name | Kind | What it is |
| --- | --- | --- |
| `DISCORD_WEBHOOK` | Secret | The channel's webhook. Without it, nothing is sent |
| `ALERT_FILTER` | Secret | A link to the page with your filters chosen. Without it, you hear about tax, audit and accounting in all three areas |
| `ALERT_HOUR` | Variable | From what hour in New York the reminders go out. Without it, that is 17, so shortly after 5 pm, and 24 turns them off |

To change the filter, choose on the page what you want, copy the address and save it as `ALERT_FILTER`. Places, kinds of work, seasons, a first day of your own, kinds of employers and search words count. The filters for pay, train time and what fits you aren't in the address, because they say something about you.

To hear only of postings that you can apply to, add to the address when you graduate and your GPA, such as `&grad=2028-12&gpa=3.2`, and `&visa=1` if you need a visa. A posting that rules you out in its own words then stays away. One that is unclear comes in, for example when it only prefers a higher GPA, or asks for a junior and you will be one by the time it starts. The page's match check goes by the same rules.

Between 11 pm and 7 am messages arrive without a sound. After one update there are ten new postings at most, and the rest follow ten minutes later. A posting that was up for more than two weeks before the site found it says "Found at" instead of "New at". One that an employer takes down and puts up again within two weeks isn't told twice.

To see that it works, open the Actions tab, choose **Update postings**, then **Run workflow**, and pick what to post: the three newest postings once more, or a message that is taken down again a second later. To see what the messages would say, run `python3 scraper/alerts.py --show`.

Anyone can read the logs of a public repository. So they say only whether the channel is up to date, and nothing about how many postings fit. What was sent is noted before the messages go out. If that note can't be kept, there are none, instead of the same ones every ten minutes.

A message can only be taken down by the webhook that posted it, and only by the number that Discord gave it. Those numbers are kept with the note, in the Actions cache, locked with the webhook's address. If the cache is lost or the webhook changes, older messages stay until someone deletes them by hand.

## The weekly check

The list looks after itself, but nobody would notice that a link someone wrote down has died. So on Mondays `scraper/selfcheck.py` opens every link in the files under [Written by hand](#written-by-hand), as far as each site's `robots.txt` allows, and looks at what runs out within a month: the train timetable, notes with a last day, dated events, opening dates. It sees whether each email address still stands on the page it was taken from, and whether each employer's stock symbol still trades. When one doesn't, someone has usually bought the company. It also checks that the page is up to date and that Discord still knows the webhook.

What it finds goes into one issue with the label `weekly-check`. The issue is rewritten each week, gets a comment when something new breaks, and is closed when all is well. Links that are gone are also noted in `site/data/links.json`, and the page leaves them out until someone corrects them. To correct one, change it in the file it is in.

## Sites that don't want to be read

The readers keep to each site's `robots.txt`, including any pause it asks for, and never try to get past a login, a block or a rate limit. On Workday, each employer's `robots.txt` says which of its job sites programs may read. It is checked about once a month, and a closed site is left alone. Employers that can't be read that way are listed on the page under "Meet people", with a link to their careers page.

There is one exception. The `robots.txt` of [USAJOBS](https://www.usajobs.gov)'s data service turns every crawler away, but its [documentation](https://developer.usajobs.gov/api-reference/get-api-historicjoa) says this part of it is public and needs no key, and its [terms](https://developer.usajobs.gov/terms-of-use) let anyone republish the postings. Federal internships come from there.

Job exchanges such as the National Labor Exchange have many of these postings too, but their terms don't allow showing them elsewhere, so they aren't used.

The Illinois CPA Society's terms ask other sites not to link to it without permission. Its events and programs are listed with a link to a web search instead.

## Whom to write to

`site/employers.json` says for each employer what it is, where students should look, and how to reach it. Two rules keep it fair to the people on the other end:

- Only shared inboxes that an employer itself publishes for applicants are listed, such as careers@ or recruiting@, each with the page it is on. A small firm that has none is listed with its one general address, marked "General questions". If the page hides the address from robots, the link to the page is given instead.
- People aren't listed. When an employer's page names its recruiters or partners, the page links there.

```json
"Example Co": {"about": "Accounting firm with 40 people", "site": "https://…", "students": "https://…",
  "email": [{"to": "careers@example.com", "for": "Resumes from students", "from": "https://…"}],
  "people": {"url": "https://…", "what": "Campus recruiters by office"}, "linkedin": "example-co", "phone": "617-555-0100", "offices": ["Worcester, MA"]}
```

An `email` with `"script": true` is one that its page only shows in a browser, so the weekly check doesn't look for it there.

Small firms can also have `"takes": true` if they take interns, a `note` on what their own site says about it, and the `page` that says so.

`form` says how an employer's addresses are built, such as `{"like": "first.last", "at": "example.com", "from": "https://…"}`. It is only noted when the employer prints several people's addresses on its own pages and they follow one pattern. The page shows the pattern and doesn't name anyone. When you add someone to your contacts, it offers what the pattern would give, and says that it's a guess.

Two more keys help the search. `also` has other names people use, such as `"also": ["Ernst & Young", "Big Four"]`, and `was` has firms that have become part of this one, such as `"was": ["Marcum"]`. Whoever searches for those then finds this employer, and is told why.

`opens` says when an accounting firm, or a company with six-month co-ops, starts taking applications:

```json
"opens": {"usual": "August to October", "months": [8, 10], "last": {"month": "2026-08", "for": "Summer 2028"}, "next": "2027-01-20",
  "note": "Winter interns are hired in the same round", "from": "https://…", "by": "Example Co", "sure": "firm"}
```

`usual` is what the page shows, and `months` has its first and last month as numbers. "September and January" means two rounds, and "All year" goes with `[1, 12]`. `last` is the latest round that a source shows. `next` is a first day that the firm has announced itself. From that day the page says when it opened, and after 45 days it takes that day for the latest round. `from` is the page that says so and `by` whose page it is. `sure` is `firm` when that is the firm's own page, `campus` for a university's, `postings` when it comes from the dates on the firm's postings, and `guide` for anything else. `"once": true` marks a firm of which only one round is known, so that the page says "last" instead of "usually".

`runs` says when its interns work, for a posting that names no day:

```json
"runs": [{"season": "Summer 2027", "dates": "Jun 1 – Aug 6", "from": "https://…", "by": "its internship page", "note": "Can move with your school's calendar"}]
```

A posting for that season takes the day from here if it names none itself and what it says leaves room for it. The page then links to `from`. Days of an earlier year only show as "In 2026 it was …", and neither the filters nor the alerts go by them.

An address that is out of date, or shouldn't be here? [Tell us](https://github.com/antoniduong17-ship-it/accounting-internships/issues/new/choose).

## What comes after applying

`site/guide.json` holds the guide. `parts` is its text, and `firms` says for each employer what happens between the application and the answer:

```json
"Example Co": {"checked": "2026-12-31",
  "steps": [{"name": "A recorded interview", "when": "within five days", "text": "Three questions, two tries each.", "from": "https://…", "by": "Example Co"}],
  "tips": [{"text": "You can apply to two offices at once.", "from": "https://…", "by": "Example Co"}],
  "hear": {"days": 14, "text": "Example Co says that it answers within two weeks."}}
```

Every step has the page that says so in `from` and whose page it is in `by`. That is the employer's own page wherever it says anything, and otherwise a university's. What nobody says is left out, so a step can be missing. An employer that only says something worth knowing has `tips` and no steps, and the page then shows the usual way next to them. `hear` is there when an employer says itself how long an answer takes. My list then waits that long before it reminds you to follow up, instead of ten days.

`refs` has what the links under "Look it up" need: a company's `stock` symbol, which leads to its reports at the SEC, and its name in those reports (`filer`), which leads to its auditor. For an accounting firm `audits` is a word that finds it at the audit regulator, for a nonprofit `tax` is its tax number. `lookup` has the links themselves.

## Written by hand

| File | What it holds |
| --- | --- |
| `scraper/byhand.json` | Postings that a person found and wrote up. See below |
| `site/employers.json` | Employers, how to reach them, when they usually open, and when their interns work |
| `site/events.json` | Student events, programs and groups. Past ones disappear by themselves |
| `site/prep.json` | Interview questions for each kind of work |
| `site/guide.json` | The guide, and each employer's steps after an application |
| `site/trains.json` | One weekday morning of the MBTA's timetable, made by `tools/trains.py`. This edition ends on April 3, 2027. After that, run the script again with a later date, and put the new last day into `TRAINS_UNTIL` in `scraper/selfcheck.py` |
| `site/logos/` | Employers' logos, with `logos.json` saying whose is whose. They belong to the employers and only show who is hiring |

The tests in `scraper/test_site.py` check these files and run before every update, so a slip stops the update instead of breaking the page.

A line in `byhand.json` needs `employer`, `title`, `url`, `places`, `seen` (the day someone read it) and `until` (the last day to show it). The facts are the ones that `site/data/jobs.json` has, such as `pay`, `deadline`, `does` and `send`. A few are rarer:

- `opens` is the first day to apply.
- `only` says who alone may apply, such as "Students of the City University of New York", and `needs` what else an applicant must have.
- `dates` says when it runs, such as `Jun 1 – Aug 7` or `Late May – mid August`, `May 18 – Jul 24 or Jul 6 – Aug 28` for two groups, or `Right away`. The page and the alerts read the first day from it.
- `write` is the address for applications, when the posting asks for them by email.
- `note` is anything else worth saying.
- `unsure` marks a posting that was seen on a job board or a university's page, but not on the employer's own. The page says so, and Discord hears of it only once someone has seen it on the employer's own page.
- `noOffice` marks a posting that doesn't say for which office it is. `places` are then the employer's offices nearby.

If the posting is on an employer's list that the scraper reads, the scraper takes it from there, even if its title alone wouldn't count, and what is written here only fills the gaps. It then leaves the page when the employer takes it down.

## Add or remove an employer

`scraper/boards.json` is the only list of employers. Each line is one:

```json
{"ats": "greenhouse", "kind": "company", "name": "Example Co", "board": "exampleco"}
```

`kind` is `firm` for an accounting firm or `company` for anyone else. `ats` is the job system and `board` says where the employer's jobs are in it. Both can be read from the address of the employer's job page:

| `ats` | Job page address | `board` |
| --- | --- | --- |
| `workday` | `https://HOST.myworkdayjobs.com/SITE` | `HOST/SITE`, such as `example.wd1/Careers` |
| `workday` | `https://HOST.myworkdaysite.com/recruiting/NAME/SITE` | `HOST/NAME/SITE` |
| `greenhouse` | `https://job-boards.greenhouse.io/NAME` | `NAME` |
| `lever` | `https://jobs.lever.co/NAME` | `NAME` |
| `ashby` | `https://jobs.ashbyhq.com/NAME` | `NAME` |
| `smartrecruiters` | `https://careers.smartrecruiters.com/NAME` | `NAME` |
| `workable` | `https://apply.workable.com/NAME` | `NAME` |
| `bamboohr` | `https://NAME.bamboohr.com/careers` | `NAME` |
| `recruitee` | `https://NAME.recruitee.com` | `NAME` |
| `pinpoint` | `https://NAME.pinpointhq.com` | `NAME` |
| `breezy` | `https://NAME.breezy.hr` | `NAME` |
| `jazzhr` | `https://NAME.applytojob.com/apply` | `NAME` |
| `jobvite` | `https://jobs.jobvite.com/NAME` | `NAME` |
| `teamtailor` | `https://HOST/jobs` | `HOST` |
| `oracle` | `https://HOST/hcmUI/CandidateExperience/en/sites/SITE` | `HOST/SITE` |
| `successfactors` | `https://HOST/job/Town-Title-ST-ZIP/ID/`, with a list at `https://HOST/sitemap.xml` | `HOST` |
| `paylocity` | `https://recruiting.paylocity.com/recruiting/jobs/All/ID` | `ID` |
| `adp` | `https://workforcenow.adp.com/…?cid=CID&ccId=CCID` | `CID/CCID`, or `CID` alone |
| `myjobs` | `https://myjobs.adp.com/NAME` | `NAME` |
| `cornerstone` | `https://NAME.csod.com/ux/ats/careersite/SITE/home` | `NAME/SITE` |
| `gem` | `https://jobs.gem.com/NAME` | `NAME` |
| `sitemap` | A careers site of the employer's own, with a sitemap that lists its job pages and has their titles in the addresses | The sitemap's address without `https://` |

`eightfold`, `neogov`, `applicantpro` (also isolved Hire), `clearcompany` (also HRM Direct), `trinet`, `zoho`, `avature`, `talnet`, `taleo`, `radancy`, `jobquery`, `nystate`, `jobsnyc`, `usajobs` and `kpmg` each serve one or a few employers here. Their readers in `scraper/boards.py` say what `board` means for them.

If a board gives town names without states, add them: `"cities": {"Wakefield": "MA"}`. The same setting puts a building in its town: `"cities": {"Central Library": "Brooklyn, NY"}`. Other settings are for single systems. `"dates": false` ignores the dates on a `sitemap` site that puts the same ones on every page, `"places": ["Boston, MA"]` gives the office for a `taleo` list that doesn't name one, and `"series": ["0599"]` says which kinds of federal job to take from `usajobs`.

An `avature` board needs `search`, a list of words to look for there, or `lists`. Those are lists of the employer's own, such as all its student jobs, which are then read to the end. Each is written as the part of its address after the question mark.

Some careers sites list their openings for programs but show the job pages to people only. If the employer has the same postings on Workday, `"workday": "HOST/SITE"` on a `sitemap` line says where, and the text comes from there. Workday finds a posting by the number in its address. Such a list is read about once an hour, and Workday is asked only about internships in accounting, finance and the like.

Two values of `ats` stand for something other than a job system:

- `page` is a small firm's own careers page. `board` is its address without `https://`, and `places` lists its offices. The reader looks for a short line that names an internship and a year or a kind of accounting work. `skip` lists lines to ignore because they are always there.
- `none` is an employer that only a person can check. It needs `url` and `places`.

Set `"wide": true` for an employer whose internships may want accounting students although their titles don't say so, such as a "Portfolio Analyst Intern". Every internship of that employer is then read, and listed if it asks for them.

Any employer can have a `note`, together with `places`. It then appears under "Meet people", even if its list is read. These settings go with it:

- `"takes": true` puts it with the employers known to take interns.
- `until` is for an opening that someone found by hand. It comes first in the list and is shown through that day.
- `later` says what changes after that day, such as `{"note": "Has taken tax interns."}`. Without it, the employer leaves the list.
- `down` is the day a broken job list should be back. The page mentions the outage until then.
- `url` is the link to show, when the address of the job list isn't the best one.

Then try it:

```sh
python3 scraper/scrape.py --only "Example Co"
```

## Run it on your computer

It needs Python 3.9 or later and nothing else.

```sh
python3 -m unittest discover scraper      # tests
python3 scraper/scrape.py                 # check everyone except Workday, then update the list
python3 scraper/scrape.py --workday       # check some of the Workday employers
python3 -m http.server -d site 8000       # then open http://localhost:8000
node extension/test/know.test.js          # tests of the form filler, with Node.js
```

## Copy it to another repository

In Settings, set Pages to deploy from GitHub Actions. Under Environments, create `next-check` with a wait timer of 10 minutes. Without the timer, checks run back to back until they reach a limit of 20 an hour.

To cover other cities, change the areas in `scraper/near.py`, `site/js/data.js` and `site/js/map.js`. The map's shapes are in `site/geo.json`.

For the form filler, put the address of your page into `extension/manifest.json`, under `homepage_url` and in the first entry of `content_scripts`.

## Limits

- Details are picked out by pattern matching and can be wrong. The employer's posting is the one to trust. An internship that names a season but no year is taken to be for the next one after it was posted.
- When an employer's site names only a posting's main office, the page can't tell whether it is also open here. Those are listed at the bottom of the page under "Might also be open here".

## Credits

- Boston train times and tracks: the MBTA's timetable for January to April 2027. Data provided by MassDOT.
- Land, water, towns and ZIP codes on the map: US Census Bureau. Beyond the United States: [Natural Earth](https://www.naturalearthdata.com/).
- Neighborhood names in New York and Chicago: US Geological Survey.
- Train lines and stations in New York and Chicago: simplified from the National Transit Map, US Department of Transportation, Bureau of Transportation Statistics, [CC BY 3.0 US](https://creativecommons.org/licenses/by/3.0/us/).
- Federal postings: [USAJOBS](https://www.usajobs.gov/).
- Logos belong to the employers they stand for and are only used to tell them apart. Public bodies whose official seal is their only logo get initials.

The font is Atkinson Hyperlegible Next, under the SIL Open Font License in `site/fonts/OFL.txt`.
