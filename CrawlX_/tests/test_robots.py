
import requests

from unittest.mock import Mock, patch
from src.crawler.robots import RobotsChecker


def make_response(status_code, text=""):
    response = Mock()
    response.status_code = status_code
    response.text = text
    return response


def test_allows_url_when_robots_returns_404():
    with RobotsChecker() as checker:
        with patch.object(
            checker.session,
            "get",
            return_value=make_response(404)
        ):
            assert checker.can_fetch("https://example.com/page")


def test_blocks_disallowed_url():
    robots = """
    User-agent: *
    Disallow: /private/
    """

    with RobotsChecker() as checker:
        with patch.object(
            checker.session,
            "get",
            return_value=make_response(200, robots)
        ):
            assert not checker.can_fetch(
                "https://example.com/private/data"
            )


def test_allows_permitted_url():
    robots = """
    User-agent: *
    Disallow: /private/
    Allow: /
    """

    with RobotsChecker() as checker:
        with patch.object(
            checker.session,
            "get",
            return_value=make_response(200, robots)
        ):
            assert checker.can_fetch(
                "https://example.com/public"
            )


def test_blocks_when_robots_returns_403():
    with RobotsChecker() as checker:
        with patch.object(
            checker.session,
            "get",
            return_value=make_response(403)
        ):
            assert not checker.can_fetch("https://example.com/page")


def test_blocks_when_server_is_unavailable():
    with RobotsChecker() as checker:
        with patch.object(
            checker.session,
            "get",
            return_value=make_response(503)
        ):
            assert not checker.can_fetch("https://example.com/page")


def test_blocks_when_request_fails():
    with RobotsChecker() as checker:
        with patch.object(
            checker.session,
            "get",
            side_effect=requests.ConnectionError("Connection failed")
        ):
            assert not checker.can_fetch("https://example.com/page")


def test_robots_is_cached():
    with RobotsChecker() as checker:
        with patch.object(
            checker.session,
            "get",
            return_value=make_response(404)
        ) as mock_get:
            checker.can_fetch("https://example.com/page1")
            checker.can_fetch("https://example.com/page2")

    assert mock_get.call_count == 1


def test_crawl_delay():
    robots = """
    User-agent: *
    Crawl-delay: 3
    """

    with RobotsChecker() as checker:
        with patch.object(
            checker.session,
            "get",
            return_value=make_response(200, robots)
        ):
            assert checker.crawl_delay("https://example.com") == 3
