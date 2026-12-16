
import pytest

from src.storage.database import Database

from src.strategies.sequential import SequentialCrawler
from src.crawler.fetcher import FetchResult


@pytest.fixture
def crawler(tmp_path):
    instance = SequentialCrawler(
        max_pages=10,
        max_depth=2,
        allowed_domains=["example.com"],
        db_path=str(tmp_path / "test.db")
    )

    yield instance

    instance.engine.close()


@pytest.fixture(autouse=True)
def mock_crawler_protection(monkeypatch):
    monkeypatch.setattr(
        "src.crawler.robots.RobotsChecker.can_fetch",
        lambda self, url: True
    )

    monkeypatch.setattr(
        "src.crawler.robots.RobotsChecker.crawl_delay",
        lambda self, url: None
    )

    monkeypatch.setattr(
        "src.crawler.rate_limiter.RateLimiter.wait",
        lambda self, url, crawl_delay=None: None
    )

    

def mock_fetch(url):
    html = """
    <html>
        <head><title>Sequential Test</title></head>
        <body><p>Test content</p></body>
    </html>
    """

    return FetchResult(
        url=url,
        status_code=200,
        html=html,
        content_type="text/html",
        elapsed_time=0.1
    )


def test_sequential_execution(crawler, monkeypatch):
    monkeypatch.setattr(crawler.engine.fetcher, "fetch", mock_fetch)

    stats = crawler.run(["https://example.com"])

    assert stats["processed_pages"] == 1
    assert stats["successful_pages"] == 1
    assert stats["failed_pages"] == 0


def test_sequential_multiple_urls(crawler, monkeypatch):
    monkeypatch.setattr(crawler.engine.fetcher, "fetch", mock_fetch)

    stats = crawler.run([
        "https://example.com",
        "https://example.com/about"
    ])

    assert stats["processed_pages"] == 2


def test_sequential_empty_input(crawler):
    stats = crawler.run([])

    assert stats["processed_pages"] == 0


def test_sequential_database_persistence(crawler, monkeypatch):
    db_path = crawler.engine.database.db_path

    monkeypatch.setattr(crawler.engine.fetcher, "fetch", mock_fetch)

    crawler.run(["https://example.com"])

    # Reopen the database to verify persistence
    with Database(str(db_path)) as database:
        result = database.get_page("https://example.com")

        assert result is not None
        assert result["title"] == "Sequential Test"