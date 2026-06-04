"""SQLite event logger and query helper."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from config import DB_PATH


class DataLogger:
    def __init__(self, db_path: str = DB_PATH) -> None:
        self.db_path = db_path
        self._init_db()

    # ── schema ────────────────────────────────────────────────────────────────

    def _init_db(self) -> None:
        with self._conn() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS zone_events (
                    id        INTEGER PRIMARY KEY AUTOINCREMENT,
                    track_id  INTEGER NOT NULL,
                    role      TEXT    NOT NULL,
                    zone_name TEXT    NOT NULL,
                    entry_s   REAL    NOT NULL,
                    exit_s    REAL    NOT NULL,
                    dwell_s   REAL    NOT NULL,
                    timestamp TEXT    NOT NULL
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_ze_zone ON zone_events(zone_name)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_ze_role ON zone_events(role)")

    # ── write ─────────────────────────────────────────────────────────────────

    def log_event(self, zone_event, role: str) -> None:
        """Insert a completed (exit) zone event. Silently ignores enter-only events."""
        if zone_event.event != "exit" or zone_event.dwell_time is None:
            return
        entry_s = zone_event.timestamp_s - zone_event.dwell_time
        with self._conn() as conn:
            conn.execute(
                """INSERT INTO zone_events
                   (track_id, role, zone_name, entry_s, exit_s, dwell_s, timestamp)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    zone_event.track_id,
                    role,
                    zone_event.zone_name,
                    round(entry_s, 3),
                    round(zone_event.timestamp_s, 3),
                    round(zone_event.dwell_time, 3),
                    datetime.now(timezone.utc).isoformat(),
                ),
            )

    # ── read ──────────────────────────────────────────────────────────────────

    def get_all(self) -> List[Dict[str, Any]]:
        """Return all rows ordered by most-recent first."""
        with self._conn() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM zone_events ORDER BY id DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def get_zone_summary(self) -> List[Dict[str, Any]]:
        """Aggregate stats per zone."""
        with self._conn() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("""
                SELECT
                    zone_name,
                    COUNT(*)                                        AS total_visits,
                    SUM(CASE WHEN role='Customer' THEN 1 ELSE 0 END) AS customer_visits,
                    SUM(CASE WHEN role='Worker'   THEN 1 ELSE 0 END) AS worker_visits,
                    ROUND(AVG(dwell_s), 2)                           AS avg_dwell_all,
                    ROUND(AVG(CASE WHEN role='Customer' THEN dwell_s END), 2)
                                                                    AS avg_dwell_customers,
                    ROUND(AVG(CASE WHEN role='Worker'   THEN dwell_s END), 2)
                                                                    AS avg_dwell_workers,
                    ROUND(MAX(dwell_s), 2)                           AS max_dwell,
                    ROUND(MIN(dwell_s), 2)                           AS min_dwell
                FROM zone_events
                GROUP BY zone_name
                ORDER BY total_visits DESC
            """).fetchall()
        return [dict(r) for r in rows]

    # ── helpers ───────────────────────────────────────────────────────────────

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.execute("PRAGMA journal_mode=WAL")
        return conn
