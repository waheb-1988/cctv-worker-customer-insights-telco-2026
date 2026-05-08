"""YOLOv8 inference — loads model once, exposes infer() + annotate()."""
from __future__ import annotations

import logging
from typing import Dict, List, Tuple

import cv2
import numpy as np

logger = logging.getLogger(__name__)

# Try loading torch for CUDA detection — safe to skip if DLL is broken
try:
    import torch as _torch
    _CUDA = _torch.cuda.is_available()
except Exception:
    _torch = None  # type: ignore
    _CUDA = False

# COCO IDs we care about
_PERSON = 0
_CAR = 2
_PHONE = 67
_RELEVANT = [_PERSON]          # extend with _CAR, _PHONE if needed

_COLORS: Dict[str, Tuple[int, int, int]] = {
    "worker":   (0,  200, 60),
    "customer": (60, 140, 255),
    "person":   (200, 200, 0),
}


class YOLOEngine:
    def __init__(self, model_path: str, frame_skip: int = 3, conf: float = 0.35) -> None:
        self.frame_skip = frame_skip
        self.conf = conf
        self.device = "cuda" if _CUDA else "cpu"
        logger.info("Loading YOLO from %s on %s", model_path, self.device)

        self._model = None
        try:
            from ultralytics import YOLO  # type: ignore
            self._model = YOLO(model_path)
            self._model.to(self.device)
            logger.info("YOLO ready ✓")
        except Exception as exc:
            logger.warning("YOLO not available (%s) — using mock detections.", exc)

        # track IDs manually assigned as workers
        self._worker_ids: set[int] = set()

    def set_worker_ids(self, ids: set[int]) -> None:
        self._worker_ids = ids

    # ── inference ─────────────────────────────────────────────────────────────

    def infer(self, frame: np.ndarray) -> List[dict]:
        if self._model is None:
            return self._mock(frame)
        try:
            results = self._model.track(
                frame,
                persist=True,
                classes=_RELEVANT,
                conf=self.conf,
                verbose=False,
                device=self.device,
            )
            return self._parse(results)
        except Exception as exc:
            logger.error("Inference error: %s", exc)
            return []

    def _parse(self, results) -> List[dict]:
        dets: List[dict] = []
        for r in results:
            if r.boxes is None:
                continue
            for box in r.boxes:
                track_id = int(box.id[0]) if box.id is not None else -1
                x1, y1, x2, y2 = box.xyxy[0].tolist()
                conf = float(box.conf[0])
                cls_id = int(box.cls[0])
                cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
                label = self._label(track_id, cls_id)
                dets.append(dict(
                    track_id=track_id,
                    bbox=(x1, y1, x2, y2),
                    conf=round(conf, 3),
                    class_id=cls_id,
                    label=label,
                    cx=cx, cy=cy,
                ))
        return dets

    def _label(self, track_id: int, class_id: int) -> str:
        if class_id != _PERSON:
            return "object"
        return "worker" if track_id in self._worker_ids else "customer"

    # ── annotation ────────────────────────────────────────────────────────────

    def annotate(self, frame: np.ndarray, detections: List[dict]) -> np.ndarray:
        for d in detections:
            x1, y1, x2, y2 = (int(v) for v in d["bbox"])
            color = _COLORS.get(d["label"], (180, 180, 180))
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            txt = f"{d['label']}#{d['track_id']} {d['conf']:.2f}"
            (tw, th), _ = cv2.getTextSize(txt, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
            cv2.rectangle(frame, (x1, y1 - th - 6), (x1 + tw + 4, y1), color, -1)
            cv2.putText(frame, txt, (x1 + 2, y1 - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        return frame

    # ── mock (no GPU / no model) ───────────────────────────────────────────────

    def _mock(self, frame: np.ndarray) -> List[dict]:
        h, w = frame.shape[:2]
        import time
        t = time.time()
        dets = []
        for tid, (fx, fy) in enumerate([(0.25 + 0.05 * (t % 3), 0.4), (0.7, 0.55 + 0.03 * (t % 5))]):
            cx, cy = w * fx, h * fy
            dets.append(dict(
                track_id=tid, bbox=(cx - 40, cy - 80, cx + 40, cy + 80),
                conf=0.91, class_id=0,
                label="worker" if tid == 0 else "customer",
                cx=cx, cy=cy,
            ))
        return dets
