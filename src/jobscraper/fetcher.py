"""Download pages politely: identify ourselves, honour robots.txt and its
Crawl-delay, retry a couple of times on network errors."""

from __future__ import annotations

import time
import urllib.robotparser
from urllib.parse import urlparse

import requests

USER_AGENT = "JobScraper/1.0 (personal portfolio project; +https://github.com/ninoleladze/JobScraper)"
DEFAULT_DELAY = 5.0  # jobs.ge robots.txt asks for Crawl-delay: 5


class FetchError(RuntimeError):
    pass


class PoliteFetcher:
    def __init__(self, session: requests.Session | None = None,
                 retries: int = 3, timeout: float = 30.0) -> None:
        self.session = session or requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        self.retries = retries
        self.timeout = timeout
        self._robots: dict[str, urllib.robotparser.RobotFileParser] = {}
        self._last_request = 0.0

    def _robots_for(self, url: str) -> urllib.robotparser.RobotFileParser:
        root = "{0.scheme}://{0.netloc}".format(urlparse(url))
        if root not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            resp = self.session.get(f"{root}/robots.txt", timeout=self.timeout)
            rp.parse(resp.text.splitlines() if resp.ok else [])
            self._robots[root] = rp
            self._last_request = time.monotonic()
        return self._robots[root]

    def get(self, url: str) -> str:
        robots = self._robots_for(url)
        if not robots.can_fetch(USER_AGENT, url):
            raise FetchError(f"robots.txt does not allow {url}")
        delay = float(robots.crawl_delay(USER_AGENT) or DEFAULT_DELAY)

        last_error: Exception | None = None
        for attempt in range(1, self.retries + 1):
            wait = self._last_request + delay - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            try:
                resp = self.session.get(url, timeout=self.timeout)
                self._last_request = time.monotonic()
                resp.raise_for_status()
                resp.encoding = "utf-8"
                return resp.text
            except requests.RequestException as e:
                self._last_request = time.monotonic()
                last_error = e
                if isinstance(e, requests.HTTPError) and e.response is not None \
                        and 400 <= e.response.status_code < 500:
                    break  # 4xx won't fix itself, don't hammer the site
        raise FetchError(f"could not fetch {url}: {last_error}")
