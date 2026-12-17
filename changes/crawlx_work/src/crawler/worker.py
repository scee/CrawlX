
"""
CrawlX - Crawler Worker

Processes individual URLs.
Handles robots.txt, rate limiting, fetching and parsing.
Does not interact with the database.
"""

import threading

from dataclasses import dataclass
from typing import Optional

from src.crawler.fetcher import Fetcher, FetchResult
from src.crawler.parser import PageParser, ParsedPage
from src.crawler.robots import RobotsChecker
from src.crawler.rate_limiter import RateLimiter


@dataclass
class WorkerResult:
    """Result produced by a crawler worker."""

    url: str
    depth: int
    fetch_result: Optional[FetchResult] = None
    page: Optional[ParsedPage] = None
    robots_blocked: bool = False
    error: Optional[str] = None

    @property
    def success(self) -> bool:
        return (
            not self.robots_blocked
            and self.error is None
            and self.fetch_result is not None
            and self.fetch_result.success
            and self.page is not None
        )


class CrawlerWorker:
    """Processes URLs using thread-local HTTP sessions."""

    def __init__(
        self,
        timeout: int = 10,
        user_agent: str = "CrawlX/0.1 (Academic Web Crawler)",
        robots_checker: Optional[RobotsChecker] = None,
        rate_limiter: Optional[RateLimiter] = None
    ):
        self.timeout = timeout
        self.user_agent = user_agent

        self._owns_robots_checker = robots_checker is None

        self.robots_checker = robots_checker or RobotsChecker(
            user_agent=user_agent,
            timeout=timeout
        )

        self.rate_limiter = rate_limiter or RateLimiter()

        self.parser = PageParser()
        self.local = threading.local()

        self._fetchers = []
        self._fetchers_lock = threading.Lock()
        self._closed = False

    def _get_fetcher(self) -> Fetcher:
        """Returns one Fetcher per worker thread."""

        if not hasattr(self.local, "fetcher"):
            fetcher = Fetcher(
                timeout=self.timeout,
                user_agent=self.user_agent
            )

            self.local.fetcher = fetcher

            with self._fetchers_lock:
                self._fetchers.append(fetcher)

        return self.local.fetcher

    def process(self, url: str, depth: int) -> WorkerResult:
        """Processes one URL and returns its result."""

        try:
            # 1. Check robots.txt
            if not self.robots_checker.can_fetch(url):
                return WorkerResult(
                    url=url,
                    depth=depth,
                    robots_blocked=True
                )

            # 2. Respect the website's requested crawl delay
            crawl_delay = self.robots_checker.crawl_delay(url)
            self.rate_limiter.wait(
                url,
                crawl_delay=crawl_delay
            )

            # 3. Fetch the page
            fetch_result = self._get_fetcher().fetch(url)

            if not fetch_result.success:
                return WorkerResult(
                    url=url,
                    depth=depth,
                    fetch_result=fetch_result
                )

            # 4. Parse the HTML
            page = self.parser.parse(
                fetch_result.html,
                fetch_result.url
            )

            return WorkerResult(
                url=url,
                depth=depth,
                fetch_result=fetch_result,
                page=page
            )

        except Exception as exc:
            return WorkerResult(
                url=url,
                depth=depth,
                error=str(exc)
            )

    def close(self):
        """Closes resources owned by this worker."""

        if self._closed:
            return

        with self._fetchers_lock:
            for fetcher in self._fetchers:
                fetcher.close()

            self._fetchers.clear()

        if self._owns_robots_checker:
            self.robots_checker.close()

        self._closed = True
