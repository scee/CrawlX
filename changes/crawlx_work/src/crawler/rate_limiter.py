
"""
CrawlX - Rate Limiter

Controls request frequency independently for each domain.
Thread-safe and reusable by concurrent crawling strategies.
"""

import time
import threading

from urllib.parse import urlparse


class RateLimiter:
    def __init__(self, min_delay: float = 1.0):
        if min_delay < 0:
            raise ValueError("min_delay cannot be negative.")

        self.min_delay = min_delay
        self.next_request = {}
        self.lock = threading.Lock()

    @staticmethod
    def _get_domain(url: str) -> str:
        parsed = urlparse(url)

        if not parsed.scheme or not parsed.hostname:
            raise ValueError("Invalid URL.")

        return parsed.netloc.lower()

    def wait(self, url: str, crawl_delay: float | None = None):
        domain = self._get_domain(url)

        delay = self.min_delay

        if crawl_delay is not None:
            delay = max(delay, crawl_delay)

        with self.lock:
            now = time.monotonic()
            scheduled_time = max(
                now,
                self.next_request.get(domain, now)
            )

            self.next_request[domain] = scheduled_time + delay

        wait_time = scheduled_time - now

        if wait_time > 0:
            time.sleep(wait_time)
