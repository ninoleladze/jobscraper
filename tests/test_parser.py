from datetime import date

import pytest

from jobscraper.parser import parse_georgian_date, parse_listing

TODAY = date(2026, 12, 13)


def by_id(jobs):
    return {j.id: j for j in jobs}


def test_parses_all_real_postings_once(listing_html):
    jobs = parse_listing(listing_html, today=TODAY)
    assert sorted(j.id for j in jobs) == [1001, 1002, 1003]


def test_reads_every_field(listing_html):
    job = by_id(parse_listing(listing_html, today=TODAY))[1001]
    assert job.title == "დეველოპერი - Python / AI Automation"
    assert job.company == "Example Data"
    assert job.published == date(2026, 12, 12)
    assert job.deadline == date(2027, 1, 12)  # January after December -> next year
    assert job.has_salary and job.is_new
    assert job.url == "https://jobs.ge/ge/?view=jobs&id=1001"


def test_company_without_link_and_no_badges(listing_html):
    job = by_id(parse_listing(listing_html, today=TODAY))[1002]
    assert job.company == "კერძო პირი"
    assert not job.has_salary and not job.is_new


def test_unknown_dates_become_none(listing_html):
    job = by_id(parse_listing(listing_html, today=TODAY))[1003]
    assert job.published is None and job.deadline is None


def test_empty_or_unrelated_html_gives_no_jobs():
    assert parse_listing("") == []
    assert parse_listing("<html><body><p>410 Gone</p></body></html>") == []


@pytest.mark.parametrize(
    ("text", "today", "expected"),
    [
        ("12 დეკემბერი", date(2026, 12, 13), date(2026, 12, 12)),
        ("12 იანვარი", date(2026, 12, 13), date(2027, 1, 12)),
        ("28 დეკემბერი", date(2027, 1, 5), date(2026, 12, 28)),  # seen in January
        ("1 მაისი", date(2026, 4, 20), date(2026, 5, 1)),
        ("29 თებერვალი", date(2027, 2, 10), date(2028, 2, 29)),  # only leap year exists nearby
    ],
)
def test_georgian_dates(text, today, expected):
    assert parse_georgian_date(text, today) == expected


@pytest.mark.parametrize("text", ["", "ხვალ", "12", "12 December", "aa დეკემბერი", "40 დეკემბერი"])
def test_bad_dates(text):
    assert parse_georgian_date(text, TODAY) is None
