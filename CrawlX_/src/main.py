
"""
CrawlX - Main Entry Point

Provides a command-line interface for running the crawler.
"""

import argparse
from urllib.parse import urlparse

from src.strategies.sequential import SequentialCrawler


def valid_url(value: str) -> str:
    """Validate an HTTP/HTTPS URL."""
    parsed = urlparse(value)

    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise argparse.ArgumentTypeError(
            f"Invalid URL: {value}. Use HTTP or HTTPS."
        )

    return value


def positive_int(value: str) -> int:
    """Validate a positive integer."""
    try:
        number = int(value)
        if number <= 0:
            raise ValueError
        return number
    except ValueError:
        raise argparse.ArgumentTypeError(
            "Value must be a positive integer."
        )


def non_negative_int(value: str) -> int:
    """Validate a non-negative integer."""
    try:
        number = int(value)
        if number < 0:
            raise ValueError
        return number
    except ValueError:
        raise argparse.ArgumentTypeError(
            "Value must be zero or greater."
        )


def parse_arguments():
    parser = argparse.ArgumentParser(
        description="CrawlX - Concurrent Web Crawling & Performance Analysis"
    )

    parser.add_argument(
        "urls",
        nargs="+",
        type=valid_url,
        help="Starting URLs for the crawler."
    )

    parser.add_argument(
        "--max-pages",
        type=positive_int,
        default=100,
        help="Maximum number of pages to crawl (default: 100)."
    )

    parser.add_argument(
        "--max-depth",
        type=non_negative_int,
        default=2,
        help="Maximum crawling depth (default: 2)."
    )

    parser.add_argument(
        "--timeout",
        type=positive_int,
        default=10,
        help="HTTP request timeout in seconds (default: 10)."
    )

    parser.add_argument(
        "--domain",
        action="append",
        dest="domains",
        help="Allowed domain. Can be specified multiple times."
    )

    parser.add_argument(
        "--db",
        default="data/crawlx.db",
        help="SQLite database path (default: data/crawlx.db)."
    )

    parser.add_argument(
    "--request-delay",
    type=non_negative_float,
    default=1.0,
    help="Minimum seconds between requests to the same domain."
    )




    return parser.parse_args()


def print_results(stats: dict):
    """Display a summary of the crawling session."""
    ######                                        ########
    print(f"Session ID:            {stats['session_id']}")

    ######                                        ########
    avg_time = stats.get("average_fetch_time")

    print("\n" + "=" * 45)
    print("             CRAWLX RESULTS")
    print("=" * 45)

    print(f"Pages processed:       {stats['processed_pages']}")
    print(f"Successful pages:      {stats['successful_pages']}")
    print(f"Failed pages:          {stats['failed_pages']}")

    print("-" * 45)

    print(f"URLs discovered:       {stats['scheduled']}")
    print(f"URLs visited:          {stats['visited']}")
    print(f"URLs pending:          {stats['pending']}")

    print("-" * 45)

    print(f"Robots blocked:        {stats['robots_blocked']}")
    
    print("-" * 45)
    
    print(f"Database records:      {stats['total_pages']}")

    print("-" * 45)

    if avg_time is not None:
        print(f"Average fetch time:    {avg_time:.4f}s")
    else:
        print("Average fetch time:    N/A")

    print("=" * 45 + "\n")


def main():
    args = parse_arguments()

    # Restrict crawling to seed domains by default.
    allowed_domains = args.domains or [
        urlparse(url).hostname for url in args.urls
    ]

    print("\nStarting CrawlX...")
    print(f"Seed URLs: {len(args.urls)}")
    print(f"Allowed domains: {', '.join(allowed_domains)}")
    print(f"Maximum pages: {args.max_pages}")
    print(f"Maximum depth: {args.max_depth}")

    crawler = SequentialCrawler(
        max_pages=args.max_pages,
        max_depth=args.max_depth,
        allowed_domains=allowed_domains,
        db_path=args.db,
        timeout=args.timeout,
        request_delay=args.request_delay
    )

    stats = crawler.run(args.urls)
    print_results(stats)

def non_negative_float(value: str) -> float:
    try:
        number = float(value)
        if number < 0:
            raise ValueError
        return number
    except ValueError:
        raise argparse.ArgumentTypeError(
            "Value must be zero or greater."
        )


if __name__ == "__main__":
    main()
