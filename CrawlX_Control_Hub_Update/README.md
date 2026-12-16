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

The dashboard contains four workspaces:

1. **Overview** — latest benchmark snapshot and performance overview.
2. **Crawler Control** — configure and run a real crawl.
3. **Benchmark Lab** — compare selected execution models and concurrency levels.
4. **Reports Center** — export PDF, HTML, JSON and CSV results.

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
