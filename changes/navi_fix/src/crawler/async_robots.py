"""
CrawlX - Async Robots Checker

Asynchronous robots.txt retrieval and caching for asyncio crawlers.
"""

import asyncio

from urllib.parse import urlparse, urlunparse
from urllib.robotparser import RobotFileParser

import aiohttp


class AsyncRobotsChecker:
    """Checks robots.txt without blocking the event loop."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        user_agent: str = "CrawlX/0.1 (Academic Web Crawler)",
        timeout: int = 10
    ):
        self.session = session
        self.user_agent = user_agent
        self.timeout = timeout
        self.cache: dict[str, RobotFileParser | None] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    @staticmethod
    def _get_origin(url: str) -> str:
        parsed = urlparse(url)

        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError("Invalid URL.")

        return urlunparse(
            (parsed.scheme, parsed.netloc, "", "", "", "")
        )

    async def _load_robots(self, url: str) -> RobotFileParser | None:
        origin = self._get_origin(url)
        lock = self._locks.setdefault(origin, asyncio.Lock())

        async with lock:
            if origin in self.cache:
                return self.cache[origin]

            parser = RobotFileParser()
            robots_url = f"{origin}/robots.txt"
            parser.set_url(robots_url)

            try:
                async with self.session.get(
                    robots_url,
                    timeout=aiohttp.ClientTimeout(total=self.timeout),
                    allow_redirects=True
                ) as response:
                    if response.status == 404:
                        parser.parse([])
                        self.cache[origin] = parser

                    elif response.status in (401, 403):
                        parser.parse([
                            "User-agent: *",
                            "Disallow: /"
                        ])
                        self.cache[origin] = parser

                    elif response.status == 200:
                        content = await response.text()
                        parser.parse(content.splitlines())
                        self.cache[origin] = parser

                    else:
                        self.cache[origin] = None

            except (aiohttp.ClientError, asyncio.TimeoutError):
                # Fail closed when robots.txt cannot be checked.
                self.cache[origin] = None

            return self.cache[origin]

    async def can_fetch(self, url: str) -> bool:
        parser = await self._load_robots(url)

        if parser is None:
            return False

        return parser.can_fetch(self.user_agent, url)

    async def crawl_delay(self, url: str) -> float | None:
        parser = await self._load_robots(url)

        if parser is None:
            return None

        return parser.crawl_delay(self.user_agent)
