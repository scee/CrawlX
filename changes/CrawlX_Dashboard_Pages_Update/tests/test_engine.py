
import pytest

from src.crawler.engine import CrawlEngine
from src.crawler.fetcher import FetchResult


@pytest.fixture
def engine(tmp_path):
    crawler = CrawlEngine(
        max_pages=10,
        max_depth=2,
        allowed_domains=["example.com"],
        db_path=str(tmp_path / "test.db")
    )

    yield crawler
    crawler.close()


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
    pages = {
        "https://example.com": """
            <html>
                <head><title>Home</title></head>
                <body>
                    <p>Homepage</p>
                    <a href="/about">About</a>
                </body>
            </html>
        """,
        "https://example.com/about": """
            <html>
                <head><title>About</title></head>
                <body><p>About page</p></body>
            </html>
        """
    }

    html = pages.get(url)

    if html is None:
        return FetchResult(
            url=url,
            status_code=404,
            html=None,
            content_type=None,
            elapsed_time=0.1,
            error="Not Found"
        )

    return FetchResult(
        url=url,
        status_code=200,
        html=html,
        content_type="text/html",
        elapsed_time=0.1
    )


def test_crawl_discovers_pages(engine, monkeypatch):
    monkeypatch.setattr(engine.fetcher, "fetch", mock_fetch)

    stats = engine.run(["https://example.com"])

    assert stats["processed_pages"] == 2
    assert stats["successful_pages"] == 2
    assert stats["failed_pages"] == 0


def test_results_are_saved(engine, monkeypatch):
    monkeypatch.setattr(engine.fetcher, "fetch", mock_fetch)

    engine.run(["https://example.com"])

    home = engine.database.get_page("https://example.com")
    about = engine.database.get_page("https://example.com/about")

    assert home["title"] == "Home"
    assert about["title"] == "About"


def test_failed_request(engine, monkeypatch):
    def failed_fetch(url):
        return mock_fetch("https://example.com/missing")

    monkeypatch.setattr(engine.fetcher, "fetch", failed_fetch)

    stats = engine.run(["https://example.com"])

    assert stats["processed_pages"] == 1
    assert stats["failed_pages"] == 1


def test_max_depth(engine, monkeypatch):
    monkeypatch.setattr(engine.fetcher, "fetch", mock_fetch)

    engine.url_manager.max_depth = 0

    stats = engine.run(["https://example.com"])

    assert stats["processed_pages"] == 1


def test_robots_blocked_url(engine, monkeypatch):
    monkeypatch.setattr(
        engine.robots_checker,
        "can_fetch",
        lambda url: False
    )

    stats = engine.run(["https://example.com/private"])

    assert stats["robots_blocked"] == 1
    assert stats["processed_pages"] == 0
    assert stats["successful_pages"] == 0
    assert stats["failed_pages"] == 0