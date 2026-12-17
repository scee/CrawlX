"""Process-level CPU and memory sampling for CrawlX runs."""

from __future__ import annotations

import os
import threading
import time
from typing import Any

import psutil


class ResourceMonitor:
    """Samples the current process while a workload is running.

    CPU percentages are expressed relative to one logical CPU and can exceed
    100% when the process uses multiple cores. RSS is resident memory in MB.
    """

    def __init__(self, interval: float = 0.05, process: psutil.Process | None = None):
        if isinstance(interval, bool) or not isinstance(interval, (int, float)):
            raise TypeError("interval must be numeric.")
        if interval <= 0:
            raise ValueError("interval must be greater than zero.")

        self.interval = float(interval)
        self.process = process or psutil.Process(os.getpid())
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._samples: list[dict[str, float | None]] = []
        self._lock = threading.Lock()
        self._cpu_start = 0.0
        self._cpu_end = 0.0

    def _sample(self, initial: bool = False) -> None:
        try:
            cpu_percent = None if initial else self.process.cpu_percent(interval=None)
            memory_mb = self.process.memory_info().rss / (1024 * 1024)
            with self._lock:
                self._samples.append({
                    "cpu_percent": float(cpu_percent) if cpu_percent is not None else None,
                    "memory_mb": float(memory_mb),
                    "timestamp": time.perf_counter(),
                })
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            self._stop_event.set()

    def _run(self) -> None:
        while not self._stop_event.wait(self.interval):
            self._sample()

    def start(self) -> "ResourceMonitor":
        if self._thread is not None:
            raise RuntimeError("ResourceMonitor has already been started.")

        self.process.cpu_percent(interval=None)  # Prime psutil's CPU counter.
        self._cpu_start = sum(self.process.cpu_times()[:2])
        self._sample(initial=True)
        self._thread = threading.Thread(
            target=self._run,
            name="crawlx-resource-monitor",
            daemon=True,
        )
        self._thread.start()
        return self

    def stop(self) -> dict[str, Any]:
        if self._thread is None:
            raise RuntimeError("ResourceMonitor has not been started.")

        self._stop_event.set()
        self._thread.join(timeout=max(1.0, self.interval * 4))
        try:
            self._sample()
            self._cpu_end = sum(self.process.cpu_times()[:2])
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            self._cpu_end = self._cpu_start

        with self._lock:
            samples = list(self._samples)

        cpu_values = [sample["cpu_percent"] for sample in samples if sample["cpu_percent"] is not None]
        memory_values = [sample["memory_mb"] for sample in samples]
        return {
            "cpu_avg_percent": sum(cpu_values) / len(cpu_values) if cpu_values else 0.0,
            "cpu_max_percent": max(cpu_values, default=0.0),
            "memory_avg_mb": sum(memory_values) / len(memory_values) if memory_values else 0.0,
            "memory_max_mb": max(memory_values, default=0.0),
            "memory_peak_mb": max(memory_values, default=0.0),
            "cpu_time_seconds": max(0.0, self._cpu_end - self._cpu_start),
            "resource_samples": len(samples),
        }

    def __enter__(self) -> "ResourceMonitor":
        return self.start()

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        self.stop()
