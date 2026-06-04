"""Accumulate detection centroids and render a COLORMAP_JET heatmap PNG."""
from __future__ import annotations

from typing import List, Tuple

import cv2
import numpy as np

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from config import HEATMAP_PATH


class HeatmapGenerator:
    def __init__(self) -> None:
        self._positions: List[Tuple[int, int]] = []

    def collect_positions(self, cx: float, cy: float, frame_shape: tuple) -> None:
        """Add a detection centroid (clipped to frame bounds)."""
        h, w = frame_shape[:2]
        x = int(np.clip(cx, 0, w - 1))
        y = int(np.clip(cy, 0, h - 1))
        self._positions.append((x, y))

    def generate_heatmap(self, frame_shape: tuple) -> np.ndarray:
        """Build a COLORMAP_JET heatmap image (BGR, same size as frame_shape)."""
        h, w = frame_shape[:2]
        acc = np.zeros((h, w), dtype=np.float32)

        for x, y in self._positions:
            acc[y, x] += 1.0

        if acc.max() > 0:
            blurred = cv2.GaussianBlur(acc, (71, 71), 25)
            normalized = (blurred / blurred.max() * 255).astype(np.uint8)
        else:
            normalized = acc.astype(np.uint8)

        return cv2.applyColorMap(normalized, cv2.COLORMAP_JET)

    def save(self, frame_shape: tuple, path: str = HEATMAP_PATH) -> None:
        """Generate and save the heatmap image."""
        img = self.generate_heatmap(frame_shape)
        cv2.imwrite(path, img)
        print(f"[Heatmap] Saved → {path}  ({len(self._positions)} data points)")
