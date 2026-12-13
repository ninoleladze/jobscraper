"""Compare job postings with a personal skill profile.

The idea is deliberately simple and explainable: a catalogue of skills, each
with the ways it is written in postings (English and Georgian). For every
posting we find which skills it mentions, then split them into
  matched  - mentioned and in your profile
  missing  - mentioned but not in your profile
and score = matched / mentioned. Postings that mention none of your skills
are not shown at all.
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

# Letters, digits and the symbols that are part of names like C#, C++, .NET.
_EDGE = r"[\w#+.\-]"


def _term(word: str) -> str:
    """Pattern for a whole word: 'Go' must not match 'Google', 'C' not 'C#'."""
    return rf"(?<!{_EDGE}){re.escape(word)}(?!\w|#|\+)"


def _stem(word: str) -> str:
    """Pattern for a Georgian stem: 'ინგლისურ' matches ინგლისური, ინგლისურის, ..."""
    return rf"(?<!\w){re.escape(word)}"


# skill -> patterns. `_term` for exact words, `_stem` for Georgian word stems,
# raw regex where neither fits.
SKILLS: dict[str, list[str]] = {
    # languages
    "C#": [_term("C#"), r"(?<!\w)C\s?sharp(?!\w)"],
    ".NET": [_term(".NET"), _term("dotnet"), _term("ASP.NET"), _term(".NET Core")],
    "ASP.NET Core": [r"ASP\.NET\s*(Core|MVC|Web\s?API)"],
    "Entity Framework": [_term("Entity Framework"), _term("EF Core")],
    "Python": [_term("Python"), _stem("პითონ")],
    "Django": [_term("Django")],
    "FastAPI": [_term("FastAPI")],
    "Flask": [_term("Flask")],
    "JavaScript": [_term("JavaScript"), _term("JS")],
    "TypeScript": [_term("TypeScript")],
    "Java": [_term("Java")],
    "Spring": [_term("Spring"), _term("Spring Boot")],
    "Kotlin": [_term("Kotlin")],
    "Swift": [r"(?<!\w)(?-i:Swift)(?!\w)"],  # case-sensitive: SWIFT is a bank transfer
    "PHP": [_term("PHP")],
    "Laravel": [_term("Laravel")],
    "Go": [_term("Golang"), r"(?<!\w)Go(?=\s*(\(|developer|დეველოპ|ენ))"],
    "C++": [_term("C++")],
    "Ruby": [_term("Ruby"), _term("Rails")],
    "Dart/Flutter": [_term("Flutter"), _term("Dart")],
    # front end
    "HTML/CSS": [_term("HTML"), _term("HTML5"), _term("CSS"), _term("CSS3"), _term("SCSS"), _term("SASS")],
    "Angular": [_term("Angular")],
    "React": [_term("React"), _term("React.js"), _term("ReactJS"), _term("Next.js")],
    "Vue": [_term("Vue"), _term("Vue.js"), _term("Nuxt")],
    "Node.js": [_term("Node.js"), _term("NodeJS"), _term("Express.js")],
    # data
    "SQL": [_term("SQL"), _term("T-SQL"), _term("PL/SQL")],
    "PostgreSQL": [_term("PostgreSQL"), _term("Postgres")],
    "MySQL": [_term("MySQL"), _term("MariaDB")],
    "SQL Server": [_term("MSSQL"), _term("MS SQL"), _term("SQL Server")],
    "Oracle": [_term("Oracle")],
    "MongoDB": [_term("MongoDB"), _term("Mongo")],
    "Redis": [_term("Redis")],
    "Excel": [_term("Excel"), _stem("ექსელ")],
    "Power BI": [_term("Power BI"), _term("PowerBI")],
    "Pandas/NumPy": [_term("pandas"), _term("NumPy")],
    "Machine learning": [_term("Machine Learning"), _term("ML"), _term("TensorFlow"), _term("PyTorch")],
    "Web scraping": [_term("scraping"), _term("web scraping"), _term("crawler"),
                     _stem("პარსერ"), _stem("პარსინგ"), _stem("ვებპარსინგ")],
    # infra & tools
    "Git": [_term("Git"), _term("GitHub"), _term("GitLab"), _term("Bitbucket")],
    "Docker": [_term("Docker")],
    "Kubernetes": [_term("Kubernetes"), _term("K8s")],
    "CI/CD": [_term("CI/CD"), _term("GitHub Actions"), _term("Jenkins"), _term("Azure DevOps")],
    "Linux": [_term("Linux"), _term("Ubuntu"), _term("Bash")],
    "AWS": [_term("AWS"), _term("Amazon Web Services")],
    "Azure": [_term("Azure")],
    "GCP": [_term("GCP"), _term("Google Cloud")],
    "RabbitMQ": [_term("RabbitMQ")],
    "Kafka": [_term("Kafka")],
    "REST API": [_term("REST"), _term("RESTful"), _term("Web API"), _term("API")],
    "GraphQL": [_term("GraphQL")],
    "Microservices": [_term("microservices"), _term("microservice"), _stem("მიკროსერვის")],
    "Unit testing": [_term("unit test"), _term("unit tests"), _term("xUnit"), _term("NUnit"),
                     _term("pytest"), _term("Jest"), _term("TDD")],
    "QA/Testing": [_term("QA"), _term("Selenium"), _term("Cypress"), _term("Playwright"),
                   _term("test automation"), _term("manual testing")],
    # SOLID only in capitals: "a solid grasp of" is not the principles
    "OOP/SOLID": [_term("OOP"), r"(?<!\w)(?-i:SOLID)(?!\w)", _term("design patterns"),
                  _term("Object-Oriented"), _stem("ობიექტზე ორიენტირებ")],
    "AI tools": [_term("AI tools"), _term("ChatGPT"), _term("Copilot"), _term("Cursor"), _term("LLM"), _term("OpenAI"),
                 _stem("AI ინსტრუმენტ")],
    "Figma": [_term("Figma")],
    "Jira": [_term("Jira")],
    "1C": [_term("1C"), _term("1С")],
    # languages (human)
    "English": [_term("English"), _stem("ინგლისურ")],
    "Russian": [_term("Russian"), _stem("რუსულ")],
}

# Common in all kinds of postings (sales, finance...). They count towards the
# score but can't make a posting relevant on their own.
GENERAL_SKILLS = {"English", "Russian", "Excel", "Jira", "Figma", "1C"}

_COMPILED = {skill: re.compile("|".join(patterns), re.IGNORECASE) for skill, patterns in SKILLS.items()}

_YEARS = re.compile(
    r"(\d{1,2})\s*(?:\+|-|–)?\s*(?:\d{1,2}\s*)?(?:წლიან|წლის|წელზე|years?|yrs)",
    re.IGNORECASE,
)


def find_skills(text: str) -> set[str]:
    return {skill for skill, rx in _COMPILED.items() if rx.search(text)}


def years_required(text: str) -> int | None:
    """Largest 'N years / N წლიანი' number in the text (capped at 15 to skip
    things like '25 years on the market')."""
    found = [int(m.group(1)) for m in _YEARS.finditer(text)]
    found = [n for n in found if 0 < n <= 15]
    return max(found) if found else None


@dataclass
class Profile:
    skills: set[str]
    max_years: int | None = None          # warn when a posting asks for more
    exclude: list[str] = field(default_factory=list)  # hide postings whose title has these words

    @classmethod
    def load(cls, path: str | Path) -> Profile:
        with open(path, "rb") as f:
            data = tomllib.load(f)
        unknown = set(data.get("skills", [])) - SKILLS.keys()
        if unknown:
            raise ValueError(f"unknown skills in {path}: {', '.join(sorted(unknown))} "
                             f"(see `jobscraper skills` for the list)")
        return cls(skills=set(data.get("skills", [])),
                   max_years=data.get("max_years"),
                   exclude=[w.lower() for w in data.get("exclude_title_words", [])])


@dataclass
class Match:
    job_id: int
    title: str
    company: str | None
    deadline: str | None
    url: str
    has_salary: bool
    matched: list[str]
    missing: list[str]
    years: int | None
    max_years: int | None = None

    @property
    def score(self) -> int:
        total = len(self.matched) + len(self.missing)
        return round(100 * len(self.matched) / total) if total else 0

    @property
    def too_senior(self) -> bool:
        if self.years is None or self.max_years is None:
            return False
        return self.years > self.max_years


def match_job(row, profile: Profile) -> Match | None:
    """`row` is a sqlite3.Row (or dict) from JobStore. Returns None when the
    posting has nothing in common with the profile."""
    title = row["title"] or ""
    if any(word in title.lower() for word in profile.exclude):
        return None
    text = f"{title}\n{row['description'] or ''}"
    mentioned = find_skills(text)
    matched = sorted(mentioned & profile.skills)
    if not set(matched) - GENERAL_SKILLS:
        return None  # e.g. a sales job that only asks for English
    return Match(
        job_id=row["id"], title=title, company=row["company"], deadline=row["deadline"],
        url=row["url"], has_salary=bool(row["has_salary"]),
        matched=matched, missing=sorted(mentioned - profile.skills),
        years=years_required(text), max_years=profile.max_years,
    )


def rank(rows, profile: Profile, min_score: int = 0) -> list[Match]:
    matches = [m for row in rows if (m := match_job(row, profile)) and m.score >= min_score]
    # best score first; among equal scores, the one with more matched skills
    return sorted(matches, key=lambda m: (m.score, len(m.matched)), reverse=True)


_IT_TITLE = re.compile(
    r"დეველოპ|პროგრამისტ|developer|programmer|software|\bQA\b|\bIT\b|DevOps|frontend|backend|"
    r"full.?stack|data (analyst|engineer|scientist)|მონაცემთა|სისტემური ადმინისტრ",
    re.IGNORECASE,
)


def unreadable_it_jobs(rows) -> list:
    """Postings whose title looks like IT but whose text we couldn't really read
    (only a link to another site, or an image) - worth a manual look."""
    return [r for r in rows
            if _IT_TITLE.search(r["title"] or "") and len(r["description"] or "") < 400]
