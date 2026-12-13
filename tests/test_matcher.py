import pytest

from jobscraper.matcher import Profile, find_skills, match_job, rank, years_required


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("C# და .NET 8", {"C#", ".NET"}),
        ("ASP.NET Core Web API", {".NET", "ASP.NET Core", "REST API"}),
        ("JavaScript, TypeScript", {"JavaScript", "TypeScript"}),
        ("Java developer", {"Java"}),
        ("MySQL და PostgreSQL", {"MySQL", "PostgreSQL"}),
        ("პითონის ცოდნა", {"Python"}),
        ("ინგლისური ენის ცოდნა", {"English"}),
        ("Go (Golang)", {"Go"}),
        ("პარსერების მხარდაჭერა", {"Web scraping"}),
        ("C++ და Docker", {"C++", "Docker"}),
    ],
)
def test_find_skills(text, expected):
    assert find_skills(text) == expected


@pytest.mark.parametrize(
    "text",
    ["Google-ში", "Vacancy for a cashier", "SWIFT გადარიცხვები", "Golden rules", "MySQL-ის",
     "a solid grasp of finance", "კოდის ტესტირება"],
)
def test_no_false_positives(text):
    found = find_skills(text)
    assert not found & {"Go", "Swift", "C#", "SQL", "OOP/SOLID", "QA/Testing"}


@pytest.mark.parametrize(
    ("text", "years"),
    [
        ("2 წლიანი გამოცდილება", 2),
        ("მინიმუმ 3 წლის გამოცდილება", 3),
        ("1-2 years of experience", 1),
        ("3+ years", 3),
        ("კომპანია ბაზარზე 25 წლისაა", None),
        ("გამოცდილება სასურველია", None),
    ],
)
def test_years_required(text, years):
    assert years_required(text) == years


PROFILE = Profile(skills={"C#", ".NET", "SQL", "PostgreSQL", "Docker", "English"},
                  max_years=1, exclude=["senior"])


def row(id, title, description="", company="Y"):
    return {"id": id, "title": title, "company": company, "deadline": "2027-01-10",
            "url": f"u{id}", "has_salary": 1, "description": description}


def test_match_splits_matched_and_missing():
    m = match_job(row(1, "Junior .NET Developer",
                      "C#, PostgreSQL, Docker, Kubernetes. 2 წლიანი გამოცდილება. ინგლისური."), PROFILE)
    assert m.matched == [".NET", "C#", "Docker", "English", "PostgreSQL"]
    assert m.missing == ["Kubernetes"]
    assert m.score == 83
    assert m.too_senior and m.years == 2


def test_unrelated_and_excluded_postings_are_hidden():
    assert match_job(row(1, "ბუღალტერი", "Excel და 1C"), PROFILE) is None
    assert match_job(row(2, "Senior .NET Developer", "C#"), PROFILE) is None
    assert match_job(row(3, "ბრენდ მენეჯერი", "ინგლისური ენის ცოდნა"), PROFILE) is None


def test_rank_orders_by_score_then_matched_count():
    rows = [
        row(1, "A", "C# Java PHP"),                 # 1/3
        row(2, "B", "C# SQL Docker"),               # 3/3
        row(3, "C", "C# PostgreSQL"),               # 2/2
        row(4, "D", "ბუღალტერი"),                    # no match
    ]
    ranked = rank(rows, PROFILE)
    assert [m.job_id for m in ranked] == [2, 3, 1]
    assert [m.job_id for m in rank(rows, PROFILE, min_score=50)] == [2, 3]


def test_profile_rejects_unknown_skills(tmp_path):
    p = tmp_path / "profile.toml"
    p.write_text('skills = ["C#", "Cobol"]\n', encoding="utf-8")
    with pytest.raises(ValueError, match="Cobol"):
        Profile.load(p)


def test_example_profile_is_valid():
    from pathlib import Path
    profile = Profile.load(Path(__file__).parent.parent / "profile.example.toml")
    assert "Python" in profile.skills


def test_more_spellings():
    assert {"OOP/SOLID", "AI tools", "QA/Testing", "JavaScript"} <= find_skills(
        "Object-Oriented Programming, AI tools, test automation with JavaScript")


def test_unreadable_it_jobs():
    from jobscraper.matcher import unreadable_it_jobs
    rows = [row(1, "IT ბიზნეს ანალიტიკოსი", "გთხოვთ ეწვიოთ ბმულს: https://x"),
            row(2, "Junior Developer", "C# " * 200),       # readable
            row(3, "მოლარე", ""),                          # not IT
            row(4, "QA ინჟინერი", None)]                   # image-only
    assert [r["id"] for r in unreadable_it_jobs(rows)] == [1, 4]
