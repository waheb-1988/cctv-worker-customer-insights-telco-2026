"""Export analytics data to Excel or PDF."""
from __future__ import annotations

import io
from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd

from core.config import REPORT_DIR
from core.database import get_db


def build_worker_df(since_ts: float, until_ts: float) -> pd.DataFrame:
    with get_db() as db:
        rows = db.execute(
            """
            SELECT track_id,
                   AVG(score)       AS avg_score,
                   MAX(score)       AS peak_score,
                   COUNT(*)         AS events,
                   SUM(is_engaging) AS engagements,
                   MIN(ts)          AS first_seen,
                   MAX(ts)          AS last_seen
            FROM   worker_events
            WHERE  ts BETWEEN ? AND ?
            GROUP  BY track_id
            ORDER  BY avg_score DESC
            """,
            (since_ts, until_ts),
        ).fetchall()

    if not rows:
        return pd.DataFrame(columns=["track_id", "avg_score", "peak_score", "events",
                                      "engagements", "status", "shift_minutes"])

    df = pd.DataFrame([dict(r) for r in rows])
    df["status"] = df["avg_score"].apply(
        lambda s: "HIGH" if s >= 75 else ("MEDIUM" if s >= 40 else "LOW")
    )
    df["shift_minutes"] = ((df["last_seen"] - df["first_seen"]) / 60).round(1)
    df["avg_score"] = df["avg_score"].round(2)
    df["peak_score"] = df["peak_score"].round(2)
    return df[["track_id", "avg_score", "peak_score", "status", "events", "engagements", "shift_minutes"]]


def build_customer_df(since_ts: float, until_ts: float) -> pd.DataFrame:
    with get_db() as db:
        rows = db.execute(
            """
            SELECT track_id,
                   MIN(ts)          AS entry_ts,
                   MAX(ts)          AS last_ts,
                   SUM(dwell_sec)   AS total_dwell,
                   GROUP_CONCAT(DISTINCT zone) AS zones
            FROM   customer_events
            WHERE  ts BETWEEN ? AND ?
            GROUP  BY track_id
            ORDER  BY entry_ts DESC
            """,
            (since_ts, until_ts),
        ).fetchall()

    if not rows:
        return pd.DataFrame(columns=["track_id", "entry_time", "dwell_min", "zones"])

    df = pd.DataFrame([dict(r) for r in rows])
    df["entry_time"] = pd.to_datetime(df["entry_ts"], unit="s", utc=True).dt.strftime("%Y-%m-%d %H:%M")
    df["dwell_min"] = (df["total_dwell"] / 60).round(1)
    return df[["track_id", "entry_time", "dwell_min", "zones"]]


# ── Excel ──────────────────────────────────────────────────────────────────────

def export_excel(since: datetime, until: datetime) -> bytes:
    since_ts, until_ts = since.timestamp(), until.timestamp()
    buf = io.BytesIO()

    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        workers_df = build_worker_df(since_ts, until_ts)
        customers_df = build_customer_df(since_ts, until_ts)

        workers_df.to_excel(writer, sheet_name="Workers", index=False)
        customers_df.to_excel(writer, sheet_name="Customers", index=False)

        # Summary sheet
        summary = pd.DataFrame({
            "Metric": ["Report period", "Total workers tracked", "Total customers",
                       "Avg worker score", "Avg customer dwell (min)"],
            "Value": [
                f"{since.date()} → {until.date()}",
                len(workers_df),
                len(customers_df),
                round(workers_df["avg_score"].mean(), 2) if len(workers_df) else 0,
                round(customers_df["dwell_min"].mean(), 2) if len(customers_df) else 0,
            ],
        })
        summary.to_excel(writer, sheet_name="Summary", index=False)

    return buf.getvalue()


# ── PDF ────────────────────────────────────────────────────────────────────────

def export_pdf(since: datetime, until: datetime) -> bytes:
    try:
        from reportlab.lib import colors  # type: ignore
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    except ImportError:
        raise RuntimeError("reportlab not installed — run: pip install reportlab")

    since_ts, until_ts = since.timestamp(), until.timestamp()
    workers_df = build_worker_df(since_ts, until_ts)
    customers_df = build_customer_df(since_ts, until_ts)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4)
    styles = getSampleStyleSheet()
    story = []

    story.append(Paragraph("Showroom Vision Analytics", styles["Title"]))
    story.append(Paragraph(f"Period: {since.date()} — {until.date()}", styles["Normal"]))
    story.append(Spacer(1, 16))

    def _df_table(df: pd.DataFrame) -> Table:
        data = [list(df.columns)] + df.values.tolist()
        t = Table([[str(c) for c in row] for row in data])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a5f")),
            ("TEXTCOLOR",  (0, 0), (-1, 0), colors.white),
            ("FONTSIZE",   (0, 0), (-1, -1), 8),
            ("GRID",       (0, 0), (-1, -1), 0.4, colors.grey),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f0f4f8")]),
        ]))
        return t

    story.append(Paragraph("Worker Effort Summary", styles["Heading2"]))
    if len(workers_df):
        story.append(_df_table(workers_df))
    else:
        story.append(Paragraph("No worker data for this period.", styles["Normal"]))

    story.append(Spacer(1, 20))
    story.append(Paragraph("Customer Summary", styles["Heading2"]))
    if len(customers_df):
        story.append(_df_table(customers_df.head(50)))
    else:
        story.append(Paragraph("No customer data for this period.", styles["Normal"]))

    doc.build(story)
    return buf.getvalue()
