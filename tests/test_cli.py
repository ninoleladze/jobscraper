from datetime import date

from jobscraper.cli import main
from jobscraper.storage import JobStore
from tests.test_storage import job


def test_match_writes_file(tmp_path):
    db, profile, out = tmp_path / "jobs.db", tmp_path / "profile.toml", tmp_path / "matches.txt"
    profile.write_text('skills = ["C#", "SQL"]\nmax_years = 1\n', encoding="utf-8")
    with JobStore(db) as store:
        store.save([job(1, "Junior .NET Developer", deadline=date(2099, 1, 1)),
                    job(2, "მოლარე", deadline=date(2099, 1, 1))])
        store.save_details(1, "C# და SQL, Kubernetes")
        store.save_details(2, "სალაროს მართვა")

    assert main(["--db", str(db), "match", "--profile", str(profile), "--out", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert text.startswith("Updated ")
    assert "50%  Junior .NET Developer" in text and "NEW" in text
    assert "- .NET, Kubernetes" in text
    assert "მოლარე" not in text
    assert "1 matching posting(s) out of 2 read" in text


def test_match_without_profile(tmp_path):
    assert main(["--db", str(tmp_path / "x.db"), "match", "--profile", str(tmp_path / "none.toml")]) == 1
