"""
CrawlX - Asynchronous Strategy

Executes web crawling tasks concurrently using asyncio and aiohttp.

The event-loop coordinator manages URL scheduling, database persistence
and session statistics. HTTP requests, robots.txt checks and rate limiting
are asynchronous; SQLite writes remain on the coordinator.
"""

import asyncio
import time

from aiohttp import ClientError, ClientSession, ClientTimeout, TCPConnector

from src.crawler.async_rate_limiter import AsyncRateLimiter
from src.crawler.async_robots import AsyncRobotsChecker
from src.crawler.engine import CrawlEngine
from src.crawler.fetcher import FetchResult
from src.crawler.parser import PageParser
from src.crawler.worker import WorkerResult


class AsyncCrawler:
    """Asynchronous web crawler using aiohttp."""

    def __init__(
        self,
        max_concurrency: int = 5,
        max_pages: int = 100,
        max_depth: int = 2,
        allowed_domains: list[str] | None = None,
        db_path: str = "data/crawlx.db",
        timeout: int = 10,
        request_delay: float = 1.0,
        user_agent: str = "CrawlX/0.1 (Academic Web Crawler)"
    ):
        if isinstance(max_concurrency, bool) or not isinstance(max_concurrency, int):
            raise TypeError("max_concurrency must be an integer.")

        if max_concurrency <= 0:
            raise ValueError("max_concurrency must be greater than zero.")

        self.max_concurrency = max_concurrency
        self.timeout = timeout
        self.user_agent = user_agent

        # Reuse the project's URL manager, database and session statistics.
        # The engine's synchronous HTTP components are not used by this strategy.
        self.engine = CrawlEngine(
            max_pages=max_pages,
            max_depth=max_depth,
            allowed_domains=allowed_domains,
            db_path=db_path,
            timeout=timeout,
            request_delay=request_delay,
            user_agent=user_agent
        )

        self.parser = PageParser()
        self.rate_limiter = AsyncRateLimiter(min_delay=request_delay)
        self._closed = False

    async def _fetch_page(
        self,
        session: ClientSession,
        url: str
    ) -> FetchResult:
        """Fetches one HTML page asynchronously."""

        start = time.perf_counter()

        try:
            if not url.startswith(("http://", "https://")):
                raise ValueError(
                    "Invalid URL scheme. Only HTTP and HTTPS are supported."
                )

            async with session.get(
                url,
                timeout=ClientTimeout(total=self.timeout),
                allow_redirects=True
            ) as response:
                elapsed = time.perf_counter() - start
                response.raise_for_status()

                content_type = response.headers.get("Content-Type", "")

                if (
                    "text/html" not in content_type.lower()
                    and "application/xhtml+xml" not in content_type.lower()
                ):
                    return FetchResult(
                        url=str(response.url),
                        status_code=response.status,
                        html=None,
                        content_type=content_type,
                        elapsed_time=elapsed,
                        error=f"Unsupported content type: {content_type}"
                    )

                html = await response.text()

                return FetchResult(
                    url=str(response.url),
                    status_code=response.status,
                    html=html,
                    content_type=content_type,
                    elapsed_time=time.perf_counter() - start
                )

        except (ClientError, asyncio.TimeoutError, ValueError) as exc:
            return FetchResult(
                url=url,
                status_code=getattr(exc, "status", None),
                html=None,
                content_type=None,
                elapsed_time=time.perf_counter() - start,
                error=str(exc)
            )

    async def _process_url(
        self,
        session: ClientSession,
        robots_checker: AsyncRobotsChecker,
        url: str,
        depth: int
    ) -> WorkerResult:
        """Checks permissions, applies async rate limiting, fetches and parses."""

        try:
            if not await robots_checker.can_fetch(url):
                return WorkerResult(
                    url=url,
                    depth=depth,
                    robots_blocked=True
                )

            crawl_delay = await robots_checker.crawl_delay(url)
            await self.rate_limiter.wait(
                url,
                crawl_delay=crawl_delay
            )

            fetch_result = await self._fetch_page(session, url)

            if not fetch_result.success:
                return WorkerResult(
                    url=url,
                    depth=depth,
                    fetch_result=fetch_result
                )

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

    def _save_result(self, result: WorkerResult) -> None:
        """Persists a completed task in the event-loop coordinator."""

        if result.robots_blocked:
            self.engine.robots_blocked += 1
            return

        self.engine.processed_pages += 1
        fetch_result = result.fetch_result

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
                    fetch_result.status_code if fetch_result else None
                ),
                fetch_duration=(
                    fetch_result.elapsed_time if fetch_result else 0.0
                ),
                depth=result.depth
            )
            return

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

        self.engine.url_manager.add_urls(
            page.links,
            depth=result.depth + 1
        )

    async def run_async(self, seed_urls: list[str]) -> dict:
        """Runs one asynchronous crawling session."""

        self.engine.session_id = self.engine.database.create_session(
            strategy="asynchronous",
            seed_urls=seed_urls,
            max_pages=self.engine.max_pages,
            max_depth=self.engine.max_depth
        )

        start_time = time.perf_counter()
        status = "completed"

        connector = TCPConnector(
            limit=self.max_concurrency,
            limit_per_host=self.max_concurrency
        )

        try:
            self.engine.url_manager.add_urls(seed_urls)

            headers = {
                "User-Agent": self.user_agent,
                "Accept": "text/html,application/xhtml+xml"
            }

            async with ClientSession(
                connector=connector,
                headers=headers
            ) as session:
                robots_checker = AsyncRobotsChecker(
                    session=session,
                    user_agent=self.user_agent,
                    timeout=self.timeout
                )

                tasks: set[asyncio.Task] = set()

                while self.engine.url_manager.has_pending() or tasks:
                    while (
                        self.engine.url_manager.has_pending()
                        and len(tasks) < self.max_concurrency
                    ):
                        item = self.engine.url_manager.get_next_url()

                        if item is None:
                            break

                        url, depth = item
                        tasks.add(asyncio.create_task(
                            self._process_url(
                                session,
                                robots_checker,
                                url,
                                depth
                            )
                        ))

                    if not tasks:
                        break

                    completed, tasks = await asyncio.wait(
                        tasks,
                        return_when=asyncio.FIRST_COMPLETED
                    )

                    for task in completed:
                        try:
                            result = task.result()
                        except Exception as exc:
                            result = WorkerResult(
                                url="",
                                depth=0,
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

    def run(self, seed_urls: list[str]) -> dict:
        """
        Synchronous entry point, matching SequentialCrawler and ThreadedCrawler.

        Use run_async() when calling from an already-running event loop.
        """

        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return asyncio.run(self.run_async(seed_urls))

        raise RuntimeError(
            "AsyncCrawler.run() cannot be called inside a running event loop. "
            "Use 'await crawler.run_async(seed_urls)' instead."
        )

    def close(self) -> None:
        """Closes engine resources."""

        if self._closed:
            return

        self.engine.close()
        self._closed = True

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
