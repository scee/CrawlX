
import pytest

from pathlib import Path

from src.benchmarks.metrics import (
    calculate_metrics,
    aggregate_results
)
from src.benchmarks.runner import BenchmarkRunner


def test_calculate_metrics():
    metrics = calculate_metrics(
        duration_seconds=5,
        pages_processed=100,
        baseline_seconds=10,
        workers=2
    )

    assert metrics["speedup"] == 2
    assert metrics["efficiency"] == 1
    assert metrics["throughput"] == 20


def test_aggregate_results_uses_median_baseline():
    runs = [
        {
            "strategy": "sequential",
            "workers": 1,
            "duration_seconds": 10,
            "successful_pages": 100
        },
        {
            "strategy": "sequential",
            "workers": 1,
            "duration_seconds": 12,
            "successful_pages": 100
        },
        {
            "strategy": "sequential",
            "workers": 1,
            "duration_seconds": 100,
            "successful_pages": 100
        },
        {
            "strategy": "threaded",
            "workers": 2,
            "duration_seconds": 5,
            "successful_pages": 100
        },
        {
            "strategy": "threaded",
            "workers": 2,
            "duration_seconds": 6,
            "successful_pages": 100
        },
        {
            "strategy": "threaded",
            "workers": 2,
            "duration_seconds": 7,
            "successful_pages": 100
        }
    ]

    summary = aggregate_results(runs)

    sequential = summary[0]
    threaded = summary[1]

    assert sequential["median_duration_seconds"] == 12
    assert threaded["median_duration_seconds"] == 6
    assert threaded["speedup"] == 2
    assert threaded["efficiency"] == 1
    assert threaded["runs"] == 3
    assert threaded["std_dev_duration_seconds"] > 0


def test_aggregate_results_requires_sequential_baseline():
    runs = [
        {
            "strategy": "threaded",
            "workers": 2,
            "duration_seconds": 5,
            "successful_pages": 100
        }
    ]

    with pytest.raises(ValueError):
        aggregate_results(runs)


def test_metrics_reject_invalid_duration():
    with pytest.raises(ValueError):
        calculate_metrics(
            duration_seconds=0,
            pages_processed=100,
            baseline_seconds=10
        )


def test_metrics_reject_invalid_workers():
    with pytest.raises(ValueError):
        calculate_metrics(
            duration_seconds=5,
            pages_processed=100,
            baseline_seconds=10,
            workers=0
        )


def test_benchmark_runner_local_execution(tmp_path):
    runner = BenchmarkRunner(
        pages=4,
        repetitions=1,
        workers=(2,),
        page_delay=0.001,
        output_dir=str(tmp_path / "reports")
    )

    results = runner.run()

    assert len(results["runs"]) == 3
    assert len(results["summary"]) == 3

    for run in results["runs"]:
        assert run["successful_pages"] == 4
        assert run["memory_peak_mb"] > 0
        assert run["cpu_avg_percent"] >= 0

    assert [item["strategy"] for item in results["summary"]] == [
        "sequential",
        "threaded",
        "asynchronous"
    ]

    assert Path(results["json_path"]).exists()
    assert Path(results["csv_path"]).exists()
    assert Path(results["html_path"]).exists()
    assert Path(results["pdf_path"]).exists()


def test_benchmark_runner_rejects_invalid_repetitions():
    with pytest.raises(ValueError):
        BenchmarkRunner(repetitions=0)


def test_benchmark_runner_rejects_duplicate_workers():
    with pytest.raises(ValueError):
        BenchmarkRunner(workers=(2, 2))


def test_benchmark_runner_can_select_execution_models(tmp_path):
    runner = BenchmarkRunner(
        pages=3,
        repetitions=1,
        workers=(2,),
        page_delay=0.001,
        output_dir=str(tmp_path / "selected-reports"),
        strategies=("asynchronous",),
    )
    results = runner.run()
    assert {run["strategy"] for run in results["runs"]} == {"sequential", "asynchronous"}
    assert len(results["runs"]) == 2
