
import pytest

from src.crawler.parser import PageParser, ParsedPage


@pytest.fixture
def parser():
    return PageParser()


@pytest.fixture
def sample_html():
    return """
    <html>
        <head>
            <title>CrawlX Test Page</title>
            <meta name="description" content="A test page">
        </head>
        <body>
            <h1>Welcome to CrawlX</h1>
            <p>Testing HTML parsing.</p>
            <script>ignore_this()</script>
            <a href="/about">About</a>
            <a href="https://example.com/contact">Contact</a>
            <a href="/about">Duplicate</a>
            <a href="mailto:test@example.com">Email</a>
        </body>
    </html>
    """


def test_returns_parsed_page(parser, sample_html):
    result = parser.parse(sample_html, "https://example.com")

    assert isinstance(result, ParsedPage)


def test_extracts_title(parser, sample_html):
    result = parser.parse(sample_html, "https://example.com")

    assert result.title == "CrawlX Test Page"


def test_extracts_text(parser, sample_html):
    result = parser.parse(sample_html, "https://example.com")

    assert "Welcome to CrawlX" in result.text
    assert "Testing HTML parsing." in result.text
    assert "ignore_this()" not in result.text


def test_extracts_and_normalizes_links(parser, sample_html):
    result = parser.parse(sample_html, "https://example.com")

    assert "https://example.com/about" in result.links
    assert "https://example.com/contact" in result.links

    assert len(result.links) == 2


def test_extracts_metadata(parser, sample_html):
    result = parser.parse(sample_html, "https://example.com")

    assert result.metadata["description"] == "A test page"


def test_missing_title(parser):
    result = parser.parse(
        "<html><body><p>Hello</p></body></html>",
        "https://example.com"
    )

    assert result.title == ""


def test_invalid_base_url(parser):
    with pytest.raises(ValueError):
        parser.parse("<html></html>", "invalid-url")


def test_invalid_html_type(parser):
    with pytest.raises(TypeError):
        parser.parse(None, "https://example.com")
