"""Threshold-based alert detection and delivery."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx

from ..core.config import settings

logger = logging.getLogger(__name__)

# Rule names (used as keys)
RULE_WORKER_IDLE = "worker_idle_too_long"
RULE_NO_WORKER = "no_worker_in_showroom"
RULE_CUSTOMER_IGNORED = "customer_ignored"
RULE_HIGH_TRAFFIC = "high_traffic"
RULE_LOITERING = "suspicious_loitering"


class AlertService:
    """
    Evaluates configurable alert rules each frame and delivers via
    WebSocket push (returned as list) + optional HTTP webhook + DB log.
    """

    def __init__(self, camera_id: str) -> None:
        self._camera_id = camera_id
        # Tracks seconds a condition has been continuously true
        self._condition_timers: Dict[str, float] = {}
        # Deduplicate: don't re-fire same rule within cooldown
        self._last_fired: Dict[str, datetime] = {}
        self._cooldown_sec = 60  # minimum seconds between repeat alerts

    # ── Core check ────────────────────────────────────────────────────────────

    async def check(
        self,
        worker_snapshots: List[Optional[Dict[str, Any]]],
        customer_count: int,
        worker_count: int,
    ) -> List[Dict[str, Any]]:
        now = datetime.now(timezone.utc)
        alerts: List[Dict[str, Any]] = []

        # 1. Worker idle too long
        for snap in worker_snapshots:
            if snap is None:
                continue
            score = snap.get("average_score", 100)
            if score < settings.WORKER_IDLE_THRESHOLD_SCORE:
                key = f"{RULE_WORKER_IDLE}_{snap['worker_id']}"
                self._condition_timers[key] = self._condition_timers.get(key, 0) + 1
                if self._condition_timers[key] >= settings.WORKER_IDLE_DURATION_SECONDS / settings.FRAME_SKIP_RATE:
                    if self._can_fire(key, now):
                        alert = self._build_alert(
                            RULE_WORKER_IDLE,
                            value=score,
                            threshold=settings.WORKER_IDLE_THRESHOLD_SCORE,
                            extra={"worker_id": snap["worker_id"]},
                        )
                        alerts.append(alert)
                        self._last_fired[key] = now
            else:
                self._condition_timers.pop(f"{RULE_WORKER_IDLE}_{snap.get('worker_id')}", None)

        # 2. No worker in showroom
        if worker_count == 0:
            key = RULE_NO_WORKER
            self._condition_timers[key] = self._condition_timers.get(key, 0) + 1
            if self._condition_timers[key] >= settings.NO_WORKER_ALERT_SECONDS / settings.FRAME_SKIP_RATE:
                if self._can_fire(key, now):
                    alerts.append(self._build_alert(RULE_NO_WORKER, value=0, threshold=1))
                    self._last_fired[key] = now
        else:
            self._condition_timers.pop(RULE_NO_WORKER, None)

        # 3. Customer ignored (customer present, no worker nearby)
        if customer_count > 0 and worker_count == 0:
            key = RULE_CUSTOMER_IGNORED
            self._condition_timers[key] = self._condition_timers.get(key, 0) + 1
            if self._condition_timers[key] >= settings.CUSTOMER_IGNORED_SECONDS / settings.FRAME_SKIP_RATE:
                if self._can_fire(key, now):
                    alerts.append(
                        self._build_alert(
                            RULE_CUSTOMER_IGNORED,
                            value=customer_count,
                            threshold=0,
                            extra={"customer_count": customer_count},
                        )
                    )
                    self._last_fired[key] = now
        else:
            self._condition_timers.pop(RULE_CUSTOMER_IGNORED, None)

        # 4. High traffic
        if customer_count > settings.HIGH_TRAFFIC_THRESHOLD:
            key = RULE_HIGH_TRAFFIC
            if self._can_fire(key, now):
                alerts.append(
                    self._build_alert(
                        RULE_HIGH_TRAFFIC,
                        value=customer_count,
                        threshold=settings.HIGH_TRAFFIC_THRESHOLD,
                    )
                )
                self._last_fired[key] = now

        # Deliver via webhook (fire-and-forget)
        if alerts and settings.ALERT_WEBHOOK_URL:
            asyncio.create_task(self._send_webhook(alerts))

        return alerts

    # ── helpers ───────────────────────────────────────────────────────────────

    def _can_fire(self, key: str, now: datetime) -> bool:
        last = self._last_fired.get(key)
        if last is None:
            return True
        return (now - last).total_seconds() >= self._cooldown_sec

    def _build_alert(
        self,
        rule_name: str,
        value: float,
        threshold: float,
        extra: Optional[Dict] = None,
    ) -> Dict[str, Any]:
        return {
            "camera_id": self._camera_id,
            "rule_name": rule_name,
            "triggered_at": datetime.now(timezone.utc).isoformat(),
            "value": value,
            "threshold": threshold,
            "extra_json": extra or {},
        }

    async def _send_webhook(self, alerts: List[Dict]) -> None:
        if not settings.ALERT_WEBHOOK_URL:
            return
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                await client.post(settings.ALERT_WEBHOOK_URL, json={"alerts": alerts})
        except Exception as exc:
            logger.warning("Webhook delivery failed: %s", exc)
