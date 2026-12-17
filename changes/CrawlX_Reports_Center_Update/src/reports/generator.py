"""Generate human-readable HTML and PDF reports from benchmark JSON."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from io import BytesIO


STRATEGY_LABELS = {
    "sequential": "Sequential",
    "threaded": "Threaded",
    "asynchronous": "Asyncio",
}


def load_benchmark(source: str | Path | dict[str, Any]) -> dict[str, Any]:
    if isinstance(source, dict):
        data = source
    else:
        with Path(source).open("r", encoding="utf-8") as file:
            data = json.load(file)
    if not isinstance(data, dict) or not data.get("summary"):
        raise ValueError("The benchmark file must contain a non-empty summary.")
    return data


def build_insights(data: dict[str, Any]) -> list[str]:
    """Build deterministic findings from the selected benchmark summary."""
    summary = data["summary"]
    sequential = next((row for row in summary if row["strategy"] == "sequential"), None)
    if sequential is None:
        return ["No sequential baseline is available; speedup comparisons are limited."]

    duration = lambda row: float(row.get("median_duration_seconds", row.get("mean_duration_seconds", float("inf"))))
    best = max(summary, key=lambda row: float(row.get("throughput", 0)))
    fastest = min(summary, key=duration)
    insights = [
        f"The highest observed throughput was {best['throughput']:.2f} pages/s with "
        f"{STRATEGY_LABELS.get(best['strategy'], best['strategy'])} ({best['workers']} workers).",
        f"The fastest median execution was {duration(fastest):.4f}s using "
        f"{STRATEGY_LABELS.get(fastest['strategy'], fastest['strategy'])} ({fastest['workers']} workers).",
        f"That configuration achieved a {fastest['speedup']:.2f}x speedup over the sequential median.",
    ]

    resource_rows = [row for row in summary if row.get("memory_peak_mb") is not None]
    if resource_rows:
        lowest_memory = min(resource_rows, key=lambda row: float(row["memory_peak_mb"]))
        insights.append(
            f"The lowest recorded peak process memory was {lowest_memory['memory_peak_mb']:.1f} MB "
            f"({STRATEGY_LABELS.get(lowest_memory['strategy'], lowest_memory['strategy'])}, "
            f"{lowest_memory['workers']} workers)."
        )

    stable_rows = [row for row in summary if row.get("coefficient_variation_percent") is not None]
    if stable_rows:
        stable = min(stable_rows, key=lambda row: float(row["coefficient_variation_percent"]))
        insights.append(
            f"The most consistent configuration was {STRATEGY_LABELS.get(stable['strategy'], stable['strategy'])} "
            f"with {stable['workers']} {'worker' if stable['workers'] == 1 else 'workers'} (coefficient of variation "
            f"{stable['coefficient_variation_percent']:.2f}%)."
        )

    threaded = {row["workers"]: row for row in summary if row["strategy"] == "threaded"}
    asynchronous = {row["workers"]: row for row in summary if row["strategy"] == "asynchronous"}
    for concurrency in sorted(threaded.keys() & asynchronous.keys()):
        threaded_time = duration(threaded[concurrency])
        async_time = duration(asynchronous[concurrency])
        if threaded_time <= 0 or async_time <= 0:
            continue
        difference = abs(threaded_time - async_time) / threaded_time * 100
        faster = "Asyncio" if async_time < threaded_time else "Threaded"
        if difference < 0.5:
            insights.append(f"At concurrency {concurrency}, Threaded and Asyncio had effectively equal median duration ({difference:.2f}% difference; below the 0.5% reporting threshold).")
        else:
            insights.append(
                f"At concurrency {concurrency}, {faster} was {difference:.1f}% faster by median duration "
                "than the alternative model (difference calculated relative to Threaded)."
            )
    return insights


def render_html(source: str | Path | dict[str, Any]) -> bytes:
    data = load_benchmark(source)
    metadata = data.get("metadata", {})
    rows = data["summary"]
    headers = ["Strategy", "Workers", "Median (s)", "Speedup", "Efficiency", "Pages/s", "CV (%)", "CPU avg %", "CPU max %", "Peak RAM (MB)"]
    body_rows = []
    for row in rows:
        body_rows.append("<tr>" + "".join([
            f"<td>{html.escape(STRATEGY_LABELS.get(row['strategy'], row['strategy']))}</td>",
            f"<td>{row['workers']}</td>",
            f"<td>{row.get('median_duration_seconds', row.get('mean_duration_seconds', 0)):.4f}</td>",
            f"<td>{row['speedup']:.2f}x</td>",
            f"<td>{row['efficiency'] * 100:.1f}%</td>",
            f"<td>{row['throughput']:.2f}</td>",
            f"<td>{row.get('coefficient_variation_percent', 0):.2f}</td>",
            f"<td>{row.get('cpu_avg_percent', 0):.1f}</td>",
            f"<td>{row.get('cpu_max_percent', 0):.1f}</td>",
            f"<td>{row.get('memory_peak_mb', 0):.1f}</td>",
        ]) + "</tr>")

    insights = "".join(f"<li>{html.escape(item)}</li>" for item in build_insights(data))
    created = html.escape(str(metadata.get("created_at", "Not specified")))
    resource_note = html.escape(str(metadata.get("resource_measurement_note", "Resource figures refer to the measured benchmark process.")))
    page_count = metadata.get("pages", "—")
    repetitions = metadata.get("repetitions", "—")
    delay = metadata.get("artificial_page_delay_seconds", "—")

    document = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>CrawlX Benchmark Report</title><style>
:root{{--bg:#0b1017;--panel:#121b26;--line:#253446;--text:#e8eef5;--muted:#91a2b5;--cyan:#00c2d8}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--text);font:15px/1.6 -apple-system,BlinkMacSystemFont,Segoe UI,sans-serif}}
main{{max-width:1100px;margin:48px auto;padding:0 24px}}.eyebrow{{color:var(--cyan);letter-spacing:.18em;text-transform:uppercase;font-size:12px;font-weight:700}}
h1{{font-size:38px;line-height:1.1;margin:10px 0}}p,.muted{{color:var(--muted)}}.grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin:28px 0}}
.card{{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:18px}}.value{{font-size:25px;font-weight:700}}
table{{min-width:1050px;width:100%;border-collapse:collapse;background:var(--panel);border:1px solid var(--line);border-radius:12px;overflow:hidden}}
th,td{{padding:12px 10px;text-align:left;border-bottom:1px solid var(--line);white-space:nowrap}}th{{color:var(--cyan);font-size:12px;text-transform:uppercase;letter-spacing:.06em}}
section{{margin-top:34px}}.table-wrap{{max-width:100%;overflow-x:auto;border-radius:12px}}li{{margin:8px 0}}.note{{border-left:3px solid var(--cyan);padding:12px 16px;background:var(--panel);color:var(--muted)}}
@media(max-width:750px){{.grid{{grid-template-columns:1fr}}main{{margin:24px auto}}h1{{font-size:30px}}.table-wrap{{overflow-x:auto}}}}
</style></head><body><main>
<div class="eyebrow">CrawlX / Performance Lab</div><h1>Benchmark Report</h1><p>Generated {created}</p>
<div class="grid"><div class="card"><div class="muted">Pages per run</div><div class="value">{page_count}</div></div>
<div class="card"><div class="muted">Repetitions</div><div class="value">{repetitions}</div></div>
<div class="card"><div class="muted">Artificial latency</div><div class="value">{delay}s</div></div></div>
<section><h2>Performance comparison</h2><div class="table-wrap"><table><thead><tr>{''.join(f'<th>{h}</th>' for h in headers)}</tr></thead><tbody>{''.join(body_rows)}</tbody></table></div></section>
<section><h2>Automatic findings</h2><ul>{insights}</ul></section>
<section><h2>Measurement notes</h2><div class="note">{resource_note}</div></section>
</main></body></html>"""
    return document.encode("utf-8")


def render_pdf(source: str | Path | dict[str, Any]) -> bytes:
    data = load_benchmark(source)
    metadata = data.get("metadata", {})
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer, pagesize=landscape(A4), rightMargin=14 * mm,
        leftMargin=14 * mm, topMargin=14 * mm, bottomMargin=14 * mm,
    )
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="SmallNote", parent=styles["BodyText"], fontSize=8, leading=11, textColor=colors.HexColor("#526273")))
    story = [
        Paragraph("CRAWLX / PERFORMANCE LAB", styles["Kicker"] if "Kicker" in styles else styles["Heading3"]),
        Paragraph("Benchmark Report", styles["Title"]),
        Paragraph(f"Generated: {metadata.get('created_at', 'Not specified')}", styles["BodyText"]),
        Spacer(1, 8 * mm),
    ]
    table_data = [["Strategy", "Workers", "Runs", "Median (s)", "Mean (s)", "Speedup", "Efficiency", "Pages/s", "CV %", "CPU avg %", "CPU max %", "Peak RAM MB"]]
    for row in data["summary"]:
        table_data.append([
            STRATEGY_LABELS.get(row["strategy"], row["strategy"]), row["workers"], row["runs"],
            f"{row.get('median_duration_seconds', row.get('mean_duration_seconds', 0)):.4f}", f"{row['mean_duration_seconds']:.4f}",
            f"{row['speedup']:.2f}x", f"{row['efficiency'] * 100:.1f}%", f"{row['throughput']:.2f}",
            f"{row.get('coefficient_variation_percent', 0):.2f}",
            f"{row.get('cpu_avg_percent', 0):.1f}", f"{row.get('cpu_max_percent', 0):.1f}",
            f"{row.get('memory_peak_mb', 0):.1f}",
        ])
    table = Table(table_data, repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#102331")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("GRID", (0, 0), (-1, -1), .35, colors.HexColor("#D5DEE7")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F5F8")]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.extend([Paragraph("Results", styles["Heading2"]), table, Spacer(1, 7 * mm), Paragraph("Automatic findings", styles["Heading2"])])
    for insight in build_insights(data):
        story.append(Paragraph(f"• {insight}", styles["BodyText"]))
    story.extend([
        Spacer(1, 5 * mm), Paragraph("Measurement notes", styles["Heading2"]),
        Paragraph(html.escape(str(metadata.get("resource_measurement_note", "Resource figures refer to the measured benchmark process."))), styles["SmallNote"]),
        Spacer(1, 3 * mm),
        Paragraph(f"Configuration: {metadata.get('pages', '—')} pages; {metadata.get('repetitions', '—')} repetitions; "
                  f"artificial latency {metadata.get('artificial_page_delay_seconds', '—')} seconds.", styles["SmallNote"]),
    ])
    document.build(story)
    return buffer.getvalue()
