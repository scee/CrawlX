from src.strategies.threaded import ThreadedCrawler

with ThreadedCrawler(
    max_workers=5,
    max_pages=20,
    max_depth=2,
    allowed_domains=["books.toscrape.com"],
    request_delay=1.0
) as crawler:

    results = crawler.run([
        "https://books.toscrape.com/"
    ])

    print(results)