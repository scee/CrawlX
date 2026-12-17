
"""
CrawlX - URL Manager

Manages pending, visited and discovered URLs.
Thread-safe implementation for concurrent crawling.
"""

import threading

from collections import deque
from urllib.parse import urldefrag, urlparse


class URLManager:
    def __init__(
        self,
        max_pages: int = 100,
        max_depth: int = 2,
        allowed_domains: list[str] | None = None
    ):
        if max_pages <= 0:
            raise ValueError("max_pages must be greater than zero.")

        if max_depth < 0:
            raise ValueError("max_depth cannot be negative.")

        self.max_pages = max_pages
        self.max_depth = max_depth

        self.allowed_domains = (
            {domain.lower() for domain in allowed_domains}
            if allowed_domains else None
        )

        self.pending = deque()
        self.visited = set()
        self.scheduled = set()

        # Protects all shared queue and set operations.
        self.lock = threading.Lock()

    @staticmethod
    def normalize_url(url: str) -> str:
        if not isinstance(url, str):
            raise TypeError("URL must be a string.")

        url = url.strip()
        parsed = urlparse(url)

        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ValueError("Invalid HTTP/HTTPS URL.")

        return urldefrag(url)[0]

    def _is_allowed_domain(self, url: str) -> bool:
        if self.allowed_domains is None:
            return True

        hostname = urlparse(url).hostname.lower()

        return any(
            hostname == domain or hostname.endswith("." + domain)
            for domain in self.allowed_domains
        )

    def add_url(self, url: str, depth: int = 0) -> bool:
        """Adds a URL atomically, respecting all crawling limits."""

        try:
            normalized = self.normalize_url(url)
        except (ValueError, TypeError):
            return False

        if depth < 0 or depth > self.max_depth:
            return False

        if not self._is_allowed_domain(normalized):
            return False

        with self.lock:
            if normalized in self.scheduled:
                return False

            if len(self.scheduled) >= self.max_pages:
                return False

            self.pending.append((normalized, depth))
            self.scheduled.add(normalized)

            return True

    def add_urls(self, urls: list[str], depth: int = 0) -> int:
        """Adds multiple URLs and returns the number accepted."""

        added = 0

        for url in urls:
            if self.add_url(url, depth):
                added += 1

        return added

    def get_next_url(self) -> tuple[str, int] | None:
        """Atomically retrieves the next URL and marks it as visited."""

        with self.lock:
            if not self.pending:
                return None

            url, depth = self.pending.popleft()
            self.visited.add(url)

            return url, depth

    def has_pending(self) -> bool:
        with self.lock:
            return bool(self.pending)

    def is_visited(self, url: str) -> bool:
        try:
            normalized = self.normalize_url(url)
        except (ValueError, TypeError):
            return False

        with self.lock:
            return normalized in self.visited

    def stats(self) -> dict[str, int]:
        """Returns a consistent snapshot of URL manager statistics."""

        with self.lock:
            return {
                "pending": len(self.pending),
                "visited": len(self.visited),
                "scheduled": len(self.scheduled),
                "remaining_capacity": (
                    self.max_pages - len(self.scheduled)
                )
            }
