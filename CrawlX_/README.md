# CrawlX

**Concurrent Web Crawling & Performance Analysis**

CrawlX is an academic web-crawling system used to compare sequential, threaded and asynchronous execution models. Its crawling engine and benchmark logic remain independent from the Streamlit interface.

## Features

- Sequential, `ThreadPoolExecutor` and `asyncio`/`aiohttp` crawling strategies.
- URL scheduling, depth/page limits, domain restrictions, `robots.txt` checks and per-domain rate limiting.
- SQLite persistence of crawl sessions and extracted pages.
- Reproducible local benchmarks with configurable page count, repetitions, latency and concurrency levels.
- Process-level CPU and resident-memory sampling during crawls and benchmarks.
- Automatic HTML and PDF reports, alongside raw JSON and CSV benchmark data.
- Streamlit Control Hub for crawler configuration, benchmark execution, result visualisation and report export.

## Requirements

Python 3.14 or newer. Dependencies are managed with `uv`.

```bash
uv sync
uv run pytest -v
```

If dependencies have changed, refresh the lockfile first:

```bash
uv lock
uv sync
```

## Run the crawler from the CLI

```bash
uv run python -m src.main https://example.com
```

## Run the dashboard

From the project root:

```bash
uv run streamlit run dashboard/app.py
```

The dashboard contains six workspaces:

1. **Overview** — crawl history, global counters and the latest benchmark snapshot.
2. **Live Crawler** — configure and execute real crawls with Sequential, Threaded or Asyncio.
3. **Benchmark Lab** — run controlled comparisons across execution models and concurrency levels.
4. **Performance** — compare throughput, median duration, speedup, stability, CPU and peak RAM from saved benchmark reports.
5. **Results** — inspect persisted crawl sessions, page records and export session pages to CSV.
6. **Reports Center** — inspect benchmark summaries and export PDF, HTML, JSON and CSV reports.

The Overview and Results pages read both `data/crawlx_dashboard.db` (dashboard-launched crawls) and `data/crawlx.db` (CLI crawls), when those databases exist.

## Run benchmarks from the CLI

```bash
uv run python -m src.benchmarks.runner
```

The default benchmark compares sequential, threaded and asynchronous execution. Results are saved under `reports/benchmarks/`.

## Resource measurement scope

CPU and memory are sampled for the Python process running the benchmark. The synthetic HTTP server used by the benchmark currently runs in that same process, so these measurements include both the crawler and the local benchmark server. They are consistent for comparing runs under the same harness, but they must not be presented as isolated crawler-only resource consumption.

For a real crawl launched from the dashboard, the measurements include the Streamlit process and crawler together. CPU percentage is expressed relative to one logical CPU and can exceed 100% when multiple cores are used. Memory is resident set size (RSS).

## Project layout

```text
src/
├── benchmarks/       # Benchmark execution and metrics
├── crawler/          # Crawling engine, fetchers, parsers and controls
├── monitoring/       # CPU and memory sampling
├── reports/          # HTML/PDF report generation
├── storage/          # SQLite persistence
└── strategies/       # Sequential, threaded and asyncio strategies

dashboard/            # Streamlit Control Hub
reports/benchmarks/   # Generated benchmark JSON and CSV files
tests/                # Automated tests
```

## Responsible crawling

Only crawl sites you are authorised to access. CrawlX respects `robots.txt`, applies per-domain request delays and identifies itself through its User-Agent. Configure limits conservatively and avoid overwhelming remote services.

## Real-world Benchmark

The Benchmark Lab now offers two modes:

- **Controlled Benchmark** keeps the local synthetic HTTP server and controlled latency for repeatable experiments.
- **Real-world Benchmark** runs the existing Sequential, Threaded and Asyncio crawler implementations against supplied external seed URLs. Sequential is always included as the speedup baseline; Threaded and/or Asyncio can be selected with multiple concurrency levels.

Real-world benchmarks run configurations one after another (never concurrently against the target sites), randomise configuration order between repetitions, and use the same seed URLs, page/depth limits, timeout and per-domain request delay. The crawler's existing `robots.txt` handling and domain restrictions remain active. A previous Live Crawler session can be selected to reuse its seed URLs; it does not reuse the previous crawl's results.

Real-world results are saved separately as `benchmark_real_*.json`, `.csv`, `.html` and `.pdf` in `reports/benchmarks/`, and are available through Performance and Reports Center. Network conditions, remote server load, robots rules and changing site content can vary between repetitions, so record the actual successful-page counts when interpreting speedup and throughput. Resource samples represent the Python process running the benchmark (including Streamlit when launched from the dashboard), not isolated crawler-only resource use.

For responsible testing, use conservative per-domain request delays, respect each site's robots policy and terms, and only benchmark sites you are permitted to access.
