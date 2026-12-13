"""SQLite storage. Re-running the scraper never duplicates a posting:
existing rows are updated and `last_seen` moves forward."""

from __future__ import annotations

import csv
import sqlite3
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Self

from .parser import Job

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id          INTEGER PRIMARY KEY,
    title       TEXT    NOT NULL,
    company     TEXT,
    published   TEXT,
    deadline    TEXT,
    has_salary  INTEGER NOT NULL,
    url         TEXT    NOT NULL,
    first_seen  TEXT    NOT NULL,
    last_seen   TEXT    NOT NULL,
    description TEXT,
    details_at  TEXT
);
CREATE INDEX IF NOT EXISTS ix_jobs_deadline ON jobs(deadline);
"""


def _iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


class JobStore:
    def __init__(self, path: str | Path = ":memory:") -> None:
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self._migrate()

    def _migrate(self) -> None:
        """Databases created before descriptions existed get the new columns."""
        columns = {row[1] for row in self.conn.execute("PRAGMA table_info(jobs)")}
        for name in ("description", "details_at"):
            if name not in columns:
                self.conn.execute(f"ALTER TABLE jobs ADD COLUMN {name} TEXT")
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def save(self, jobs: list[Job], now: datetime | None = None) -> list[Job]:
        """Insert or update the jobs; return the ones we had never seen."""
        stamp = (now or datetime.now(UTC)).isoformat(timespec="seconds")
        known = {row[0] for row in self.conn.execute("SELECT id FROM jobs")}
        new_jobs = [job for job in jobs if job.id not in known]
        with self.conn:  # one transaction
            self.conn.executemany(
                """
                INSERT INTO jobs (id, title, company, published, deadline,
                                  has_salary, url, first_seen, last_seen)
                VALUES (:id, :title, :company, :published, :deadline,
                        :has_salary, :url, :now, :now)
                ON CONFLICT(id) DO UPDATE SET
                    title = excluded.title,
                    company = excluded.company,
                    deadline = excluded.deadline,
                    has_salary = excluded.has_salary,
                    last_seen = excluded.last_seen
                """,
                [
                    {
                        "id": j.id, "title": j.title, "company": j.company,
                        "published": _iso(j.published), "deadline": _iso(j.deadline),
                        "has_salary": int(j.has_salary), "url": j.url, "now": stamp,
                    }
                    for j in jobs
                ],
            )
        return new_jobs

    def count(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]

    def search(self, keyword: str = "", open_on: date | None = None,
               salary_only: bool = False) -> list[sqlite3.Row]:
        """Case-insensitive search in title and company. `open_on` hides
        postings whose deadline has already passed."""
        sql = "SELECT * FROM jobs WHERE (title LIKE :kw OR company LIKE :kw)"
        params: dict = {"kw": f"%{keyword}%"}
        if open_on:
            sql += " AND (deadline IS NULL OR deadline >= :open_on)"
            params["open_on"] = open_on.isoformat()
        if salary_only:
            sql += " AND has_salary = 1"
        sql += " ORDER BY published DESC, id DESC"
        return self.conn.execute(sql, params).fetchall()

    def missing_details(self, open_on: date | None = None, limit: int | None = None) -> list[int]:
        """IDs of postings whose page we haven't read yet, newest first."""
        sql = "SELECT id FROM jobs WHERE details_at IS NULL"
        params: dict = {}
        if open_on:
            sql += " AND (deadline IS NULL OR deadline >= :open_on)"
            params["open_on"] = open_on.isoformat()
        sql += " ORDER BY id DESC"
        if limit:
            sql += " LIMIT :limit"
            params["limit"] = limit
        return [row[0] for row in self.conn.execute(sql, params)]

    def save_details(self, job_id: int, description: str | None, now: datetime | None = None) -> None:
        """Store the description. `details_at` is set even when the text is empty
        (image-only posting) so we don't download the same page every day."""
        stamp = (now or datetime.now(UTC)).isoformat(timespec="seconds")
        with self.conn:
            self.conn.execute("UPDATE jobs SET description = ?, details_at = ? WHERE id = ?",
                              (description, stamp, job_id))

    def with_details(self, open_on: date | None = None) -> list[sqlite3.Row]:
        sql = "SELECT * FROM jobs WHERE details_at IS NOT NULL"
        params: dict = {}
        if open_on:
            sql += " AND (deadline IS NULL OR deadline >= :open_on)"
            params["open_on"] = open_on.isoformat()
        return self.conn.execute(sql + " ORDER BY id DESC", params).fetchall()

    def export_csv(self, path: str | Path, open_on: date | None = None) -> int:
        rows = self.search(open_on=open_on)
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["id", "title", "company", "published", "deadline",
                             "has_salary", "url"])
            for r in rows:
                writer.writerow([r["id"], r["title"], r["company"], r["published"],
                                 r["deadline"], r["has_salary"], r["url"]])
        return len(rows)
