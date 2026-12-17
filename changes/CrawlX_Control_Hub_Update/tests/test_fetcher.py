
import pytest
import requests

from unittest.mock import Mock, patch
from src.crawler.fetcher import Fetcher


def test_successful_fetch():
    mock_response = Mock()
    mock_response.status_code = 200
    mock_response.url = "https://example.com/"
    mock_response.text = "<html><title>Example</title></html>"
    mock_response.headers = {"Content-Type": "text/html"}
    mock_response.raise_for_status.return_value = None

    with Fetcher() as fetcher:
        with patch.object(
            fetcher.session,
            "get",
            return_value=mock_response
        ) as mock_get:
            result = fetcher.fetch("https://example.com")

    assert result.success
    assert result.status_code == 200
    assert result.html == mock_response.text
    assert result.content_type == "text/html"
    mock_get.assert_called_once()


def test_invalid_url():
    with Fetcher() as fetcher:
        result = fetcher.fetch("ftp://example.com")

    assert not result.success
    assert "Invalid URL scheme" in result.error


def test_invalid_domain():
    with Fetcher() as fetcher:
        with patch.object(
            fetcher.session,
            "get",
            side_effect=requests.ConnectionError("DNS failure")
        ):
            result = fetcher.fetch("https://invalid.example")

    assert not result.success
    assert result.html is None
    assert "DNS failure" in result.error


def test_elapsed_time():
    mock_response = Mock()
    mock_response.status_code = 200
    mock_response.url = "https://example.com/"
    mock_response.text = "<html></html>"
    mock_response.headers = {"Content-Type": "text/html"}
    mock_response.raise_for_status.return_value = None

    with Fetcher() as fetcher:
        with patch.object(
            fetcher.session,
            "get",
            return_value=mock_response
        ):
            result = fetcher.fetch("https://example.com")

    assert result.elapsed_time >= 0
