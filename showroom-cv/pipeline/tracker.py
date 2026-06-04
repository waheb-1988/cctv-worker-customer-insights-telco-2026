"""ByteTrack wrapper for persistent person tracking."""
from __future__ import annotations

import supervision as sv


class Tracker:
    def __init__(self) -> None:
        self._tracker = sv.ByteTrack()
        self._active_ids: set[int] = set()

    def update(self, detections: sv.Detections) -> sv.Detections:
        """Assign tracker_ids to detections and return the updated Detections."""
        tracked = self._tracker.update_with_detections(detections)
        if tracked.tracker_id is not None and len(tracked.tracker_id) > 0:
            self._active_ids = set(int(t) for t in tracked.tracker_id)
        else:
            self._active_ids = set()
        return tracked

    def get_active_ids(self) -> set[int]:
        """Return the set of track IDs seen in the last update."""
        return self._active_ids

    def reset(self) -> None:
        self._tracker = sv.ByteTrack()
        self._active_ids = set()
