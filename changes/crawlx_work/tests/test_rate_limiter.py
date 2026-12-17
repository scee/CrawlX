
import pytest

from unittest.mock import patch
from src.crawler.rate_limiter import RateLimiter


def test_first_request_does_not_wait():
    limiter = RateLimiter(min_delay=1)

    with patch("src.crawler.rate_limiter.time.sleep") as mock_sleep:
        limiter.wait("https://example.com/page1")

    mock_sleep.assert_not_called()


def test_same_domain_requests_are_spaced():
    limiter = RateLimiter(min_delay=1)

    with patch(
        "src.crawler.rate_limiter.time.monotonic",
        side_effect=[100, 100.5]
    ):
        with patch(
            "src.crawler.rate_limiter.time.sleep"
        ) as mock_sleep:
            limiter.wait("https://example.com/page1")
            limiter.wait("https://example.com/page2")

    mock_sleep.assert_called_once_with(0.5)


def test_different_domains_are_independent():
    limiter = RateLimiter(min_delay=1)

    with patch(
        "src.crawler.rate_limiter.time.monotonic",
        side_effect=[100, 100]
    ):
        with patch(
            "src.crawler.rate_limiter.time.sleep"
        ) as mock_sleep:
            limiter.wait("https://example.com/page1")
            limiter.wait("https://example.org/page1")

    mock_sleep.assert_not_called()


def test_respects_robots_crawl_delay():
    limiter = RateLimiter(min_delay=1)

    with patch(
        "src.crawler.rate_limiter.time.monotonic",
        side_effect=[100, 100.5]
    ):
        with patch(
            "src.crawler.rate_limiter.time.sleep"
        ) as mock_sleep:
            limiter.wait(
                "https://example.com/page1",
                crawl_delay=3
            )
            limiter.wait(
                "https://example.com/page2",
                crawl_delay=3
            )

    mock_sleep.assert_called_once_with(2.5)


def test_rejects_negative_delay():
    with pytest.raises(ValueError):
        RateLimiter(min_delay=-1)


def test_rejects_invalid_url():
    limiter = RateLimiter()

    with pytest.raises(ValueError):
        limiter.wait("invalid-url")
