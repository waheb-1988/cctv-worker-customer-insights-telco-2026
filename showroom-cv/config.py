"""Central configuration — edit here before running."""
import numpy as np

# ── Queue Analysis ────────────────────────────────────────────────────────────
QUEUE_VIDEO_PATH   = "input/retail.mp4"
QUEUE_OUTPUT_VIDEO = "output/queue_annotated.mp4"
QUEUE_CSV          = "output/queue_time.csv"

# Staff (cashiers) who stand INSIDE checkout zones — they must NOT be counted
# as customers. Run once with empty set, watch the output video, note the
# track IDs of cashiers, then fill in, e.g.:  KNOWN_QUEUE_STAFF_IDS = {3, 4}
KNOWN_QUEUE_STAFF_IDS: set = {2, 3, 4}   # ID:4 cashier lane2, ID:3 cashier lane3, ID:2 manager

# Checkout-lane ROI polygons for retail.mp4 (1280x720).
# Refine these coords using: python setup_zones.py --video input/retail.mp4
QUEUE_ZONES = [
    {
        "name":   "Checkout Lane 1",
        "color":  (0, 255, 0),       # green
        "coords": np.array([[30, 150], [320, 150], [320, 620], [30, 620]], dtype=np.int32),
    },
    {
        "name":   "Checkout Lane 2",
        "color":  (0, 165, 255),     # orange
        "coords": np.array([[350, 120], [650, 120], [650, 590], [350, 590]], dtype=np.int32),
    },
    {
        "name":   "Checkout Lane 3",
        "color":  (255, 0, 255),     # magenta
        "coords": np.array([[700, 80], [1060, 80], [1060, 490], [700, 490]], dtype=np.int32),
    },
]

# ── Video I/O ─────────────────────────────────────────────────────────────────
VIDEO_PATH        = "input/showroom.mp4"      # or RTSP URL e.g. rtsp://...
OUTPUT_VIDEO_PATH = "output/annotated.mp4"

# ── Model ─────────────────────────────────────────────────────────────────────
MODEL_ID = "rfdetr-base"   # or your custom Roboflow model ID, e.g. "my-ws/my-model/1"

# ── Processing ────────────────────────────────────────────────────────────────
FPS = 25   # used for dwell-time calculation; overridden by video meta when available

# ── Output paths ──────────────────────────────────────────────────────────────
DB_PATH     = "output/showroom_data.db"
REPORT_CSV  = "output/analytics.csv"
REPORT_TXT  = "output/summary_report.txt"
HEATMAP_PATH = "output/heatmap.png"

# ── Dashboard ─────────────────────────────────────────────────────────────────
FLASK_PORT = 5050

# ── Worker IDs ────────────────────────────────────────────────────────────────
# Run analysis once, watch the annotated video, note staff track IDs, then fill:
# e.g. KNOWN_WORKER_IDS = {1, 2, 5}
KNOWN_WORKER_IDS: set = set()

# ── Zone configuration ────────────────────────────────────────────────────────
# coords: list of [x, y] pixel points — fill after running setup_zones.py
# Leave coords as [] to skip that zone during processing.
ZONE_CONFIGS = [
    {
        "name":   "Entrance",
        "color":  (0, 255, 255),   # cyan
        "coords": [[0, 540], [384, 540], [384, 720], [0, 720]],
    },
    {
        "name":   "Display Area A",
        "color":  (0, 165, 255),   # orange
        "coords": [[384, 0], [768, 0], [768, 360], [384, 360]],
    },
    {
        "name":   "Display Area B",
        "color":  (255, 0, 255),   # magenta
        "coords": [[768, 0], [1152, 0], [1152, 360], [768, 360]],
    },
    {
        "name":   "Service Desk",
        "color":  (0, 255, 0),     # green
        "coords": [[384, 360], [896, 360], [896, 540], [384, 540]],
    },
    {
        "name":   "Cashier / Reception",
        "color":  (255, 0, 0),     # blue (BGR)
        "coords": [[896, 360], [1280, 360], [1280, 720], [896, 720]],
    },
]
