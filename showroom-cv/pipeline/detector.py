"""
Person detector — RF-DETR via Roboflow Inference with automatic YOLOv8 fallback.

Priority:
  1. Roboflow Inference (RF-DETR or any custom model) — requires ROBOFLOW_API_KEY
  2. YOLOv8 via Ultralytics — local, no API key needed (auto-fallback)
"""
from __future__ import annotations

import supervision as sv


class Detector:
    def __init__(self, model_id: str) -> None:
        self.model_id  = model_id
        self._rf_model = None
        self._yolo     = None
        self._backend  = "none"
        self._load(model_id)

    # ── loading ───────────────────────────────────────────────────────────────

    def _load(self, model_id: str) -> None:
        # 1 — Try Roboflow Inference
        try:
            from inference import get_roboflow_model
            model = get_roboflow_model(model_id=model_id)
            # Smoke test: infer on a tiny frame — just confirm no exception
            import numpy as np
            test   = np.zeros((64, 64, 3), dtype="uint8")
            result = model.infer(test)
            sv.Detections.from_inference(
                result[0] if isinstance(result, list) else result
            )
            self._rf_model = model
            self._backend  = "roboflow"
            print(f"[Detector] Backend: Roboflow Inference  model={model_id}")
            return
        except Exception as exc:
            print(f"[Detector] Roboflow Inference unavailable ({type(exc).__name__}: {exc})")

        # 2 — Fall back to YOLOv8
        self._load_yolo()

    def _load_yolo(self) -> None:
        try:
            from ultralytics import YOLO
            self._yolo    = YOLO("yolov8n.pt")
            self._backend = "yolo"
            print("[Detector] Backend: YOLOv8 (ultralytics)  model=yolov8n.pt")
        except Exception as exc:
            print(f"[Detector] YOLOv8 also unavailable: {exc}")
            print("[Detector] Running in mock mode — no real detections.")
            self._backend = "mock"

    # ── inference ─────────────────────────────────────────────────────────────

    def predict(self, frame) -> sv.Detections:
        """Return person detections for a BGR frame."""
        if self._backend == "roboflow":
            return self._predict_rf(frame)
        if self._backend == "yolo":
            return self._predict_yolo(frame)
        return sv.Detections.empty()

    def _predict_rf(self, frame) -> sv.Detections:
        try:
            results = self._rf_model.infer(frame, confidence=0.35)
            raw     = results[0] if isinstance(results, list) else results
            dets    = sv.Detections.from_inference(raw)
            if len(dets) == 0:
                return dets
            # Filter to persons only — use class_name when available (model-agnostic)
            if "class_name" in dets.data:
                import numpy as np
                person_mask = dets.data["class_name"] == "person"
                return dets[person_mask]
            # Fallback: RF-DETR COCO labels person as class_id=1
            if dets.class_id is not None:
                return dets[(dets.class_id == 0) | (dets.class_id == 1)]
            return dets
        except Exception as exc:
            print(f"[Detector] Roboflow inference error: {exc}")
            self._load_yolo()
            return self._predict_yolo(frame)

    def _predict_yolo(self, frame) -> sv.Detections:
        try:
            results = self._yolo.predict(
                frame,
                classes=[0],       # person only
                conf=0.35,
                verbose=False,
            )
            dets = sv.Detections.from_ultralytics(results[0])
            return dets
        except Exception as exc:
            print(f"[Detector] YOLOv8 inference error: {exc}")
            return sv.Detections.empty()

    @property
    def backend(self) -> str:
        return self._backend
