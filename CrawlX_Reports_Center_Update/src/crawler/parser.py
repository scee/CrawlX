
"""
CrawlX - HTML Parser

Extracts structured information from HTML documents.
"""

from dataclasses import dataclass
from urllib.parse import urljoin, urldefrag, urlparse

from bs4 import BeautifulSoup


@dataclass
class ParsedPage:
    """Structured information extracted from an HTML page."""

    title: str
    text: str
    links: list[str]
    metadata: dict[str, str]


class PageParser:
    """Parses HTML documents and extracts relevant information."""

    def parse(self, html: str, base_url: str) -> ParsedPage:
        """
        Parses HTML and extracts its title, text, links and metadata.

        Args:
            html: Raw HTML content.
            base_url: URL of the original page, used to resolve relative links.

        Returns:
            ParsedPage containing the extracted information.
        """

        if not isinstance(html, str):
            raise TypeError("HTML content must be a string.")

        if not isinstance(base_url, str):
            raise TypeError("Base URL must be a string.")

        if not urlparse(base_url).scheme or not urlparse(base_url).netloc:
            raise ValueError("Invalid base URL.")

        soup = BeautifulSoup(html, "html.parser")

        # Extract page title
        title_tag = soup.find("title")
        title = title_tag.get_text(strip=True) if title_tag else ""

        # Extract metadata
        metadata = {}

        for tag in soup.find_all("meta"):
            name = tag.get("name") or tag.get("property")

            if name and tag.get("content"):
                metadata[name.lower()] = tag["content"].strip()

        # Remove elements that do not contain useful page text
        for tag in soup(["script", "style", "noscript", "svg"]):
            tag.decompose()

        # Extract visible page text
        text = soup.get_text(separator=" ", strip=True)

        # Extract and normalize hyperlinks
        links = []
        seen_links = set()

        for tag in soup.find_all("a", href=True):
            href = tag["href"].strip()

            if not href:
                continue

            absolute_url = urljoin(base_url, href)
            absolute_url, _ = urldefrag(absolute_url)

            parsed_url = urlparse(absolute_url)

            if parsed_url.scheme not in ("http", "https"):
                continue

            if not parsed_url.netloc:
                continue

            if absolute_url not in seen_links:
                links.append(absolute_url)
                seen_links.add(absolute_url)

        return ParsedPage(
            title=title,
            text=text,
            links=links,
            metadata=metadata
        )
