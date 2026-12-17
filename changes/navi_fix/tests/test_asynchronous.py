import asyncio

import pytest

from src.crawler.fetcher import FetchResult
from src.storage.database import Database
from src.strategies.asynchronous import AsyncCrawler
from src.crawler.async_robots import AsyncRobotsChecker


@pytest.fixture
def allow_robots(monkeypatch):
    async def can_fetch(self, url):
        return True

    async def crawl_delay(self, url):
        return None

    monkeypatch.setattr(AsyncRobotsChecker, "can_fetch", can_fetch)
    monkeypatch.setattr(AsyncRobotsChecker, "crawl_delay", crawl_delay)


def make_fetch_result(url, links=""):
    html = f"""
    <html>
        <head><title>Async Test</title></head>
        <body>
            <p>Asynchronous test content.</p>
            {links}
        </body>
    </html>
    """

    return FetchResult(
        url=url,
        status_code=200,
        html=html,
        content_type="text/html",
        elapsed_time=0.01
    )


def test_async_crawl_discovers_and_persists_pages(
    tmp_path,
    monkeypatch,
    allow_robots
):
    async def fake_fetch(self, session, url):
        links = (
            '<a href="/child">Child</a>'
            if url.endswith("/")
            else ""
        )
        return make_fetch_result(url, links)

    monkeypatch.setattr(AsyncCrawler, "_fetch_page", fake_fetch)

    db_path = tmp_path / "async.db"
    crawler = AsyncCrawler(
        max_concurrency=3,
        max_pages=10,
        max_depth=1,
        allowed_domains=["example.com"],
        db_path=str(db_path),
        request_delay=0
    )

    stats = crawler.run(["https://example.com/"])

    assert stats["processed_pages"] == 2
    assert stats["successful_pages"] == 2
    assert stats["failed_pages"] == 0
    assert stats["visited"] == 2

    with Database(str(db_path)) as database:
        pages = database.get_all_pages()
        assert len(pages) == 2
        assert {page["title"] for page in pages} == {"Async Test"}


def test_async_crawler_uses_multiple_concurrent_tasks(
    tmp_path,
    monkeypatch,
    allow_robots
):
    active_tasks = 0
    max_active_tasks = 0

    async def fake_fetch(self, session, url):
        nonlocal active_tasks, max_active_tasks

        active_tasks += 1
        max_active_tasks = max(max_active_tasks, active_tasks)

        await asyncio.sleep(0.03)

        active_tasks -= 1
        return make_fetch_result(url)

    monkeypatch.setattr(AsyncCrawler, "_fetch_page", fake_fetch)

    crawler = AsyncCrawler(
        max_concurrency=4,
        max_pages=10,
        max_depth=0,
        allowed_domains=["example.com"],
        db_path=str(tmp_path / "concurrency.db"),
        request_delay=0
    )

    seeds = [
        f"https://example.com/{index}"
        for index in range(8)
    ]

    stats = crawler.run(seeds)

    assert stats["successful_pages"] == 8
    assert max_active_tasks > 1
    assert max_active_tasks <= 4


def test_async_crawler_respects_max_pages(
    tmp_path,
    monkeypatch,
    allow_robots
):
    async def fake_fetch(self, session, url):
        return make_fetch_result(url)

    monkeypatch.setattr(AsyncCrawler, "_fetch_page", fake_fetch)

    crawler = AsyncCrawler(
        max_concurrency=4,
        max_pages=3,
        max_depth=0,
        allowed_domains=["example.com"],
        db_path=str(tmp_path / "limits.db"),
        request_delay=0
    )

    seeds = [
        f"https://example.com/{index}"
        for index in range(10)
    ]

    stats = crawler.run(seeds)

    assert stats["scheduled"] == 3
    assert stats["successful_pages"] == 3


def test_async_crawler_rejects_invalid_concurrency():
    with pytest.raises(ValueError):
        AsyncCrawler(max_concurrency=0)

    with pytest.raises(ValueError):
        AsyncCrawler(max_concurrency=-1)

    with pytest.raises(TypeError):
        AsyncCrawler(max_concurrency=2.5)

    with pytest.raises(TypeError):
        AsyncCrawler(max_concurrency=True)


def test_run_rejects_existing_event_loop(tmp_path):
    async def check():
        crawler = AsyncCrawler(
            db_path=str(tmp_path / "running-loop.db"),
            request_delay=0
        )

        with pytest.raises(RuntimeError, match="run_async"):
            crawler.run(["https://example.com"])

        crawler.close()

    asyncio.run(check())
