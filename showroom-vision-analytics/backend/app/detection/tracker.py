"""ByteTrack wrapper using the supervision library."""
from __future__ import annotations

import logging
from typing import List, Optional, Tuple

import numpy as np

from .yolo_engine import Detection

logger = logging.getLogger(__name__)


class ByteTracker:
    """Wraps supervision.ByteTrack to assign persistent track IDs across frames."""

    def __init__(
        self,
        track_activation_threshold: float = 0.25,
        lost_track_buffer: int = 30,
        minimum_matching_threshold: float = 0.8,
        frame_rate: int = 15,
    ) -> None:
        try:
            import supervision as sv  # type: ignore

            self._tracker = sv.ByteTrack(
                track_activation_threshold=track_activation_threshold,
                lost_track_buffer=lost_track_buffer,
                minimum_matching_threshold=minimum_matching_threshold,
                frame_rate=frame_rate,
            )
            self._sv = sv
            self._available = True
        except ImportError:
            logger.warning("supervision not available — tracker in pass-through mode.")
            self._tracker = None
            self._available = False

    def update(
        self,
        detections: List[Detection],
        frame_shape: Tuple[int, int],
    ) -> List[Detection]:
        """Return detections with updated track IDs from ByteTrack."""
        if not self._available or not detections or self._tracker is None:
            return detections

        # Build arrays for supervision
        xyxy = np.array([[*d.bbox] for d in detections], dtype=np.float32)
        confidence = np.array([d.confidence for d in detections], dtype=np.float32)
        class_ids = np.array([d.class_id for d in detections], dtype=int)

        sv_dets = self._sv.Detections(
            xyxy=xyxy,
            confidence=confidence,
            class_id=class_ids,
        )

        tracked = self._tracker.update_with_detections(sv_dets)

        # Map tracked IDs back to Detection objects by bbox proximity
        updated: List[Detection] = []
        for i, (tx1, ty1, tx2, ty2) in enumerate(tracked.xyxy):
            track_id = int(tracked.tracker_id[i]) if tracked.tracker_id is not None else -1
            # Find nearest original detection
            best_idx = self._nearest_detection(
                (tx1, ty1, tx2, ty2), [(d.bbox) for d in detections]
            )
            if best_idx is not None:
                orig = detections[best_idx]
                updated.append(
                    Detection(
                        track_id=track_id,
                        bbox=orig.bbox,
                        confidence=orig.confidence,
                        class_id=orig.class_id,
                        class_name=orig.class_name,
                        label=orig.label,
                        cx=orig.cx,
                        cy=orig.cy,
                    )
                )
        return updated if updated else detections

    @staticmethod
    def _nearest_detection(
        target_bbox: Tuple, bbox_list: List[Tuple], max_dist: float = 50.0
    ) -> Optional[int]:
        tx1, ty1, tx2, ty2 = target_bbox
        tcx, tcy = (tx1 + tx2) / 2, (ty1 + ty2) / 2
        best_idx: Optional[int] = None
        best_dist = max_dist
        for i, (x1, y1, x2, y2) in enumerate(bbox_list):
            dist = ((tcx - (x1 + x2) / 2) ** 2 + (tcy - (y1 + y2) / 2) ** 2) ** 0.5
            if dist < best_dist:
                best_dist = dist
                best_idx = i
        return best_idx
