"""Alert rules CRUD and history endpoints."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.database import get_db
from ..models.events import Alert
from ..models.schemas import AlertOut, AlertRuleCreate

logger = logging.getLogger(__name__)
router = APIRouter()

# In-memory rule registry (source of truth for live detection)
# Persisted as alerts in DB when triggered.
_active_rules: dict = {}


@router.post("/rules", status_code=201)
async def create_rule(payload: AlertRuleCreate):
    _active_rules[payload.rule_name] = payload.model_dump()
    return {"message": "Rule created", "rule": payload.rule_name}


@router.get("/rules")
async def list_rules():
    return list(_active_rules.values())


@router.delete("/rules/{rule_name}", status_code=204)
async def delete_rule(rule_name: str):
    if rule_name not in _active_rules:
        raise HTTPException(404, "Rule not found")
    del _active_rules[rule_name]


@router.get("/history", response_model=List[AlertOut])
async def alert_history(
    limit: int = Query(100, le=500),
    camera_id: Optional[int] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Alert).order_by(Alert.triggered_at.desc()).limit(limit)
    if camera_id is not None:
        stmt = stmt.where(Alert.camera_id == camera_id)
    rows = (await db.execute(stmt)).scalars().all()
    return rows


@router.post("/{alert_id}/resolve", status_code=200)
async def resolve_alert(alert_id: int, db: AsyncSession = Depends(get_db)):
    alert = await db.get(Alert, alert_id)
    if not alert:
        raise HTTPException(404, "Alert not found")
    alert.resolved_at = datetime.now(timezone.utc)
    return {"message": "Alert resolved"}


def get_active_rules() -> dict:
    """Return current rule config (used by AlertService)."""
    return _active_rules
