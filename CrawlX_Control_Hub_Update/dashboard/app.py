"""CrawlX Control Hub — Streamlit interface."""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

import pandas as pd
import plotly.express as px
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.benchmarks.runner import BenchmarkRunner
from src.monitoring import ResourceMonitor
from src.reports.generator import render_html, render_pdf
from src.strategies.sequential import SequentialCrawler
from src.strategies.threaded import ThreadedCrawler
from src.strategies.asynchronous import AsyncCrawler

REPORT_DIR = ROOT / "reports" / "benchmarks"
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "crawlx_dashboard.db"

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
        ["Overview", "Crawler Control", "Benchmark Lab", "Reports Center"],
        label_visibility="collapsed",
    )
    st.divider()
    st.caption("SYSTEM STATUS")
    st.markdown("<span style='color:#00c2d8'>●</span> Local instance", unsafe_allow_html=True)
    st.caption(f"Python {sys.version.split()[0]} · {datetime.now().astimezone().strftime('%H:%M')}")


if page == "Overview":
    header("Overview", "A single workspace to crawl, benchmark and understand execution behaviour.")
    reports = load_reports()
    latest = None
    if reports:
        try:
            latest = json.loads(reports[0].read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            latest = None

    if latest:
        summary = latest.get("summary", [])
        best = max(summary, key=lambda row: row.get("throughput", 0), default={})
        best_speedup = max(summary, key=lambda row: row.get("speedup", 0), default={})
        cols = st.columns(4)
        with cols[0]: metric_card("Benchmark runs", str(len(latest.get("runs", []))), "Latest experiment")
        with cols[1]: metric_card("Pages / run", str(latest.get("metadata", {}).get("pages", "—")), "Synthetic workload")
        with cols[2]: metric_card("Best throughput", f"{best.get('throughput', 0):.1f} p/s", f"{best.get('strategy', '—')} · {best.get('workers', '—')} workers")
        with cols[3]: metric_card("Best speedup", f"{best_speedup.get('speedup', 0):.2f}×", f"{best_speedup.get('strategy', '—')} · {best_speedup.get('workers', '—')} workers")
        st.subheader("Latest benchmark snapshot")
        df = pd.DataFrame(summary)
        if not df.empty:
            df["strategy"] = df["strategy"].map({"sequential":"Sequential", "threaded":"Threaded", "asynchronous":"Asyncio"})
            fig = px.line(df, x="workers", y="throughput", color="strategy", markers=True,
                          template="plotly_dark", labels={"workers":"Workers / concurrency", "throughput":"Pages per second", "strategy":"Execution model"})
            fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", margin=dict(l=10,r=10,t=25,b=10))
            st.plotly_chart(fig, use_container_width=True)
    else:
        cols = st.columns(3)
        with cols[0]: metric_card("Execution models", "03", "Sequential · Threaded · Asyncio")
        with cols[1]: metric_card("Benchmark history", "0", "No reports yet")
        with cols[2]: metric_card("Workspace", "Ready", "Configure your first run")
        st.info("Ainda não existem benchmarks guardados. Abre o Benchmark Lab para iniciar a primeira experiência.")

    st.subheader("Workspace modules")
    cards = st.columns(3)
    with cards[0]:
        st.markdown("**01 / Crawler Control**")
        st.caption("Define URLs, limites, estratégia e concorrência para crawls reais.")
    with cards[1]:
        st.markdown("**02 / Benchmark Lab**")
        st.caption("Compara modelos de execução com uma carga local controlada.")
    with cards[2]:
        st.markdown("**03 / Reports Center**")
        st.caption("Consulta resultados e exporta relatórios PDF, HTML, JSON e CSV.")


elif page == "Crawler Control":
    header("Crawler Control", "Configura uma sessão de crawling sem mexer no núcleo do CrawlX.")
    with st.form("crawler_form"):
        urls_text = st.text_area("Seed URLs (uma por linha)", placeholder="https://example.com", height=100)
        c1, c2, c3 = st.columns(3)
        strategy_label = c1.selectbox("Execution model", ["Sequential", "Threaded", "Asyncio"])
        workers = c2.number_input("Workers / concurrency", min_value=1, max_value=128, value=8, step=1)
        max_pages = c3.number_input("Maximum pages", min_value=1, max_value=10000, value=30, step=1)
        c4, c5, c6 = st.columns(3)
        max_depth = c4.number_input("Maximum depth", min_value=0, max_value=20, value=2, step=1)
        timeout = c5.number_input("Timeout (seconds)", min_value=1, max_value=120, value=10, step=1)
        delay = c6.number_input("Request delay (seconds)", min_value=0.0, max_value=30.0, value=1.0, step=0.1)
        submitted = st.form_submit_button("▶  Start crawl", use_container_width=True)

    if submitted:
        seeds = [line.strip() for line in urls_text.splitlines() if line.strip()]
        if not seeds:
            st.error("Adiciona pelo menos um URL.")
        elif any(urlsplit(url).scheme not in {"http", "https"} or not urlsplit(url).netloc for url in seeds):
            st.error("Todos os URLs devem usar HTTP ou HTTPS e incluir um domínio válido.")
        else:
            domains = sorted({urlsplit(url).hostname for url in seeds if urlsplit(url).hostname})
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            common = dict(max_pages=int(max_pages), max_depth=int(max_depth), allowed_domains=domains,
                          db_path=str(DB_PATH), timeout=int(timeout), request_delay=float(delay))
            if strategy_label == "Sequential":
                crawler = SequentialCrawler(**common)
            elif strategy_label == "Threaded":
                crawler = ThreadedCrawler(max_workers=int(workers), **common)
            else:
                crawler = AsyncCrawler(max_concurrency=int(workers), **common)
            monitor = ResourceMonitor().start()
            started = datetime.now().astimezone()
            try:
                with st.spinner(f"CrawlX is crawling {len(seeds)} seed URL(s)…"):
                    stats = crawler.run(seeds)
                resources = monitor.stop()
                elapsed = (datetime.now().astimezone() - started).total_seconds()
                st.session_state["last_crawl"] = {"stats": stats, "resources": resources, "duration": elapsed, "strategy": strategy_label, "seeds": seeds}
                st.success("Crawl concluído.")
            except Exception as exc:
                monitor.stop()
                st.exception(exc)

    result = st.session_state.get("last_crawl")
    if result:
        st.subheader("Latest crawl result")
        stats, resources = result["stats"], result["resources"]
        cols = st.columns(4)
        cols[0].metric("Successful pages", stats.get("successful_pages", 0))
        cols[1].metric("Failed pages", stats.get("failed_pages", 0))
        cols[2].metric("Duration", f"{result['duration']:.2f}s")
        cols[3].metric("Peak RAM", f"{resources['memory_peak_mb']:.1f} MB")
        cols2 = st.columns(3)
        cols2[0].metric("CPU average", f"{resources['cpu_avg_percent']:.1f}%")
        cols2[1].metric("CPU max", f"{resources['cpu_max_percent']:.1f}%")
        cols2[2].metric("CPU time", f"{resources['cpu_time_seconds']:.3f}s")
        st.json({"strategy": result["strategy"], "seeds": result["seeds"], **stats, "resources": resources})
        st.caption("A monitorização de um crawl real mede o processo Streamlit e o crawler em conjunto.")


elif page == "Benchmark Lab":
    header("Benchmark Lab", "Executa experiências reproduzíveis e compara os modelos de execução.")
    with st.form("benchmark_form"):
        c1, c2, c3 = st.columns(3)
        pages = c1.number_input("Pages per run", min_value=2, max_value=500, value=30, step=1)
        repetitions = c2.number_input("Repetitions", min_value=1, max_value=30, value=5, step=1)
        delay = c3.number_input("Artificial latency (s)", min_value=0.0, max_value=2.0, value=0.05, step=0.01)
        selected = st.multiselect("Execution models", ["Threaded", "Asyncio"], default=["Threaded", "Asyncio"])
        worker_text = st.text_input("Worker / concurrency levels", value="2,4,8,16", help="Valores separados por vírgulas.")
        run_benchmark = st.form_submit_button("▶  Run benchmark", use_container_width=True)

    if run_benchmark:
        try:
            worker_values = tuple(dict.fromkeys(int(value.strip()) for value in worker_text.split(",") if value.strip()))
            if not worker_values or any(value <= 0 for value in worker_values):
                raise ValueError("Indica pelo menos um número de workers positivo.")
            strategies = tuple(("threaded" if item == "Threaded" else "asynchronous") for item in selected)
            if not strategies:
                strategies = ("sequential",)
            runner = BenchmarkRunner(pages=int(pages), repetitions=int(repetitions), workers=worker_values,
                                     page_delay=float(delay), strategies=strategies)
            progress = st.progress(0, text="A preparar benchmark…")
            with st.spinner("Benchmark em execução. Isto pode demorar alguns minutos…"):
                result = runner.run()
            st.session_state["last_benchmark"] = result
            progress.progress(100, text="Benchmark concluído")
            st.success("Benchmark concluído e relatórios JSON/CSV guardados.")
        except Exception as exc:
            st.error(str(exc))

    benchmark = st.session_state.get("last_benchmark")
    if benchmark:
        summary = pd.DataFrame(benchmark["summary"])
        st.subheader("Results")
        display = summary.copy()
        display["strategy"] = display["strategy"].map({"sequential":"Sequential", "threaded":"Threaded", "asynchronous":"Asyncio"})
        st.dataframe(display, use_container_width=True, hide_index=True)
        left, right = st.columns(2)
        with left:
            fig = px.bar(display, x="workers", y="throughput", color="strategy", barmode="group", template="plotly_dark",
                         labels={"workers":"Workers / concurrency", "throughput":"Pages per second", "strategy":"Model"})
            fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
            st.plotly_chart(fig, use_container_width=True)
        with right:
            fig = px.line(display, x="workers", y="memory_peak_mb", color="strategy", markers=True, template="plotly_dark",
                          labels={"workers":"Workers / concurrency", "memory_peak_mb":"Peak process RAM (MB)", "strategy":"Model"})
            fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
            st.plotly_chart(fig, use_container_width=True)
        st.caption("CPU/RAM representam o processo completo do benchmark, incluindo o servidor HTTP local; não são medições isoladas do crawler.")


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
            st.dataframe(summary, use_container_width=True, hide_index=True)
            html_bytes = render_html(report_data)
            pdf_bytes = render_pdf(report_data)
            json_bytes = selected_report.read_bytes()
            csv_path = selected_report.with_suffix(".csv")
            col1, col2, col3, col4 = st.columns(4)
            col1.download_button("↓ PDF report", pdf_bytes, file_name=f"{selected_report.stem}.pdf", mime="application/pdf", use_container_width=True)
            col2.download_button("↓ HTML report", html_bytes, file_name=f"{selected_report.stem}.html", mime="text/html", use_container_width=True)
            col3.download_button("↓ JSON data", json_bytes, file_name=selected_report.name, mime="application/json", use_container_width=True)
            if csv_path.exists():
                col4.download_button("↓ CSV summary", csv_path.read_bytes(), file_name=csv_path.name, mime="text/csv", use_container_width=True)
            st.subheader("Automatic interpretation")
            from src.reports.generator import build_insights
            for insight in build_insights(report_data):
                st.markdown(f"- {insight}")
            with st.expander("Measurement methodology"):
                st.write(metadata.get("resource_measurement_note", "Resource figures refer to the measured benchmark process."))
        except (OSError, json.JSONDecodeError, KeyError, ValueError) as exc:
            st.error(f"Não foi possível abrir este relatório: {exc}")
