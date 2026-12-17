from src.reports.generator import build_insights, render_html, render_pdf


def sample_report():
    return {
        "metadata": {
            "created_at": "2026-12-16T22:00:00+00:00",
            "pages": 10,
            "repetitions": 2,
            "artificial_page_delay_seconds": 0.01,
            "resource_measurement_note": "Test resource note.",
        },
        "runs": [],
        "summary": [
            {
                "strategy": "sequential", "workers": 1, "runs": 2,
                "median_duration_seconds": 1.0, "mean_duration_seconds": 1.0,
                "speedup": 1.0, "efficiency": 1.0, "throughput": 10.0,
                "cpu_avg_percent": 12.0, "cpu_max_percent": 30.0,
                "memory_peak_mb": 50.0,
            },
            {
                "strategy": "asynchronous", "workers": 4, "runs": 2,
                "median_duration_seconds": 0.4, "mean_duration_seconds": 0.4,
                "speedup": 2.5, "efficiency": 0.625, "throughput": 25.0,
                "cpu_avg_percent": 20.0, "cpu_max_percent": 45.0,
                "memory_peak_mb": 60.0,
            },
        ],
    }


def test_report_generator_builds_insights():
    insights = build_insights(sample_report())
    assert any("25.00 pages/s" in item for item in insights)


def test_report_generator_renders_html_and_pdf():
    html = render_html(sample_report())
    pdf = render_pdf(sample_report())
    assert b"Benchmark Report" in html
    assert html.startswith(b"<!doctype html>")
    assert pdf.startswith(b"%PDF")


def test_report_generator_rejects_empty_summary():
    try:
        render_html({"summary": []})
    except ValueError:
        pass
    else:
        raise AssertionError("Expected ValueError")
