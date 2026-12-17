"""
CrawlX - Async Rate Limiter

Applies per-domain request spacing without blocking the event loop.
"""

import asyncio
import time

from urllib.parse import urlparse


class AsyncRateLimiter:
    """Schedules request start times independently for each domain."""

    def __init__(self, min_delay: float = 1.0):
        if isinstance(min_delay, bool) or not isinstance(min_delay, (int, float)):
            raise TypeError("min_delay must be numeric.")

        if min_delay < 0:
            raise ValueError("min_delay cannot be negative.")

        self.min_delay = float(min_delay)
        self.next_request: dict[str, float] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    @staticmethod
    def _get_domain(url: str) -> str:
        parsed = urlparse(url)

        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ValueError("Invalid URL.")

        return parsed.netloc.lower()

    async def wait(
        self,
        url: str,
        crawl_delay: float | None = None
    ) -> None:
        domain = self._get_domain(url)
        delay = self.min_delay

        if crawl_delay is not None:
            if crawl_delay < 0:
                raise ValueError("crawl_delay cannot be negative.")
            delay = max(delay, float(crawl_delay))

        lock = self._locks.setdefault(domain, asyncio.Lock())

        async with lock:
            now = time.monotonic()
            scheduled_time = max(
                now,
                self.next_request.get(domain, now)
            )
            self.next_request[domain] = scheduled_time + delay

        wait_time = scheduled_time - time.monotonic()

        if wait_time > 0:
            await asyncio.sleep(wait_time)
