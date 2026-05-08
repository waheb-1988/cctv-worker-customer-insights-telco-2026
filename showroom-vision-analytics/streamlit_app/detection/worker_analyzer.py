"""Worker effort analyzer — stationary detection, velocity, engagement, effort score."""
from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Deque, Dict, List, Optional, Tuple

from core.config import INTERACTION_ZONES, ZONES

_STATIONARY_PX = 15
_STATIONARY_AFTER_SEC = 30
_PROXIMITY_PX = 150
_HIST = 60
_VEL_WIN = 10


@dataclass
class _Rec:
    cx: float; cy: float; ts: datetime


@dataclass
class WorkerSnapshot:
    track_id: int
    activity_score: float
    status: str
    zone: Optional[str]
    is_idle: bool
    engagement_count: int
    total_engagement_sec: float
    velocity_px_per_sec: float
    total_distance_px: float
    zones_visited: List[str]
    current_zone: Optional[str]
    timestamp: datetime


@dataclass
class _State:
    track_id: int
    hist: Deque[_Rec] = field(default_factory=lambda: deque(maxlen=_HIST))
    stationary_since: Optional[datetime] = None
    current_zone: Optional[str] = None
    engagement_start: Optional[datetime] = None
    engagement_count: int = 0
    total_engagement_sec: float = 0.0
    total_dist_px: float = 0.0
    zones_visited: set = field(default_factory=set)
    scores: Deque[float] = field(default_factory=lambda: deque(maxlen=600))
    first_seen: Optional[datetime] = None
    last_seen: Optional[datetime] = None


class WorkerEffortAnalyzer:
    def __init__(self) -> None:
        self._zones = {k: [[float(p[0]), float(p[1])] for p in v] for k, v in ZONES.items()}
        self._states: Dict[int, _State] = {}

    def update(
        self,
        track_id: int,
        cx: float,
        cy: float,
        ts: datetime,
        customer_centers: List[Tuple[float, float]],
    ) -> WorkerSnapshot:
        s = self._states.setdefault(track_id, _State(track_id))
        if s.first_seen is None:
            s.first_seen = ts
        s.last_seen = ts

        if s.hist:
            prev = s.hist[-1]
            dist = math.dist((cx, cy), (prev.cx, prev.cy))
            s.total_dist_px += dist
            if dist < _STATIONARY_PX:
                s.stationary_since = s.stationary_since or ts
            else:
                s.stationary_since = None
        s.hist.append(_Rec(cx, cy, ts))

        zone = self._zone_of((cx, cy))
        s.current_zone = zone
        if zone:
            s.zones_visited.add(zone)

        engaging = any(math.dist((cx, cy), cp) < _PROXIMITY_PX for cp in customer_centers)
        if engaging:
            s.engagement_start = s.engagement_start or ts
            s.engagement_count += 1 if s.engagement_start == ts else 0
        else:
            if s.engagement_start:
                s.total_engagement_sec += (ts - s.engagement_start).total_seconds()
                s.engagement_start = None

        score = self._score(s, ts)
        s.scores.append(score)

        idle_sec = (ts - s.stationary_since).total_seconds() if s.stationary_since else 0.0

        return WorkerSnapshot(
            track_id=track_id,
            activity_score=score,
            status=_status(score),
            zone=zone,
            is_idle=idle_sec > _STATIONARY_AFTER_SEC,
            engagement_count=s.engagement_count,
            total_engagement_sec=s.total_engagement_sec,
            velocity_px_per_sec=self._velocity(s),
            total_distance_px=s.total_dist_px,
            zones_visited=list(s.zones_visited),
            current_zone=zone,
            timestamp=ts,
        )

    def get_summary(self, track_id: int) -> Optional[dict]:
        s = self._states.get(track_id)
        if not s or not s.scores:
            return None
        scores = list(s.scores)
        avg = sum(scores) / len(scores)
        dur = (s.last_seen - s.first_seen).total_seconds() if s.first_seen and s.last_seen else 0.0
        return {
            "worker_id": track_id,
            "average_score": round(avg, 2),
            "peak_score": round(max(scores), 2),
            "status": _status(avg),
            "engagement_count": s.engagement_count,
            "total_engagement_sec": round(s.total_engagement_sec, 1),
            "customers_per_hour": round(s.engagement_count / (dur / 3600) if dur > 0 else 0.0, 2),
            "zones_visited": list(s.zones_visited),
            "current_zone": s.current_zone,
            "total_distance_px": round(s.total_dist_px, 1),
        }

    @property
    def active_worker_ids(self) -> List[int]:
        return list(self._states.keys())

    # ── private ───────────────────────────────────────────────────────────────

    def _score(self, s: _State, now: datetime) -> float:
        score = 50.0
        vel = self._velocity(s)
        score += min(25.0, vel * 0.5) - 12.5
        if s.stationary_since:
            idle = (now - s.stationary_since).total_seconds()
            if idle > _STATIONARY_AFTER_SEC:
                score -= min(35.0, (idle - _STATIONARY_AFTER_SEC) / 60 * 15)
        if s.engagement_start:
            score += 20.0
        elif s.engagement_count:
            score += min(10.0, s.engagement_count * 2.0)
        if s.current_zone in INTERACTION_ZONES:
            score += 8.0
        score += min(7.0, len(s.zones_visited) * 1.5)
        return max(0.0, min(100.0, score))

    def _velocity(self, s: _State) -> float:
        h = list(s.hist)
        if len(h) < 2:
            return 0.0
        w = h[-min(_VEL_WIN, len(h)):]
        d = sum(math.dist((w[i].cx, w[i].cy), (w[i-1].cx, w[i-1].cy)) for i in range(1, len(w)))
        t = (w[-1].ts - w[0].ts).total_seconds()
        return d / t if t > 0 else 0.0

    def _zone_of(self, pt: Tuple[float, float]) -> Optional[str]:
        for name, poly in self._zones.items():
            if _pip(pt, poly):
                return name
        return None


def _pip(pt: Tuple[float, float], poly: List[List[float]]) -> bool:
    x, y = pt; n = len(poly); inside = False; j = n - 1
    for i in range(n):
        xi, yi = poly[i]; xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _status(score: float) -> str:
    return "HIGH" if score >= 75 else ("MEDIUM" if score >= 40 else "LOW")
