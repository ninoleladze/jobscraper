# JobScraper

[![CI](https://github.com/ninoleladze/JobScraper/actions/workflows/ci.yml/badge.svg)](https://github.com/ninoleladze/JobScraper/actions/workflows/ci.yml)
[![Daily scrape](https://github.com/ninoleladze/JobScraper/actions/workflows/scrape.yml/badge.svg)](https://github.com/ninoleladze/JobScraper/actions/workflows/scrape.yml)

A small Python tool that collects job postings from [jobs.ge](https://jobs.ge), stores them in SQLite,
lets you search them from the command line and **ranks them against your own skill profile**, showing
which requirements you meet and which you don't. A GitHub Actions job runs it every morning and
commits a CSV of all open postings to [`data/jobs.csv`](data/jobs.csv).

```text
$ jobscraper scrape --keyword developer
INFO parsed 310 jobs, 12 new, 1544 in database
NEW  Junior Backend Developer | Example LLC | until 2027-01-10 | https://jobs.ge/ge/?view=jobs&id=...

$ jobscraper search developer --salary
2027-01-10  $$  Junior Backend Developer | Example LLC
            https://jobs.ge/ge/?view=jobs&id=...
```

*(example output; company and numbers are illustrative)*

Matching against a profile (`profile.toml`):

```text
$ jobscraper match --top 2
 83%  Junior .NET Developer | Example LLC | until 2027-01-10 $$
      + .NET, C#, Docker, English, PostgreSQL
      - Kubernetes
      ! asks for 2+ years of experience
      https://jobs.ge/ge/?view=jobs&id=...

 67%  Backend Developer | Example Tech | until 2027-01-08
      + C#, SQL
      - Java
      https://jobs.ge/ge/?view=jobs&id=...
```

*(example output; companies are illustrative)*

## Features

- **Parser**: reads title, company, publish date, deadline and the "salary shown" / "new" badges
  from the listing table. Rows that don't look like a posting are skipped, not crashed on.
- **Georgian dates**: `12 იანვარი` → `2027-01-12`. The site shows no year, so the year closest to today
  is chosen (a January deadline seen in December belongs to next year).
- **SQLite storage with upsert**: running it again never duplicates a posting. Each row keeps
  `first_seen` / `last_seen`, so you can tell which postings are new today.
- **Polite fetching**: own User-Agent, reads `robots.txt` and waits its `Crawl-delay` (5 s on jobs.ge),
  retries network errors but never retries 4xx responses.
- **Fails loudly**: if the page parses to 0 jobs (layout changed) the command exits with code 2,
  so the scheduled run shows up red instead of silently saving nothing.
- **Descriptions**: `details` opens each posting's page once and stores the text. Image-only postings
  are marked as read too, so the same page is never downloaded twice.
  When the Georgian page only says "full text in English", it reads the `/en/` version instead.
  IT-looking postings whose text is just a link or an image are listed separately to check by hand.
- **Profile matching**: a catalogue of ~60 skills, each with the ways it is written in postings in English
  and Georgian (`C#`, `ASP.NET Core`, `პითონი`, `ინგლისური`, `პარსერი`...). Every posting gets
  *matched* / *missing* skills and a score = matched ÷ mentioned. It also reads "N years of experience"
  (`2 წლიანი გამოცდილება`, `3+ years`) and warns when that is above your `max_years`.
  Word boundaries are handled carefully: `Java` ≠ `JavaScript`, `SQL` ≠ `MySQL`, `Go` ≠ `Google`,
  and the bank's `SWIFT` is not the Swift language. General skills such as English or Excel count towards
  the score but can't make a sales or finance posting show up on their own.
- **CLI**: `scrape`, `details`, `match` (`--top`, `--min`), `search` (keyword, `--salary`, `--all`),
  `skills`, `export` to CSV.

## Run it

```bash
python -m venv .venv
.venv/Scripts/activate          # Windows;  source .venv/bin/activate on Linux/macOS
pip install -e ".[dev]"

jobscraper scrape               # download + store  (data/jobs.db)
jobscraper search python        # search open postings
jobscraper search --salary      # only postings that show a salary
jobscraper details              # read descriptions (5 s per page, first run ~25 min)
cp profile.example.toml profile.toml   # then list your own skills
jobscraper match --top 10       # best matches first
jobscraper export               # data/jobs.csv
pytest                          # 63 tests
```

Every evening on Windows (your profile stays on your PC, so matching runs locally):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install-task.ps1 -At 21:00
# result: data\matches.txt (postings first seen in the last 24 h are marked NEW), log: data\daily.log
```

With Docker:

```bash
docker build -t jobscraper .
docker run --rm -v "$PWD/data:/app/data" jobscraper scrape
docker run --rm -v "$PWD/data:/app/data" jobscraper search python
```

## How it is built

```
src/jobscraper/
  fetcher.py   requests + robots.txt + crawl delay + retries
  parser.py    BeautifulSoup -> Job dataclass, Georgian dates, job page description
  storage.py   SQLite schema (+ migration), upsert, search, CSV export
  matcher.py   skill catalogue, profile, matched/missing, years of experience, ranking
  cli.py       argparse commands
scripts/       run-daily.ps1 + install-task.ps1 (Windows scheduled task)
tests/         pytest: parser and job page (HTML fixtures), storage, matcher, fetcher (fake HTTP session)
.github/workflows/
  ci.yml       ruff + pytest on Python 3.11 and 3.13
  scrape.yml   daily cron: listing + new descriptions; SQLite kept in the Actions cache, commits data/jobs.csv
```

The tests never touch the real site: the parser is tested against a hand-written HTML file with the same
structure as the real page (including a duplicate row, a broken row and a row without dates), and the fetcher
against a fake session, so delays and retries are checked without waiting or making requests.

## Working with AI

I used AI tools while building this and checked their output myself. Things I checked or changed along the way:

- The first listing URL I tried returned **410 Gone**, and `/rss/` turned out to serve HTML, not RSS.
  I checked the real responses with `curl` before writing any parsing code and picked the URL that works (`/ge/`).
- I read `robots.txt` (it asks for a 5-second crawl delay) and made the fetcher follow it. There's a test for it.
- The page shows dates without a year. A naive `date(today.year, ...)` would make every January deadline
  look expired in December, so there are tests for year boundaries and 29 February.
- The same posting appears twice on the real page (VIP block). The parser removes duplicates by ID, and so does the database.
- I ran it against the live site and checked the database: 310 postings, no empty company, date or deadline fields.
- For matching I chose a skill catalogue over sending postings to an AI model: it's free, fast, works offline,
  and every result can be explained ("matched because the text says `ASP.NET Core`"). The false-positive cases
  I found (`Java` inside `JavaScript`, `SWIFT` transfers, `Go` inside `Google`) are now tests.

## Notes

This is a personal learning project. Once a day it reads the public listing page and the pages of
new postings, waiting 5 seconds between requests as the site's `robots.txt` asks. Your `profile.toml` is git-ignored.
