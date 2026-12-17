
"""
CrawlX - Robots Module

Checks website crawling permissions through robots.txt.
Thread-safe cache for concurrent crawling strategies.
"""

import threading
import requests

from urllib.robotparser import RobotFileParser
from urllib.parse import urlparse, urlunparse


class RobotsChecker:
    def __init__(
        self,
        user_agent: str = "CrawlX/0.1",
        timeout: int = 10
    ):
        self.user_agent = user_agent
        self.timeout = timeout

        self.session = requests.Session()
        self.session.headers.update({"User-Agent": user_agent})

        self.cache = {}
        self.cache_lock = threading.Lock()

    def _get_origin(self, url: str) -> str:
        parsed = urlparse(url)

        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError("Invalid URL.")

        return urlunparse(
            (parsed.scheme, parsed.netloc, "", "", "", "")
        )

    def _load_robots(self, url: str):
        origin = self._get_origin(url)

        with self.cache_lock:
            if origin in self.cache:
                return self.cache[origin]

            robots_url = f"{origin}/robots.txt"
            parser = RobotFileParser()
            parser.set_url(robots_url)

            try:
                response = self.session.get(
                    robots_url,
                    timeout=self.timeout,
                    allow_redirects=True
                )

                if response.status_code == 404:
                    parser.parse([])
                    self.cache[origin] = parser

                elif response.status_code in (401, 403):
                    parser.parse([
                        "User-agent: *",
                        "Disallow: /"
                    ])
                    self.cache[origin] = parser

                elif response.status_code == 200:
                    parser.parse(response.text.splitlines())
                    self.cache[origin] = parser

                else:
                    self.cache[origin] = None

            except requests.RequestException:
                self.cache[origin] = None

            return self.cache[origin]

    def can_fetch(self, url: str) -> bool:
        parser = self._load_robots(url)

        if parser is None:
            return False

        return parser.can_fetch(self.user_agent, url)

    def crawl_delay(self, url: str) -> float | None:
        parser = self._load_robots(url)

        if parser is None:
            return None

        return parser.crawl_delay(self.user_agent)

    def close(self):
        self.session.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
