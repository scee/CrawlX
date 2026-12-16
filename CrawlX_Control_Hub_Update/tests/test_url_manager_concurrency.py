
from concurrent.futures import ThreadPoolExecutor

from src.crawler.url_manager import URLManager


def test_concurrent_duplicate_urls_are_added_once():
    manager = URLManager(max_pages=100)

    urls = ["https://example.com/page"] * 1000

    with ThreadPoolExecutor(max_workers=16) as executor:
        results = list(executor.map(manager.add_url, urls))

    assert sum(results) == 1
    assert manager.stats()["scheduled"] == 1
    assert manager.stats()["pending"] == 1


def test_concurrent_add_respects_max_pages():
    manager = URLManager(max_pages=50)

    urls = [
        f"https://example.com/page/{i}"
        for i in range(200)
    ]

    with ThreadPoolExecutor(max_workers=16) as executor:
        results = list(executor.map(manager.add_url, urls))

    assert sum(results) == 50
    assert manager.stats()["scheduled"] == 50
    assert manager.stats()["pending"] == 50


def test_concurrent_retrieval_returns_each_url_once():
    manager = URLManager(max_pages=100)

    urls = [
        f"https://example.com/page/{i}"
        for i in range(100)
    ]

    manager.add_urls(urls)

    with ThreadPoolExecutor(max_workers=16) as executor:
        results = list(
            executor.map(
                lambda _: manager.get_next_url(),
                range(120)
            )
        )

    retrieved = [item[0] for item in results if item is not None]

    assert len(retrieved) == 100
    assert len(set(retrieved)) == 100
    assert manager.stats()["visited"] == 100
    assert manager.stats()["pending"] == 0
