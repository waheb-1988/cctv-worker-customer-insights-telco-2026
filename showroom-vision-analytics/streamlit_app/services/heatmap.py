"""OpenCV heatmap generator: accumulates bbox centres and renders COLORMAP_JET overlay."""
from __future__ import annotations

import os
from pathlib import Path
from typing import List, Tuple

import cv2
import numpy as np
import plotly.graph_objects as go

from core.config import FLOORPLAN_H, FLOORPLAN_PATH, FLOORPLAN_W, HEATMAP_DIR


def render_heatmap(
    points: List[Tuple[float, float]],
    label: str = "combined",
    camera_id: str = "cam0",
    date_str: str = "today",
) -> np.ndarray:
    """Build a blended COLORMAP_JET heatmap image (BGR numpy array)."""
    # Background: floorplan or dark canvas
    if Path(FLOORPLAN_PATH).exists():
        bg = cv2.imread(str(FLOORPLAN_PATH))
        bg = cv2.resize(bg, (FLOORPLAN_W, FLOORPLAN_H))
    else:
        bg = _default_floorplan()

    if not points:
        return bg

    acc = np.zeros((FLOORPLAN_H, FLOORPLAN_W), dtype=np.float32)
    for cx, cy in points:
        px = int(np.clip(cx, 0, FLOORPLAN_W - 1))
        py = int(np.clip(cy, 0, FLOORPLAN_H - 1))
        acc[py, px] += 1.0

    blurred = cv2.GaussianBlur(acc, (71, 71), 25)
    if blurred.max() > 0:
        blurred = (blurred / blurred.max() * 255).astype(np.uint8)
    else:
        blurred = blurred.astype(np.uint8)

    heat = cv2.applyColorMap(blurred, cv2.COLORMAP_JET)
    alpha = np.clip(blurred.astype(np.float32) / 255.0 * 1.6, 0, 0.85)
    alpha3 = np.stack([alpha] * 3, axis=-1)
    out = (heat * alpha3 + bg * (1 - alpha3)).astype(np.uint8)
    return out


def save_heatmap(img: np.ndarray, camera_id: str, date_str: str, label: str) -> Path:
    out_dir = HEATMAP_DIR / camera_id / date_str
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{label}.png"
    cv2.imwrite(str(path), img)
    return path


def heatmap_to_plotly(img_bgr: np.ndarray) -> go.Figure:
    """Return a Plotly figure wrapping the heatmap image for Streamlit display."""
    import plotly.express as px

    img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
    fig = px.imshow(img_rgb)
    fig.update_layout(
        margin=dict(l=0, r=0, t=0, b=0),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        coloraxis_showscale=False,
    )
    fig.update_xaxes(showticklabels=False)
    fig.update_yaxes(showticklabels=False)
    return fig


# ── default floorplan (drawn with OpenCV when no image is available) ──────────

def _default_floorplan() -> np.ndarray:
    from core.config import ZONES

    img = np.full((FLOORPLAN_H, FLOORPLAN_W, 3), 20, dtype=np.uint8)
    colors = [
        (50, 50, 80), (60, 40, 80), (40, 60, 80),
        (80, 50, 40), (40, 80, 50), (60, 60, 40),
    ]
    for i, (zone_name, poly) in enumerate(ZONES.items()):
        pts = np.array(poly, dtype=np.int32)
        cv2.fillPoly(img, [pts], colors[i % len(colors)])
        cv2.polylines(img, [pts], True, (120, 120, 120), 1)
        cx = int(np.mean(pts[:, 0]))
        cy = int(np.mean(pts[:, 1]))
        cv2.putText(img, zone_name, (cx - 40, cy), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (200, 200, 200), 1)
    return img
