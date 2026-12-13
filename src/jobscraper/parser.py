"""Turn the jobs.ge listing page (HTML) into Job objects.

The listing is one big <table>; every posting is a <tr> with five cells:
  [0] favourite button   [1] title link + badges   [2] logo
  [3] company link       [4] published date        [5] deadline
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from bs4 import BeautifulSoup, Tag

BASE_URL = "https://jobs.ge"

GEORGIAN_MONTHS = {
    "იანვარი": 1, "თებერვალი": 2, "მარტი": 3, "აპრილი": 4,
    "მაისი": 5, "ივნისი": 6, "ივლისი": 7, "აგვისტო": 8,
    "სექტემბერი": 9, "ოქტომბერი": 10, "ნოემბერი": 11, "დეკემბერი": 12,
}

_JOB_ID = re.compile(r"[?&]id=(\d+)")


@dataclass(frozen=True)
class Job:
    id: int
    title: str
    company: str | None
    published: date | None
    deadline: date | None
    has_salary: bool
    is_new: bool

    @property
    def url(self) -> str:
        return f"{BASE_URL}/ge/?view=jobs&id={self.id}"


def parse_georgian_date(text: str, today: date) -> date | None:
    """'12 დეკემბერი' -> date. The page shows no year, so we pick the one
    closest to `today` (a December post seen in January is last year's)."""
    parts = text.split()
    if len(parts) != 2 or not parts[0].isdigit() or parts[1] not in GEORGIAN_MONTHS:
        return None
    day, month = int(parts[0]), GEORGIAN_MONTHS[parts[1]]
    candidates = []
    for year in (today.year - 1, today.year, today.year + 1):
        try:
            candidates.append(date(year, month, day))
        except ValueError:  # 29 თებერვალი in a non-leap year
            pass
    if not candidates:
        return None
    return min(candidates, key=lambda d: abs((d - today).days))


def _clean(text: str) -> str:
    return " ".join(text.split())


def _parse_row(row: Tag, today: date) -> Job | None:
    cells = row.find_all("td", recursive=False)
    if len(cells) < 6:
        return None
    link = cells[1].find("a", href=_JOB_ID)
    if link is None:
        return None
    match = _JOB_ID.search(link["href"])
    title = _clean(link.get_text())
    if not match or not title:
        return None

    company_link = cells[3].find("a")
    company = _clean(company_link.get_text()) if company_link else _clean(cells[3].get_text())

    return Job(
        id=int(match.group(1)),
        title=title,
        company=company or None,
        published=parse_georgian_date(_clean(cells[4].get_text()), today),
        deadline=parse_georgian_date(_clean(cells[5].get_text()), today),
        has_salary=cells[1].find(class_="badge-salary") is not None,
        is_new=cells[1].find(class_="badge-new") is not None,
    )


def parse_listing(html: str, today: date | None = None) -> list[Job]:
    """Parse every posting on the page. Rows that don't look like a posting
    (headers, ads, broken markup) are skipped instead of crashing the run."""
    today = today or date.today()
    soup = BeautifulSoup(html, "html.parser")
    jobs: dict[int, Job] = {}
    for row in soup.find_all("tr"):
        job = _parse_row(row, today)
        if job is not None:
            jobs.setdefault(job.id, job)  # the same post can appear twice (VIP block)
    return list(jobs.values())


def parse_detail(html: str) -> str | None:
    """Return the plain-text description from a job page (`?view=jobs&id=...`).

    The page has a table.dtable: the first rows (class "dtitle") hold title,
    company and dates; the description is the first cell without that class.
    Some postings are only an image or a PDF, so the text can be empty -> None.
    """
    soup = BeautifulSoup(html, "html.parser")
    table = soup.find("table", class_="dtable")
    if table is None:
        return None
    for cell in table.find_all("td"):
        if "dtitle" in (cell.get("class") or []):
            continue
        for br in cell.find_all("br"):
            br.replace_with("\n")
        lines = [" ".join(line.split()) for line in cell.get_text().splitlines()]
        text = "\n".join(line for line in lines if line)
        return text or None
    return None


def points_to_english(description: str | None) -> bool:
    """Some Georgian pages only say 'see the full text in English'; the real
    text is then on the /en/ version of the same page."""
    return bool(description) and len(description) < 400 and "ინგლისურ ენაზე" in description
