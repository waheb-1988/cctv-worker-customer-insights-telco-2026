"""YOLOv8 real-time inference engine with multi-camera support."""
from __future__ import annotations

import asyncio
import base64
import logging
import threading
import time
from dataclasses import dataclass, field
from typing import AsyncGenerator, Dict, List, Optional, Tuple

import cv2
import numpy as np
import torch

from ..core.config import settings

logger = logging.getLogger(__name__)

# COCO class IDs relevant to showroom analytics
PERSON_CLASS_ID = 0
CAR_CLASS_ID = 2
PHONE_CLASS_ID = 67
RELEVANT_CLASSES = [PERSON_CLASS_ID, CAR_CLASS_ID, PHONE_CLASS_ID]

# Colours per label type (BGR)
LABEL_COLORS: Dict[str, Tuple[int, int, int]] = {
    "worker": (0, 200, 0),
    "customer": (0, 120, 255),
    "person": (180, 180, 0),
    "car": (255, 80, 0),
}


@dataclass
class Detection:
    track_id: int
    bbox: Tuple[float, float, float, float]  # x1, y1, x2, y2
    confidence: float
    class_id: int
    class_name: str
    label: str  # worker | customer | person
    cx: float
    cy: float


@dataclass
class StreamState:
    camera_id: str
    url: str
    latest_frame: Optional[np.ndarray] = None
    latest_detections: List[Detection] = field(default_factory=list)
    frame_number: int = 0
    last_update: float = 0.0
    running: bool = False
    thread: Optional[threading.Thread] = None
    lock: threading.Lock = field(default_factory=threading.Lock)


class YOLOEngine:
    """Loads YOLOv8x once and manages per-camera capture threads."""

    def __init__(self, model_path: str = "yolov8x.pt", frame_skip: int = 3) -> None:
        self.frame_skip = frame_skip
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        logger.info("Loading YOLO model %s on %s", model_path, self.device)

        try:
            from ultralytics import YOLO  # type: ignore
            self._model = YOLO(model_path)
            self._model.to(self.device)
        except Exception as exc:
            logger.warning("YOLO load failed (%s). Using mock engine.", exc)
            self._model = None  # type: ignore

        # worker track IDs are assigned externally via set_worker_ids()
        self._worker_track_ids: set[int] = set()
        self._streams: Dict[str, StreamState] = {}

    # ── public API ────────────────────────────────────────────────────────────

    def set_worker_ids(self, track_ids: set[int]) -> None:
        self._worker_track_ids = track_ids

    def add_camera(self, camera_id: str, url: str) -> None:
        if camera_id in self._streams:
            self.remove_camera(camera_id)

        state = StreamState(camera_id=camera_id, url=url)
        state.running = True
        state.thread = threading.Thread(
            target=self._capture_loop,
            args=(state,),
            daemon=True,
            name=f"cam-{camera_id}",
        )
        self._streams[camera_id] = state
        state.thread.start()
        logger.info("Camera %s started (%s)", camera_id, url)

    def remove_camera(self, camera_id: str) -> None:
        if state := self._streams.pop(camera_id, None):
            state.running = False
            if state.thread:
                state.thread.join(timeout=3)

    def get_latest(self, camera_id: str) -> Optional[Tuple[np.ndarray, List[Detection]]]:
        state = self._streams.get(camera_id)
        if not state:
            return None
        with state.lock:
            if state.latest_frame is None:
                return None
            return state.latest_frame.copy(), list(state.latest_detections)

    async def frame_generator(
        self, camera_id: str, fps: int = 15
    ) -> AsyncGenerator[Tuple[bytes, List[Detection]], None]:
        """Yield (JPEG bytes, detections) at the requested FPS."""
        interval = 1.0 / fps
        while True:
            result = self.get_latest(camera_id)
            if result:
                frame, dets = result
                _, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
                yield bytes(buf), dets
            await asyncio.sleep(interval)

    def list_cameras(self) -> List[str]:
        return list(self._streams.keys())

    def shutdown(self) -> None:
        for cid in list(self._streams):
            self.remove_camera(cid)

    # ── internal capture loop ─────────────────────────────────────────────────

    def _capture_loop(self, state: StreamState) -> None:
        cap = self._open_capture(state.url)
        frame_count = 0

        while state.running:
            ret, frame = cap.read()
            if not ret:
                logger.warning("Camera %s: frame read failed, reconnecting…", state.camera_id)
                cap.release()
                time.sleep(2)
                cap = self._open_capture(state.url)
                continue

            frame_count += 1
            if frame_count % self.frame_skip != 0:
                continue

            detections = self._infer(frame)
            annotated = self._annotate(frame.copy(), detections)

            with state.lock:
                state.latest_frame = annotated
                state.latest_detections = detections
                state.frame_number = frame_count
                state.last_update = time.time()

        cap.release()

    def _open_capture(self, url: str) -> cv2.VideoCapture:
        cap = cv2.VideoCapture(url)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 2)
        return cap

    # ── inference ─────────────────────────────────────────────────────────────

    def _infer(self, frame: np.ndarray) -> List[Detection]:
        if self._model is None:
            return self._mock_detections(frame)

        try:
            results = self._model.track(
                frame,
                persist=True,
                classes=RELEVANT_CLASSES,
                verbose=False,
                device=self.device,
            )
        except Exception as exc:
            logger.error("YOLO inference error: %s", exc)
            return []

        return self._parse_results(results)

    def _parse_results(self, results) -> List[Detection]:
        detections: List[Detection] = []
        for result in results:
            if result.boxes is None:
                continue
            boxes = result.boxes
            for i in range(len(boxes)):
                box = boxes[i]
                track_id = int(box.id[0]) if box.id is not None else -1
                x1, y1, x2, y2 = box.xyxy[0].tolist()
                conf = float(box.conf[0])
                cls_id = int(box.cls[0])
                cls_name = result.names.get(cls_id, str(cls_id))
                cx = (x1 + x2) / 2
                cy = (y1 + y2) / 2
                label = self._assign_label(track_id, cls_id)
                detections.append(
                    Detection(
                        track_id=track_id,
                        bbox=(x1, y1, x2, y2),
                        confidence=conf,
                        class_id=cls_id,
                        class_name=cls_name,
                        label=label,
                        cx=cx,
                        cy=cy,
                    )
                )
        return detections

    def _assign_label(self, track_id: int, class_id: int) -> str:
        if class_id != PERSON_CLASS_ID:
            return {CAR_CLASS_ID: "car", PHONE_CLASS_ID: "phone"}.get(class_id, "object")
        if track_id in self._worker_track_ids:
            return "worker"
        return "customer"

    # ── annotation ────────────────────────────────────────────────────────────

    def _annotate(self, frame: np.ndarray, detections: List[Detection]) -> np.ndarray:
        for det in detections:
            x1, y1, x2, y2 = (int(v) for v in det.bbox)
            color = LABEL_COLORS.get(det.label, (200, 200, 200))
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            text = f"{det.label}#{det.track_id} {det.confidence:.2f}"
            (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
            cv2.rectangle(frame, (x1, y1 - th - 6), (x1 + tw + 4, y1), color, -1)
            cv2.putText(frame, text, (x1 + 2, y1 - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        return frame

    # ── mock for dev without a GPU / RTSP stream ──────────────────────────────

    def _mock_detections(self, frame: np.ndarray) -> List[Detection]:
        h, w = frame.shape[:2]
        dets = []
        for tid, (fx, fy) in enumerate([(0.3, 0.4), (0.7, 0.6)]):
            cx, cy = w * fx, h * fy
            dets.append(
                Detection(
                    track_id=tid,
                    bbox=(cx - 40, cy - 80, cx + 40, cy + 80),
                    confidence=0.9,
                    class_id=0,
                    class_name="person",
                    label="worker" if tid == 0 else "customer",
                    cx=cx,
                    cy=cy,
                )
            )
        return dets


# Module-level singleton — initialised in main.py lifespan
yolo_engine: Optional[YOLOEngine] = None


def get_engine() -> YOLOEngine:
    if yolo_engine is None:
        raise RuntimeError("YOLO engine not initialised — check startup lifespan.")
    return yolo_engine
