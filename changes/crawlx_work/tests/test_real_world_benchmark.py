import json

import pytest

from src.benchmarks.real_world import RealWorldBenchmarkRunner
from src.benchmarks.runner import BenchmarkServer


def test_real_world_runner_validates_seed_urls(tmp_path):
    with pytest.raises(ValueError, match="seed URL"):
        RealWorldBenchmarkRunner(seed_urls=["not-a-url"], output_dir=tmp_path)


def test_real_world_runner_requires_concurrent_strategy(tmp_path):
    with pytest.raises(ValueError, match="Threaded and/or Asyncio"):
        RealWorldBenchmarkRunner(
            seed_urls=["https://example.com"],
            strategies=("sequential",),
            output_dir=tmp_path,
        )


def test_real_world_runner_executes_against_real_http_target(tmp_path):
    # Use the local HTTP fixture as a deterministic stand-in for an external
    # target; the real-world runner itself does not create or own this server.
    with BenchmarkServer(pages=3, page_delay=0) as server:
        runner = RealWorldBenchmarkRunner(
            seed_urls=[f"{server.base_url}/page/0"],
            max_pages=3,
            max_depth=1,
            repetitions=1,
            workers=(2,),
            strategies=("threaded",),
            timeout=3,
            request_delay=0,
            output_dir=tmp_path,
        )
        result = runner.run()

    assert len(result["runs"]) == 2
    assert {run["strategy"] for run in result["runs"]} == {"sequential", "threaded"}
    assert all(run["successful_pages"] == 3 for run in result["runs"])
    assert len(result["summary"]) == 2
    for key in ("json_path", "csv_path", "html_path", "pdf_path"):
        assert (tmp_path / __import__("pathlib").Path(result[key]).name).is_file()

    report = json.loads(__import__("pathlib").Path(result["json_path"]).read_text(encoding="utf-8"))
    assert report["metadata"]["benchmark_mode"] == "real_world"
    assert report["metadata"]["seed_urls"] == [f"{server.base_url}/page/0"]
