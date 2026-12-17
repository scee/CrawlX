
"""
CrawlX - Database Module

Stores crawl sessions and crawled pages using SQLite.
"""

import json
import sqlite3

from pathlib import Path
from datetime import datetime, timezone


def utc_now():
    return datetime.now(timezone.utc).isoformat()


class Database:
    def __init__(self, db_path: str = "data/crawlx.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        self.connection = sqlite3.connect(self.db_path)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")

        self._create_tables()

    def _create_tables(self):
        tables = self.connection.execute("""
            SELECT name FROM sqlite_master
            WHERE type = 'table' AND name = 'pages'
        """).fetchone()

        if tables:
            columns = {
                row["name"]
                for row in self.connection.execute(
                    "PRAGMA table_info(pages)"
                ).fetchall()
            }

            if "session_id" not in columns:
                self._migrate_legacy_pages()

        with self.connection:
            self.connection.execute("""
                CREATE TABLE IF NOT EXISTS crawl_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    strategy TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'running',
                    started_at TEXT NOT NULL,
                    finished_at TEXT,
                    duration REAL,
                    seed_urls TEXT NOT NULL,
                    max_pages INTEGER NOT NULL,
                    max_depth INTEGER NOT NULL,
                    processed_pages INTEGER DEFAULT 0,
                    successful_pages INTEGER DEFAULT 0,
                    failed_pages INTEGER DEFAULT 0,
                    discovered_urls INTEGER DEFAULT 0,
                    visited_urls INTEGER DEFAULT 0,
                    pending_urls INTEGER DEFAULT 0
                )
            """)

            self.connection.execute("""
                CREATE TABLE IF NOT EXISTS pages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id INTEGER NOT NULL,
                    url TEXT NOT NULL,
                    title TEXT,
                    text TEXT,
                    links TEXT,
                    metadata TEXT,
                    status_code INTEGER,
                    fetch_duration REAL,
                    depth INTEGER NOT NULL DEFAULT 0,
                    crawled_at TEXT NOT NULL,
                    UNIQUE(session_id, url),
                    FOREIGN KEY(session_id)
                        REFERENCES crawl_sessions(id)
                        ON DELETE CASCADE
                )
            """)

            self.connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_pages_status
                ON pages(status_code)
            """)

            self.connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_pages_session
                ON pages(session_id)
            """)

    def _migrate_legacy_pages(self):
        """Preserve pages from the original database schema."""

        with self.connection:
            self.connection.execute(
                "ALTER TABLE pages RENAME TO pages_legacy"
            )

            self.connection.execute("""
                CREATE TABLE IF NOT EXISTS crawl_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    strategy TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'running',
                    started_at TEXT NOT NULL,
                    finished_at TEXT,
                    duration REAL,
                    seed_urls TEXT NOT NULL,
                    max_pages INTEGER NOT NULL,
                    max_depth INTEGER NOT NULL,
                    processed_pages INTEGER DEFAULT 0,
                    successful_pages INTEGER DEFAULT 0,
                    failed_pages INTEGER DEFAULT 0,
                    discovered_urls INTEGER DEFAULT 0,
                    visited_urls INTEGER DEFAULT 0,
                    pending_urls INTEGER DEFAULT 0
                )
            """)

            self.connection.execute("""
                CREATE TABLE pages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id INTEGER NOT NULL,
                    url TEXT NOT NULL,
                    title TEXT,
                    text TEXT,
                    links TEXT,
                    metadata TEXT,
                    status_code INTEGER,
                    fetch_duration REAL,
                    depth INTEGER NOT NULL DEFAULT 0,
                    crawled_at TEXT NOT NULL,
                    UNIQUE(session_id, url),
                    FOREIGN KEY(session_id)
                        REFERENCES crawl_sessions(id)
                        ON DELETE CASCADE
                )
            """)

            old_rows = self.connection.execute(
                "SELECT COUNT(*) AS total FROM pages_legacy"
            ).fetchone()["total"]

            if old_rows:
                timestamps = self.connection.execute("""
                    SELECT MIN(crawled_at) AS first,
                           MAX(crawled_at) AS last
                    FROM pages_legacy
                """).fetchone()

                started_at = timestamps["first"] or utc_now()
                finished_at = timestamps["last"] or started_at

                self.connection.execute("""
                    INSERT INTO crawl_sessions (
                        strategy, status, started_at, finished_at,
                        seed_urls, max_pages, max_depth,
                        processed_pages, successful_pages, failed_pages
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    "legacy",
                    "imported",
                    started_at,
                    finished_at,
                    "[]",
                    old_rows,
                    0,
                    old_rows,
                    0,
                    0
                ))

                session_id = self.connection.execute(
                    "SELECT last_insert_rowid()"
                ).fetchone()[0]

                self.connection.execute("""
                    INSERT INTO pages (
                        id, session_id, url, title, text, links,
                        metadata, status_code, fetch_duration,
                        depth, crawled_at
                    )
                    SELECT
                        id, ?, url, title, text, links,
                        metadata, status_code, fetch_duration,
                        depth, crawled_at
                    FROM pages_legacy
                """, (session_id,))

            self.connection.execute("DROP TABLE pages_legacy")

    def create_session(
        self,
        strategy: str,
        seed_urls: list[str],
        max_pages: int,
        max_depth: int
    ) -> int:
        with self.connection:
            cursor = self.connection.execute("""
                INSERT INTO crawl_sessions (
                    strategy, started_at, seed_urls,
                    max_pages, max_depth
                )
                VALUES (?, ?, ?, ?, ?)
            """, (
                strategy,
                utc_now(),
                json.dumps(seed_urls, ensure_ascii=False),
                max_pages,
                max_depth
            ))

        return cursor.lastrowid

    def finish_session(
        self,
        session_id: int,
        stats: dict,
        duration: float,
        status: str = "completed"
    ):
        with self.connection:
            self.connection.execute("""
                UPDATE crawl_sessions
                SET status = ?,
                    finished_at = ?,
                    duration = ?,
                    processed_pages = ?,
                    successful_pages = ?,
                    failed_pages = ?,
                    discovered_urls = ?,
                    visited_urls = ?,
                    pending_urls = ?
                WHERE id = ?
            """, (
                status,
                utc_now(),
                duration,
                stats["processed_pages"],
                stats["successful_pages"],
                stats["failed_pages"],
                stats["scheduled"],
                stats["visited"],
                stats["pending"],
                session_id
            ))

    def save_page(
        self,
        session_id: int,
        url: str,
        title: str,
        text: str,
        links: list[str],
        metadata: dict[str, str],
        status_code: int | None,
        fetch_duration: float,
        depth: int = 0
    ) -> bool:
        try:
            with self.connection:
                self.connection.execute("""
                    INSERT INTO pages (
                        session_id, url, title, text, links,
                        metadata, status_code, fetch_duration,
                        depth, crawled_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    session_id,
                    url,
                    title,
                    text,
                    json.dumps(links, ensure_ascii=False),
                    json.dumps(metadata, ensure_ascii=False),
                    status_code,
                    fetch_duration,
                    depth,
                    utc_now()
                ))
            return True

        except sqlite3.IntegrityError:
            return False

    def get_page(self, url: str, session_id: int | None = None):
        if session_id is None:
            row = self.connection.execute("""
                SELECT * FROM pages
                WHERE url = ?
                ORDER BY id DESC LIMIT 1
            """, (url,)).fetchone()
        else:
            row = self.connection.execute("""
                SELECT * FROM pages
                WHERE url = ? AND session_id = ?
            """, (url, session_id)).fetchone()

        return dict(row) if row else None

    def get_all_pages(self, session_id: int | None = None) -> list[dict]:
        if session_id is None:
            rows = self.connection.execute(
                "SELECT * FROM pages ORDER BY id"
            ).fetchall()
        else:
            rows = self.connection.execute("""
                SELECT * FROM pages
                WHERE session_id = ?
                ORDER BY id
            """, (session_id,)).fetchall()

        return [dict(row) for row in rows]

    def get_stats(self, session_id: int | None = None) -> dict:
        if session_id is None:
            query = """
                SELECT
                    COUNT(*) AS total_pages,
                    COUNT(CASE WHEN status_code BETWEEN 200 AND 299
                        THEN 1 END) AS successful_pages,
                    COUNT(CASE WHEN status_code >= 400
                        THEN 1 END) AS failed_pages,
                    AVG(fetch_duration) AS average_fetch_time
                FROM pages
            """
            row = self.connection.execute(query).fetchone()
        else:
            query = """
                SELECT
                    COUNT(*) AS total_pages,
                    COUNT(CASE WHEN status_code BETWEEN 200 AND 299
                        THEN 1 END) AS successful_pages,
                    COUNT(CASE WHEN status_code >= 400
                        THEN 1 END) AS failed_pages,
                    AVG(fetch_duration) AS average_fetch_time
                FROM pages
                WHERE session_id = ?
            """
            row = self.connection.execute(query, (session_id,)).fetchone()

        return dict(row)

    def get_sessions(self) -> list[dict]:
        rows = self.connection.execute("""
            SELECT * FROM crawl_sessions
            ORDER BY id DESC
        """).fetchall()

        return [dict(row) for row in rows]

    def get_session(self, session_id: int):
        row = self.connection.execute("""
            SELECT * FROM crawl_sessions WHERE id = ?
        """, (session_id,)).fetchone()

        return dict(row) if row else None

    def close(self):
        if self.connection:
            self.connection.close()
            self.connection = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
