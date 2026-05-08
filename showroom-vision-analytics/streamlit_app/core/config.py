"""Central configuration — reads from .env or environment variables."""
from __future__ import annotations

import json
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

# ── Model ──────────────────────────────────────────────────────────────────────
YOLO_MODEL_PATH: str = os.getenv("YOLO_MODEL_PATH", "yolov8n.pt")   # n=nano for speed; swap to x for accuracy
FRAME_SKIP: int = int(os.getenv("FRAME_SKIP", "3"))
CONFIDENCE_THRESHOLD: float = float(os.getenv("CONFIDENCE_THRESHOLD", "0.35"))

# ── Video source ───────────────────────────────────────────────────────────────
DEFAULT_VIDEO_SOURCE: str = os.getenv("DEFAULT_VIDEO_SOURCE", "0")   # 0=webcam, or path/RTSP URL

# ── Roboflow ───────────────────────────────────────────────────────────────────
ROBOFLOW_API_KEY: str = os.getenv("ROBOFLOW_API_KEY", "")
ROBOFLOW_WORKSPACE: str = os.getenv("ROBOFLOW_WORKSPACE", "roboflow-100")
ROBOFLOW_PROJECT: str = os.getenv("ROBOFLOW_PROJECT", "people-detection-general")
ROBOFLOW_VERSION: int = int(os.getenv("ROBOFLOW_VERSION", "1"))

# ── Database ───────────────────────────────────────────────────────────────────
DB_PATH: str = os.getenv("DB_PATH", str(Path(__file__).parent.parent / "showroom.db"))

# ── Static dirs ────────────────────────────────────────────────────────────────
STATIC_DIR = Path(__file__).parent.parent / "static"
HEATMAP_DIR = STATIC_DIR / "heatmaps"
REPORT_DIR = STATIC_DIR / "reports"
FLOORPLAN_PATH = STATIC_DIR / "floorplan.png"

FLOORPLAN_W: int = int(os.getenv("FLOORPLAN_W", "1280"))
FLOORPLAN_H: int = int(os.getenv("FLOORPLAN_H", "720"))

# ── Zones (polygon vertices [x,y]) ────────────────────────────────────────────
ZONES: dict[str, list[list[int]]] = {
    "Reception":      [[0,   0],   [320, 0],   [320, 360], [0,   360]],
    "Display A":      [[320, 0],   [640, 0],   [640, 360], [320, 360]],
    "Display B":      [[640, 0],   [960, 0],   [960, 360], [640, 360]],
    "Test Drive Desk":[[960, 0],   [1280,0],   [1280,360], [960, 360]],
    "Lounge":         [[0,   360], [640, 360],  [640, 720], [0,   720]],
    "Exit":           [[640, 360], [1280,360],  [1280,720], [640, 720]],
}
ENTRY_ZONE: list[list[int]] = [[0, 580], [320, 580], [320, 720], [0, 720]]
INTERACTION_ZONES: set[str] = {"Display A", "Display B", "Test Drive Desk"}

# ── Alert thresholds ───────────────────────────────────────────────────────────
WORKER_IDLE_SCORE_THRESHOLD: float = float(os.getenv("WORKER_IDLE_SCORE", "20.0"))
WORKER_IDLE_DURATION_SEC: int = int(os.getenv("WORKER_IDLE_SEC", "300"))
NO_WORKER_ALERT_SEC: int = int(os.getenv("NO_WORKER_SEC", "120"))
CUSTOMER_IGNORED_SEC: int = int(os.getenv("CUSTOMER_IGNORED_SEC", "180"))
HIGH_TRAFFIC_COUNT: int = int(os.getenv("HIGH_TRAFFIC_COUNT", "20"))

# ── Streamlit refresh ──────────────────────────────────────────────────────────
LIVE_REFRESH_MS: int = int(os.getenv("LIVE_REFRESH_MS", "500"))
DASHBOARD_REFRESH_SEC: int = int(os.getenv("DASHBOARD_REFRESH_SEC", "5"))
