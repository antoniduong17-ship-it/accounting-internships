# Accounting internships

Open tax, audit and accounting internships around Boston and in New York City and Chicago, on one page. It reads employers' own job boards, and every posting links to the employer's page.

**Open it: https://antoniduong17-ship-it.github.io/accounting-internships/**

GitHub Actions checks for new postings about every 10 minutes and republishes the page. There is no server, no database and no API key.

## What it covers

| Area | What counts |
| --- | --- |
| Boston area | Massachusetts towns within 30 miles of downtown Boston, in a straight line |
| Rest of Massachusetts | Every other Massachusetts town |
| New York City | The five boroughs |
| Chicago | The city, not its suburbs |

It lists internships and co-ops whose title says tax, audit or accounting, and at accounting firms also advisory work and leadership programs. Two other kinds are listed only when the posting asks for accounting students, or describes work such as journal entries, reconciliations and month-end close: finance internships, and general ones such as "Summer 2028 Internship" or "Corporate Internship". New York City's "college aides" and the federal government's "student trainees" count as interns.

Postings that are only remote are left out.

## How it works

1. `scraper/scrape.py` reads the boards listed in `scraper/boards.json`, using the readers in `scraper/boards.py`.
2. `scraper/parse.py` picks out the season, pay, closing date, GPA, graduation window, class year, hours, days in the office and visa rules where the posting gives them. When pay differs by region, it takes the figure for the office nearby. The closing date is the last day to apply. Workday takes a posting down as its end date begins, so for Workday that is the day before.
3. `scraper/near.py` works out which area each office is in. `site/towns.json` has the position and train lines of every Massachusetts town, from the US Census Bureau and the MBTA.
4. The list goes to `site/data/jobs.json`. The workflow commits that file only when it changes, then publishes the `site` folder to GitHub Pages.

If a board can't be read, its last known postings stay up for two weeks, and the page says when it was last read. A list that is suddenly empty is only believed after two hours.

## How often each employer is checked

| Employers | How often |
| --- | --- |
| Accounting firms, and companies with something open nearby | Every run, about 10 minutes apart |
| Other companies, and employers whose own website is read | About once an hour |
| Small firms' own careers pages | Every 3 hours |
| Employers on Workday | A group each run, so a full round takes several hours. Accounting firms and companies with something open nearby come up more often |

A run stops reading after six minutes, so that one slow site can't hold up the page. Employers it didn't get to go first in the next one.

Workday hosts about a quarter of the employers and has to be read slowly, so it has a job of its own in the workflow. The script reads the sitemaps Workday publishes for crawlers and the job pages themselves, one every four seconds.

Workday spreads employers over several data centers, and the busiest ones often refuse GitHub's machines. A data center that refuses is left alone for a while, longer each time, and employers in the others are read in the meantime. The log of each `workday` job says how that went.

A Workday sitemap lists at most 100 postings, which seem to be the newest. For larger employers the script also asks the search behind the job page, but that often refuses. Then the log says "newest only", and an older posting can be missed until the search answers. Many of these employers also list every opening on a careers site of their own, and then that site is read instead.

What each run learns is kept in `scraper/state/`, which lives in the Actions cache and not in git. If the cache is lost, the next runs start again from the published list.

GitHub starts scheduled runs when it has room and often skips them. So each run also waits ten minutes and, if nothing newer has started, starts the next one itself. The wait is a timer on the `next-check` environment, so no machine sits idle. To stop the updates, open the Actions tab, choose **Update postings**, then **Disable workflow** in the menu.

## Sites that don't want to be read

The readers keep to each site's `robots.txt`, including any pause it asks for, and never try to get past a login, a block or a rate limit. On Workday, each employer's `robots.txt` says which of its job sites programs may read. It is checked about once a month, and a closed site is left alone. Employers that can't be read that way are listed on the page under "Worth checking yourself", with a link to their careers page.

There is one exception. The `robots.txt` of [USAJOBS](https://www.usajobs.gov)'s data service turns every crawler away, but its [documentation](https://developer.usajobs.gov/api-reference/get-api-historicjoa) says this part of it is public and needs no key, and its [terms](https://developer.usajobs.gov/terms-of-use) let anyone republish the postings. Federal internships come from there.

Job exchanges such as the National Labor Exchange have many of these postings too, but their terms don't allow showing them elsewhere, so they aren't used.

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

If a board gives town names without states, add them: `"cities": {"Wakefield": "MA"}`. Three more settings are for single systems. `"dates": false` ignores the dates on a `sitemap` site that puts the same ones on every page, `"places": ["Boston, MA"]` gives the office for a `taleo` list that doesn't name one, and `"series": ["0599"]` says which kinds of federal job to take from `usajobs`.

Two values of `ats` stand for something other than a job system:

- `page` is a small firm's own careers page. `board` is its address without `https://`, and `places` lists its offices. The reader looks for a short line that names an internship and a year or a kind of accounting work. `skip` lists lines to ignore because they are always there.
- `none` is an employer that only a person can check. It needs `url` and `places`.

Set `"wide": true` for an employer whose internships may want accounting students although their titles don't say so, such as a "Portfolio Analyst Intern". Every internship of that employer is then read, and listed if it asks for them.

Any employer can have a `note`, together with `places`. It then appears under "Worth checking yourself", even if its list is read. These settings go with it:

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

To cover other cities, change the areas in `scraper/near.py` and at the top of `site/app.js`.

## Limits

- Details are picked out by pattern matching and can be wrong. The employer's posting is the one to trust. An internship that names a season but no year is taken to be for the next one after it was posted.
- When an employer's site names only a posting's main office, the page can't tell whether it is also open here. Those are listed at the bottom of the page under "Might also be open here".

The font is Atkinson Hyperlegible Next, under the SIL Open Font License in `site/fonts/OFL.txt`.
