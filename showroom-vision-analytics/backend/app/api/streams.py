"""WebSocket endpoint streaming annotated MJPEG frames + JSON metadata."""
from __future__ import annotations

import asyncio
import base64
import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ..core.config import settings
from ..detection.customer_analyzer import CustomerBehaviorAnalyzer
from ..detection.worker_analyzer import WorkerEffortAnalyzer
from ..detection.yolo_engine import get_engine
from ..models.schemas import DetectionResult, FrameMetadata, WSMessage, BoundingBox
from ..services.alert_service import AlertService

logger = logging.getLogger(__name__)
router = APIRouter()

# Per-camera analyzer singletons (shared across WS sessions)
_worker_analyzers: Dict[str, WorkerEffortAnalyzer] = {}
_customer_analyzers: Dict[str, CustomerBehaviorAnalyzer] = {}
_alert_services: Dict[str, AlertService] = {}


def _get_analyzers(camera_id: str):
    if camera_id not in _worker_analyzers:
        _worker_analyzers[camera_id] = WorkerEffortAnalyzer()
        _customer_analyzers[camera_id] = CustomerBehaviorAnalyzer()
        _alert_services[camera_id] = AlertService(camera_id)
    return _worker_analyzers[camera_id], _customer_analyzers[camera_id], _alert_services[camera_id]


@router.websocket("/live/{camera_id}")
async def live_stream(websocket: WebSocket, camera_id: str):
    await websocket.accept()
    logger.info("WS client connected to camera %s", camera_id)
    engine = get_engine()
    worker_az, customer_az, alert_svc = _get_analyzers(camera_id)
    frame_num = 0

    try:
        async for jpeg_bytes, detections in engine.frame_generator(camera_id, fps=15):
            now = datetime.now(timezone.utc)
            frame_num += 1

            # Separate workers and customers
            worker_centers = [
                (d.cx, d.cy) for d in detections if d.label == "worker"
            ]
            customer_centers = [
                (d.cx, d.cy) for d in detections if d.label == "customer"
            ]

            # Update analyzers
            for det in detections:
                if det.label == "worker":
                    worker_az.update(det.track_id, det.cx, det.cy, now, customer_centers)
                elif det.label == "customer":
                    customer_az.update(det.track_id, det.cx, det.cy, now, worker_centers)

            # Check alerts
            active_alerts = await alert_svc.check(
                worker_snapshots=[
                    worker_az.get_summary(tid) for tid in worker_az.active_worker_ids
                ],
                customer_count=len(customer_az.active_customer_ids),
                worker_count=len(worker_az.active_worker_ids),
            )

            det_results = [
                DetectionResult(
                    track_id=d.track_id,
                    bbox=BoundingBox(x1=d.bbox[0], y1=d.bbox[1], x2=d.bbox[2], y2=d.bbox[3]),
                    confidence=round(d.confidence, 3),
                    class_id=d.class_id,
                    class_name=d.class_name,
                    label=d.label,
                    cx=d.cx,
                    cy=d.cy,
                )
                for d in detections
            ]

            metadata = FrameMetadata(
                camera_id=camera_id,
                timestamp=now,
                frame_number=frame_num,
                detections=det_results,
                worker_count=len(worker_centers),
                customer_count=len(customer_centers),
                active_alerts=[a["rule_name"] for a in active_alerts],
            )

            # Send frame as base64 + metadata
            frame_b64 = base64.b64encode(jpeg_bytes).decode()
            msg: Dict[str, Any] = {
                "type": "frame",
                "frame": frame_b64,
                "metadata": metadata.model_dump(mode="json"),
            }

            await websocket.send_text(json.dumps(msg))

            # Also push alert payloads separately so the front-end can render them
            for alert in active_alerts:
                alert_msg = WSMessage(type="alert", payload=alert)
                await websocket.send_text(alert_msg.model_dump_json())

            # Yield to event loop briefly
            await asyncio.sleep(0)

    except WebSocketDisconnect:
        logger.info("WS client disconnected from camera %s", camera_id)
    except Exception as exc:
        logger.exception("WS error on camera %s: %s", camera_id, exc)
        try:
            await websocket.close(code=1011)
        except Exception:
            pass
