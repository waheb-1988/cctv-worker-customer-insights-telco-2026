"""All OpenCV drawing helpers for annotated frames."""
from __future__ import annotations

from typing import Optional

import cv2
import numpy as np

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from config import ZONE_CONFIGS

# ── Constants ─────────────────────────────────────────────────────────────────
FONT              = cv2.FONT_HERSHEY_SIMPLEX
FONT_SCALE_LABEL  = 0.55
FONT_SCALE_ZONE   = 0.42
FONT_SCALE_HUD    = 0.50
FONT_THICKNESS    = 1
BOX_THICKNESS     = 2
ZONE_FILL_ALPHA   = 0.20    # transparency of zone polygon fills
HUD_ALPHA         = 0.70    # transparency of HUD panel background


# ── Zone polygons ─────────────────────────────────────────────────────────────

def draw_zones(frame: np.ndarray) -> np.ndarray:
    """Draw semi-transparent filled zone polygons, borders, and zone name labels."""
    active = [zc for zc in ZONE_CONFIGS if zc["coords"]]
    if not active:
        return frame

    bg = frame.copy()

    # Step 1 — filled polygons drawn on frame
    for zc in active:
        pts = np.array(zc["coords"], dtype=np.int32)
        cv2.drawContours(frame, [pts], -1, zc["color"], -1)

    # Step 2 — blend so fills are semi-transparent
    frame[:] = cv2.addWeighted(bg, 1 - ZONE_FILL_ALPHA, frame, ZONE_FILL_ALPHA, 0)

    # Step 3 — solid borders and zone name text (not blended)
    for zc in active:
        pts = np.array(zc["coords"], dtype=np.int32)
        cv2.drawContours(frame, [pts], -1, zc["color"], 2)

        cx = int(np.mean(pts[:, 0]))
        cy = int(np.mean(pts[:, 1]))
        label = zc["name"]
        (lw, lh), _ = cv2.getTextSize(label, FONT, FONT_SCALE_ZONE, FONT_THICKNESS)
        # Small dark background behind zone name
        cv2.rectangle(
            frame,
            (cx - lw // 2 - 3, cy - lh - 4),
            (cx + lw // 2 + 3, cy + 4),
            (20, 20, 20),
            -1,
        )
        cv2.putText(
            frame, label,
            (cx - lw // 2, cy),
            FONT, FONT_SCALE_ZONE, zc["color"], FONT_THICKNESS, cv2.LINE_AA,
        )

    return frame


# ── Detection boxes ───────────────────────────────────────────────────────────

def draw_detections(frame: np.ndarray, detections, role_classifier, zone_manager) -> np.ndarray:
    """Draw bounding boxes, role labels, and current-zone tags for each tracked person."""
    import supervision as sv

    if detections.tracker_id is None or len(detections.tracker_id) == 0:
        return frame

    for bbox, tid_raw in zip(detections.xyxy, detections.tracker_id):
        if tid_raw is None:
            continue
        tid   = int(tid_raw)
        role  = role_classifier.classify(tid)
        color = role_classifier.get_color(role)

        x1, y1, x2, y2 = map(int, bbox)

        # Bounding box
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, BOX_THICKNESS)

        # Role label above box
        label = f"{role} #{tid}"
        (lw, lh), _ = cv2.getTextSize(label, FONT, FONT_SCALE_LABEL, FONT_THICKNESS)
        cv2.rectangle(frame, (x1, y1 - lh - 6), (x1 + lw + 4, y1), color, -1)
        cv2.putText(
            frame, label,
            (x1 + 2, y1 - 4),
            FONT, FONT_SCALE_LABEL, (255, 255, 255), FONT_THICKNESS, cv2.LINE_AA,
        )

        # Current zone tag below box
        zone = zone_manager.get_zone_of(tid)
        if zone:
            (zw, zh), _ = cv2.getTextSize(zone, FONT, FONT_SCALE_ZONE, FONT_THICKNESS)
            cv2.rectangle(frame, (x1, y2), (x1 + zw + 6, y2 + zh + 6), (20, 20, 20), -1)
            cv2.putText(
                frame, zone,
                (x1 + 3, y2 + zh + 2),
                FONT, FONT_SCALE_ZONE, (200, 200, 200), FONT_THICKNESS, cv2.LINE_AA,
            )

    return frame


# ── HUD overlay ───────────────────────────────────────────────────────────────

def draw_hud(
    frame: np.ndarray,
    zone_manager,
    elapsed_frames: int,
    fps: float,
) -> np.ndarray:
    """Draw top-right ZONE OCCUPANCY panel and bottom-left elapsed timer."""
    h, w = frame.shape[:2]
    occupancy = zone_manager.get_zone_occupancy()

    # ── Panel geometry ────────────────────────────────────────────────────────
    padding   = 8
    line_h    = 22
    panel_w   = 230
    n_lines   = len(occupancy) + 2          # title line + blank + zone lines
    panel_h   = n_lines * line_h + padding * 2
    x0        = w - panel_w - 10
    y0        = 10

    # ── Semi-transparent dark background ─────────────────────────────────────
    overlay = frame.copy()
    cv2.rectangle(overlay, (x0, y0), (x0 + panel_w, y0 + panel_h), (15, 15, 15), -1)
    cv2.addWeighted(overlay, HUD_ALPHA, frame, 1 - HUD_ALPHA, 0, frame)
    cv2.rectangle(frame, (x0, y0), (x0 + panel_w, y0 + panel_h), (70, 70, 70), 1)

    # ── Title ─────────────────────────────────────────────────────────────────
    cv2.putText(
        frame, "ZONE OCCUPANCY",
        (x0 + padding, y0 + padding + line_h - 4),
        FONT, FONT_SCALE_HUD, (0, 200, 255), FONT_THICKNESS, cv2.LINE_AA,
    )

    # ── Per-zone counts ───────────────────────────────────────────────────────
    for i, (zone_name, count) in enumerate(occupancy.items()):
        y = y0 + padding + (i + 2) * line_h
        short = (zone_name[:20] + "..") if len(zone_name) > 22 else zone_name
        color = (0, 220, 80) if count > 0 else (160, 160, 160)
        cv2.putText(
            frame, f"{short}: {count}",
            (x0 + padding, y),
            FONT, FONT_SCALE_ZONE, color, FONT_THICKNESS, cv2.LINE_AA,
        )

    # ── Elapsed timer (bottom-left) ───────────────────────────────────────────
    elapsed_s = int(elapsed_frames / fps) if fps > 0 else 0
    mm, ss    = divmod(elapsed_s, 60)
    timer_str = f"Elapsed  {mm:02d}:{ss:02d}"
    (tw, th), _ = cv2.getTextSize(timer_str, FONT, 0.60, FONT_THICKNESS)
    cv2.rectangle(frame, (6, h - th - 12), (tw + 14, h - 4), (15, 15, 15), -1)
    cv2.putText(
        frame, timer_str,
        (10, h - 8),
        FONT, 0.60, (200, 200, 200), FONT_THICKNESS, cv2.LINE_AA,
    )

    return frame
