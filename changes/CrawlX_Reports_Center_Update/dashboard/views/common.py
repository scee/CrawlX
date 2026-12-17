"""Shared helpers for CrawlX dashboard pages."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "crawlx_dashboard.db"
DATABASE_CANDIDATES = (DB_PATH, DATA_DIR / "crawlx.db")
REPORT_DIR = ROOT / "reports" / "benchmarks"

STRATEGY_LABELS = {
    "sequential": "Sequential",
    "threaded": "Threaded",
    "asynchronous": "Asyncio",
}


def page_header(title: str, subtitle: str) -> None:
    st.markdown('<div class="cx-kicker">CRAWLX / CONTROL HUB</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="cx-title">{title}</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="cx-sub">{subtitle}</div>', unsafe_allow_html=True)


def benchmark_files() -> list[Path]:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    return sorted(
        REPORT_DIR.glob("benchmark_*.json"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )


def read_benchmark(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def display_strategy(value: str) -> str:
    return STRATEGY_LABELS.get(value, value.replace("_", " ").title())


def open_database(db_path: Path | None = None):
    """Return a Database instance using the requested persistent DB path."""
    from src.storage.database import Database

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    return Database(str(db_path or DB_PATH))


def existing_database_paths() -> list[Path]:
    """Return known CrawlX databases that already exist on disk."""
    return [path for path in DATABASE_CANDIDATES if path.is_file()]
