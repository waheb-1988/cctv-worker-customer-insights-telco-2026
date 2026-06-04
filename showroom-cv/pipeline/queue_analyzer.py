"""
Queue-time analyzer.

Tracks how long each person spends inside each checkout-lane ROI polygon.
Mirrors the Roboflow tutorial logic, integrated into the showroom-cv project.
"""
from __future__ import annotations

import csv
import os
from typing import Dict, List, Tuple

import cv2
import numpy as np
import supervision as sv

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from config import QUEUE_ZONES, KNOWN_QUEUE_STAFF_IDS

# Drawing constants
FONT            = cv2.FONT_HERSHEY_COMPLEX_SMALL
FONT_SCALE      = 0.75
FONT_THICKNESS  = 2
BOX_COLOR_IN    = (0, 255, 0)    # green  — person inside a queue
BOX_COLOR_OUT   = (180, 180, 180) # grey   — person outside
HUD_BG          = (15, 15, 15)
HUD_ALPHA       = 0.65


class QueueAnalyzer:
    """Stateful tracker: records entry frame per (track_id, zone) pair."""

    def __init__(self, fps: float) -> None:
        self.fps = fps
        # {str(track_id): {zone_name: entry_frame}}
        self._in_queue:  Dict[str, Dict[str, int]] = {}
        # completed records: (track_id, zone_name, time_spent_s)
        self._completed: List[Tuple[int, str, float]] = []

    # ── per-frame update ─────────────────────────────────────────────────────

    def update(
        self,
        detections: sv.Detections,
        frame: np.ndarray,
        frame_count: int,
    ) -> np.ndarray:
        """
        Check each tracked person against every ROI.
        Draw annotated frame in-place and return it.
        """
        annotated = frame.copy()

        # Draw ROI polygons
        for zc in QUEUE_ZONES:
            cv2.drawContours(annotated, [zc["coords"]], -1, zc["color"], 2)
            # Zone label at centroid
            cx = int(np.mean(zc["coords"][:, 0]))
            cy = int(np.mean(zc["coords"][:, 1]))
            cv2.putText(annotated, zc["name"], (cx - 60, cy),
                        FONT, 0.6, zc["color"], 1, cv2.LINE_AA)

        if detections.tracker_id is None or len(detections.tracker_id) == 0:
            self._draw_hud(annotated, frame_count)
            return annotated

        boxes      = detections.xyxy
        track_ids  = detections.tracker_id

        for box, tid_raw in zip(boxes, track_ids):
            tid   = int(tid_raw)
            tid_s = str(tid)
            x1, y1, x2, y2 = map(int, box)
            cx = float((x1 + x2) / 2)
            cy = float((y1 + y2) / 2)

            in_any_zone = False

            for zc in QUEUE_ZONES:
                zone_name = zc["name"]
                inside = cv2.pointPolygonTest(zc["coords"], (cx, cy), False) > 0

                if inside:
                    in_any_zone = True
                    # Only track customers — skip known staff IDs
                    if tid not in KNOWN_QUEUE_STAFF_IDS:
                        self._in_queue.setdefault(tid_s, {})
                        if zone_name not in self._in_queue[tid_s]:
                            self._in_queue[tid_s][zone_name] = frame_count
                else:
                    # Person left this zone — record dwell time (customers only)
                    if tid_s in self._in_queue and zone_name in self._in_queue[tid_s]:
                        entry  = self._in_queue[tid_s].pop(zone_name)
                        dwell  = (frame_count - entry) / self.fps
                        self._completed.append((tid, zone_name, dwell))

            # ── Classify: Staff (known cashier IDs) vs Customer ───────────────
            is_staff = tid in KNOWN_QUEUE_STAFF_IDS

            if is_staff:
                # ── Staff / cashier — always red regardless of zone ───────────
                color = (50, 50, 255)
                cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
                label = f"Staff #{tid}"
                (lw, lh), _ = cv2.getTextSize(label, FONT, FONT_SCALE, FONT_THICKNESS)
                cv2.rectangle(annotated, (x1, y1 - lh - 8), (x1 + lw + 6, y1), color, -1)
                cv2.putText(annotated, label, (x1 + 3, y1 - 5),
                            FONT, FONT_SCALE, (255, 255, 255), FONT_THICKNESS, cv2.LINE_AA)
                # Remove from queue tracking if accidentally entered
                self._in_queue.pop(str(tid), None)

            elif in_any_zone:
                # ── Customer inside checkout zone — show live wait time ────────
                color = BOX_COLOR_IN
                cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
                max_entry = max(
                    (self._in_queue[str(tid)].get(zc["name"], frame_count)
                     for zc in QUEUE_ZONES
                     if str(tid) in self._in_queue
                     and zc["name"] in self._in_queue[str(tid)]),
                    default=frame_count,
                )
                live_s = (frame_count - max_entry) / self.fps
                label  = f"Customer #{tid}  wait: {live_s:.1f}s"
                (lw, lh), _ = cv2.getTextSize(label, FONT, FONT_SCALE, FONT_THICKNESS)
                cv2.rectangle(annotated, (x1, y1 - lh - 8), (x1 + lw + 6, y1), color, -1)
                cv2.putText(annotated, label, (x1 + 3, y1 - 5),
                            FONT, FONT_SCALE, (0, 0, 0), FONT_THICKNESS, cv2.LINE_AA)

            else:
                # ── Person outside zone — show ID only so user can identify ───
                color = BOX_COLOR_OUT
                cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
                # Show ID prominently so user can identify staff track IDs
                label = f"#{tid} ?"
                cv2.putText(annotated, label, (x1, y1 - 5),
                            FONT, 0.60, color, 1, cv2.LINE_AA)

        self._draw_hud(annotated, frame_count)
        return annotated

    # ── end of video flush ───────────────────────────────────────────────────

    def flush(self, final_frame: int) -> None:
        """Flush everyone still inside a zone at video end."""
        for tid_s, zones in list(self._in_queue.items()):
            for zone_name, entry in zones.items():
                dwell = (final_frame - entry) / self.fps
                self._completed.append((int(tid_s), zone_name, dwell))
        self._in_queue.clear()

    # ── results ──────────────────────────────────────────────────────────────

    def save_csv(self, path: str) -> float:
        """Write per-person times + average to CSV. Returns average seconds."""
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        times = [t for _, _, t in self._completed]
        average = sum(times) / len(times) if times else 0.0

        with open(path, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(["Person ID", "Zone", "Time Spent (s)"])
            for tid, zone, t in self._completed:
                writer.writerow([tid, zone, round(t, 3)])
            writer.writerow([])
            writer.writerow(["Average time in queue (s)", round(average, 3)])

        print(f"[Queue] CSV saved → {path}  ({len(self._completed)} records)")
        return average

    def get_summary(self) -> Dict[str, dict]:
        """Return per-zone summary dict."""
        summary: Dict[str, dict] = {}
        for tid, zone, t in self._completed:
            if zone not in summary:
                summary[zone] = {"visits": 0, "total_s": 0.0, "times": []}
            summary[zone]["visits"]  += 1
            summary[zone]["total_s"] += t
            summary[zone]["times"].append(t)
        for z, s in summary.items():
            s["avg_s"]  = s["total_s"] / s["visits"]
            s["max_s"]  = max(s["times"])
            s["min_s"]  = min(s["times"])
        return summary

    # ── HUD ──────────────────────────────────────────────────────────────────

    def _draw_hud(self, frame: np.ndarray, frame_count: int) -> None:
        h, w = frame.shape[:2]
        in_queue_now = sum(len(v) for v in self._in_queue.values())
        elapsed_s = int(frame_count / self.fps)
        mm, ss = divmod(elapsed_s, 60)

        lines = [
            "QUEUE MONITOR",
            f"Customers in queue : {in_queue_now}",
            f"Served (completed) : {len(self._completed)}",
            f"Elapsed            : {mm:02d}:{ss:02d}",
        ]

        pad, lh = 8, 22
        pw = 260
        ph = len(lines) * lh + pad * 2
        x0, y0 = w - pw - 10, 10

        overlay = frame.copy()
        cv2.rectangle(overlay, (x0, y0), (x0 + pw, y0 + ph), HUD_BG, -1)
        cv2.addWeighted(overlay, HUD_ALPHA, frame, 1 - HUD_ALPHA, 0, frame)
        cv2.rectangle(frame, (x0, y0), (x0 + pw, y0 + ph), (70, 70, 70), 1)

        for i, line in enumerate(lines):
            color = (0, 200, 255) if i == 0 else (200, 200, 200)
            fscale = 0.52 if i == 0 else 0.46
            cv2.putText(frame, line, (x0 + pad, y0 + pad + (i + 1) * lh - 4),
                        cv2.FONT_HERSHEY_SIMPLEX, fscale, color, 1, cv2.LINE_AA)
