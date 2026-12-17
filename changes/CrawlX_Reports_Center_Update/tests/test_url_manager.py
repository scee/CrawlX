
import pytest

from src.crawler.url_manager import URLManager


@pytest.fixture
def manager():
    return URLManager(max_pages=5, max_depth=2)


def test_add_url(manager):
    assert manager.add_url("https://example.com")
    assert manager.has_pending()


def test_reject_duplicate(manager):
    assert manager.add_url("https://example.com")
    assert not manager.add_url("https://example.com")


def test_normalize_fragment(manager):
    assert manager.add_url("https://example.com/page#section")
    assert not manager.add_url("https://example.com/page#other")


def test_depth_limit(manager):
    assert manager.add_url("https://example.com", depth=2)
    assert not manager.add_url("https://other.com", depth=3)


def test_page_limit(manager):
    for i in range(5):
        assert manager.add_url(f"https://example.com/{i}")

    assert not manager.add_url("https://example.com/extra")


def test_get_next_url(manager):
    manager.add_url("https://example.com")

    result = manager.get_next_url()

    assert result == ("https://example.com", 0)
    assert manager.is_visited("https://example.com")


def test_empty_queue(manager):
    assert manager.get_next_url() is None


def test_invalid_url(manager):
    assert not manager.add_url("ftp://example.com")


def test_allowed_domains():
    manager = URLManager(
        max_pages=10,
        allowed_domains=["example.com"]
    )

    assert manager.add_url("https://example.com")
    assert manager.add_url("https://blog.example.com")
    assert not manager.add_url("https://notexample.com")


def test_statistics(manager):
    manager.add_url("https://example.com")
    manager.add_url("https://example.org")

    manager.get_next_url()

    stats = manager.stats()

    assert stats["pending"] == 1
    assert stats["visited"] == 1
    assert stats["scheduled"] == 2
    assert stats["remaining_capacity"] == 3


def test_invalid_configuration():
    with pytest.raises(ValueError):
        URLManager(max_pages=0)

    with pytest.raises(ValueError):
        URLManager(max_depth=-1)
