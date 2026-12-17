
"""
CrawlX - Sequential Strategy

Executes web crawling tasks sequentially.
"""

from src.crawler.engine import CrawlEngine


class SequentialCrawler:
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
        self.engine = CrawlEngine(
            max_pages=max_pages,
            max_depth=max_depth,
            allowed_domains=allowed_domains,
            db_path=db_path,
            timeout=timeout,
            request_delay=request_delay,
            user_agent=user_agent
        )

    def run(self, seed_urls: list[str]) -> dict:
        try:
            return self.engine.run(
                seed_urls,
                strategy="sequential"
            )
        finally:
            self.engine.close()
