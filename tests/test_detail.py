from datetime import date

from jobscraper.parser import parse_detail
from jobscraper.storage import JobStore
from tests.test_storage import job

T = date(2026, 12, 13)


def test_reads_description_lines(fixtures_dir):
    text = parse_detail((fixtures_dir / "detail.html").read_text(encoding="utf-8"))
    lines = text.splitlines()
    assert lines[0] == '"Y Tech" ეძებს Junior .NET დეველოპერს.'  # spaces collapsed
    assert "** C# და ASP.NET Core;" in lines
    assert "დასახელება" not in text  # header rows are not part of the description


def test_image_only_or_unknown_page():
    assert parse_detail("<table class='dtable'><tr><td class='dtitle'>x</td></tr>"
                        "<tr><td><img src='a.png'></td></tr></table>") is None
    assert parse_detail("<html>410 Gone</html>") is None


def test_missing_details_and_save():
    with JobStore() as store:
        store.save([job(1), job(2), job(3, deadline=date(2026, 1, 1))])
        assert store.missing_details(open_on=T) == [2, 1]     # newest first, expired skipped
        assert store.missing_details(open_on=T, limit=1) == [2]
        store.save_details(2, "C# და SQL")
        store.save_details(1, None)                           # image-only: still marked as read
        assert store.missing_details(open_on=T) == []
        assert [r["id"] for r in store.with_details(open_on=T)] == [2, 1]


def test_old_database_gets_new_columns(tmp_path):
    import sqlite3
    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, title TEXT NOT NULL, company TEXT, "
                "published TEXT, deadline TEXT, has_salary INTEGER NOT NULL, url TEXT NOT NULL, "
                "first_seen TEXT NOT NULL, last_seen TEXT NOT NULL)")
    con.execute("INSERT INTO jobs VALUES (1,'x',NULL,NULL,NULL,0,'u','t','t')")
    con.commit()
    con.close()
    with JobStore(path) as store:
        assert store.missing_details() == [1]
        store.save_details(1, "text")
        assert store.with_details()[0]["description"] == "text"


def test_points_to_english():
    from jobscraper.parser import points_to_english
    assert points_to_english("a1qa აცხადებს ვაკანსიას.\nიხილეთ ამ განცხადების სრული ტექსტი ინგლისურ ენაზე.")
    assert not points_to_english("ინგლისურ ენაზე თავისუფლად საუბარი. " * 30)  # a long real text
    assert not points_to_english(None)
