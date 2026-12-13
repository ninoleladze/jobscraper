# JobScraper

[![CI](https://github.com/ninoleladze/jobscraper/actions/workflows/ci.yml/badge.svg)](https://github.com/ninoleladze/jobscraper/actions/workflows/ci.yml)
[![Daily scrape](https://github.com/ninoleladze/jobscraper/actions/workflows/scrape.yml/badge.svg)](https://github.com/ninoleladze/jobscraper/actions/workflows/scrape.yml)
![Python](https://img.shields.io/badge/python-3.11%20%7C%203.13-blue)

**Finds the job postings on [jobs.ge](https://jobs.ge) that fit your skills, and tells you why.**

jobs.ge publishes about 300 postings at a time, most of them outside IT. JobScraper collects them every day,
reads each posting's full text, compares it with a short list of your skills and shows only the ones that fit,
best first, with what you have and what you're missing.

```text
$ jobscraper match
 83%  Junior .NET Developer | Example LLC | until 2027-01-10 $$  NEW
      + .NET, C#, Docker, English, PostgreSQL
      - Kubernetes
      ! asks for 2+ years of experience
      https://jobs.ge/ge/?view=jobs&id=...

 67%  QA Engineer Intern | Example QA | until 2027-01-11
      + AI tools, English, JavaScript, OOP/SOLID
      - Java, QA/Testing
      https://jobs.ge/ge/?view=jobs&id=...

Look like IT jobs, but the text is a link or an image - check them yourself:
      IT Business Analyst | Example Group | until 2026-12-25
      https://jobs.ge/ge/?view=jobs&id=...

2 matching posting(s) out of 310 read
```

<sub>Example output; company names are illustrative. `+` you have it · `-` you don't · `!` experience warning ·
`$$` salary shown · `NEW` first seen in the last 24 hours.</sub>

## How matching works

1. **Your profile** is a small TOML file with the skills you actually have:

   ```toml
   skills = ["C#", ".NET", "SQL", "PostgreSQL", "Docker", "Git", "Python", "English"]
   max_years = 1                                   # warn above this
   exclude_title_words = ["senior", "lead", "უფროსი"]
   ```

2. **A skill catalogue** (~60 skills) knows how each skill is written in postings, in English and Georgian:

   | Skill | Matches |
   |---|---|
   | Python | `Python`, `პითონი`, `პითონის` |
   | English | `English`, `ინგლისური`, `ინგლისურის ცოდნა` |
   | Web scraping | `scraping`, `crawler`, `პარსერი`, `ვებპარსინგი` |
   | ASP.NET Core | `ASP.NET Core`, `ASP.NET MVC`, `ASP.NET Web API` |

3. **For every posting** it finds the skills mentioned in the title and description, then

   - `matched` = mentioned ∩ your skills, `missing` = mentioned − your skills
   - **score = matched ÷ mentioned**
   - reads the years of experience asked for (`2 წლიანი გამოცდილება`, `3+ years`) and warns when it's above `max_years`
   - hides postings with no technical skill in common. English or Excel alone won't bring in a sales job.

**Why not an AI model?** A catalogue is free, fast, works offline and every result can be explained:
"matched because the text says `ASP.NET Core`". When it gets something wrong, the fix is one pattern plus one test.

## Quick start

```bash
python -m venv .venv
.venv\Scripts\activate                 # Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"

jobscraper scrape                      # collect the listing        -> data/jobs.db
jobscraper details                     # read each posting's text   (5 s per page; first run ~25 min)
copy profile.example.toml profile.toml # then list your own skills  (jobscraper skills shows the names)
jobscraper match                       # postings that fit you, best first
```

## Commands

| Command | What it does |
|---|---|
| `scrape [--keyword python]` | Downloads the listing and stores new postings; prints new ones whose title has the keyword |
| `details [--limit N]` | Reads the page of every open posting not read yet |
| `match [--min 50] [--top 10] [--out file]` | Ranks postings against `profile.toml` |
| `search [word] [--salary] [--all]` | Searches titles and companies; `--all` includes expired postings |
| `skills` | Lists the skill names a profile can use |
| `export [--out data/jobs.csv]` | Writes all open postings to CSV |

## Runs by itself

**On GitHub, every morning** ([`scrape.yml`](.github/workflows/scrape.yml)): collects the listing, reads up to 150 new
descriptions and commits a CSV of all open postings to [`data/jobs.csv`](data/jobs.csv). The SQLite file is kept in
the Actions cache, so `first_seen` history survives between runs.

**On your PC, every evening**: your profile is git-ignored, so matching runs locally. One command registers a Windows
scheduled task (if the PC is off at that time, it runs as soon as it's on):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install-task.ps1 -At 21:00
# result: data\matches.txt   log: data\daily.log
# remove: Unregister-ScheduledTask -TaskName JobScraper -Confirm:$false
```

**With Docker:**

```bash
docker build -t jobscraper .
docker run --rm -v "$PWD/data:/app/data" jobscraper scrape
docker run --rm -v "$PWD/data:/app/data" jobscraper search python
```

## How it is built

```
src/jobscraper/
  fetcher.py    requests + robots.txt + crawl delay + retries
  parser.py     listing table -> Job dataclass, Georgian dates, job page text, "full text in English" pages
  storage.py    SQLite: upsert, first/last seen, descriptions, schema migration, search, CSV
  matcher.py    skill catalogue, profile, matched/missing, years of experience, ranking
  cli.py        argparse commands
scripts/        run-daily.ps1, install-task.ps1   (Windows scheduled task)
tests/          63 pytest tests + HTML fixtures
.github/workflows/
  ci.yml        ruff + pytest on Python 3.11 and 3.13
  scrape.yml    daily cron
```

Details worth knowing:

- **Polite**: its own User-Agent, follows `robots.txt` and its `Crawl-delay` (5 s on jobs.ge), retries network errors
  but never 4xx. Every page is read once; image-only postings are marked as read so they aren't downloaded again.
- **Georgian dates**: the site shows `12 იანვარი` with no year, so the year closest to today is chosen. A January deadline
  seen in December is next year's.
- **Idempotent**: running anything twice never duplicates a posting (upsert by ID; the page also shows some posts twice).
- **Fails loudly**: if the listing parses to 0 jobs (the layout changed) `scrape` exits with code 2 and the scheduled run goes red.
- **Tests never touch the real site**: parsers run against hand-written HTML that mirrors the real pages (duplicate,
  broken and date-less rows included), and the fetcher against a fake session, so delays and retries are checked without waiting.

## Working with AI

I used AI tools while building this and checked their output myself. What I checked or changed along the way:

- **Checked real responses first.** The first listing URL returned `410 Gone` and `/rss/` turned out to serve HTML,
  so I looked at the actual pages with `curl` before writing any parser.
- **Ran it on live data and read the results.** That's how I found every problem below. Each one is now a test.
  - A trader posting scored 100% because its English text said *"a solid grasp of"*, read as the SOLID principles.
    `SOLID` now only counts in capitals.
  - A brand manager posting showed up because it asked for English. General skills can't bring a posting in alone any more.
  - An internship that fit my profile well didn't appear at all: its Georgian page only says "see the full text in English".
    The tool now follows the `/en/` page.
  - `Java` inside `JavaScript`, `SQL` inside `MySQL`, `Go` inside `Google`, the bank's `SWIFT` as the Swift language.
- **Dates without a year.** A naive `date(today.year, ...)` would make every January deadline look expired in December,
  so there are tests for year boundaries and 29 February.

## Notes

A personal project. It only reads public pages, once a day, 5 seconds apart, as the site's `robots.txt` asks.
Your `profile.toml`, the database and your match results stay on your machine (git-ignored).
