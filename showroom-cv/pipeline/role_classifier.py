"""Classifies a track ID as Worker or Customer."""
from __future__ import annotations

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from config import KNOWN_WORKER_IDS


class RoleClassifier:
    def classify(self, track_id: int) -> str:
        """Return 'Worker' if track_id is in KNOWN_WORKER_IDS, else 'Customer'."""
        return "Worker" if track_id in KNOWN_WORKER_IDS else "Customer"

    def get_color(self, role: str) -> tuple:
        """BGR color for bounding-box drawing.
        Worker → red-ish (50, 50, 255)
        Customer → green-ish (50, 200, 50)
        """
        return (50, 50, 255) if role == "Worker" else (50, 200, 50)
