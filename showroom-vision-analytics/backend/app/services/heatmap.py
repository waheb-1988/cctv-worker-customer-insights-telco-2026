"""OpenCV heatmap generator: accumulates detections and renders colored overlays."""
from __future__ import annotations

import asyncio
import logging
import os
from collections import defaultdict
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from ..core.config import settings

logger = logging.getLogger(__name__)


class HeatmapService:
    """
    Accumulates bounding-box centres per camera/date/type and renders
    a COLORMAP_JET heatmap overlaid on the floorplan.
    """

    def __init__(self) -> None:
        self._output_dir = settings.HEATMAP_OUTPUT_DIR
        self._fp_w = settings.FLOORPLAN_WIDTH
        self._fp_h = settings.FLOORPLAN_HEIGHT
        # {camera_id: {date_str: {type: [(cx, cy), ...]}}}
        self._accum: Dict[str, Dict[str, Dict[str, List[Tuple[float, float]]]]] = defaultdict(
            lambda: defaultdict(lambda: defaultdict(list))
        )
        os.makedirs(self._output_dir, exist_ok=True)

    # ── Public API ────────────────────────────────────────────────────────────

    def record(self, camera_id: str, cx: float, cy: float, label: str, ts: datetime) -> None:
        """Add a detection center to the accumulator."""
        date_key = ts.strftime("%Y-%m-%d")
        htype = "worker" if label == "worker" else "customer"
        self._accum[camera_id][date_key][htype].append((cx, cy))
        self._accum[camera_id][date_key]["combined"].append((cx, cy))

    async def render_all(self) -> None:
        """Render and save heatmaps for all accumulated data."""
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, self._render_sync)

    def get_path(self, camera_id: str, date_str: str, htype: str) -> Optional[str]:
        path = self._build_path(camera_id, date_str, htype)
        return path if os.path.exists(path) else None

    # ── Rendering ─────────────────────────────────────────────────────────────

    def _render_sync(self) -> None:
        for cam_id, dates in self._accum.items():
            for date_str, types in dates.items():
                for htype, points in types.items():
                    if not points:
                        continue
                    try:
                        img = self._render_heatmap(points)
                        path = self._build_path(cam_id, date_str, htype)
                        os.makedirs(os.path.dirname(path), exist_ok=True)
                        cv2.imwrite(path, img)
                        logger.debug("Heatmap saved: %s", path)
                    except Exception as exc:
                        logger.error("Heatmap render error for %s/%s/%s: %s", cam_id, date_str, htype, exc)

    def _render_heatmap(self, points: List[Tuple[float, float]]) -> np.ndarray:
        # Try loading floorplan; fall back to blank canvas
        if os.path.exists(settings.FLOORPLAN_PATH):
            bg = cv2.imread(settings.FLOORPLAN_PATH)
            bg = cv2.resize(bg, (self._fp_w, self._fp_h))
        else:
            bg = np.ones((self._fp_h, self._fp_w, 3), dtype=np.uint8) * 30

        # Build accumulation map
        acc = np.zeros((self._fp_h, self._fp_w), dtype=np.float32)
        for cx, cy in points:
            px = int(np.clip(cx, 0, self._fp_w - 1))
            py = int(np.clip(cy, 0, self._fp_h - 1))
            acc[py, px] += 1.0

        # Gaussian blur to spread heat
        blurred = cv2.GaussianBlur(acc, (71, 71), 25)

        # Normalise to 0-255
        if blurred.max() > 0:
            blurred = (blurred / blurred.max() * 255).astype(np.uint8)
        else:
            blurred = blurred.astype(np.uint8)

        # Apply colormap
        heatmap_color = cv2.applyColorMap(blurred, cv2.COLORMAP_JET)

        # Blend with background (only where heat > threshold)
        mask = (blurred > 10).astype(np.uint8) * 180  # alpha mask
        alpha = mask.astype(np.float32) / 255.0
        alpha3 = np.stack([alpha, alpha, alpha], axis=-1)
        blended = (heatmap_color.astype(np.float32) * alpha3 + bg.astype(np.float32) * (1 - alpha3))
        return blended.astype(np.uint8)

    def _build_path(self, camera_id: str, date_str: str, htype: str) -> str:
        return os.path.join(self._output_dir, camera_id, date_str, f"{htype}.png")
