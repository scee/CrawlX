"""Real-world benchmarks using CrawlX's production crawler strategies."""

from __future__ import annotations

import json
import random
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from src.benchmarks.metrics import aggregate_results
from src.monitoring import ResourceMonitor
from src.reports.generator import render_html, render_pdf
from src.strategies.asynchronous import AsyncCrawler
from src.strategies.sequential import SequentialCrawler
from src.strategies.threaded import ThreadedCrawler


class RealWorldBenchmarkRunner:
    """Compare crawler strategies against the same real-world seed URLs.

    Runs are sequential (never concurrently against target websites), and the
    configuration order is shuffled between repetitions. Robots.txt and the
    configured per-domain request delay are respected by each crawler.
    """

    ALLOWED_STRATEGIES = {"threaded", "asynchronous"}

    def __init__(
        self,
        seed_urls: list[str],
        max_pages: int = 30,
        max_depth: int = 2,
        repetitions: int = 3,
        workers: tuple[int, ...] = (2, 4, 8),
        strategies: tuple[str, ...] = ("threaded", "asynchronous"),
        timeout: int = 15,
        request_delay: float = 1.0,
        output_dir: str | Path = "reports/benchmarks",
        random_seed: int = 42,
        user_agent: str = "CrawlX/0.1 (Academic Web Crawler; contact: crawlx-project)",
    ):
        self.seed_urls = list(dict.fromkeys(url.strip() for url in seed_urls if url.strip()))
        if not self.seed_urls:
            raise ValueError("At least one seed URL is required.")
        for url in self.seed_urls:
            parsed = urlsplit(url)
            if parsed.scheme not in {"http", "https"} or not parsed.hostname:
                raise ValueError(f"Invalid seed URL: {url}")

        if isinstance(max_pages, bool) or not isinstance(max_pages, int) or max_pages < 1:
            raise ValueError("max_pages must be a positive integer.")
        if isinstance(max_depth, bool) or not isinstance(max_depth, int) or max_depth < 0:
            raise ValueError("max_depth must be a non-negative integer.")
        if isinstance(repetitions, bool) or not isinstance(repetitions, int) or repetitions < 1:
            raise ValueError("repetitions must be a positive integer.")
        if isinstance(timeout, bool) or not isinstance(timeout, int) or timeout < 1:
            raise ValueError("timeout must be a positive integer.")
        if isinstance(request_delay, bool) or not isinstance(request_delay, (int, float)) or request_delay < 0:
            raise ValueError("request_delay must be a non-negative number.")

        self.workers = tuple(dict.fromkeys(workers))
        if not self.workers or any(isinstance(v, bool) or not isinstance(v, int) or v < 1 for v in self.workers):
            raise ValueError("workers must contain positive integers.")
        strategies = tuple(dict.fromkeys(strategies))
        if not strategies or any(s not in self.ALLOWED_STRATEGIES for s in strategies):
            raise ValueError("Select Threaded and/or Asyncio. Sequential is always included as baseline.")

        self.max_pages = max_pages
        self.max_depth = max_depth
        self.repetitions = repetitions
        self.strategies = ("sequential", *strategies)
        self.timeout = timeout
        self.request_delay = float(request_delay)
        self.output_dir = Path(output_dir)
        self.random_seed = random_seed
        self.user_agent = user_agent
        self.allowed_domains = sorted({urlsplit(url).hostname for url in self.seed_urls if urlsplit(url).hostname})

    def _execute(self, strategy: str, workers: int, repetition: int, execution_order: int, db_path: str) -> dict:
        config = {
            "max_pages": self.max_pages,
            "max_depth": self.max_depth,
            "allowed_domains": self.allowed_domains,
            "db_path": db_path,
            "timeout": self.timeout,
            "request_delay": self.request_delay,
            "user_agent": self.user_agent,
        }
        if strategy == "sequential":
            crawler = SequentialCrawler(**config)
        elif strategy == "threaded":
            crawler = ThreadedCrawler(max_workers=workers, **config)
        else:
            crawler = AsyncCrawler(max_concurrency=workers, **config)

        monitor = ResourceMonitor(interval=0.05).start()
        started = time.perf_counter()
        try:
            stats = crawler.run(self.seed_urls)
        finally:
            duration = time.perf_counter() - started
            resources = monitor.stop()

        return {
            "strategy": strategy,
            "workers": workers,
            "repetition": repetition,
            "execution_order": execution_order,
            "duration_seconds": duration,
            "successful_pages": int(stats.get("successful_pages", 0)),
            "failed_pages": int(stats.get("failed_pages", 0)),
            "robots_blocked": int(stats.get("robots_blocked", 0)),
            "processed_pages": int(stats.get("processed_pages", 0)),
            "average_fetch_time": float(stats.get("average_fetch_time") or 0.0),
            **resources,
        }

    def _save_reports(self, runs: list[dict], summary: list[dict]) -> dict[str, str]:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
        paths = {ext: self.output_dir / f"benchmark_real_{timestamp}.{ext}" for ext in ("json", "csv", "html", "pdf")}
        note = (
            "Real-world benchmark using external websites. Resource metrics sample the Python process "
            "running the benchmark (including Streamlit when launched from the dashboard), not an isolated crawler process. "
            "CPU percentage is relative to one logical CPU and can exceed 100%. Each model is run sequentially, "
            "with identical seed URLs and crawl limits; websites, network conditions, server load, robots rules, "
            "and content changes can vary between repetitions. Request delay is applied per domain."
        )
        report = {
            "metadata": {
                "created_at": datetime.now(timezone.utc).isoformat(),
                "benchmark_mode": "real_world",
                "environment": "external websites",
                "seed_urls": self.seed_urls,
                "allowed_domains": self.allowed_domains,
                "pages": self.max_pages,
                "max_depth": self.max_depth,
                "repetitions": self.repetitions,
                "concurrency_levels": list(self.workers),
                "strategies": list(self.strategies),
                "timeout_seconds": self.timeout,
                "request_delay_seconds": self.request_delay,
                "random_seed": self.random_seed,
                "speedup_reference": "median sequential duration",
                "resource_scope": "benchmark Python process",
                "resource_measurement_note": note,
                "methodology_note": note,
            },
            "runs": runs,
            "summary": summary,
        }
        paths["json"].write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        paths["html"].write_bytes(render_html(report))
        paths["pdf"].write_bytes(render_pdf(report))

        import csv
        with paths["csv"].open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(summary[0].keys()))
            writer.writeheader()
            writer.writerows(summary)
        return {key: str(path) for key, path in paths.items()}

    def run(self) -> dict:
        configurations = [("sequential", 1)]
        for count in self.workers:
            configurations.extend((strategy, count) for strategy in self.strategies if strategy != "sequential")

        rng = random.Random(self.random_seed)
        runs: list[dict] = []
        with tempfile.TemporaryDirectory(prefix="crawlx-real-benchmark-") as temp_dir:
            for repetition in range(1, self.repetitions + 1):
                batch = configurations.copy()
                rng.shuffle(batch)
                for order, (strategy, workers) in enumerate(batch, start=1):
                    db_path = Path(temp_dir) / f"{repetition}_{strategy}_{workers}.sqlite"
                    result = self._execute(strategy, workers, repetition, order, str(db_path))
                    runs.append(result)

        summary = aggregate_results(runs)
        paths = self._save_reports(runs, summary)
        return {"runs": runs, "summary": summary, **{f"{key}_path": value for key, value in paths.items()}}
