"""Command line:  python -m jobscraper scrape | search | export"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from .fetcher import FetchError, PoliteFetcher
from .matcher import SKILLS, Profile, rank, unreadable_it_jobs
from .parser import BASE_URL, parse_detail, parse_listing, points_to_english
from .storage import JobStore

LISTING_URL = "https://jobs.ge/ge/"
log = logging.getLogger("jobscraper")


def cmd_scrape(args: argparse.Namespace) -> int:
    try:
        html = PoliteFetcher().get(args.url)
    except FetchError as e:
        log.error("%s", e)
        return 1

    jobs = parse_listing(html)
    if not jobs:
        # An empty result almost always means the page layout changed.
        log.error("parsed 0 jobs - the page structure may have changed")
        return 2

    with JobStore(args.db) as store:
        new = store.save(jobs)
        log.info("parsed %d jobs, %d new, %d in database", len(jobs), len(new), store.count())

    keyword = (args.keyword or "").lower()
    for job in new:
        if keyword in job.title.lower():
            print(f"NEW  {job.title} | {job.company or '-'} | until {job.deadline or '?'} | {job.url}")
    return 0


def cmd_details(args: argparse.Namespace) -> int:
    """Download the page of every open posting we haven't read yet."""
    with JobStore(args.db) as store:
        todo = store.missing_details(open_on=date.today(), limit=args.limit or None)
        if not todo:
            log.info("all open postings already have descriptions")
            return 0
        log.info("reading %d job pages (~%d min, the site asks for 5 s between requests)",
                 len(todo), round(len(todo) * 5 / 60))
        fetcher = PoliteFetcher()
        failed = 0
        for n, job_id in enumerate(todo, 1):
            try:
                text = parse_detail(fetcher.get(f"{BASE_URL}/ge/?view=jobs&id={job_id}"))
                if points_to_english(text):
                    text = parse_detail(fetcher.get(f"{BASE_URL}/en/?view=jobs&id={job_id}")) or text
            except FetchError as e:
                log.warning("%s", e)
                failed += 1
                continue
            store.save_details(job_id, text)
            if n % 25 == 0:
                log.info("%d/%d", n, len(todo))
        log.info("done: %d read, %d failed", len(todo) - failed, failed)
    return 1 if failed == len(todo) else 0


def cmd_match(args: argparse.Namespace) -> int:
    try:
        profile = Profile.load(args.profile)
    except FileNotFoundError:
        log.error("no %s - copy profile.example.toml to profile.toml and list your skills", args.profile)
        return 1
    with JobStore(args.db) as store:
        rows = store.with_details(open_on=date.today())
        unread = len(store.missing_details(open_on=date.today()))
    matches = rank(rows, profile, min_score=args.min)
    if args.top:
        matches = matches[: args.top]

    since = (datetime.now(UTC) - timedelta(days=1)).isoformat(timespec="seconds")
    first_seen = {r["id"]: r["first_seen"] for r in rows}
    lines: list[str] = []
    if args.out:
        lines.append(f"Updated {datetime.now():%Y-%m-%d %H:%M}\n")
    for m in matches:
        salary = " $$" if m.has_salary else ""
        new = "  NEW" if first_seen.get(m.job_id, "") >= since else ""
        lines.append(f"{m.score:3d}%  {m.title} | {m.company or '-'} | until {m.deadline or '?'}{salary}{new}")
        lines.append(f"      + {', '.join(m.matched)}")
        if m.missing:
            lines.append(f"      - {', '.join(m.missing)}")
        if m.too_senior:
            lines.append(f"      ! asks for {m.years}+ years of experience")
        lines.append(f"      {m.url}\n")
    unclear = [r for r in unreadable_it_jobs(rows) if r["id"] not in {m.job_id for m in matches}]
    if unclear:
        lines.append("Look like IT jobs, but the text is a link or an image - check them yourself:")
        for r in unclear:
            lines.append(f"      {r['title']} | {r['company'] or '-'} | until {r['deadline'] or '?'}\n      {r['url']}")
        lines.append("")
    lines.append(f"{len(matches)} matching posting(s) out of {len(rows)} read")
    if unread:
        lines.append(f"({unread} open posting(s) not read yet - run `jobscraper details`)")

    text = "\n".join(lines) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        log.info("wrote %d match(es) to %s", len(matches), args.out)
    else:
        print(text, end="")
    return 0


def cmd_skills(args: argparse.Namespace) -> int:
    for name in SKILLS:
        print(name)
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    with JobStore(args.db) as store:
        rows = store.search(args.keyword, open_on=None if args.all else date.today(),
                            salary_only=args.salary)
    for r in rows:
        salary = "$$" if r["has_salary"] else "  "
        print(f"{r['deadline'] or '?':10}  {salary}  {r['title']} | {r['company'] or '-'}\n            {r['url']}")
    print(f"\n{len(rows)} result(s)")
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    with JobStore(args.db) as store:
        n = store.export_csv(args.out, open_on=date.today())
    log.info("wrote %d open jobs to %s", n, args.out)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="jobscraper", description="Collect job postings from jobs.ge")
    p.add_argument("--db", default="data/jobs.db", help="SQLite file (default: data/jobs.db)")
    sub = p.add_subparsers(dest="command", required=True)

    s = sub.add_parser("scrape", help="download the listing and store it")
    s.add_argument("--url", default=LISTING_URL)
    s.add_argument("--keyword", help="print new postings whose title contains this")
    s.set_defaults(func=cmd_scrape)

    s = sub.add_parser("search", help="search stored postings")
    s.add_argument("keyword", nargs="?", default="")
    s.add_argument("--salary", action="store_true", help="only postings that show a salary")
    s.add_argument("--all", action="store_true", help="include expired postings")
    s.set_defaults(func=cmd_search)

    s = sub.add_parser("details", help="read the description of postings not read yet")
    s.add_argument("--limit", type=int, default=0, help="read at most N pages (0 = all)")
    s.set_defaults(func=cmd_details)

    s = sub.add_parser("match", help="postings that fit your profile, best first")
    s.add_argument("--profile", default="profile.toml")
    s.add_argument("--min", type=int, default=0, help="hide matches below this score (0-100)")
    s.add_argument("--top", type=int, default=0, help="show only the best N")
    s.add_argument("--out", help="write the result to this file instead of the screen")
    s.set_defaults(func=cmd_match)

    s = sub.add_parser("skills", help="list the skill names a profile can use")
    s.set_defaults(func=cmd_skills)

    s = sub.add_parser("export", help="write open postings to CSV")
    s.add_argument("--out", default="data/jobs.csv")
    s.set_defaults(func=cmd_export)
    return p


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # Georgian text on Windows consoles
    args = build_parser().parse_args(argv)
    return args.func(args)
