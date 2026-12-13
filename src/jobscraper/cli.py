"""Command line:  python -m jobscraper scrape | search | export"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import date

from .fetcher import FetchError, PoliteFetcher
from .parser import parse_listing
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
