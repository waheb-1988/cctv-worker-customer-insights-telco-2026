"""PDF and Excel report generation."""
from __future__ import annotations

import io
import logging
import os
import tempfile
from datetime import datetime
from typing import Tuple

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.events import CustomerEvent, Person, WorkerEvent

logger = logging.getLogger(__name__)

REPORT_DIR = "static/reports"


class ReportService:
    def __init__(self) -> None:
        os.makedirs(REPORT_DIR, exist_ok=True)

    async def generate(
        self,
        db: AsyncSession,
        start: datetime,
        end: datetime,
        fmt: str = "xlsx",
    ) -> Tuple[str, str]:
        worker_data = await self._fetch_worker_data(db, start, end)
        customer_data = await self._fetch_customer_data(db, start, end)

        if fmt == "xlsx":
            return await self._excel(worker_data, customer_data, start, end)
        return await self._pdf(worker_data, customer_data, start, end)

    # ── data fetching ─────────────────────────────────────────────────────────

    async def _fetch_worker_data(self, db: AsyncSession, start: datetime, end: datetime):
        stmt = (
            select(
                Person.track_id,
                func.avg(WorkerEvent.activity_score).label("avg_score"),
                func.max(WorkerEvent.activity_score).label("peak_score"),
                func.count(WorkerEvent.id).label("events"),
            )
            .join(WorkerEvent, WorkerEvent.worker_id == Person.id)
            .where(
                Person.type == "worker",
                WorkerEvent.timestamp >= start,
                WorkerEvent.timestamp <= end,
            )
            .group_by(Person.track_id)
        )
        return (await db.execute(stmt)).all()

    async def _fetch_customer_data(self, db: AsyncSession, start: datetime, end: datetime):
        stmt = (
            select(
                Person.first_seen,
                Person.last_seen,
                Person.track_id,
            )
            .where(
                Person.type == "customer",
                Person.first_seen >= start,
                Person.first_seen <= end,
            )
            .order_by(Person.first_seen)
        )
        return (await db.execute(stmt)).all()

    # ── Excel ─────────────────────────────────────────────────────────────────

    async def _excel(self, workers, customers, start, end) -> Tuple[str, str]:
        try:
            import openpyxl  # type: ignore
            from openpyxl.styles import Font, PatternFill
        except ImportError:
            raise RuntimeError("openpyxl not installed")

        wb = openpyxl.Workbook()

        # Workers sheet
        ws_w = wb.active
        ws_w.title = "Workers"
        headers_w = ["Track ID", "Avg Score", "Peak Score", "Events", "Status"]
        ws_w.append(headers_w)
        for row in workers:
            status = "HIGH" if (row.avg_score or 0) >= 75 else ("MEDIUM" if (row.avg_score or 0) >= 40 else "LOW")
            ws_w.append([row.track_id, round(row.avg_score or 0, 2), round(row.peak_score or 0, 2), row.events, status])

        # Customers sheet
        ws_c = wb.create_sheet("Customers")
        headers_c = ["Track ID", "Entry Time", "Exit Time", "Dwell (s)"]
        ws_c.append(headers_c)
        for row in customers:
            dwell = (row.last_seen - row.first_seen).total_seconds() if row.last_seen and row.first_seen else 0
            ws_c.append([row.track_id, str(row.first_seen), str(row.last_seen), round(dwell, 1)])

        path = os.path.join(REPORT_DIR, f"report_{start.date()}_{end.date()}.xlsx")
        wb.save(path)
        return path, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    # ── PDF ───────────────────────────────────────────────────────────────────

    async def _pdf(self, workers, customers, start, end) -> Tuple[str, str]:
        try:
            from reportlab.lib.pagesizes import A4  # type: ignore
            from reportlab.lib.styles import getSampleStyleSheet
            from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
            from reportlab.lib import colors
        except ImportError:
            raise RuntimeError("reportlab not installed")

        path = os.path.join(REPORT_DIR, f"report_{start.date()}_{end.date()}.pdf")
        doc = SimpleDocTemplate(path, pagesize=A4)
        styles = getSampleStyleSheet()
        story = []

        story.append(Paragraph(f"Showroom Vision Analytics Report", styles["Title"]))
        story.append(Paragraph(f"Period: {start.date()} → {end.date()}", styles["Normal"]))
        story.append(Spacer(1, 20))

        # Workers table
        story.append(Paragraph("Worker Effort Summary", styles["Heading2"]))
        data_w = [["Track ID", "Avg Score", "Peak Score", "Events"]]
        for row in workers:
            data_w.append([row.track_id, round(row.avg_score or 0, 2), round(row.peak_score or 0, 2), row.events])
        t = Table(data_w)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.grey), ("GRID", (0, 0), (-1, -1), 0.5, colors.black)]))
        story.append(t)
        story.append(Spacer(1, 20))

        # Customers table
        story.append(Paragraph("Customer Summary", styles["Heading2"]))
        data_c = [["Track ID", "Entry Time", "Dwell (s)"]]
        for row in customers:
            dwell = (row.last_seen - row.first_seen).total_seconds() if row.last_seen and row.first_seen else 0
            data_c.append([row.track_id, str(row.first_seen)[:19], round(dwell, 1)])
        t2 = Table(data_c)
        t2.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.grey), ("GRID", (0, 0), (-1, -1), 0.5, colors.black)]))
        story.append(t2)

        doc.build(story)
        return path, "application/pdf"
