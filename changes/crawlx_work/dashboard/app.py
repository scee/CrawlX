"""CrawlX Control Hub — Streamlit interface."""

from __future__ import annotations

import csv
import io
import json
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.benchmarks.runner import BenchmarkRunner
from src.benchmarks.real_world import RealWorldBenchmarkRunner
from src.reports.generator import render_html, render_pdf
from dashboard.views import overview, live_crawler, performance, results
from dashboard.views.common import DATABASE_CANDIDATES

REPORT_DIR = ROOT / "reports" / "benchmarks"

st.set_page_config(
    page_title="CrawlX Control Hub",
    page_icon="🕸️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Manrope:wght@400;500;600;700;800&display=swap');
:root { --cx-bg:#0a0f15; --cx-panel:#111a24; --cx-panel2:#172330; --cx-line:#263747; --cx-text:#e8f0f5; --cx-muted:#8fa3b5; --cx-cyan:#00c2d8; }
.stApp { background:var(--cx-bg); color:var(--cx-text); font-family:'Manrope',sans-serif; }
[data-testid="stSidebar"] { background:#0d151e; border-right:1px solid var(--cx-line); }
[data-testid="stSidebar"] * { color:var(--cx-text); }
.block-container { padding-top:2.2rem; max-width:1500px; }
.cx-kicker { color:var(--cx-cyan); font:500 11px 'DM Mono',monospace; letter-spacing:.2em; text-transform:uppercase; }
.cx-title { font-size:2.2rem; font-weight:800; letter-spacing:-.06em; margin:.2rem 0 .4rem; }
.cx-sub { color:var(--cx-muted); margin-bottom:1.7rem; }
.cx-card { background:linear-gradient(145deg,#14202c,#101821); border:1px solid var(--cx-line); border-radius:15px; padding:18px 20px; min-height:110px; }
.cx-label { color:var(--cx-muted); font:11px 'DM Mono',monospace; letter-spacing:.12em; text-transform:uppercase; }
.cx-value { color:var(--cx-text); font-size:1.8rem; font-weight:800; margin-top:8px; }
.cx-small { color:var(--cx-muted); font-size:12px; margin-top:3px; }
div[data-testid="stMetric"] { background:#111a24; border:1px solid var(--cx-line); border-radius:13px; padding:15px 17px; }
.stButton>button, .stDownloadButton>button { border-radius:9px; border:1px solid #087f91; background:#00aabe; color:#06151a; font-weight:800; min-height:42px; }
.stButton>button:hover, .stDownloadButton>button:hover { background:#4bd7e5; color:#06151a; border-color:#4bd7e5; }
hr { border-color:var(--cx-line); }
h1,h2,h3 { letter-spacing:-.04em; }
[data-testid="stDataFrame"] { border:1px solid var(--cx-line); border-radius:10px; }
</style>
""", unsafe_allow_html=True)


def header(section: str, subtitle: str) -> None:
    st.markdown('<div class="cx-kicker">CRAWLX / CONTROL HUB</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="cx-title">{section}</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="cx-sub">{subtitle}</div>', unsafe_allow_html=True)


def metric_card(label: str, value: str, note: str = "") -> None:
    st.markdown(
        f'<div class="cx-card"><div class="cx-label">{label}</div>'
        f'<div class="cx-value">{value}</div><div class="cx-small">{note}</div></div>',
        unsafe_allow_html=True,
    )


def load_reports() -> list[Path]:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    return sorted(REPORT_DIR.glob("benchmark_*.json"), key=lambda path: path.stat().st_mtime, reverse=True)


with st.sidebar:
    st.markdown("## 🕸️ CrawlX")
    st.caption("CONCURRENT WEB CRAWLING")
    page = st.radio(
        "WORKSPACE",
        ["Overview", "Live Crawler", "Benchmark Lab", "Performance", "Results", "Reports Center"],
        label_visibility="collapsed",
    )
    st.divider()
    st.caption("SYSTEM STATUS")
    st.markdown("<span style='color:#00c2d8'>●</span> Local instance", unsafe_allow_html=True)
    st.caption(f"Python {sys.version.split()[0]} · {datetime.now().astimezone().strftime('%H:%M')}")


if page == "Overview":
    overview.render()

elif page == "Live Crawler":
    live_crawler.render()

elif page == "Benchmark Lab":
    header("Benchmark Lab", "Compara os modelos de execução em ambiente controlado ou em websites reais.")
    benchmark_mode = st.radio(
        "Benchmark mode",
        ["Controlled Benchmark", "Real-world Benchmark"],
        horizontal=True,
        help="Controlled usa o servidor HTTP sintético. Real-world utiliza websites externos.",
    )

    if benchmark_mode == "Controlled Benchmark":
        with st.form("benchmark_form"):
            c1, c2, c3 = st.columns(3)
            pages = c1.number_input("Pages per run", min_value=2, max_value=500, value=30, step=1)
            repetitions = c2.number_input("Repetitions", min_value=1, max_value=30, value=5, step=1)
            delay = c3.number_input("Artificial latency (s)", min_value=0.0, max_value=2.0, value=0.05, step=0.01)
            selected = st.multiselect("Execution models", ["Threaded", "Asyncio"], default=["Threaded", "Asyncio"])
            worker_text = st.text_input("Worker / concurrency levels", value="2,4,8,16", help="Valores separados por vírgulas.")
            run_benchmark = st.form_submit_button("▶  Run controlled benchmark", use_container_width=True)

        if run_benchmark:
            try:
                worker_values = tuple(dict.fromkeys(int(value.strip()) for value in worker_text.split(",") if value.strip()))
                if not worker_values or any(value <= 0 for value in worker_values):
                    raise ValueError("Indica pelo menos um número de workers positivo.")
                strategies = tuple(("threaded" if item == "Threaded" else "asynchronous") for item in selected)
                if not strategies:
                    strategies = ("threaded", "asynchronous")
                runner = BenchmarkRunner(pages=int(pages), repetitions=int(repetitions), workers=worker_values,
                                         page_delay=float(delay), strategies=strategies)
                progress = st.progress(0, text="A preparar benchmark controlado…")
                with st.spinner("Benchmark em execução…"):
                    result = runner.run()
                st.session_state["last_benchmark"] = result
                progress.progress(100, text="Benchmark concluído")
                st.success("Benchmark controlado concluído. Relatórios JSON/CSV/PDF/HTML guardados.")
            except Exception as exc:
                st.error(str(exc))

    else:
        session_options = []
        for db_path in DATABASE_CANDIDATES:
            if db_path.is_file():
                try:
                    from src.storage.database import Database
                    with Database(str(db_path)) as database:
                        for session in database.get_sessions():
                            try:
                                seeds = json.loads(session.get("seed_urls") or "[]")
                            except (TypeError, json.JSONDecodeError):
                                seeds = []
                            if seeds:
                                session_options.append({"db": db_path, "session": session, "seeds": seeds})
                except Exception:
                    continue
        session_options.sort(key=lambda item: item["session"].get("id", 0), reverse=True)

        with st.form("real_world_benchmark_form"):
            source = st.radio("Seed URL source", ["Enter URLs", "Import Live Crawler session"], horizontal=True)
            imported_seeds = []
            if source == "Import Live Crawler session":
                if session_options:
                    selected_index = st.selectbox(
                        "Previous crawl session",
                        range(len(session_options)),
                        format_func=lambda i: f"Session #{session_options[i]['session']['id']} · {session_options[i]['session']['strategy']} · {len(session_options[i]['seeds'])} seed(s) · {session_options[i]['session']['started_at']}",
                    )
                    imported_seeds = session_options[selected_index]["seeds"]
                    st.caption("Seed URLs importados. O benchmark volta a executar os modelos; não reutiliza resultados do crawl anterior.")
                else:
                    st.warning("Não foram encontradas sessões com seed URLs nas bases de dados do CrawlX.")
            urls_text = st.text_area(
                "Seed URLs — um por linha",
                value="\n".join(imported_seeds) if source == "Import Live Crawler session" else "",
                placeholder="https://example.com\nhttps://www.example.org",
                height=120,
                disabled=(source == "Import Live Crawler session"),
            )
            c1, c2, c3 = st.columns(3)
            max_pages = c1.number_input("Maximum pages per run", min_value=1, max_value=1000, value=30, step=1)
            max_depth = c2.number_input("Maximum depth", min_value=0, max_value=20, value=2, step=1)
            repetitions = c3.number_input("Repetitions", min_value=1, max_value=10, value=3, step=1)
            selected = st.multiselect("Execution models", ["Threaded", "Asyncio"], default=["Threaded", "Asyncio"])
            c4, c5, c6 = st.columns(3)
            worker_text = c4.text_input("Worker / concurrency levels", value="2,4,8")
            timeout = c5.number_input("Timeout (seconds)", min_value=2, max_value=120, value=15, step=1)
            request_delay = c6.number_input("Per-domain request delay (s)", min_value=0.5, max_value=30.0, value=1.0, step=0.5,
                                            help="Intervalo mínimo entre pedidos ao mesmo domínio. Mantém um valor respeitador das políticas dos sites.")
            run_real = st.form_submit_button("▶  Run real-world benchmark", use_container_width=True)

        if run_real:
            try:
                seeds = imported_seeds if source == "Import Live Crawler session" else [line.strip() for line in urls_text.splitlines() if line.strip()]
                if not seeds:
                    raise ValueError("Adiciona ou importa pelo menos um seed URL.")
                worker_values = tuple(dict.fromkeys(int(value.strip()) for value in worker_text.split(",") if value.strip()))
                if not worker_values or any(value <= 0 for value in worker_values):
                    raise ValueError("Indica níveis de concorrência positivos.")
                strategies = tuple("threaded" if item == "Threaded" else "asynchronous" for item in selected)
                if not strategies:
                    raise ValueError("Selecciona pelo menos Threaded ou Asyncio. Sequential é sempre incluído como baseline.")
                runner = RealWorldBenchmarkRunner(
                    seed_urls=seeds, max_pages=int(max_pages), max_depth=int(max_depth),
                    repetitions=int(repetitions), workers=worker_values, strategies=strategies,
                    timeout=int(timeout), request_delay=float(request_delay), output_dir=REPORT_DIR,
                )
                total = int(repetitions) * (1 + len(strategies) * len(worker_values))
                progress = st.progress(0, text=f"A preparar {total} execuções reais…")
                with st.spinner("Benchmark real em execução. Os modelos são executados um de cada vez; isto pode demorar."):
                    result = runner.run()
                st.session_state["last_benchmark"] = result
                progress.progress(100, text="Benchmark real concluído")
                st.success("Benchmark real concluído. Resultados guardados em JSON, CSV, PDF e HTML.")
            except Exception as exc:
                st.error(str(exc))

    benchmark = st.session_state.get("last_benchmark")
    if benchmark:
        summary = pd.DataFrame(benchmark["summary"])
        st.subheader("Latest benchmark results")
        display = summary.copy()
        display["strategy"] = display["strategy"].map({"sequential":"Sequential", "threaded":"Threaded", "asynchronous":"Asyncio"})
        st.dataframe(display, use_container_width=True, hide_index=True)
        left, right = st.columns(2)
        with left:
            fig = px.bar(display, x="workers", y="throughput", color="strategy", barmode="group", template="plotly_dark",
                         labels={"workers":"Workers / concurrency", "throughput":"Successful pages per second", "strategy":"Model"})
            fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
            st.plotly_chart(fig, use_container_width=True)
        with right:
            if "memory_peak_mb" in display.columns:
                fig = px.line(display, x="workers", y="memory_peak_mb", color="strategy", markers=True, template="plotly_dark",
                              labels={"workers":"Workers / concurrency", "memory_peak_mb":"Peak process RAM (MB)", "strategy":"Model"})
                fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
                st.plotly_chart(fig, use_container_width=True)
        metadata_path = benchmark.get("json_path")
        if metadata_path and Path(metadata_path).exists():
            st.caption(f"Report: {Path(metadata_path).name}")
        st.caption("Resource measurements sample the benchmark Python process. For real-world runs, CPU/RAM may include Streamlit and are not crawler-only measurements.")

elif page == "Performance":
    performance.render()

elif page == "Results":
    results.render()


elif page == "Reports Center":
    header("Reports Center", "Transforma os resultados dos benchmarks em relatórios prontos para análise e apresentação.")
    reports = load_reports()
    if not reports:
        st.info("Ainda não há relatórios. Executa primeiro uma experiência no Benchmark Lab.")
    else:
        selected_report = st.selectbox("Select benchmark", reports, format_func=lambda path: path.name)
        try:
            report_data = json.loads(selected_report.read_text(encoding="utf-8"))
            metadata = report_data.get("metadata", {})
            st.caption(f"Created: {metadata.get('created_at', '—')} · {metadata.get('pages', '—')} pages · {metadata.get('repetitions', '—')} repetitions")
            summary = pd.DataFrame(report_data.get("summary", []))
            if summary.empty:
                st.warning("O benchmark seleccionado não contém resultados agregados.")
                st.stop()

            from src.reports.generator import STRATEGY_LABELS, build_insights
            display = summary.copy()
            display["strategy"] = display["strategy"].map(
                lambda value: STRATEGY_LABELS.get(value, value)
            )
            preferred_columns = [
                "strategy", "workers", "runs", "median_duration_seconds",
                "mean_duration_seconds", "speedup", "efficiency", "throughput",
                "coefficient_variation_percent", "cpu_avg_percent", "cpu_max_percent",
                "memory_avg_mb", "memory_peak_mb",
            ]
            display = display[[column for column in preferred_columns if column in display.columns]]
            st.subheader("Benchmark results")
            st.caption("Tabela completa — desliza horizontalmente para consultar todas as métricas.")
            column_config = {
                "strategy": st.column_config.TextColumn("Strategy", width="small"),
                "workers": st.column_config.NumberColumn("Workers", format="%d", width="small"),
                "runs": st.column_config.NumberColumn("Runs", format="%d", width="small"),
                "median_duration_seconds": st.column_config.NumberColumn("Median (s)", format="%.4f"),
                "mean_duration_seconds": st.column_config.NumberColumn("Mean (s)", format="%.4f"),
                "speedup": st.column_config.NumberColumn("Speedup", format="%.2fx"),
                "efficiency": st.column_config.NumberColumn("Efficiency", format="%.1f%%"),
                "throughput": st.column_config.NumberColumn("Pages/s", format="%.2f"),
                "coefficient_variation_percent": st.column_config.NumberColumn("CV (%)", format="%.2f%%"),
                "cpu_avg_percent": st.column_config.NumberColumn("CPU avg (%)", format="%.1f%%"),
                "cpu_max_percent": st.column_config.NumberColumn("CPU max (%)", format="%.1f%%"),
                "memory_avg_mb": st.column_config.NumberColumn("RAM avg (MB)", format="%.1f"),
                "memory_peak_mb": st.column_config.NumberColumn("Peak RAM (MB)", format="%.1f"),
            }
            st.dataframe(
                display,
                width="stretch",
                hide_index=True,
                height=min(520, 42 + 38 * len(display)),
                column_config=column_config,
            )

            html_bytes = render_html(report_data)
            pdf_bytes = render_pdf(report_data)
            json_bytes = selected_report.read_bytes()
            csv_path = selected_report.with_suffix(".csv")
            if csv_path.exists():
                csv_bytes = csv_path.read_bytes()
            else:
                csv_buffer = io.StringIO(newline="")
                writer = csv.DictWriter(csv_buffer, fieldnames=list(summary.columns))
                writer.writeheader()
                writer.writerows(summary.to_dict(orient="records"))
                csv_bytes = csv_buffer.getvalue().encode("utf-8-sig")

            st.subheader("Export selected benchmark")
            col1, col2, col3, col4 = st.columns(4)
            col1.download_button("↓ PDF report", pdf_bytes, file_name=f"{selected_report.stem}.pdf", mime="application/pdf", use_container_width=True)
            col2.download_button("↓ HTML report", html_bytes, file_name=f"{selected_report.stem}.html", mime="text/html", use_container_width=True)
            col3.download_button("↓ JSON data", json_bytes, file_name=selected_report.name, mime="application/json", use_container_width=True)
            col4.download_button("↓ CSV summary", csv_bytes, file_name=f"{selected_report.stem}.csv", mime="text/csv", use_container_width=True)

            st.subheader("Automatic interpretation")
            for insight in build_insights(report_data):
                st.markdown(f"- {insight}")

            with st.expander("Measurement methodology", expanded=True):
                st.info(metadata.get(
                    "resource_measurement_note",
                    "Resource figures refer to the measured benchmark process.",
                ))
        except (OSError, json.JSONDecodeError, KeyError, ValueError) as exc:
            st.error(f"Não foi possível abrir este relatório: {exc}")
