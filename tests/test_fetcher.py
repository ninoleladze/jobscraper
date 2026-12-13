import pytest
import requests

from jobscraper import fetcher
from jobscraper.fetcher import FetchError, PoliteFetcher

ROBOTS = "User-agent: BadBot\nDisallow: /\n\nUser-agent: *\nDisallow: /admin/\nCrawl-delay: 5\n"


class FakeResponse:
    def __init__(self, text="", status=200):
        self.text, self.status_code = text, status
        self.ok = status < 400
        self.encoding = None

    def raise_for_status(self):
        if not self.ok:
            raise requests.HTTPError(response=self)


class FakeSession:
    def __init__(self, pages):
        self.pages, self.headers, self.calls = pages, {}, []

    def get(self, url, timeout):
        self.calls.append(url)
        page = self.pages[url]
        if isinstance(page, list):
            page = page.pop(0)
        if isinstance(page, Exception):
            raise page
        return page


@pytest.fixture
def no_sleep(monkeypatch):
    slept = []
    monkeypatch.setattr(fetcher.time, "sleep", slept.append)
    return slept


def test_waits_crawl_delay_and_returns_page(no_sleep):
    s = FakeSession({"https://x.ge/robots.txt": FakeResponse(ROBOTS),
                     "https://x.ge/jobs": FakeResponse("<html>ok</html>")})
    assert PoliteFetcher(session=s).get("https://x.ge/jobs") == "<html>ok</html>"
    assert s.headers["User-Agent"].startswith("JobScraper/")
    assert no_sleep and 4 < no_sleep[0] <= 5  # waited ~5 s after robots.txt


def test_refuses_disallowed_paths(no_sleep):
    s = FakeSession({"https://x.ge/robots.txt": FakeResponse(ROBOTS)})
    with pytest.raises(FetchError, match="robots.txt"):
        PoliteFetcher(session=s).get("https://x.ge/admin/")
    assert s.calls == ["https://x.ge/robots.txt"]


def test_retries_network_errors(no_sleep):
    s = FakeSession({"https://x.ge/robots.txt": FakeResponse(ROBOTS),
                     "https://x.ge/jobs": [requests.ConnectionError("boom"), FakeResponse("fine")]})
    assert PoliteFetcher(session=s).get("https://x.ge/jobs") == "fine"


def test_does_not_retry_4xx(no_sleep):
    s = FakeSession({"https://x.ge/robots.txt": FakeResponse(ROBOTS),
                     "https://x.ge/jobs": [FakeResponse("", 410), FakeResponse("never")]})
    with pytest.raises(FetchError):
        PoliteFetcher(session=s).get("https://x.ge/jobs")
    assert s.calls.count("https://x.ge/jobs") == 1
