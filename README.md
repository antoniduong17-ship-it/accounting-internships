# Accounting internships

A page of open tax, audit and accounting internships in the US. It reads employers' own job boards, and every posting links to the employer's page.

GitHub Actions checks for new postings about every 10 minutes and republishes the page. There is no server, no database and no API key.

## How it works

1. `scraper/scrape.py` reads the boards listed in `scraper/boards.json`.
2. It keeps US internships in tax, audit, accounting and, at accounting firms, advisory. It picks out the season, pay, closing date and graduation window where the posting gives them.
3. The list goes to `site/data/jobs.json`. The workflow commits that file only when it changes.
4. The workflow publishes the `site` folder to GitHub Pages.

If a board can't be read, its last known postings stay up and the page says when it was last read.

## How fresh it is

- GitHub starts scheduled runs when it has room and often skips them. So each run also waits ten minutes and, if nothing newer has started, starts the next one itself. The wait is a timer on the `next-check` environment, so no machine sits idle.
- To stop the updates, open the Actions tab, choose **Update postings**, then **Disable workflow** in the menu.
- Most boards are read on every run. Workday hosts many of the employers. For those, the script reads the sitemaps Workday publishes for crawlers and the job pages themselves, slowly, a few employers per run with the longest-waiting first. A full round takes an hour or two.
- For its largest employers, a Workday sitemap lists only the newest 100 postings. New internships are caught, but one posted before this site started following that employer can be missing.
- Workday sometimes turns automated readers away. The script then stops asking until the next run, and doesn't try to get around it.
- GitHub pauses scheduled runs in a public repository after 60 days without activity. Updates to the list count as activity. If it ever pauses, turn it back on in the Actions tab.

## Add or remove an employer

Edit `scraper/boards.json`. Each line is one board:

```json
{"ats": "greenhouse", "kind": "company", "name": "Example Co", "board": "exampleco"}
```

`kind` is `firm` for an accounting firm, which also lets in advisory and leadership programs, or `company` for anyone else. `board` depends on the job system, and you can read it from the address of the employer's job page:

| `ats` | Job page address | `board` |
| --- | --- | --- |
| `workday` | `https://HOST.myworkdayjobs.com/SITE` | `HOST/SITE`, such as `example.wd1/Careers` |
| `greenhouse` | `https://job-boards.greenhouse.io/NAME` | `NAME` |
| `lever` | `https://jobs.lever.co/NAME` | `NAME` |
| `ashby` | `https://jobs.ashbyhq.com/NAME` | `NAME` |
| `smartrecruiters` | `https://jobs.smartrecruiters.com/NAME` | `NAME` |
| `oracle` | `https://HOST/hcmUI/CandidateExperience/en/sites/SITE` | `HOST/SITE` |
| `ultipro` | `https://HOST/COMPANY/JobBoard/ID` | `HOST/COMPANY/JobBoard/ID` |

If a board gives city names without states, add them so the state filter works: `"cities": {"Wakefield": "MA"}`.

Then check it:

```sh
python3 scraper/scrape.py --only "Example Co"
```

## Run it on your computer

It needs Python 3.9 or later and nothing else.

```sh
python3 -m unittest discover scraper      # tests
python3 scraper/scrape.py                 # update the list
python3 -m http.server -d site 8000       # then open http://localhost:8000
```

## Copy it to another repository

In Settings, set Pages to deploy from GitHub Actions. Under Environments, create `next-check` with a wait timer of 10 minutes. Without the timer, checks run back to back until they reach a limit of 20 an hour.

## Limits

- Deloitte, EY and KPMG, and firms on iCIMS such as BerryDunn, don't offer a feed this can read.
- Details are picked out by pattern matching and can be wrong. The employer's posting is the one to trust.

The font is Atkinson Hyperlegible Next, under the SIL Open Font License in `site/fonts/OFL.txt`.
