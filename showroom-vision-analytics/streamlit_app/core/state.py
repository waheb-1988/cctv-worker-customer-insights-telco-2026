"""
Module-level singleton holding the YOLO engine + analyzers + latest frame.
Persists across Streamlit reruns for a single-user deployment.
"""
from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from .config import (
    CONFIDENCE_THRESHOLD,
    CUSTOMER_IGNORED_SEC,
    FRAME_SKIP,
    HIGH_TRAFFIC_COUNT,
    NO_WORKER_ALERT_SEC,
    WORKER_IDLE_DURATION_SEC,
    WORKER_IDLE_SCORE_THRESHOLD,
    YOLO_MODEL_PATH,
)


class AppState:
    """Singleton accessed via AppState.get()."""

    _instance: Optional["AppState"] = None
    _init_lock = threading.Lock()

    # ── factory ───────────────────────────────────────────────────────────────

    @classmethod
    def get(cls) -> "AppState":
        if cls._instance is None:
            with cls._init_lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    # ── constructor ───────────────────────────────────────────────────────────

    def __init__(self) -> None:
        # Lazy-loaded YOLO
        self._engine = None
        self._engine_lock = threading.Lock()

        # Video capture
        self._cap: Optional[cv2.VideoCapture] = None
        self._source: Optional[str] = None
        self._thread: Optional[threading.Thread] = None
        self._running = False

        # Latest frame (protected by lock)
        self._frame: Optional[np.ndarray] = None
        self._raw_frame: Optional[np.ndarray] = None
        self._detections: List[dict] = []
        self._frame_lock = threading.Lock()
        self._frame_number = 0

        # Per-track analyzers (imported lazily to avoid circular import)
        self._worker_az = None
        self._customer_az = None

        # Alerts ring buffer
        self._alerts: List[dict] = []
        self._alert_lock = threading.Lock()
        self._no_worker_since: Optional[float] = None
        self._customer_ignored_since: Optional[float] = None

        # Heatmap accumulators: {label: [(cx, cy), ...]}
        self._heatmap_points: Dict[str, List[Tuple[float, float]]] = {
            "worker": [], "customer": [], "combined": []
        }
        self._heatmap_lock = threading.Lock()

    # ── YOLO engine (lazy) ────────────────────────────────────────────────────

    @property
    def engine(self):
        with self._engine_lock:
            if self._engine is None:
                from detection.yolo_engine import YOLOEngine
                self._engine = YOLOEngine(YOLO_MODEL_PATH, FRAME_SKIP, CONFIDENCE_THRESHOLD)
            return self._engine

    # ── analyzers (lazy) ──────────────────────────────────────────────────────

    @property
    def worker_az(self):
        if self._worker_az is None:
            from detection.worker_analyzer import WorkerEffortAnalyzer
            self._worker_az = WorkerEffortAnalyzer()
        return self._worker_az

    @property
    def customer_az(self):
        if self._customer_az is None:
            from detection.customer_analyzer import CustomerBehaviorAnalyzer
            self._customer_az = CustomerBehaviorAnalyzer()
        return self._customer_az

    # ── video stream control ──────────────────────────────────────────────────

    def start_stream(self, source: str) -> None:
        if self._running and self._source == source:
            return
        self.stop_stream()
        self._source = source
        self._running = True
        self._thread = threading.Thread(
            target=self._capture_loop, daemon=True, name="capture"
        )
        self._thread.start()

    def stop_stream(self) -> None:
        self._running = False
        if self._thread:
            self._thread.join(timeout=3)
        if self._cap:
            self._cap.release()
        self._cap = None
        self._thread = None

    def is_running(self) -> bool:
        return self._running

    # ── frame access ──────────────────────────────────────────────────────────

    def get_frame(self) -> Tuple[Optional[np.ndarray], List[dict]]:
        with self._frame_lock:
            return (
                self._frame.copy() if self._frame is not None else None,
                list(self._detections),
            )

    def get_raw_frame(self) -> Optional[np.ndarray]:
        with self._frame_lock:
            return self._raw_frame.copy() if self._raw_frame is not None else None

    @property
    def frame_number(self) -> int:
        return self._frame_number

    # ── heatmap data ──────────────────────────────────────────────────────────

    def get_heatmap_points(self, label: str) -> List[Tuple[float, float]]:
        with self._heatmap_lock:
            return list(self._heatmap_points.get(label, []))

    def clear_heatmap(self) -> None:
        with self._heatmap_lock:
            for k in self._heatmap_points:
                self._heatmap_points[k].clear()

    # ── alerts ────────────────────────────────────────────────────────────────

    def get_alerts(self, n: int = 20) -> List[dict]:
        with self._alert_lock:
            return list(self._alerts[-n:])

    def _push_alert(self, rule: str, value: float, threshold: float) -> None:
        alert = {
            "rule_name": rule,
            "value": value,
            "threshold": threshold,
            "ts": datetime.now(timezone.utc).isoformat(),
        }
        with self._alert_lock:
            self._alerts.append(alert)
            if len(self._alerts) > 200:
                self._alerts = self._alerts[-200:]
        # Also persist to DB
        try:
            from .database import insert_alert
            insert_alert(rule, value, threshold)
        except Exception:
            pass

    # ── capture loop (background thread) ─────────────────────────────────────

    def _capture_loop(self) -> None:
        src = self._source
        try:
            src_arg = int(src) if src and src.isdigit() else src
        except (ValueError, TypeError):
            src_arg = src

        cap = cv2.VideoCapture(src_arg)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 2)
        self._cap = cap

        frame_count = 0

        while self._running:
            ret, frame = cap.read()
            if not ret:
                if isinstance(src_arg, str):  # video file — loop it
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue
                time.sleep(0.1)
                continue

            frame_count += 1
            if frame_count % FRAME_SKIP != 0:
                continue

            now = datetime.now(timezone.utc)
            detections = self.engine.infer(frame)
            annotated = self.engine.annotate(frame.copy(), detections)

            # Update analyzers
            worker_centers = [(d["cx"], d["cy"]) for d in detections if d["label"] == "worker"]
            customer_centers = [(d["cx"], d["cy"]) for d in detections if d["label"] == "customer"]

            for d in detections:
                if d["label"] == "worker":
                    snap = self.worker_az.update(d["track_id"], d["cx"], d["cy"], now, customer_centers)
                    self._maybe_worker_idle_alert(snap)
                elif d["label"] == "customer":
                    self.customer_az.update(d["track_id"], d["cx"], d["cy"], now, worker_centers)

            # Heatmap accumulation
            with self._heatmap_lock:
                for d in detections:
                    pt = (d["cx"], d["cy"])
                    lbl = d["label"]
                    if lbl in ("worker", "customer"):
                        self._heatmap_points[lbl].append(pt)
                        self._heatmap_points["combined"].append(pt)
                    # Cap size
                    for k in self._heatmap_points:
                        if len(self._heatmap_points[k]) > 50_000:
                            self._heatmap_points[k] = self._heatmap_points[k][-50_000:]

            # No-worker and customer-ignored alerts
            self._check_presence_alerts(len(worker_centers), len(customer_centers), now)

            # Store frame
            with self._frame_lock:
                self._frame = annotated
                self._raw_frame = frame
                self._detections = detections
                self._frame_number = frame_count

            # Persist periodic DB snapshot (every ~30 frames)
            if frame_count % 30 == 0:
                self._persist_snapshots(now)

        cap.release()

    def _maybe_worker_idle_alert(self, snap) -> None:
        if snap is None:
            return
        if snap.is_idle and snap.activity_score < WORKER_IDLE_SCORE_THRESHOLD:
            self._push_alert("worker_idle_too_long", snap.activity_score, WORKER_IDLE_SCORE_THRESHOLD)

    def _check_presence_alerts(self, n_workers: int, n_customers: int, now: datetime) -> None:
        ts = now.timestamp()
        if n_workers == 0:
            if self._no_worker_since is None:
                self._no_worker_since = ts
            elif ts - self._no_worker_since > NO_WORKER_ALERT_SEC:
                self._push_alert("no_worker_in_showroom", 0, 1)
                self._no_worker_since = ts  # re-arm
        else:
            self._no_worker_since = None

        if n_customers > 0 and n_workers == 0:
            if self._customer_ignored_since is None:
                self._customer_ignored_since = ts
            elif ts - self._customer_ignored_since > CUSTOMER_IGNORED_SEC:
                self._push_alert("customer_ignored", n_customers, 0)
                self._customer_ignored_since = ts
        else:
            self._customer_ignored_since = None

        if n_customers > HIGH_TRAFFIC_COUNT:
            self._push_alert("high_traffic", n_customers, HIGH_TRAFFIC_COUNT)

    def _persist_snapshots(self, now: datetime) -> None:
        try:
            from .database import insert_worker_event, insert_customer_event
            for tid in self.worker_az.active_worker_ids:
                snap = self.worker_az.get_summary(tid)
                if snap:
                    insert_worker_event(
                        tid, snap["average_score"], snap["status"],
                        snap.get("current_zone"), snap.get("engagement_count", 0) > 0
                    )
            for tid in self.customer_az.active_customer_ids:
                j = self.customer_az.get_customer_journey(tid, now)
                if j:
                    insert_customer_event(tid, "update", j.get("current_zone"), j.get("total_dwell_seconds", 0))
        except Exception:
            pass
