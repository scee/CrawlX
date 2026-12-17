
"""
CrawlX - Fetcher Module

Responsible for retrieving HTML content from web pages.
Handles HTTP requests, response validation and connection errors.
"""

import time
import requests

from dataclasses import dataclass
from typing import Optional


@dataclass
class FetchResult:
    """Stores the result of an HTTP request."""

    url: str
    status_code: Optional[int]
    html: Optional[str]
    content_type: Optional[str]
    elapsed_time: float
    error: Optional[str] = None

    @property
    def success(self) -> bool:
        """Indicates whether the request was successful."""
        return self.error is None and self.html is not None


class Fetcher:
    """Handles HTTP requests for the CrawlX crawler."""

    def __init__(
        self,
        timeout: int = 10,
        user_agent: str = "CrawlX/0.1 (Academic Web Crawler)"
    ):
        self.timeout = timeout

        self.session = requests.Session()

        self.session.headers.update({
            "User-Agent": user_agent,
            "Accept": "text/html,application/xhtml+xml"
        })

    def fetch(self, url: str) -> FetchResult:
        """
        Fetches a web page and returns its HTML content.

        Args:
            url: Target URL.

        Returns:
            FetchResult containing the response information.
        """

        start_time = time.perf_counter()

        try:
            # Validate URL scheme
            if not url.startswith(("http://", "https://")):
                raise ValueError("Invalid URL scheme. Only HTTP and HTTPS are supported.")

            # Perform HTTP request
            response = self.session.get(
                url,
                timeout=self.timeout,
                allow_redirects=True
            )

            elapsed = time.perf_counter() - start_time

            # Validate HTTP status
            response.raise_for_status()

            # Validate content type
            content_type = response.headers.get("Content-Type", "")

            if "text/html" not in content_type.lower() and \
               "application/xhtml+xml" not in content_type.lower():

                return FetchResult(
                    url=response.url,
                    status_code=response.status_code,
                    html=None,
                    content_type=content_type,
                    elapsed_time=elapsed,
                    error=f"Unsupported content type: {content_type}"
                )

            return FetchResult(
                url=response.url,
                status_code=response.status_code,
                html=response.text,
                content_type=content_type,
                elapsed_time=elapsed
            )

        except (requests.RequestException, ValueError) as exc:

            elapsed = time.perf_counter() - start_time

            response = getattr(exc, "response", None)

            return FetchResult(
                url=url,
                status_code=response.status_code if response is not None else None,
                html=None,
                content_type=(
                    response.headers.get("Content-Type")
                    if response is not None else None
                ),
                elapsed_time=elapsed,
                error=str(exc)
            )

    def close(self):
        """Closes the HTTP session."""
        self.session.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
