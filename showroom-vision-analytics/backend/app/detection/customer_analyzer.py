"""Customer behavior analysis: entry/exit, zone journeys, behavior classification."""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from ..core.config import settings
from .worker_analyzer import _point_in_polygon

# ── Behavior thresholds ───────────────────────────────────────────────────────

BROWSER_MAX_SEC = 300          # < 5 min  → Browser
INTERESTED_MIN_SEC = 600       # > 10 min + ≥ 2 zones
FOLLOW_UP_SEC = 900            # > 15 min → follow-up flag
HIGH_INTENT_ZONE = "test_drive_desk"


# ── Data structures ───────────────────────────────────────────────────────────

@dataclass
class ZoneStay:
    zone_name: str
    entry_time: datetime
    exit_time: Optional[datetime] = None
    revisit: bool = False

    @property
    def dwell_seconds(self) -> float:
        if self.exit_time is None:
            return 0.0
        return (self.exit_time - self.entry_time).total_seconds()


@dataclass
class CustomerState:
    track_id: int
    entry_time: datetime
    positions: List[Tuple[float, float]] = field(default_factory=list)
    current_zone: Optional[str] = None
    zone_entry_time: Optional[datetime] = None
    completed_stays: List[ZoneStay] = field(default_factory=list)
    journey: List[str] = field(default_factory=list)      # ordered zone names
    worker_interactions: int = 0
    exit_time: Optional[datetime] = None
    is_active: bool = True
    # raw zone visit counts (for revisit detection)
    zone_visit_counts: Dict[str, int] = field(default_factory=lambda: defaultdict(int))


@dataclass
class CustomerSnapshot:
    track_id: int
    entry_time: datetime
    total_dwell_sec: float
    current_zone: Optional[str]
    zone_sequence: List[str]
    behavior_type: str
    conversion_signals: List[str]
    worker_interactions: int
    zones_visited: List[str]
    is_active: bool


# ── Analyzer ──────────────────────────────────────────────────────────────────

class CustomerBehaviorAnalyzer:
    """
    Tracks every detected customer from first appearance to exit.
    """

    def __init__(self) -> None:
        self._zones: Dict[str, List[List[float]]] = {
            k: [[float(p[0]), float(p[1])] for p in v]
            for k, v in settings.ZONES.items()
        }
        self._entry_zone: List[List[float]] = [
            [float(p[0]), float(p[1])] for p in settings.ENTRY_ZONE
        ]
        self._customers: Dict[int, CustomerState] = {}
        self._hourly_counts: Dict[str, int] = defaultdict(int)

    # ── public ────────────────────────────────────────────────────────────────

    def update(
        self,
        track_id: int,
        cx: float,
        cy: float,
        timestamp: datetime,
        worker_centers: List[Tuple[float, float]],
    ) -> CustomerSnapshot:
        state = self._customers.setdefault(
            track_id,
            CustomerState(track_id=track_id, entry_time=timestamp),
        )
        # Increment hourly bucket on first appearance
        if not state.positions:
            bucket = timestamp.strftime("%Y-%m-%d-%H")
            self._hourly_counts[bucket] += 1

        state.positions.append((cx, cy))

        # Zone tracking
        detected_zone = self._detect_zone((cx, cy))
        if detected_zone != state.current_zone:
            # Close previous zone stay
            if state.current_zone is not None and state.zone_entry_time is not None:
                stay = ZoneStay(
                    zone_name=state.current_zone,
                    entry_time=state.zone_entry_time,
                    exit_time=timestamp,
                    revisit=state.zone_visit_counts[state.current_zone] > 1,
                )
                state.completed_stays.append(stay)
                state.journey.append(state.current_zone)

            state.current_zone = detected_zone
            state.zone_entry_time = timestamp if detected_zone else None
            if detected_zone:
                state.zone_visit_counts[detected_zone] += 1

        # Worker proximity
        if any(math.dist((cx, cy), wpos) < 150 for wpos in worker_centers):
            state.worker_interactions += 1

        now_dwell = (timestamp - state.entry_time).total_seconds()
        behavior = self._classify(state, timestamp)
        signals = self._conversion_signals(state, timestamp)

        return CustomerSnapshot(
            track_id=track_id,
            entry_time=state.entry_time,
            total_dwell_sec=now_dwell,
            current_zone=state.current_zone,
            zone_sequence=list(state.journey),
            behavior_type=behavior,
            conversion_signals=signals,
            worker_interactions=state.worker_interactions,
            zones_visited=list(state.zone_visit_counts.keys()),
            is_active=state.is_active,
        )

    def mark_exit(self, track_id: int, timestamp: datetime) -> None:
        if state := self._customers.get(track_id):
            state.exit_time = timestamp
            state.is_active = False

    def get_customer_journey(self, track_id: int, now: datetime) -> Optional[Dict]:
        state = self._customers.get(track_id)
        if not state:
            return None
        dwell = (
            (state.exit_time - state.entry_time).total_seconds()
            if state.exit_time
            else (now - state.entry_time).total_seconds()
        )
        return {
            "customer_id": track_id,
            "track_id": track_id,
            "entry_time": state.entry_time.isoformat(),
            "exit_time": state.exit_time.isoformat() if state.exit_time else None,
            "total_dwell_seconds": round(dwell, 1),
            "zone_sequence": list(state.journey),
            "behavior_type": self._classify(state, now),
            "conversion_signals": self._conversion_signals(state, now),
            "worker_interactions": state.worker_interactions,
        }

    def get_summary(self, since: datetime, until: datetime) -> Dict:
        relevant = [
            c for c in self._customers.values()
            if since <= c.entry_time <= until
        ]
        total = len(relevant)
        if total == 0:
            return {
                "total_customers": 0,
                "avg_dwell_seconds": 0.0,
                "browser_count": 0,
                "interested_count": 0,
                "engaged_count": 0,
                "lost_count": 0,
                "conversion_rate": 0.0,
                "zone_stats": [],
            }

        dwells = []
        behavior_counts: Dict[str, int] = defaultdict(int)
        zone_dwells: Dict[str, List[float]] = defaultdict(list)

        for c in relevant:
            ref = until
            dwell = (
                (c.exit_time - c.entry_time).total_seconds()
                if c.exit_time
                else (ref - c.entry_time).total_seconds()
            )
            dwells.append(dwell)
            btype = self._classify(c, ref)
            behavior_counts[btype] += 1
            for stay in c.completed_stays:
                zone_dwells[stay.zone_name].append(stay.dwell_seconds)

        zone_stats = [
            {
                "zone_name": z,
                "avg_dwell_seconds": round(sum(v) / len(v), 1),
                "visit_count": len(v),
                "unique_customers": len({c.track_id for c in relevant for s in c.completed_stays if s.zone_name == z}),
                "hot_rank": 0,
            }
            for z, v in sorted(zone_dwells.items(), key=lambda x: -sum(x[1]))
        ]
        for rank, stat in enumerate(zone_stats, 1):
            stat["hot_rank"] = rank

        engaged = behavior_counts.get("Engaged", 0)
        return {
            "total_customers": total,
            "avg_dwell_seconds": round(sum(dwells) / len(dwells), 1),
            "browser_count": behavior_counts.get("Browser", 0),
            "interested_count": behavior_counts.get("Interested", 0),
            "engaged_count": engaged,
            "lost_count": behavior_counts.get("Lost", 0),
            "conversion_rate": round(engaged / total * 100, 1),
            "zone_stats": zone_stats,
        }

    @property
    def hourly_counts(self) -> Dict[str, int]:
        return dict(self._hourly_counts)

    @property
    def active_customer_ids(self) -> List[int]:
        return [tid for tid, s in self._customers.items() if s.is_active]

    def remove_stale(self, active_track_ids: set[int], now: datetime) -> None:
        for tid, state in list(self._customers.items()):
            if tid not in active_track_ids and state.is_active:
                self.mark_exit(tid, now)

    # ── classification ────────────────────────────────────────────────────────

    def _classify(self, state: CustomerState, now: datetime) -> str:
        dwell = (
            (state.exit_time or now) - state.entry_time
        ).total_seconds()
        n_zones = len(state.zone_visit_counts)

        if dwell < BROWSER_MAX_SEC:
            return "Browser"
        if state.worker_interactions > 0 and dwell >= INTERESTING_ENGAGED_THRESHOLD:
            return "Engaged"
        if dwell >= INTERESTED_MIN_SEC and n_zones >= 2:
            return "Interested"
        return "Lost"

    def _conversion_signals(self, state: CustomerState, now: datetime) -> List[str]:
        signals: List[str] = []
        dwell = ((state.exit_time or now) - state.entry_time).total_seconds()
        if HIGH_INTENT_ZONE in state.zone_visit_counts:
            signals.append("high_intent")
        if dwell >= FOLLOW_UP_SEC:
            signals.append("follow_up")
        if state.worker_interactions > 1:
            signals.append("serious_buyer")
        return signals

    def _detect_zone(self, point: Tuple[float, float]) -> Optional[str]:
        for name, poly in self._zones.items():
            if _point_in_polygon(point, poly):
                return name
        return None


# Threshold used inside _classify (defined after class to avoid forward ref)
INTERESTING_ENGAGED_THRESHOLD = 600  # seconds
