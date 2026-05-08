"""Worker effort analysis: tracks movement, engagement, and computes effort scores."""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Deque, Dict, List, Optional, Tuple

from ..core.config import settings

# ── Constants ─────────────────────────────────────────────────────────────────

STATIONARY_PIXEL_THRESHOLD = 15       # px movement to count as moving
STATIONARY_PENALTY_AFTER_SEC = 30     # seconds before idle penalty kicks in
PROXIMITY_PIXELS = 150                 # px radius to count as engaging a customer
MAX_POSITION_HISTORY = 60             # keep last N positions
VELOCITY_WINDOW = 10                   # positions used for velocity calc

SCORE_HIGH = 75.0
SCORE_LOW = 40.0


# ── Data structures ───────────────────────────────────────────────────────────

@dataclass
class PositionRecord:
    cx: float
    cy: float
    ts: datetime


@dataclass
class WorkerState:
    track_id: int
    history: Deque[PositionRecord] = field(default_factory=lambda: deque(maxlen=MAX_POSITION_HISTORY))
    stationary_since: Optional[datetime] = None
    current_zone: Optional[str] = None
    engagement_start: Optional[datetime] = None
    engagement_count: int = 0
    total_engagement_sec: float = 0.0
    total_distance_px: float = 0.0
    zones_visited: set = field(default_factory=set)
    score_history: Deque[float] = field(default_factory=lambda: deque(maxlen=600))
    first_seen: Optional[datetime] = None
    last_seen: Optional[datetime] = None


@dataclass
class WorkerSnapshot:
    track_id: int
    activity_score: float
    status: str
    zone: Optional[str]
    engagement_count: int
    total_engagement_sec: float
    velocity_px_per_sec: float
    is_idle: bool
    total_distance_px: float
    zones_visited: List[str]
    timestamp: datetime


# ── Analyzer ──────────────────────────────────────────────────────────────────

class WorkerEffortAnalyzer:
    """
    Maintains state for all active workers and computes effort scores each frame.
    """

    def __init__(self) -> None:
        self._zones: Dict[str, List[List[float]]] = {
            k: [[float(p[0]), float(p[1])] for p in v]
            for k, v in settings.ZONES.items()
        }
        self._interaction_zones = set(settings.INTERACTION_ZONE_NAMES)
        self._workers: Dict[int, WorkerState] = {}

    # ── public ────────────────────────────────────────────────────────────────

    def update(
        self,
        track_id: int,
        cx: float,
        cy: float,
        timestamp: datetime,
        customer_centers: List[Tuple[float, float]],
    ) -> WorkerSnapshot:
        state = self._workers.setdefault(track_id, WorkerState(track_id=track_id))

        if state.first_seen is None:
            state.first_seen = timestamp
        state.last_seen = timestamp

        # Position history
        rec = PositionRecord(cx=cx, cy=cy, ts=timestamp)
        if state.history:
            prev = state.history[-1]
            dist = math.dist((cx, cy), (prev.cx, prev.cy))
            state.total_distance_px += dist
            if dist < STATIONARY_PIXEL_THRESHOLD:
                if state.stationary_since is None:
                    state.stationary_since = timestamp
            else:
                state.stationary_since = None
        state.history.append(rec)

        # Zone detection
        zone = self._get_zone((cx, cy))
        state.current_zone = zone
        if zone:
            state.zones_visited.add(zone)

        # Engagement detection
        is_engaging = any(
            math.dist((cx, cy), cpos) < PROXIMITY_PIXELS for cpos in customer_centers
        )
        if is_engaging:
            if state.engagement_start is None:
                state.engagement_start = timestamp
                state.engagement_count += 1
        else:
            if state.engagement_start is not None:
                dur = (timestamp - state.engagement_start).total_seconds()
                state.total_engagement_sec += dur
                state.engagement_start = None

        # Score computation
        score = self._compute_score(state, timestamp)
        state.score_history.append(score)

        velocity = self._velocity(state)
        idle_sec = (
            (timestamp - state.stationary_since).total_seconds()
            if state.stationary_since
            else 0.0
        )
        is_idle = idle_sec > STATIONARY_PENALTY_AFTER_SEC

        return WorkerSnapshot(
            track_id=track_id,
            activity_score=score,
            status=self._status(score),
            zone=zone,
            engagement_count=state.engagement_count,
            total_engagement_sec=state.total_engagement_sec
            + ((timestamp - state.engagement_start).total_seconds() if state.engagement_start else 0.0),
            velocity_px_per_sec=velocity,
            is_idle=is_idle,
            total_distance_px=state.total_distance_px,
            zones_visited=list(state.zones_visited),
            timestamp=timestamp,
        )

    def get_summary(self, track_id: int) -> Optional[Dict]:
        state = self._workers.get(track_id)
        if not state or not state.score_history:
            return None
        scores = list(state.score_history)
        avg = sum(scores) / len(scores)
        peak = max(scores)
        duration_sec = (
            (state.last_seen - state.first_seen).total_seconds()
            if state.first_seen and state.last_seen
            else 0.0
        )
        idle_sec = sum(
            1 for s in scores if s < SCORE_LOW
        ) * 1.0  # rough estimate
        customers_per_hour = (
            state.engagement_count / (duration_sec / 3600) if duration_sec > 0 else 0.0
        )
        return {
            "worker_id": track_id,
            "average_score": round(avg, 2),
            "peak_score": round(peak, 2),
            "status": self._status(avg),
            "total_active_seconds": duration_sec - idle_sec,
            "total_idle_seconds": idle_sec,
            "engagement_count": state.engagement_count,
            "avg_engagement_duration": (
                state.total_engagement_sec / state.engagement_count
                if state.engagement_count
                else 0.0
            ),
            "customers_per_hour": round(customers_per_hour, 2),
            "zones_visited": list(state.zones_visited),
        }

    def remove_stale(self, active_track_ids: set[int]) -> None:
        stale = [tid for tid in self._workers if tid not in active_track_ids]
        for tid in stale:
            del self._workers[tid]

    @property
    def active_worker_ids(self) -> List[int]:
        return list(self._workers.keys())

    # ── scoring ───────────────────────────────────────────────────────────────

    def _compute_score(self, state: WorkerState, now: datetime) -> float:
        score = 50.0

        # Movement component: +/- 25 points
        vel = self._velocity(state)
        # 0 vel → -25, 50+ px/s → +25
        movement_delta = min(25.0, vel * 0.5) - 12.5
        score += movement_delta

        # Idle penalty
        if state.stationary_since:
            idle_sec = (now - state.stationary_since).total_seconds()
            if idle_sec > STATIONARY_PENALTY_AFTER_SEC:
                excess = idle_sec - STATIONARY_PENALTY_AFTER_SEC
                penalty = min(35.0, excess / 60 * 15)
                score -= penalty

        # Engagement bonus
        if state.engagement_start:
            score += 20.0
        elif state.engagement_count > 0:
            recency_bonus = min(10.0, state.engagement_count * 2.0)
            score += recency_bonus

        # Interaction zone bonus
        if state.current_zone in self._interaction_zones:
            score += 8.0

        # Zone coverage bonus (more zones visited = higher effort)
        coverage_bonus = min(7.0, len(state.zones_visited) * 1.5)
        score += coverage_bonus

        return max(0.0, min(100.0, score))

    def _velocity(self, state: WorkerState) -> float:
        hist = list(state.history)
        if len(hist) < 2:
            return 0.0
        window = hist[-min(VELOCITY_WINDOW, len(hist)):]
        total_dist = sum(
            math.dist((window[i].cx, window[i].cy), (window[i - 1].cx, window[i - 1].cy))
            for i in range(1, len(window))
        )
        elapsed = (window[-1].ts - window[0].ts).total_seconds()
        return total_dist / elapsed if elapsed > 0 else 0.0

    # ── helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _status(score: float) -> str:
        if score >= SCORE_HIGH:
            return "HIGH"
        if score >= SCORE_LOW:
            return "MEDIUM"
        return "LOW"

    def _get_zone(self, point: Tuple[float, float]) -> Optional[str]:
        for name, poly in self._zones.items():
            if _point_in_polygon(point, poly):
                return name
        return None


# ── geometry helper ───────────────────────────────────────────────────────────

def _point_in_polygon(point: Tuple[float, float], polygon: List[List[float]]) -> bool:
    """Ray-casting algorithm for point-in-polygon test."""
    x, y = point
    n = len(polygon)
    inside = False
    j = n - 1
    for i in range(n):
        xi, yi = polygon[i]
        xj, yj = polygon[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi) + xi):
            inside = not inside
        j = i
    return inside
