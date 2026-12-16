
"""
CrawlX - Threaded Strategy

Executes web crawling tasks concurrently using ThreadPoolExecutor.

The coordinator manages:
- URL scheduling
- Database persistence
- Session statistics

Workers handle:
- robots.txt verification
- Rate limiting
- HTTP requests
- HTML parsing
"""

import time

from concurrent.futures import (
    ThreadPoolExecutor,
    wait,
    FIRST_COMPLETED
)

from src.crawler.engine import CrawlEngine
from src.crawler.worker import CrawlerWorker, WorkerResult


class ThreadedCrawler:
    """Concurrent web crawler using multiple threads."""

    def __init__(
        self,
        max_workers: int = 5,
        max_pages: int = 100,
        max_depth: int = 2,
        allowed_domains: list[str] | None = None,
        db_path: str = "data/crawlx.db",
        timeout: int = 10,
        request_delay: float = 1.0,
        user_agent: str = "CrawlX/0.1 (Academic Web Crawler)"
    ):
        if isinstance(max_workers, bool) or not isinstance(max_workers, int):
            raise TypeError("max_workers must be an integer.")

        if max_workers <= 0:
            raise ValueError("max_workers must be greater than zero.")

        self.max_workers = max_workers

        self.engine = CrawlEngine(
            max_pages=max_pages,
            max_depth=max_depth,
            allowed_domains=allowed_domains,
            db_path=db_path,
            timeout=timeout,
            request_delay=request_delay,
            user_agent=user_agent
        )

        # Workers share thread-safe crawling protection.
        self.worker = CrawlerWorker(
            timeout=timeout,
            user_agent=user_agent,
            robots_checker=self.engine.robots_checker,
            rate_limiter=self.engine.rate_limiter
        )

        self._closed = False

    def _save_result(self, result: WorkerResult):
        """Processes a worker result in the coordinator thread."""

        # URLs blocked by robots.txt are not fetched or stored.
        if result.robots_blocked:
            self.engine.robots_blocked += 1
            return

        self.engine.processed_pages += 1

        fetch_result = result.fetch_result

        # Failed request, parser error or unexpected worker error.
        if not result.success:
            self.engine.failed_pages += 1

            self.engine.database.save_page(
                session_id=self.engine.session_id,
                url=result.url,
                title="",
                text="",
                links=[],
                metadata={},
                status_code=(
                    fetch_result.status_code
                    if fetch_result else None
                ),
                fetch_duration=(
                    fetch_result.elapsed_time
                    if fetch_result else 0.0
                ),
                depth=result.depth
            )

            return

        # Persist successful result.
        page = result.page

        self.engine.database.save_page(
            session_id=self.engine.session_id,
            url=fetch_result.url,
            title=page.title,
            text=page.text,
            links=page.links,
            metadata=page.metadata,
            status_code=fetch_result.status_code,
            fetch_duration=fetch_result.elapsed_time,
            depth=result.depth
        )

        self.engine.successful_pages += 1

        # Discover new URLs in the coordinator.
        self.engine.url_manager.add_urls(
            page.links,
            depth=result.depth + 1
        )

    def run(self, seed_urls: list[str]) -> dict:
        """Starts a concurrent crawling session."""

        self.engine.session_id = self.engine.database.create_session(
            strategy="threaded",
            seed_urls=seed_urls,
            max_pages=self.engine.max_pages,
            max_depth=self.engine.max_depth
        )

        start_time = time.perf_counter()
        status = "completed"

        try:
            self.engine.url_manager.add_urls(seed_urls)

            with ThreadPoolExecutor(
                max_workers=self.max_workers,
                thread_name_prefix="CrawlX"
            ) as executor:

                futures = {}

                while (
                    self.engine.url_manager.has_pending()
                    or futures
                ):

                    # Submit tasks while workers are available.
                    while (
                        self.engine.url_manager.has_pending()
                        and len(futures) < self.max_workers
                    ):
                        item = self.engine.url_manager.get_next_url()

                        if item is None:
                            break

                        url, depth = item

                        future = executor.submit(
                            self.worker.process,
                            url,
                            depth
                        )

                        futures[future] = (url, depth)

                    if not futures:
                        break

                    # Wait until at least one task completes.
                    completed, _ = wait(
                        futures,
                        return_when=FIRST_COMPLETED
                    )

                    for future in completed:
                        original_url, depth = futures.pop(future)

                        try:
                            result = future.result()

                        except Exception as exc:
                            result = WorkerResult(
                                url=original_url,
                                depth=depth,
                                error=str(exc)
                            )

                        self._save_result(result)

            return self.engine.stats()

        except Exception:
            status = "failed"
            raise

        finally:
            duration = time.perf_counter() - start_time

            try:
                self.engine.database.finish_session(
                    session_id=self.engine.session_id,
                    stats=self.engine.stats(),
                    duration=duration,
                    status=status
                )
            finally:
                self.close()

    def close(self):
        """Closes all crawler resources."""

        if self._closed:
            return

        self.worker.close()
        self.engine.close()

        self._closed = True

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
