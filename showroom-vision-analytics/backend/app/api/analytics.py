"""REST analytics endpoints."""
from __future__ import annotations

import logging
import os
from datetime import datetime, date, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import settings
from ..core.database import get_db
from ..models.events import Camera, CustomerEvent, Person, WorkerEvent, ZoneVisit
from ..models.schemas import (
    CameraCreate,
    CameraOut,
    CustomerJourney,
    CustomerSummary,
    DashboardKPIs,
    ReportRequest,
    WorkerSummary,
    WorkerTimeline,
)
from ..services.heatmap import HeatmapService
from ..services.report import ReportService

logger = logging.getLogger(__name__)
router = APIRouter()
heatmap_svc = HeatmapService()
report_svc = ReportService()


# ── Cameras ───────────────────────────────────────────────────────────────────

@router.get("/cameras", response_model=List[CameraOut])
async def list_cameras(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Camera))
    return result.scalars().all()


@router.post("/cameras", response_model=CameraOut, status_code=201)
async def add_camera(payload: CameraCreate, db: AsyncSession = Depends(get_db)):
    camera = Camera(**payload.model_dump())
    db.add(camera)
    await db.flush()
    await db.refresh(camera)

    # Register in YOLO engine
    from ..detection.yolo_engine import get_engine
    try:
        get_engine().add_camera(str(camera.id), camera.rtsp_url)
    except RuntimeError:
        pass  # engine not started yet during tests

    return camera


@router.delete("/cameras/{camera_id}", status_code=204)
async def remove_camera(camera_id: int, db: AsyncSession = Depends(get_db)):
    cam = await db.get(Camera, camera_id)
    if not cam:
        raise HTTPException(404, "Camera not found")
    cam.is_active = False
    from ..detection.yolo_engine import get_engine
    try:
        get_engine().remove_camera(str(camera_id))
    except RuntimeError:
        pass


# ── Workers ───────────────────────────────────────────────────────────────────

@router.get("/workers/summary")
async def workers_summary(db: AsyncSession = Depends(get_db)):
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)

    stmt = (
        select(
            Person.id,
            Person.track_id,
            func.avg(WorkerEvent.activity_score).label("avg_score"),
            func.max(WorkerEvent.activity_score).label("peak_score"),
            func.count(WorkerEvent.id).label("event_count"),
        )
        .join(WorkerEvent, WorkerEvent.worker_id == Person.id)
        .where(Person.type == "worker", WorkerEvent.timestamp >= today_start)
        .group_by(Person.id, Person.track_id)
    )
    rows = (await db.execute(stmt)).all()
    summaries = []
    for row in rows:
        avg = row.avg_score or 0.0
        summaries.append(
            {
                "worker_id": row.id,
                "track_id": row.track_id,
                "average_score": round(avg, 2),
                "peak_score": round(row.peak_score or 0.0, 2),
                "status": _effort_status(avg),
                "event_count": row.event_count,
            }
        )
    return summaries


@router.get("/workers/{worker_id}/timeline")
async def worker_timeline(
    worker_id: int,
    db: AsyncSession = Depends(get_db),
    hours: int = Query(8, ge=1, le=48),
):
    from datetime import timedelta
    since = datetime.now(timezone.utc) - timedelta(hours=hours)

    stmt = (
        select(
            func.date_trunc("hour", WorkerEvent.timestamp).label("hour"),
            func.avg(WorkerEvent.activity_score).label("avg_score"),
            func.count(WorkerEvent.id).label("engagement_count"),
        )
        .where(WorkerEvent.worker_id == worker_id, WorkerEvent.timestamp >= since)
        .group_by(func.date_trunc("hour", WorkerEvent.timestamp))
        .order_by("hour")
    )
    rows = (await db.execute(stmt)).all()
    return [
        {
            "worker_id": worker_id,
            "hour": row.hour.isoformat() if row.hour else None,
            "avg_score": round(row.avg_score or 0.0, 2),
            "engagement_count": row.engagement_count,
            "idle_minutes": 0.0,  # computed in analyzer, not stored per-row
        }
        for row in rows
    ]


# ── Customers ─────────────────────────────────────────────────────────────────

@router.get("/customers/summary")
async def customers_summary(
    target_date: Optional[str] = Query(None, description="YYYY-MM-DD, defaults to today"),
    db: AsyncSession = Depends(get_db),
):
    if target_date:
        day = datetime.fromisoformat(target_date).replace(tzinfo=timezone.utc)
    else:
        day = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    from datetime import timedelta
    next_day = day + timedelta(days=1)

    total_stmt = (
        select(func.count(Person.id))
        .where(Person.type == "customer", Person.first_seen >= day, Person.first_seen < next_day)
    )
    total = (await db.execute(total_stmt)).scalar_one_or_none() or 0

    # Hourly counts
    hourly_stmt = (
        select(
            func.date_trunc("hour", Person.first_seen).label("hour"),
            func.count(Person.id).label("count"),
        )
        .where(Person.type == "customer", Person.first_seen >= day, Person.first_seen < next_day)
        .group_by(func.date_trunc("hour", Person.first_seen))
        .order_by("hour")
    )
    hourly_rows = (await db.execute(hourly_stmt)).all()
    hourly = {
        row.hour.strftime("%H:00"): row.count
        for row in hourly_rows
        if row.hour
    }

    # Avg dwell (from zone_visits sum per customer)
    dwell_stmt = (
        select(func.avg(CustomerEvent.dwell_seconds))
        .join(Person, Person.id == CustomerEvent.customer_id)
        .where(
            CustomerEvent.event_type == "exit",
            Person.first_seen >= day,
            Person.first_seen < next_day,
        )
    )
    avg_dwell = (await db.execute(dwell_stmt)).scalar_one_or_none() or 0.0

    return {
        "date": day.date().isoformat(),
        "total_customers": total,
        "avg_dwell_seconds": round(avg_dwell, 1),
        "hourly_counts": hourly,
        "browser_count": 0,     # populated via in-memory analyzer
        "interested_count": 0,
        "engaged_count": 0,
        "lost_count": 0,
        "conversion_rate": 0.0,
        "zone_stats": [],
    }


@router.get("/customers/journeys")
async def customer_journeys(
    limit: int = Query(50, le=200),
    db: AsyncSession = Depends(get_db),
):
    stmt = (
        select(
            Person.id,
            Person.track_id,
            Person.first_seen,
            Person.last_seen,
        )
        .where(Person.type == "customer")
        .order_by(Person.first_seen.desc())
        .limit(limit)
    )
    persons = (await db.execute(stmt)).all()

    journeys = []
    for p in persons:
        zone_stmt = (
            select(ZoneVisit.zone_name, ZoneVisit.entry_time, ZoneVisit.dwell_seconds)
            .where(ZoneVisit.customer_id == p.id)
            .order_by(ZoneVisit.entry_time)
        )
        zones = (await db.execute(zone_stmt)).all()
        dwell = (p.last_seen - p.first_seen).total_seconds() if p.last_seen and p.first_seen else 0.0
        journeys.append(
            {
                "customer_id": p.id,
                "track_id": p.track_id,
                "entry_time": p.first_seen.isoformat() if p.first_seen else None,
                "total_dwell_seconds": round(dwell, 1),
                "zone_sequence": [z.zone_name for z in zones],
            }
        )
    return journeys


# ── Heatmap ───────────────────────────────────────────────────────────────────

@router.get("/heatmap/{camera_id}")
async def get_heatmap(
    camera_id: str,
    hmap_type: str = Query("combined", pattern="^(worker|customer|combined)$"),
    target_date: Optional[str] = Query(None),
):
    day_str = target_date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    path = heatmap_svc.get_path(camera_id, day_str, hmap_type)
    if not path or not os.path.exists(path):
        raise HTTPException(404, "Heatmap not yet generated for this date/camera.")
    return FileResponse(path, media_type="image/png")


# ── Dashboard KPIs ────────────────────────────────────────────────────────────

@router.get("/analytics/dashboard")
async def dashboard_kpis(db: AsyncSession = Depends(get_db)):
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    from datetime import timedelta
    next_day = today + timedelta(days=1)

    # Customer count today
    cust_count = (
        await db.execute(
            select(func.count(Person.id)).where(
                Person.type == "customer", Person.first_seen >= today, Person.first_seen < next_day
            )
        )
    ).scalar_one_or_none() or 0

    # Active workers (seen in last 2 minutes)
    two_min_ago = datetime.now(timezone.utc) - __import__("datetime").timedelta(minutes=2)
    worker_count = (
        await db.execute(
            select(func.count(Person.id)).where(
                Person.type == "worker", Person.last_seen >= two_min_ago
            )
        )
    ).scalar_one_or_none() or 0

    # Average dwell
    avg_dwell = (
        await db.execute(
            select(func.avg(CustomerEvent.dwell_seconds)).where(
                CustomerEvent.event_type == "exit",
            )
        )
    ).scalar_one_or_none() or 0.0

    # Average worker score today
    avg_score = (
        await db.execute(
            select(func.avg(WorkerEvent.activity_score)).where(
                WorkerEvent.timestamp >= today
            )
        )
    ).scalar_one_or_none() or 0.0

    return DashboardKPIs(
        active_workers=worker_count,
        customers_today=cust_count,
        avg_dwell_seconds=round(avg_dwell, 1),
        engagement_rate=0.0,
        worker_avg_score=round(avg_score, 1),
        alert_count_today=0,
        top_zone=None,
        timestamp=datetime.now(timezone.utc),
    )


# ── Reports ───────────────────────────────────────────────────────────────────

@router.get("/reports/export")
async def export_report(
    start: str = Query(..., description="YYYY-MM-DD"),
    end: str = Query(..., description="YYYY-MM-DD"),
    fmt: str = Query("xlsx", pattern="^(xlsx|pdf)$"),
    db: AsyncSession = Depends(get_db),
):
    start_dt = datetime.fromisoformat(start).replace(tzinfo=timezone.utc)
    end_dt = datetime.fromisoformat(end).replace(tzinfo=timezone.utc)
    path, media_type = await report_svc.generate(db, start_dt, end_dt, fmt)
    return FileResponse(path, media_type=media_type, filename=f"report_{start}_{end}.{fmt}")


# ── helpers ───────────────────────────────────────────────────────────────────

def _effort_status(score: float) -> str:
    if score >= 75:
        return "HIGH"
    if score >= 40:
        return "MEDIUM"
    return "LOW"
