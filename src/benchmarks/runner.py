
"""
CrawlX - Benchmark Runner

Compares sequential, threaded and asynchronous crawling scalability
using a local HTTP server with controlled response latency.
"""

import csv
import json
import random
import time

from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from src.benchmarks.metrics import aggregate_results
from src.strategies.sequential import SequentialCrawler
from src.strategies.threaded import ThreadedCrawler
from src.strategies.asynchronous import AsyncCrawler
from src.monitoring import ResourceMonitor
from src.reports.generator import render_html, render_pdf


class BenchmarkServer:
    """Local HTTP server that generates a controlled website."""

    def __init__(self, pages: int, page_delay: float):
        page_count = pages
        response_delay = page_delay

        class Handler(BaseHTTPRequestHandler):
            # Enable persistent HTTP connections.
            protocol_version = "HTTP/1.1"

            def do_GET(self):
                path = urlsplit(self.path).path

                # Robots.txt: no restrictions for this local benchmark.
                if path == "/robots.txt":
                    self.send_response(404)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return

                if not path.startswith("/page/"):
                    self.send_error(404)
                    return

                try:
                    page_id = int(path.rsplit("/", 1)[-1])
                except ValueError:
                    self.send_error(404)
                    return

                if not 0 <= page_id < page_count:
                    self.send_error(404)
                    return

                # Simulate network latency.
                time.sleep(response_delay)

                links = ""

                # The first page discovers all remaining pages.
                if page_id == 0:
                    links = "".join(
                        f'<a href="/page/{i}">Page {i}</a>'
                        for i in range(1, page_count)
                    )

                html = f"""
                <!DOCTYPE html>
                <html>
                    <head>
                        <title>Benchmark Page {page_id}</title>
                    </head>
                    <body>
                        <h1>Page {page_id}</h1>
                        <p>CrawlX benchmark content.</p>
                        {links}
                    </body>
                </html>
                """

                body = html.encode("utf-8")

                self.send_response(200)
                self.send_header(
                    "Content-Type",
                    "text/html; charset=utf-8"
                )
                self.send_header(
                    "Content-Length",
                    str(len(body))
                )
                self.end_headers()

                try:
                    self.wfile.write(body)
                except BrokenPipeError:
                    pass

            def log_message(self, format, *args):
                # Suppress HTTP server logs during benchmarks.
                pass

        class LocalHTTPServer(ThreadingHTTPServer):
            daemon_threads = True
            allow_reuse_address = True

            # Increase the pending connection queue.
            request_queue_size = 128

        self.server = LocalHTTPServer(
            ("127.0.0.1", 0),
            Handler
        )

        self.thread = Thread(
            target=self.server.serve_forever,
            daemon=True
        )

        self.thread.start()

        host, port = self.server.server_address
        self.base_url = f"http://{host}:{port}"

    def close(self):
        """Stops the local HTTP server."""

        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()


class BenchmarkRunner:
    """Runs and records CrawlX performance experiments."""

    def __init__(
        self,
        pages: int = 30,
        repetitions: int = 10,
        workers: tuple[int, ...] = (2, 4, 5, 8, 10, 16),
        page_delay: float = 0.05,
        output_dir: str = "reports/benchmarks",
        random_seed: int = 42,
        strategies: tuple[str, ...] = ("sequential", "threaded", "asynchronous")
    ):
        if isinstance(pages, bool) or not isinstance(pages, int):
            raise TypeError("pages must be an integer.")

        if pages < 2:
            raise ValueError("pages must be at least 2.")

        if isinstance(repetitions, bool) or not isinstance(repetitions, int):
            raise TypeError("repetitions must be an integer.")

        if repetitions < 1:
            raise ValueError("repetitions must be at least 1.")

        if (
            isinstance(page_delay, bool)
            or not isinstance(page_delay, (int, float))
        ):
            raise TypeError("page_delay must be numeric.")

        if page_delay < 0:
            raise ValueError("page_delay cannot be negative.")

        workers = tuple(workers)

        if not workers:
            raise ValueError(
                "At least one worker configuration is required."
            )

        if any(
            isinstance(value, bool)
            or not isinstance(value, int)
            or value <= 0
            for value in workers
        ):
            raise ValueError(
                "All worker counts must be positive integers."
            )

        if len(set(workers)) != len(workers):
            raise ValueError(
                "Worker configurations must be unique."
            )

        self.pages = pages
        self.repetitions = repetitions
        self.workers = workers
        self.page_delay = float(page_delay)
        self.output_dir = Path(output_dir)
        allowed_strategies = {"sequential", "threaded", "asynchronous"}
        strategies = tuple(dict.fromkeys(strategies))
        if not strategies or any(item not in allowed_strategies for item in strategies):
            raise ValueError(
                "strategies must contain one or more of: sequential, threaded, asynchronous."
            )
        # A sequential run is always included as the reference for speedup.
        self.strategies = tuple(
            ["sequential"] + [item for item in strategies if item != "sequential"]
        )
        self.random_seed = random_seed

    def _execute(
        self,
        strategy: str,
        workers: int,
        seed_url: str,
        db_path: str,
        repetition: int,
        execution_order: int
    ) -> dict:
        """Executes one benchmark run."""

        common_config = {
            "max_pages": self.pages,
            "max_depth": 1,
            "allowed_domains": ["127.0.0.1"],
            "db_path": db_path,
            "timeout": 10,
            "request_delay": 0.0
        }

        if strategy == "sequential":
            crawler = SequentialCrawler(**common_config)

        elif strategy == "threaded":
            crawler = ThreadedCrawler(
                max_workers=workers,
                **common_config
            )

        elif strategy == "asynchronous":
            crawler = AsyncCrawler(
                max_concurrency=workers,
                **common_config
            )

        else:
            raise ValueError(f"Unknown benchmark strategy: {strategy}")

        monitor = ResourceMonitor(interval=0.05).start()
        start = time.perf_counter()
        try:
            stats = crawler.run([seed_url])
        finally:
            duration = time.perf_counter() - start
            resource_metrics = monitor.stop()

        successful_pages = stats["successful_pages"]

        if successful_pages != self.pages:
            raise RuntimeError(
                f"{strategy} ({workers} workers) processed "
                f"{successful_pages}/{self.pages} pages."
            )

        if (
            stats["failed_pages"] != 0
            or stats["robots_blocked"] != 0
        ):
            raise RuntimeError(
                f"Unexpected crawler errors: {stats}"
            )

        return {
            "strategy": strategy,
            "workers": workers,
            "repetition": repetition,
            "execution_order": execution_order,
            "duration_seconds": duration,
            "successful_pages": successful_pages,
            **resource_metrics,
        }

    def _save_reports(
        self,
        runs: list[dict],
        summary: list[dict]
    ) -> tuple[Path, Path, Path, Path]:
        """Saves JSON/CSV data and automatically generated HTML/PDF reports."""

        self.output_dir.mkdir(
            parents=True,
            exist_ok=True
        )

        timestamp = datetime.now(
            timezone.utc
        ).strftime("%Y%m%d_%H%M%S")

        json_path = self.output_dir / f"benchmark_{timestamp}.json"
        csv_path = self.output_dir / f"benchmark_{timestamp}.csv"
        html_path = self.output_dir / f"benchmark_{timestamp}.html"
        pdf_path = self.output_dir / f"benchmark_{timestamp}.pdf"

        report = {
            "metadata": {
                "created_at": datetime.now(timezone.utc).isoformat(),
                "pages": self.pages,
                "repetitions": self.repetitions,
                "concurrency_levels": list(self.workers),
                "strategies": list(self.strategies),
                "artificial_page_delay_seconds": self.page_delay,
                "environment": "local HTTP server",
                "random_seed": self.random_seed,
                "speedup_reference": "median sequential duration",
                "resource_scope": "benchmark process (crawler plus in-process local HTTP benchmark server)",
                "resource_measurement_note": (
                    "CPU and RSS are sampled for the Python benchmark process. "
                    "Because the synthetic HTTP server runs in this same process, "
                    "resource figures include both crawler and benchmark-server activity; "
                    "they are useful for comparing this harness consistently, but are not "
                    "isolated crawler-only measurements. CPU percentage is relative to one logical CPU. "
                    "Efficiency is speedup divided by the configured worker/task count; for Asyncio, "
                    "this is concurrency efficiency, not CPU-core utilisation."
                ),
            },
            "runs": runs,
            "summary": summary
        }

        with json_path.open("w", encoding="utf-8") as file:
            json.dump(
                report,
                file,
                indent=4,
                ensure_ascii=False
            )

        html_path.write_bytes(render_html(report))
        pdf_path.write_bytes(render_pdf(report))

        with csv_path.open(
            "w",
            newline="",
            encoding="utf-8"
        ) as file:
            writer = csv.DictWriter(
                file,
                fieldnames=list(summary[0].keys())
            )

            writer.writeheader()
            writer.writerows(summary)

        return json_path, csv_path, html_path, pdf_path

    def run(self) -> dict:
        """Runs the complete benchmark experiment."""

        raw_results = []

        configurations = [("sequential", 1)]

        for worker_count in self.workers:
            if "threaded" in self.strategies:
                configurations.append(("threaded", worker_count))
            if "asynchronous" in self.strategies:
                configurations.append(("asynchronous", worker_count))

        total_runs = len(configurations) * self.repetitions
        current_run = 0

        rng = random.Random(self.random_seed)

        print("\nCRAWLX EXECUTION MODELS BENCHMARK")
        print("=" * 46)
        print(f"Pages: {self.pages}")
        print(f"Repetitions: {self.repetitions}")
        print(f"Concurrency levels (threads/async tasks): {list(self.workers)}")
        print(f"Artificial latency: {self.page_delay}s")
        print(f"Total executions: {total_runs}")
        print("=" * 46)

        with BenchmarkServer(
            pages=self.pages,
            page_delay=self.page_delay
        ) as server:

            seed_url = f"{server.base_url}/page/0"

            with TemporaryDirectory(
                prefix="crawlx-benchmark-"
            ) as temp_dir:

                temp_path = Path(temp_dir)

                for repetition in range(
                    1,
                    self.repetitions + 1
                ):

                    # Randomize configuration order in each repetition.
                    repetition_configurations = configurations.copy()
                    rng.shuffle(repetition_configurations)

                    print(
                        f"\nREPETITION {repetition}/{self.repetitions}"
                    )

                    for execution_order, (
                        strategy,
                        worker_count
                    ) in enumerate(
                        repetition_configurations,
                        start=1
                    ):
                        current_run += 1

                        db_path = temp_path / (
                            f"{strategy}_{worker_count}_{repetition}.db"
                        )

                        print(
                            f"[{current_run}/{total_runs}] "
                            f"{strategy.upper()} | "
                            f"workers={worker_count}"
                        )

                        result = self._execute(
                            strategy=strategy,
                            workers=worker_count,
                            seed_url=seed_url,
                            db_path=str(db_path),
                            repetition=repetition,
                            execution_order=execution_order
                        )

                        raw_results.append(result)

                        print(
                            f"    Duration: "
                            f"{result['duration_seconds']:.4f}s"
                        )

        summary = aggregate_results(raw_results)

        json_path, csv_path, html_path, pdf_path = self._save_reports(
            raw_results,
            summary
        )

        print("\nBENCHMARK SUMMARY")
        print("=" * 105)

        print(
            f"{'Strategy':<12} "
            f"{'Workers':>7} "
            f"{'Median (s)':>12} "
            f"{'Mean (s)':>11} "
            f"{'Std Dev':>10} "
            f"{'Speedup':>10} "
            f"{'Efficiency':>12} "
            f"{'Pages/s':>10} "
            f"{'CPU avg':>9} "
            f"{'Peak RAM':>10}"
        )

        print("-" * 105)

        for result in summary:
            print(
                f"{result['strategy']:<12} "
                f"{result['workers']:>7} "
                f"{result['median_duration_seconds']:>12.4f} "
                f"{result['mean_duration_seconds']:>11.4f} "
                f"{result['std_dev_duration_seconds']:>10.4f} "
                f"{result['speedup']:>9.2f}x "
                f"{result['efficiency'] * 100:>11.1f}% "
                f"{result['throughput']:>10.2f} "
                f"{result.get('cpu_avg_percent', 0):>8.1f}% "
                f"{result.get('memory_peak_mb', 0):>9.1f}MB"
            )

        print("\nREPORTS SAVED")
        print(f"JSON: {json_path}")
        print(f"CSV:  {csv_path}")
        print(f"HTML: {html_path}")
        print(f"PDF:  {pdf_path}")

        return {
            "runs": raw_results,
            "summary": summary,
            "json_path": str(json_path),
            "csv_path": str(csv_path),
            "html_path": str(html_path),
            "pdf_path": str(pdf_path),
        }


if __name__ == "__main__":
    benchmark = BenchmarkRunner()
    benchmark.run()
