import csv
from datetime import UTC, date, datetime

from jobscraper.parser import Job
from jobscraper.storage import JobStore

T1 = datetime(2026, 12, 13, 8, 0, tzinfo=UTC)
T2 = datetime(2026, 12, 14, 8, 0, tzinfo=UTC)


def job(id, title="Python Developer", company="X", deadline=date(2027, 1, 12), salary=True):
    return Job(id=id, title=title, company=company, published=date(2026, 12, 12),
               deadline=deadline, has_salary=salary, is_new=True)


def test_save_reports_only_new_jobs():
    with JobStore() as store:
        assert [j.id for j in store.save([job(1), job(2)], now=T1)] == [1, 2]
        assert [j.id for j in store.save([job(2), job(3)], now=T2)] == [3]
        assert store.count() == 3


def test_rerun_updates_instead_of_duplicating():
    with JobStore() as store:
        store.save([job(1, deadline=date(2027, 1, 12))], now=T1)
        store.save([job(1, deadline=date(2027, 1, 20))], now=T2)
        row = store.search()[0]
        assert store.count() == 1
        assert row["deadline"] == "2027-01-20"
        assert row["first_seen"].startswith("2026-12-13")
        assert row["last_seen"].startswith("2026-12-14")


def test_search_keyword_is_case_insensitive_and_checks_company():
    with JobStore() as store:
        store.save([job(1, "Python Developer"), job(2, "Accountant", company="PyCorp")], now=T1)
        assert {r["id"] for r in store.search("python")} == {1}
        assert {r["id"] for r in store.search("py")} == {1, 2}


def test_search_filters_expired_and_salary():
    with JobStore() as store:
        store.save([
            job(1, deadline=date(2026, 12, 1)),           # expired
            job(2, deadline=None),                         # no deadline -> keep
            job(3, salary=False),
        ], now=T1)
        assert {r["id"] for r in store.search(open_on=date(2026, 12, 13))} == {2, 3}
        assert {r["id"] for r in store.search(salary_only=True)} == {1, 2}


def test_export_csv(tmp_path):
    out = tmp_path / "jobs.csv"
    with JobStore() as store:
        store.save([job(1, "დეველოპერი"), job(2, deadline=date(2026, 1, 1))], now=T1)
        assert store.export_csv(out, open_on=date(2026, 12, 13)) == 1
    rows = list(csv.DictReader(out.open(encoding="utf-8")))
    assert rows[0]["title"] == "დეველოპერი"


def test_database_survives_reopen(tmp_path):
    path = tmp_path / "jobs.db"
    with JobStore(path) as store:
        store.save([job(1)], now=T1)
    with JobStore(path) as store:
        assert store.count() == 1
        assert store.save([job(1)], now=T2) == []
