"""Performance page: compare benchmark history and execution models."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard.pages.common import benchmark_files, display_strategy, page_header, read_benchmark


def render() -> None:
    page_header("Performance", "Compara throughput, duração, speedup, estabilidade e recursos entre modelos de execução.")

    files = benchmark_files()
    valid = [(path, read_benchmark(path)) for path in files]
    valid = [(path, data) for path, data in valid if data is not None and data.get("summary")]
    if not valid:
        st.info("Ainda não existem benchmarks válidos. Executa uma experiência no Benchmark Lab.")
        return

    names = [path.name for path, _ in valid]
    selected_name = st.selectbox("Benchmark dataset", names)
    selected_path, data = next(item for item in valid if item[0].name == selected_name)
    summary = pd.DataFrame(data["summary"])
    if summary.empty:
        st.warning("O benchmark seleccionado não contém resultados agregados.")
        return

    summary["Model"] = summary["strategy"].map(display_strategy)
    meta = data.get("metadata", {})
    st.caption(f"{selected_path.name} · {meta.get('pages', '—')} páginas · {meta.get('repetitions', '—')} repetições · {meta.get('created_at', 'data desconhecida')}")

    best = summary.loc[summary["throughput"].idxmax()]
    fastest = summary.loc[summary["median_duration_seconds"].idxmin()]
    most_stable = summary.loc[summary["coefficient_variation_percent"].idxmin()] if "coefficient_variation_percent" in summary else None
    cols = st.columns(3)
    cols[0].metric("Highest throughput", f"{best['throughput']:.2f} pages/s", f"{best['Model']} · {int(best['workers'])} workers")
    cols[1].metric("Fastest median", f"{fastest['median_duration_seconds']:.4f}s", f"{fastest['Model']} · {int(fastest['workers'])} workers")
    if most_stable is not None:
        cols[2].metric("Lowest variation", f"{most_stable['coefficient_variation_percent']:.2f}%", f"{most_stable['Model']} · {int(most_stable['workers'])} workers")
    else:
        cols[2].metric("Configurations", len(summary))

    st.subheader("Throughput")
    fig = px.bar(summary, x="workers", y="throughput", color="Model", barmode="group", text_auto=".1f",
                 template="plotly_dark", labels={"workers": "Workers / concurrency", "throughput": "Pages per second"})
    fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
    st.plotly_chart(fig, use_container_width=True)

    left, right = st.columns(2)
    with left:
        st.subheader("Median duration")
        fig = px.line(summary, x="workers", y="median_duration_seconds", color="Model", markers=True,
                      template="plotly_dark", labels={"workers": "Workers / concurrency", "median_duration_seconds": "Median duration (s)"})
        fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig, use_container_width=True)
    with right:
        st.subheader("Peak process RAM")
        if "memory_peak_mb" in summary:
            fig = px.line(summary, x="workers", y="memory_peak_mb", color="Model", markers=True,
                          template="plotly_dark", labels={"workers": "Workers / concurrency", "memory_peak_mb": "Peak process RAM (MB)"})
            fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", yaxis_rangemode="tozero")
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Este benchmark não contém medições de memória.")

    if "cpu_avg_percent" in summary:
        st.subheader("Average CPU usage")
        fig = px.line(summary, x="workers", y="cpu_avg_percent", color="Model", markers=True,
                      template="plotly_dark", labels={"workers": "Workers / concurrency", "cpu_avg_percent": "Average CPU (%)"})
        fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", yaxis_rangemode="tozero")
        st.plotly_chart(fig, use_container_width=True)

    st.subheader("Aggregated results")
    display_columns = [column for column in ["Model", "workers", "runs", "average_pages", "mean_duration_seconds", "median_duration_seconds", "std_dev_duration_seconds", "coefficient_variation_percent", "speedup", "efficiency", "throughput", "memory_peak_mb"] if column in summary]
    st.dataframe(summary[display_columns], use_container_width=True, hide_index=True)
    st.caption(meta.get("resource_measurement_note", "CPU/RAM representam o processo medido pelo benchmark, não necessariamente apenas o crawler."))
