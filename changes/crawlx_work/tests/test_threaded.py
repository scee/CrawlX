
import threading
import time

from src.strategies.threaded import ThreadedCrawler
from src.crawler.worker import CrawlerWorker, WorkerResult
from src.crawler.fetcher import FetchResult
from src.crawler.parser import ParsedPage


def successful_result(url, depth, links=None):
    fetch_result = FetchResult(
        url=url,
        status_code=200,
        html="<html></html>",
        content_type="text/html",
        elapsed_time=0.01
    )

    page = ParsedPage(
        title=f"Page {depth}",
        text="Test content",
        links=links or [],
        metadata={}
    )

    return WorkerResult(
        url=url,
        depth=depth,
        fetch_result=fetch_result,
        page=page
    )


def test_threaded_crawl_discovers_pages(tmp_path, monkeypatch):
    def fake_process(self, url, depth):
        if url.endswith("/"):
            links = ["https://example.com/child"]
        else:
            links = []

        return successful_result(url, depth, links)

    monkeypatch.setattr(CrawlerWorker, "process", fake_process)

    crawler = ThreadedCrawler(
        max_workers=3,
        max_pages=10,
        max_depth=1,
        allowed_domains=["example.com"],
        db_path=str(tmp_path / "test.db"),
        request_delay=0
    )

    stats = crawler.run(["https://example.com/"])

    assert stats["processed_pages"] == 2
    assert stats["successful_pages"] == 2
    assert stats["failed_pages"] == 0
    assert stats["visited"] == 2


def test_threaded_execution_uses_multiple_workers(tmp_path, monkeypatch):
    active_workers = 0
    max_active_workers = 0
    lock = threading.Lock()

    def fake_process(self, url, depth):
        nonlocal active_workers, max_active_workers

        with lock:
            active_workers += 1
            max_active_workers = max(
                max_active_workers,
                active_workers
            )

        time.sleep(0.05)

        with lock:
            active_workers -= 1

        return successful_result(url, depth)

    monkeypatch.setattr(CrawlerWorker, "process", fake_process)

    crawler = ThreadedCrawler(
        max_workers=4,
        max_pages=10,
        max_depth=0,
        allowed_domains=["example.com"],
        db_path=str(tmp_path / "concurrency.db"),
        request_delay=0
    )

    seeds = [
        f"https://example.com/{i}"
        for i in range(8)
    ]

    stats = crawler.run(seeds)

    assert stats["successful_pages"] == 8
    assert max_active_workers > 1


def test_threaded_crawl_respects_max_pages(tmp_path, monkeypatch):
    def fake_process(self, url, depth):
        return successful_result(url, depth)

    monkeypatch.setattr(CrawlerWorker, "process", fake_process)

    crawler = ThreadedCrawler(
        max_workers=4,
        max_pages=3,
        max_depth=0,
        allowed_domains=["example.com"],
        db_path=str(tmp_path / "limits.db"),
        request_delay=0
    )

    seeds = [
        f"https://example.com/{i}"
        for i in range(10)
    ]

    stats = crawler.run(seeds)

    assert stats["scheduled"] == 3
    assert stats["successful_pages"] == 3


def test_threaded_crawler_rejects_invalid_workers():
    import pytest

    with pytest.raises(ValueError):
        ThreadedCrawler(max_workers=0)

    with pytest.raises(ValueError):
        ThreadedCrawler(max_workers=-1)

    with pytest.raises(TypeError):
        ThreadedCrawler(max_workers=2.5)
