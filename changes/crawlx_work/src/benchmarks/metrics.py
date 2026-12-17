
"""
CrawlX - Benchmark Metrics

Calculates and aggregates performance metrics.
"""

from collections import defaultdict
from statistics import mean, median, stdev


def calculate_metrics(
    duration_seconds: float,
    pages_processed: float,
    baseline_seconds: float,
    workers: int = 1
) -> dict[str, float]:
    """Calculates speedup, efficiency and throughput."""

    if duration_seconds <= 0:
        raise ValueError("duration_seconds must be greater than zero.")

    if baseline_seconds <= 0:
        raise ValueError("baseline_seconds must be greater than zero.")

    if pages_processed < 0:
        raise ValueError("pages_processed cannot be negative.")

    if isinstance(workers, bool) or not isinstance(workers, int):
        raise TypeError("workers must be an integer.")

    if workers <= 0:
        raise ValueError("workers must be greater than zero.")

    speedup = baseline_seconds / duration_seconds
    efficiency = speedup / workers
    throughput = pages_processed / duration_seconds

    return {
        "speedup": speedup,
        "efficiency": efficiency,
        "throughput": throughput
    }


def aggregate_results(runs: list[dict]) -> list[dict]:
    """
    Aggregates repeated runs by strategy and worker count.

    Speedup is calculated using median execution times
    against the sequential baseline median.
    """

    if not runs:
        raise ValueError("No benchmark results were provided.")

    grouped = defaultdict(list)

    for run in runs:
        key = (run["strategy"], run["workers"])
        grouped[key].append(run)

    sequential_runs = grouped.get(("sequential", 1))

    if not sequential_runs:
        raise ValueError("A sequential baseline is required.")

    baseline_seconds = median(
        run["duration_seconds"]
        for run in sequential_runs
    )

    summary = []

    for (strategy, workers), group in grouped.items():
        durations = [
            run["duration_seconds"]
            for run in group
        ]

        pages = [
            run["successful_pages"]
            for run in group
        ]

        average_duration = mean(durations)
        median_duration = median(durations)

        standard_deviation = (
            stdev(durations)
            if len(durations) > 1
            else 0.0
        )

        coefficient_variation = (
            (standard_deviation / average_duration) * 100
            if average_duration > 0
            else 0.0
        )

        average_pages = mean(pages)

        metrics = calculate_metrics(
            duration_seconds=median_duration,
            pages_processed=average_pages,
            baseline_seconds=baseline_seconds,
            workers=workers
        )

        resource_fields = (
            "cpu_avg_percent", "cpu_max_percent", "memory_avg_mb",
            "memory_max_mb", "memory_peak_mb", "cpu_time_seconds",
        )
        resource_summary = {}
        for field in resource_fields:
            values = [run[field] for run in group if field in run]
            if values:
                if field in {"cpu_max_percent", "memory_max_mb", "memory_peak_mb"}:
                    resource_summary[field] = max(values)
                else:
                    resource_summary[field] = mean(values)

        summary.append({
            "strategy": strategy,
            "workers": workers,
            "runs": len(group),
            "average_pages": average_pages,
            "mean_duration_seconds": average_duration,
            "median_duration_seconds": median_duration,
            "std_dev_duration_seconds": standard_deviation,
            "coefficient_variation_percent": coefficient_variation,
            "min_duration_seconds": min(durations),
            "max_duration_seconds": max(durations),
            **metrics,
            **resource_summary,
        })

    strategy_order = {
        "sequential": 0,
        "threaded": 1,
        "asynchronous": 2
    }

    return sorted(
        summary,
        key=lambda item: (
            strategy_order.get(item["strategy"], 99),
            item["workers"]
        )
    )
