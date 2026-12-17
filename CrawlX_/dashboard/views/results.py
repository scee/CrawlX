"""Results page: inspect persisted crawl sessions and crawled pages."""

from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from dashboard.views.common import display_strategy, existing_database_paths, open_database, page_header


def render() -> None:
    page_header("Results", "Consulta sessões anteriores, páginas recolhidas e detalhes de cada execução.")

    sessions = []
    try:
        for db_path in existing_database_paths():
            with open_database(db_path) as database:
                for item in database.get_sessions():
                    sessions.append({"database_path": db_path, **item})
    except Exception as exc:
        st.error(f"Não foi possível consultar as bases de dados: {exc}")
        return

    if not sessions:
        st.info("Ainda não existem sessões guardadas. Inicia um crawl em Live Crawler.")
        return

    options = {
        f"{item['database_path'].name} · #{item['id']} · {display_strategy(item.get('strategy', ''))} · {item.get('started_at', '')} · {item.get('status', '')}": (item["database_path"], item["id"])
        for item in sessions
    }
    selected_label = st.selectbox("Crawl session", list(options))
    selected_db, session_id = options[selected_label]

    try:
        with open_database(selected_db) as database:
            session = database.get_session(session_id)
            pages = database.get_all_pages(session_id)
            stats = database.get_stats(session_id)
    except Exception as exc:
        st.error(f"Não foi possível carregar a sessão: {exc}")
        return

    if not session:
        st.warning("A sessão seleccionada já não existe.")
        return

    seeds = session.get("seed_urls", "[]")
    try:
        seeds = json.loads(seeds) if isinstance(seeds, str) else seeds
    except json.JSONDecodeError:
        seeds = []

    cols = st.columns(4)
    cols[0].metric("Processed", session.get("processed_pages", 0))
    cols[1].metric("Successful", session.get("successful_pages", 0))
    cols[2].metric("Failed", session.get("failed_pages", 0))
    duration = session.get("duration")
    cols[3].metric("Duration", f"{duration:.2f}s" if duration is not None else "—")

    with st.expander("Session configuration", expanded=False):
        st.write({
            "session_id": session_id,
            "strategy": display_strategy(session.get("strategy", "")),
            "status": session.get("status"),
            "started_at": session.get("started_at"),
            "finished_at": session.get("finished_at"),
            "max_pages": session.get("max_pages"),
            "max_depth": session.get("max_depth"),
            "seed_urls": seeds,
            "discovered_urls": session.get("discovered_urls"),
            "visited_urls": session.get("visited_urls"),
            "pending_urls": session.get("pending_urls"),
            "average_fetch_time": stats.get("average_fetch_time"),
        })

    st.subheader("Crawled pages")
    if not pages:
        st.info("Esta sessão não tem páginas persistidas.")
        return

    frame = pd.DataFrame(pages)
    if "links" in frame:
        frame["links_count"] = frame["links"].apply(lambda value: len(json.loads(value)) if isinstance(value, str) and value else 0)
    if "metadata" in frame:
        frame = frame.drop(columns=["metadata", "text", "links"], errors="ignore")
    columns = [column for column in ["url", "title", "status_code", "fetch_duration", "depth", "links_count", "crawled_at"] if column in frame]
    st.dataframe(frame[columns], use_container_width=True, hide_index=True)

    csv_bytes = frame.to_csv(index=False).encode("utf-8")
    st.download_button(
        "↓ Export session pages (CSV)",
        data=csv_bytes,
        file_name=f"crawlx_session_{session_id}_pages.csv",
        mime="text/csv",
    )

    with st.expander("Page details"):
        page_labels = {f"{item.get('title') or 'Untitled'} — {item.get('url', '')}": item for item in pages}
        selected_page = st.selectbox("Select page", list(page_labels), key=f"page_details_{session_id}")
        page = page_labels[selected_page]
        st.write({key: page.get(key) for key in ["url", "title", "status_code", "fetch_duration", "depth", "crawled_at"]})
        st.text((page.get("text") or "")[:5000])
