"""PolygonZone management — enter/exit events and dwell-time tracking."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

import numpy as np
import supervision as sv

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from config import ZONE_CONFIGS, FPS


@dataclass
class ZoneEvent:
    track_id:   int
    zone_name:  str
    event:      str          # "enter" | "exit"
    frame:      int
    timestamp_s: float
    dwell_time: Optional[float] = None   # seconds; set on exit only


class ZoneManager:
    def __init__(self) -> None:
        self.zones:      List[sv.PolygonZone] = []
        self.zone_names: List[str]            = []
        self.zone_colors: List[tuple]         = []

        for zc in ZONE_CONFIGS:
            if not zc["coords"]:
                continue
            polygon = np.array(zc["coords"], dtype=np.int32)
            self.zones.append(sv.PolygonZone(polygon=polygon))
            self.zone_names.append(zc["name"])
            self.zone_colors.append(zc["color"])

        # {track_id: {zone_name: enter_frame}}
        self._inside: Dict[int, Dict[str, int]] = {}

    # ── public API ────────────────────────────────────────────────────────────

    def update(self, detections: sv.Detections, frame_count: int) -> List[ZoneEvent]:
        """Trigger all zones against current detections; return new events."""
        events: List[ZoneEvent] = []

        if detections.tracker_id is None or len(detections.tracker_id) == 0:
            return events

        for zone, zone_name in zip(self.zones, self.zone_names):
            in_zone_mask = zone.trigger(detections=detections)

            for tid_raw, inside in zip(detections.tracker_id, in_zone_mask):
                tid = int(tid_raw)

                if inside:
                    # Register entry if not already inside this zone
                    self._inside.setdefault(tid, {})
                    if zone_name not in self._inside[tid]:
                        self._inside[tid][zone_name] = frame_count
                        events.append(ZoneEvent(
                            track_id=tid,
                            zone_name=zone_name,
                            event="enter",
                            frame=frame_count,
                            timestamp_s=frame_count / FPS,
                        ))
                else:
                    # Register exit if previously inside
                    if tid in self._inside and zone_name in self._inside[tid]:
                        enter_frame = self._inside[tid].pop(zone_name)
                        dwell = (frame_count - enter_frame) / FPS
                        events.append(ZoneEvent(
                            track_id=tid,
                            zone_name=zone_name,
                            event="exit",
                            frame=frame_count,
                            timestamp_s=frame_count / FPS,
                            dwell_time=dwell,
                        ))

        return events

    def flush_remaining(self, final_frame: int) -> List[ZoneEvent]:
        """Emit exit events for everyone still inside at end of video."""
        events: List[ZoneEvent] = []
        for tid, zones in list(self._inside.items()):
            for zone_name, enter_frame in zones.items():
                dwell = (final_frame - enter_frame) / FPS
                events.append(ZoneEvent(
                    track_id=tid,
                    zone_name=zone_name,
                    event="exit",
                    frame=final_frame,
                    timestamp_s=final_frame / FPS,
                    dwell_time=dwell,
                ))
        self._inside.clear()
        return events

    def get_zone_of(self, track_id: int) -> Optional[str]:
        """Return the first zone the track is currently inside, or None."""
        zones = self._inside.get(track_id, {})
        return next(iter(zones), None)

    def get_zone_occupancy(self) -> Dict[str, int]:
        """Return {zone_name: current_person_count} for all configured zones."""
        occupancy: Dict[str, int] = {name: 0 for name in self.zone_names}
        for zones in self._inside.values():
            for zone_name in zones:
                if zone_name in occupancy:
                    occupancy[zone_name] += 1
        return occupancy
