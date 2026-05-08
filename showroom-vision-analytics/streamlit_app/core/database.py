"""SQLite helper — init schema + all CRUD used by the app."""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime
from typing import Generator

from .config import DB_PATH

_local = threading.local()


def _connect() -> sqlite3.Connection:
    if not hasattr(_local, "conn") or _local.conn is None:
        _local.conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        _local.conn.row_factory = sqlite3.Row
        _local.conn.execute("PRAGMA journal_mode=WAL")
        _local.conn.execute("PRAGMA foreign_keys=ON")
    return _local.conn


@contextmanager
def get_db() -> Generator[sqlite3.Connection, None, None]:
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def init_db() -> None:
    with get_db() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS worker_events (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                track_id    INTEGER NOT NULL,
                ts          REAL    NOT NULL,
                score       REAL    NOT NULL,
                status      TEXT    NOT NULL,
                zone        TEXT,
                is_engaging INTEGER DEFAULT 0
            );
            CREATE INDEX IF NOT EXISTS idx_we_ts ON worker_events(ts);
            CREATE INDEX IF NOT EXISTS idx_we_tid ON worker_events(track_id);

            CREATE TABLE IF NOT EXISTS customer_events (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                track_id    INTEGER NOT NULL,
                ts          REAL    NOT NULL,
                event_type  TEXT    NOT NULL,
                zone        TEXT,
                dwell_sec   REAL    DEFAULT 0
            );
            CREATE INDEX IF NOT EXISTS idx_ce_ts ON customer_events(ts);
            CREATE INDEX IF NOT EXISTS idx_ce_tid ON customer_events(track_id);

            CREATE TABLE IF NOT EXISTS zone_visits (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                track_id     INTEGER NOT NULL,
                zone_name    TEXT    NOT NULL,
                entry_ts     REAL    NOT NULL,
                exit_ts      REAL,
                dwell_sec    REAL    DEFAULT 0,
                revisit      INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS alerts (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                rule_name    TEXT  NOT NULL,
                triggered_ts REAL  NOT NULL,
                value        REAL  NOT NULL,
                threshold    REAL  NOT NULL,
                extra        TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_alerts_ts ON alerts(triggered_ts);
        """)


# ── Workers ────────────────────────────────────────────────────────────────────

def insert_worker_event(track_id: int, score: float, status: str, zone: str | None, is_engaging: bool) -> None:
    with get_db() as db:
        db.execute(
            "INSERT INTO worker_events (track_id, ts, score, status, zone, is_engaging) VALUES (?,?,?,?,?,?)",
            (track_id, datetime.utcnow().timestamp(), score, status, zone, int(is_engaging)),
        )


def get_worker_summaries(since_ts: float) -> list[sqlite3.Row]:
    with get_db() as db:
        return db.execute(
            """
            SELECT track_id,
                   AVG(score)  AS avg_score,
                   MAX(score)  AS peak_score,
                   COUNT(*)    AS n_events,
                   SUM(is_engaging) AS engagements
            FROM   worker_events
            WHERE  ts >= ?
            GROUP  BY track_id
            ORDER  BY avg_score DESC
            """,
            (since_ts,),
        ).fetchall()


def get_worker_timeline(track_id: int, since_ts: float) -> list[sqlite3.Row]:
    with get_db() as db:
        return db.execute(
            """
            SELECT CAST(ts / 3600 AS INTEGER) * 3600 AS hour_ts,
                   AVG(score) AS avg_score,
                   SUM(is_engaging) AS engagements
            FROM   worker_events
            WHERE  track_id = ? AND ts >= ?
            GROUP  BY hour_ts
            ORDER  BY hour_ts
            """,
            (track_id, since_ts),
        ).fetchall()


# ── Customers ──────────────────────────────────────────────────────────────────

def insert_customer_event(track_id: int, event_type: str, zone: str | None, dwell_sec: float = 0) -> None:
    with get_db() as db:
        db.execute(
            "INSERT INTO customer_events (track_id, ts, event_type, zone, dwell_sec) VALUES (?,?,?,?,?)",
            (track_id, datetime.utcnow().timestamp(), event_type, zone, dwell_sec),
        )


def get_customer_daily_summary(day_start_ts: float, day_end_ts: float) -> dict:
    with get_db() as db:
        total = db.execute(
            "SELECT COUNT(DISTINCT track_id) FROM customer_events WHERE ts BETWEEN ? AND ? AND event_type='entry'",
            (day_start_ts, day_end_ts),
        ).fetchone()[0]

        avg_dwell = db.execute(
            "SELECT AVG(dwell_sec) FROM customer_events WHERE ts BETWEEN ? AND ? AND event_type='exit'",
            (day_start_ts, day_end_ts),
        ).fetchone()[0] or 0.0

        # Hourly counts
        rows = db.execute(
            """
            SELECT CAST((ts - ?) / 3600 AS INTEGER) AS hour_offset, COUNT(DISTINCT track_id)
            FROM   customer_events
            WHERE  ts BETWEEN ? AND ? AND event_type='entry'
            GROUP  BY hour_offset
            """,
            (day_start_ts, day_start_ts, day_end_ts),
        ).fetchall()
        hourly = {r[0]: r[1] for r in rows}

    return {"total": total, "avg_dwell": avg_dwell, "hourly": hourly}


def get_customer_journeys(limit: int = 30) -> list[sqlite3.Row]:
    with get_db() as db:
        return db.execute(
            """
            SELECT e.track_id,
                   MIN(e.ts) AS entry_ts,
                   MAX(e.ts) AS last_ts,
                   GROUP_CONCAT(DISTINCT e.zone) AS zones
            FROM   customer_events e
            GROUP  BY e.track_id
            ORDER  BY entry_ts DESC
            LIMIT  ?
            """,
            (limit,),
        ).fetchall()


def get_zone_stats(day_start_ts: float, day_end_ts: float) -> list[sqlite3.Row]:
    with get_db() as db:
        return db.execute(
            """
            SELECT zone,
                   AVG(dwell_sec) AS avg_dwell,
                   COUNT(*)       AS visits,
                   COUNT(DISTINCT track_id) AS unique_customers
            FROM   customer_events
            WHERE  ts BETWEEN ? AND ? AND zone IS NOT NULL
            GROUP  BY zone
            ORDER  BY avg_dwell DESC
            """,
            (day_start_ts, day_end_ts),
        ).fetchall()


# ── Alerts ─────────────────────────────────────────────────────────────────────

def insert_alert(rule_name: str, value: float, threshold: float, extra: str | None = None) -> None:
    with get_db() as db:
        db.execute(
            "INSERT INTO alerts (rule_name, triggered_ts, value, threshold, extra) VALUES (?,?,?,?,?)",
            (rule_name, datetime.utcnow().timestamp(), value, threshold, extra),
        )


def get_recent_alerts(limit: int = 50) -> list[sqlite3.Row]:
    with get_db() as db:
        return db.execute(
            "SELECT * FROM alerts ORDER BY triggered_ts DESC LIMIT ?", (limit,)
        ).fetchall()
