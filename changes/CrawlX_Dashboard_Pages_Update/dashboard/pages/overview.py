"""Overview page: live crawl history and latest benchmark snapshot."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard.pages.common import (
    benchmark_files,
    existing_database_paths,
    display_strategy,
    open_database,
    page_header,
    read_benchmark,
)


def render() -> None:
    page_header("Overview", "Visão geral da actividade do CrawlX, sessões recentes e desempenho dos modelos.")

    sessions = []
    total_persisted_pages = 0
    try:
        for db_path in existing_database_paths():
            with open_database(db_path) as database:
                for session in database.get_sessions():
                    session["database"] = db_path.name
                    sessions.append(session)
                total_persisted_pages += database.get_stats().get("total_pages", 0) or 0
        sessions.sort(key=lambda item: item.get("id", 0), reverse=True)
    except Exception as exc:
        st.error(f"Não foi possível consultar a base de dados: {exc}")

    reports = benchmark_files()
    latest = read_benchmark(reports[0]) if reports else None
    summary = latest.get("summary", []) if latest else []
    best = max(summary, key=lambda row: row.get("throughput", 0), default={})

    successful = sum(int(item.get("successful_pages") or 0) for item in sessions)
    failed = sum(int(item.get("failed_pages") or 0) for item in sessions)
    completed = sum(1 for item in sessions if item.get("status") == "completed")

    cols = st.columns(4)
    cols[0].metric("Crawl sessions", len(sessions))
    cols[1].metric("Successful pages", successful)
    cols[2].metric("Failed pages", failed)
    cols[3].metric("Benchmark reports", len(reports))

    st.subheader("Latest benchmark")
    if latest and summary:
        meta = latest.get("metadata", {})
        c1, c2, c3 = st.columns(3)
        c1.metric("Pages per run", meta.get("pages", "—"))
        c2.metric("Repetitions", meta.get("repetitions", "—"))
        c3.metric("Best throughput", f"{best.get('throughput', 0):.2f} pages/s")

        frame = pd.DataFrame(summary)
        if not frame.empty and {"workers", "throughput", "strategy"}.issubset(frame.columns):
            frame["Model"] = frame["strategy"].map(display_strategy)
            fig = px.line(
                frame, x="workers", y="throughput", color="Model", markers=True,
                template="plotly_dark",
                labels={"workers": "Workers / concurrency", "throughput": "Pages per second"},
            )
            fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
            st.plotly_chart(fig, use_container_width=True)
        st.caption(f"Fonte: {reports[0].name} · {meta.get('created_at', 'data desconhecida')}")
    else:
        st.info("Ainda não existem benchmarks. Executa uma experiência no Benchmark Lab para preencher esta secção.")

    st.subheader("Recent crawl sessions")
    if sessions:
        frame = pd.DataFrame(sessions[:10])
        if "strategy" in frame:
            frame["strategy"] = frame["strategy"].map(display_strategy)
        columns = [name for name in ["id", "database", "strategy", "status", "started_at", "duration", "processed_pages", "successful_pages", "failed_pages"] if name in frame]
        st.dataframe(frame[columns], use_container_width=True, hide_index=True)
    else:
        st.info("Ainda não existem sessões de crawling guardadas. Inicia um crawl em Live Crawler.")

    st.caption(f"Bases de dados: {total_persisted_pages} páginas persistidas · {completed} sessões concluídas.")
