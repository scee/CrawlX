"""Live Crawler page: configure and execute real crawl sessions."""

from __future__ import annotations

from datetime import datetime
from urllib.parse import urlsplit

import streamlit as st

from dashboard.pages.common import DB_PATH, DATA_DIR, page_header
from src.monitoring import ResourceMonitor
from src.strategies.asynchronous import AsyncCrawler
from src.strategies.sequential import SequentialCrawler
from src.strategies.threaded import ThreadedCrawler


def _valid_seeds(raw: str) -> tuple[list[str], str | None]:
    seeds = [line.strip() for line in raw.splitlines() if line.strip()]
    if not seeds:
        return [], "Adiciona pelo menos um URL inicial."
    for url in seeds:
        parsed = urlsplit(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            return [], f"URL inválido: {url}. Utiliza HTTP ou HTTPS e um domínio válido."
    return seeds, None


def render() -> None:
    page_header("Live Crawler", "Configura e executa crawls reais com os três modelos de execução do CrawlX.")

    with st.form("live_crawler_form"):
        urls_text = st.text_area(
            "Seed URLs — um por linha",
            placeholder="https://example.com\nhttps://www.example.org",
            height=120,
        )
        c1, c2, c3 = st.columns(3)
        strategy = c1.selectbox("Execution model", ["Sequential", "Threaded", "Asyncio"])
        workers = c2.number_input("Workers / concurrency", min_value=1, max_value=128, value=8, step=1,
                                  disabled=(strategy == "Sequential"))
        max_pages = c3.number_input("Maximum pages", min_value=1, max_value=10000, value=30, step=1)
        c4, c5, c6 = st.columns(3)
        max_depth = c4.number_input("Maximum depth", min_value=0, max_value=20, value=2, step=1)
        timeout = c5.number_input("Timeout (seconds)", min_value=1, max_value=120, value=10, step=1)
        delay = c6.number_input("Request delay (seconds)", min_value=0.0, max_value=30.0, value=1.0, step=0.1)
        submitted = st.form_submit_button("▶  Start crawl", use_container_width=True)

    if submitted:
        seeds, error = _valid_seeds(urls_text)
        if error:
            st.error(error)
        else:
            domains = sorted({urlsplit(url).hostname for url in seeds if urlsplit(url).hostname})
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            common = {
                "max_pages": int(max_pages),
                "max_depth": int(max_depth),
                "allowed_domains": domains,
                "db_path": str(DB_PATH),
                "timeout": int(timeout),
                "request_delay": float(delay),
            }
            if strategy == "Sequential":
                crawler = SequentialCrawler(**common)
            elif strategy == "Threaded":
                crawler = ThreadedCrawler(max_workers=int(workers), **common)
            else:
                crawler = AsyncCrawler(max_concurrency=int(workers), **common)

            monitor = ResourceMonitor().start()
            started = datetime.now().astimezone()
            try:
                with st.spinner(f"CrawlX está a processar {len(seeds)} URL(s) iniciais…"):
                    stats = crawler.run(seeds)
                resources = monitor.stop()
                elapsed = (datetime.now().astimezone() - started).total_seconds()
                st.session_state["last_crawl"] = {
                    "stats": stats,
                    "resources": resources,
                    "duration": elapsed,
                    "strategy": strategy,
                    "seeds": seeds,
                    "started_at": started.isoformat(),
                }
                st.success("Crawl concluído e sessão guardada na base de dados.")
            except Exception as exc:
                try:
                    monitor.stop()
                except RuntimeError:
                    pass
                st.exception(exc)

    result = st.session_state.get("last_crawl")
    if result:
        st.divider()
        st.subheader("Latest crawl result")
        stats, resources = result["stats"], result["resources"]
        cols = st.columns(4)
        cols[0].metric("Successful pages", stats.get("successful_pages", 0))
        cols[1].metric("Failed pages", stats.get("failed_pages", 0))
        cols[2].metric("Duration", f"{result['duration']:.2f}s")
        cols[3].metric("Peak RAM", f"{resources.get('memory_peak_mb', 0):.1f} MB")
        cols2 = st.columns(3)
        cols2[0].metric("CPU average", f"{resources.get('cpu_avg_percent', 0):.1f}%")
        cols2[1].metric("CPU max", f"{resources.get('cpu_max_percent', 0):.1f}%")
        cols2[2].metric("CPU time", f"{resources.get('cpu_time_seconds', 0):.3f}s")
        with st.expander("Session details"):
            st.json({
                "strategy": result["strategy"],
                "seeds": result["seeds"],
                "started_at": result.get("started_at"),
                **stats,
                "resources": resources,
            })
        st.caption("A monitorização de um crawl real mede o processo Streamlit e o crawler em conjunto.")
    else:
        st.info("Configura os URLs e os parâmetros acima para iniciar o teu primeiro crawl nesta página.")
