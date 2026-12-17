import time

import pytest

from src.monitoring import ResourceMonitor


def test_resource_monitor_returns_cpu_and_memory_metrics():
    monitor = ResourceMonitor(interval=0.01).start()
    try:
        values = [index * index for index in range(100_000)]
        time.sleep(0.03)
    finally:
        metrics = monitor.stop()

    assert values[-1] == 99_999 * 99_999
    assert metrics["cpu_avg_percent"] >= 0
    assert metrics["cpu_max_percent"] >= 0
    assert metrics["memory_peak_mb"] > 0
    assert metrics["cpu_time_seconds"] >= 0
    assert metrics["resource_samples"] >= 2


def test_resource_monitor_rejects_invalid_interval():
    with pytest.raises(ValueError):
        ResourceMonitor(interval=0)


def test_resource_monitor_cannot_be_started_twice():
    monitor = ResourceMonitor(interval=0.01).start()
    with pytest.raises(RuntimeError):
        monitor.start()
    monitor.stop()
