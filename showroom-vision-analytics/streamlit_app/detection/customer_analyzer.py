"""Customer behavior analyzer — zone visits, dwell time, journey, conversion signals."""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from core.config import ZONES
from .worker_analyzer import _pip

_BROWSER_MAX = 300
_INTERESTED_MIN = 600
_FOLLOW_UP_MIN = 900
_HIGH_INTENT_ZONE = "Test Drive Desk"
_PROXIMITY_PX = 150


@dataclass
class _Stay:
    zone: str
    entry_ts: datetime
    exit_ts: Optional[datetime] = None

    @property
    def dwell(self) -> float:
        if self.exit_ts is None:
            return 0.0
        return (self.exit_ts - self.entry_ts).total_seconds()


@dataclass
class _State:
    track_id: int
    entry_ts: datetime
    positions: List[Tuple[float, float]] = field(default_factory=list)
    current_zone: Optional[str] = None
    zone_entry_ts: Optional[datetime] = None
    completed_stays: List[_Stay] = field(default_factory=list)
    journey: List[str] = field(default_factory=list)
    zone_counts: Dict[str, int] = field(default_factory=lambda: defaultdict(int))
    worker_interactions: int = 0
    exit_ts: Optional[datetime] = None
    is_active: bool = True


@dataclass
class CustomerSnapshot:
    track_id: int
    entry_ts: datetime
    total_dwell_sec: float
    current_zone: Optional[str]
    zone_sequence: List[str]
    behavior_type: str
    conversion_signals: List[str]
    worker_interactions: int
    is_active: bool


class CustomerBehaviorAnalyzer:
    def __init__(self) -> None:
        self._zones = {k: [[float(p[0]), float(p[1])] for p in v] for k, v in ZONES.items()}
        self._states: Dict[int, _State] = {}
        self._hourly: Dict[str, int] = defaultdict(int)

    def update(
        self,
        track_id: int,
        cx: float,
        cy: float,
        ts: datetime,
        worker_centers: List[Tuple[float, float]],
    ) -> CustomerSnapshot:
        s = self._states.setdefault(track_id, _State(track_id=track_id, entry_ts=ts))
        if not s.positions:
            self._hourly[ts.strftime("%Y-%m-%d-%H")] += 1

        s.positions.append((cx, cy))

        zone = self._zone_of((cx, cy))
        if zone != s.current_zone:
            if s.current_zone and s.zone_entry_ts:
                stay = _Stay(s.current_zone, s.zone_entry_ts, ts)
                s.completed_stays.append(stay)
                s.journey.append(s.current_zone)
            s.current_zone = zone
            s.zone_entry_ts = ts if zone else None
            if zone:
                s.zone_counts[zone] += 1

        if any(math.dist((cx, cy), wp) < _PROXIMITY_PX for wp in worker_centers):
            s.worker_interactions += 1

        dwell = (ts - s.entry_ts).total_seconds()
        return CustomerSnapshot(
            track_id=track_id,
            entry_ts=s.entry_ts,
            total_dwell_sec=dwell,
            current_zone=s.current_zone,
            zone_sequence=list(s.journey),
            behavior_type=_classify(s, ts),
            conversion_signals=_signals(s, ts),
            worker_interactions=s.worker_interactions,
            is_active=s.is_active,
        )

    def mark_exit(self, track_id: int, ts: datetime) -> None:
        if s := self._states.get(track_id):
            s.exit_ts = ts
            s.is_active = False

    def get_customer_journey(self, track_id: int, now: datetime) -> Optional[dict]:
        s = self._states.get(track_id)
        if not s:
            return None
        dwell = ((s.exit_ts or now) - s.entry_ts).total_seconds()
        return {
            "customer_id": track_id,
            "track_id": track_id,
            "entry_time": s.entry_ts.isoformat(),
            "exit_time": s.exit_ts.isoformat() if s.exit_ts else None,
            "total_dwell_seconds": round(dwell, 1),
            "zone_sequence": list(s.journey),
            "behavior_type": _classify(s, now),
            "conversion_signals": _signals(s, now),
            "worker_interactions": s.worker_interactions,
            "current_zone": s.current_zone,
        }

    @property
    def active_customer_ids(self) -> List[int]:
        return [tid for tid, s in self._states.items() if s.is_active]

    @property
    def hourly_counts(self) -> Dict[str, int]:
        return dict(self._hourly)

    def _zone_of(self, pt: Tuple[float, float]) -> Optional[str]:
        for name, poly in self._zones.items():
            if _pip(pt, poly):
                return name
        return None


def _classify(s: _State, now: datetime) -> str:
    dwell = ((s.exit_ts or now) - s.entry_ts).total_seconds()
    if dwell < _BROWSER_MAX:
        return "Browser"
    if s.worker_interactions > 0 and dwell >= _INTERESTED_MIN:
        return "Engaged"
    if dwell >= _INTERESTED_MIN and len(s.zone_counts) >= 2:
        return "Interested"
    return "Lost"


def _signals(s: _State, now: datetime) -> List[str]:
    sigs: List[str] = []
    dwell = ((s.exit_ts or now) - s.entry_ts).total_seconds()
    if _HIGH_INTENT_ZONE in s.zone_counts:
        sigs.append("high_intent")
    if dwell >= _FOLLOW_UP_MIN:
        sigs.append("follow_up")
    if s.worker_interactions > 1:
        sigs.append("serious_buyer")
    return sigs
