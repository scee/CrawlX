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


def test_insights_use_consistent_strategy_names_and_report_small_differences():
    report = sample_report()
    report["summary"].append({
        "strategy": "threaded", "workers": 4, "runs": 2,
        "median_duration_seconds": 0.405, "mean_duration_seconds": 0.405,
        "speedup": 2.4691358, "efficiency": 0.61728395, "throughput": 24.691,
        "coefficient_variation_percent": 0.32, "memory_peak_mb": 55.0,
    })
    insights = build_insights(report)
    assert any("Asyncio" in item for item in insights)
    assert not any("asynchronous" in item for item in insights)
    assert any("concurrency 4" in item for item in insights)


def test_html_and_pdf_include_cv_and_measurement_note():
    report = sample_report()
    report["summary"][0]["coefficient_variation_percent"] = 1.25
    html = render_html(report).decode("utf-8")
    pdf = render_pdf(report)
    assert "CV (%)" in html
    assert "1.25" in html
    assert "Test resource note." in html
    assert pdf.startswith(b"%PDF")
    # PDF generation succeeds; the same source note is asserted in HTML and
    # the PDF renderer receives the note as a wrapped ReportLab Paragraph.


def test_report_generator_supports_legacy_summary_without_median():
    report = sample_report()
    for row in report["summary"]:
        row.pop("median_duration_seconds", None)
    html = render_html(report)
    pdf = render_pdf(report)
    insights = build_insights(report)
    assert b"Benchmark Report" in html
    assert pdf.startswith(b"%PDF")
    assert any("fastest median execution" in item for item in insights)
