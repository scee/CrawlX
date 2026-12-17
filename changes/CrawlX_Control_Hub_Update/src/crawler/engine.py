
"""
CrawlX - Crawler Engine

Coordinates URL management, fetching, parsing, storage
and crawling protection.
"""

import time

from src.crawler.fetcher import Fetcher
from src.crawler.parser import PageParser
from src.crawler.url_manager import URLManager
from src.crawler.robots import RobotsChecker
from src.crawler.rate_limiter import RateLimiter
from src.storage.database import Database


class CrawlEngine:
    def __init__(
        self,
        max_pages: int = 100,
        max_depth: int = 2,
        allowed_domains: list[str] | None = None,
        db_path: str = "data/crawlx.db",
        timeout: int = 10,
        request_delay: float = 1.0,
        user_agent: str = "CrawlX/0.1 (Academic Web Crawler)"
    ):
        self.max_pages = max_pages
        self.max_depth = max_depth

        self.url_manager = URLManager(
            max_pages=max_pages,
            max_depth=max_depth,
            allowed_domains=allowed_domains
        )

        self.fetcher = Fetcher(
            timeout=timeout,
            user_agent=user_agent
        )

        self.parser = PageParser()

        self.database = Database(db_path)

        self.robots_checker = RobotsChecker(
            user_agent=user_agent,
            timeout=timeout
        )

        self.rate_limiter = RateLimiter(
            min_delay=request_delay
        )

        self.processed_pages = 0
        self.successful_pages = 0
        self.failed_pages = 0
        self.robots_blocked = 0

        self.session_id = None

    def process_url(self, url: str, depth: int) -> bool:
        """
        Checks permissions, applies rate limiting,
        fetches and processes a URL.
        """

        # 1. Check robots.txt permissions
        if not self.robots_checker.can_fetch(url):
            self.robots_blocked += 1
            return False

        # 2. Get the website's requested crawl delay
        crawl_delay = self.robots_checker.crawl_delay(url)

        # 3. Apply rate limiting
        self.rate_limiter.wait(
            url,
            crawl_delay=crawl_delay
        )

        # 4. Fetch the page
        result = self.fetcher.fetch(url)
        self.processed_pages += 1

        # 5. Handle unsuccessful requests
        if not result.success:
            self.failed_pages += 1

            self.database.save_page(
                session_id=self.session_id,
                url=url,
                title="",
                text="",
                links=[],
                metadata={},
                status_code=result.status_code,
                fetch_duration=result.elapsed_time,
                depth=depth
            )

            return False

        # 6. Parse successful responses
        page = self.parser.parse(result.html, result.url)

        # 7. Save page to database
        self.database.save_page(
            session_id=self.session_id,
            url=result.url,
            title=page.title,
            text=page.text,
            links=page.links,
            metadata=page.metadata,
            status_code=result.status_code,
            fetch_duration=result.elapsed_time,
            depth=depth
        )

        # 8. Update successful page counter
        self.successful_pages += 1

        # 9. Discover new URLs
        self.url_manager.add_urls(
            page.links,
            depth=depth + 1
        )

        return True

    def stats(self) -> dict:
        """Returns statistics for the current crawling session."""

        database_stats = self.database.get_stats(
            self.session_id
        )

        return {
            "session_id": self.session_id,
            "processed_pages": self.processed_pages,
            "successful_pages": self.successful_pages,
            "failed_pages": self.failed_pages,
            "robots_blocked": self.robots_blocked,
            **self.url_manager.stats(),
            **database_stats
        }

    def run(
        self,
        seed_urls: list[str],
        strategy: str = "sequential"
    ) -> dict:
        """Starts and manages a crawling session."""

        self.session_id = self.database.create_session(
            strategy=strategy,
            seed_urls=seed_urls,
            max_pages=self.max_pages,
            max_depth=self.max_depth
        )

        start_time = time.perf_counter()
        status = "completed"

        try:
            # Add initial URLs
            self.url_manager.add_urls(seed_urls)

            # Process pending URLs
            while self.url_manager.has_pending():
                item = self.url_manager.get_next_url()

                if item is None:
                    break

                url, depth = item
                self.process_url(url, depth)

            return self.stats()

        except Exception:
            status = "failed"
            raise

        finally:
            duration = time.perf_counter() - start_time

            self.database.finish_session(
                session_id=self.session_id,
                stats=self.stats(),
                duration=duration,
                status=status
            )

    def close(self):
        """Closes all resources."""

        self.fetcher.close()
        self.robots_checker.close()
        self.database.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
