# Accounting internships

Open tax, audit and accounting internships around Boston and in New York City and Chicago, on one page: where they are, what the work is, whether you fit, and whom to write to. It reads employers' own job boards, and every posting links to the employer's page.

**Open it: https://antoniduong17-ship-it.github.io/accounting-internships/**

GitHub Actions checks for new postings about every 10 minutes and republishes the page. There is no server, no database and no API key.

## What the page does

- **A map** of Greater Boston, New York City and Chicago with the openings on it. Pick your Massachusetts town, and it draws the train trip to each office and says how long it takes.
- **Every posting opened up:** pay next to similar jobs, dates, duties, what to send, and questions to expect in the interview.
- **A match check.** Enter your graduation date and GPA, and paste your resume if you like. The page then shows which postings you fit and which of the skills they name your resume lacks.
- **Your list:** saved and applied postings, stages, notes, and a reminder to follow up. It downloads as a spreadsheet or a calendar, and a link carries it to another browser.
- **People to write to:** addresses that employers publish for applicants, links to their recruiters' pages, small firms to ask, student events, and messages to start from.
- **Updates** as feeds and as calendars of closing dates.

Your details, your list and your resume stay in your browser. The page sends them nowhere, and there is nothing to sign up for.

## What it covers

| Area | What counts |
| --- | --- |
| Boston area | Massachusetts towns within 30 miles of downtown Boston, in a straight line |
| Rest of Massachusetts | Every other Massachusetts town |
| New York City | The five boroughs |
| Chicago | The city, not its suburbs |

It lists internships and co-ops whose title says tax, audit or accounting, and at accounting firms also advisory work and leadership programs. Two other kinds are listed only when the posting asks for accounting students, or describes work such as journal entries, reconciliations and month-end close: finance internships, and general ones such as "Summer 2028 Internship" or "Corporate Internship". New York City's "college aides" and the federal government's "student trainees" count as interns.

A posting that names only remote work, or only a suburb of New York City or Chicago, is left out.

## How it works

1. `scraper/scrape.py` reads the boards listed in `scraper/boards.json`, using the readers in `scraper/boards.py`.
2. `scraper/parse.py` picks out the season, pay, closing date, GPA, graduation window, class year, hours, days in the office and visa rules where the posting gives them. When pay differs by region, it takes the figure for the office nearby. The closing date is the last day to apply. Workday takes a posting down as its end date begins, so for Workday that is the day before. `scraper/details.py` adds what the job itself is like: two to four of the posting's own duties, when it runs, what to send, the software and accounting subjects it names, and who alone may apply. What a posting isn't clear about is left out.
3. `scraper/near.py` works out which area each office is in. `site/towns.json` has the position and train lines of every Massachusetts town, from the US Census Bureau and the MBTA.
4. The list goes to `site/data/jobs.json`. The workflow commits that file only when it changes, then publishes the `site` folder to GitHub Pages.
5. `scraper/feeds.py` writes the feeds (`new-all.xml`, `new-ma.xml`, `new-nyc.xml`, `new-chicago.xml`) and the calendars of closing dates (`closing-all.ics` and so on) into `site/data/` for each area.

The page is plain HTML, CSS and JavaScript modules in `site/js/`, without a framework or a build step. `app.js` puts it together. Its files are loaded with `?v=dev`, which the workflow replaces with a code made from their contents, so that nobody gets an old script with a new page.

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

## Sites that don't want to be read

The readers keep to each site's `robots.txt`, including any pause it asks for, and never try to get past a login, a block or a rate limit. On Workday, each employer's `robots.txt` says which of its job sites programs may read. It is checked about once a month, and a closed site is left alone. Employers that can't be read that way are listed on the page under "Meet people", with a link to their careers page.

There is one exception. The `robots.txt` of [USAJOBS](https://www.usajobs.gov)'s data service turns every crawler away, but its [documentation](https://developer.usajobs.gov/api-reference/get-api-historicjoa) says this part of it is public and needs no key, and its [terms](https://developer.usajobs.gov/terms-of-use) let anyone republish the postings. Federal internships come from there.

Job exchanges such as the National Labor Exchange have many of these postings too, but their terms don't allow showing them elsewhere, so they aren't used.

## Whom to write to

`site/employers.json` says for each employer what it is, where students should look, and how to reach it. Two rules keep it fair to the people on the other end:

- Only shared inboxes that an employer itself publishes for applicants are listed, such as careers@ or recruiting@, each with the page it is on. A small firm that has none is listed with its one general address, marked "General questions". If the page hides the address from robots, the link to the page is given instead.
- People aren't listed. When an employer's page names its recruiters or partners, the page links there.

```json
"Example Co": {"about": "Accounting firm with 40 people", "site": "https://…", "students": "https://…",
  "email": [{"to": "careers@example.com", "for": "Resumes from students", "from": "https://…"}],
  "people": {"url": "https://…", "what": "Campus recruiters by office"}, "linkedin": "example-co", "phone": "617-555-0100", "offices": ["Braintree, MA"]}
```

Small firms can also have `"takes": true` if they take interns, a `note` on what their own site says about it, and the `page` that says so.

An address that is out of date, or shouldn't be here? [Open an issue](https://github.com/antoniduong17-ship-it/accounting-internships/issues).

## Written by hand

| File | What it holds |
| --- | --- |
| `scraper/byhand.json` | Postings that a person found and wrote up. See below |
| `site/employers.json` | Employers and how to reach them |
| `site/events.json` | Student events, programs and groups. Past ones disappear by themselves |
| `site/prep.json` | Interview questions for each kind of work |
| `site/trains.json` | One weekday morning of the MBTA's timetable, made by `tools/trains.py`. This edition ends on April 3, 2027. After that, run the script again with a later date |
| `site/logos/` | Employers' logos, with `logos.json` saying whose is whose. They belong to the employers and only show who is hiring |

The tests in `scraper/test_site.py` check these files and run before every update, so a slip stops the update instead of breaking the page.

A line in `byhand.json` needs `employer`, `title`, `url`, `places`, `seen` (the day someone read it) and `until` (the last day to show it). The facts are the ones that `site/data/jobs.json` has, such as `pay`, `deadline`, `does` and `send`. A few are rarer:

- `opens` is the first day to apply.
- `only` says who alone may apply, such as "Students of the City University of New York", and `needs` what else an applicant must have.
- `write` is the address for applications, when the posting asks for them by email.
- `note` is anything else worth saying.
- `unsure` marks a posting that was only seen on job boards. The page says so and shows little more than its title and place.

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

If a board gives town names without states, add them: `"cities": {"Wakefield": "MA"}`. The same setting puts a building in its town: `"cities": {"Central Library": "Brooklyn, NY"}`. Three more settings are for single systems. `"dates": false` ignores the dates on a `sitemap` site that puts the same ones on every page, `"places": ["Boston, MA"]` gives the office for a `taleo` list that doesn't name one, and `"series": ["0599"]` says which kinds of federal job to take from `usajobs`.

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
```

## Copy it to another repository

In Settings, set Pages to deploy from GitHub Actions. Under Environments, create `next-check` with a wait timer of 10 minutes. Without the timer, checks run back to back until they reach a limit of 20 an hour.

To cover other cities, change the areas in `scraper/near.py`, `site/js/data.js` and `site/js/map.js`. The map's shapes are in `site/geo.json`.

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
