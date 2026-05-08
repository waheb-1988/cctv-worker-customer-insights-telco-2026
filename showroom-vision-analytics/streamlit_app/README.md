# Showroom Vision Analytics — Streamlit Edition

Real-time CCTV analytics for **worker effort** and **customer behavior** in a car/retail showroom,
powered by **YOLOv8** detection, **Roboflow** public datasets, and a **Streamlit** dashboard.

```
┌─────────────────────────────────────────────────────┐
│  RTSP / Webcam / Video file                         │
│         │                                           │
│   ┌─────▼──────┐    ┌─────────────────────────┐    │
│   │ YOLOv8     │───▶│  WorkerEffortAnalyzer    │    │
│   │ Detection  │    │  CustomerBehaviorAnalyzer│    │
│   │ (per-frame)│    │  HeatmapService          │    │
│   └─────┬──────┘    └──────────┬──────────────┘    │
│         │                      │                    │
│   ┌─────▼──────────────────────▼──────────────┐    │
│   │          SQLite  (showroom.db)             │    │
│   └──────────────────┬─────────────────────────┘    │
│                      │                              │
│   ┌──────────────────▼─────────────────────────┐   │
│   │         Streamlit Dashboard                 │   │
│   │  Dashboard · Live Feed · Workers            │   │
│   │  Customers · Heatmap · Reports              │   │
│   └─────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────┘
```

## Quick Start

```bash
# 1. Clone & enter the app directory
cd showroom-vision-analytics/streamlit_app

# 2. Create virtual environment
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure
cp .env.example .env
# Edit .env — set ROBOFLOW_API_KEY and video source

# 5. Run
streamlit run app.py
```

Open **http://localhost:8501** in your browser.

---

## Dataset — Roboflow

```bash
# Download the default public dataset (people-detection-general)
python data/download_roboflow.py

# Or list other public alternatives
python data/download_roboflow.py --list-public

# Custom project
python data/download_roboflow.py \
  --workspace my-workspace \
  --project my-project \
  --version 3
```

Requires a free [Roboflow](https://roboflow.com) account.
The app works **without** downloading a dataset — YOLOv8 pre-trained weights
(COCO) detect persons out of the box.

---

## Fine-tune (optional)

```bash
# After downloading the dataset:
python ml/train.py                          # nano model, 50 epochs, GPU auto-detected

# Full-accuracy run
python ml/train.py --model yolov8x.pt --epochs 100 --imgsz 1280

# Then update .env:
# YOLO_MODEL_PATH=runs/detect/showroom_v1/weights/best.pt
```

---

## Page Guide

| Page | URL | Description |
|------|-----|-------------|
| Dashboard | `/` | KPIs, live feed thumbnail, effort bars, alert feed |
| Live Feed | `/Live_Feed` | Full-screen annotated video + per-track table |
| Workers | `/Workers` | Effort gauges, hourly timeline, summary table |
| Customers | `/Customers` | Behavior pie, dwell histogram, journey table |
| Heatmap | `/Heatmap` | Worker/customer/combined path density map |
| Reports | `/Reports` | Excel & PDF export with date-range filter |

---

## Worker ID Assignment

YOLOv8 assigns sequential track IDs to **all** persons.
To classify specific IDs as **workers** (green boxes) vs customers (blue):

1. Watch the live feed
2. Note the track IDs of your staff
3. Enter them in the **sidebar → Worker IDs** field, e.g. `0, 2, 5`
4. Click **Apply worker IDs**

---

## Zone Configuration

Edit `core/config.py → ZONES` dict.
Each zone is a list of `[x, y]` pixel corners on the frame:

```python
ZONES = {
    "Reception":       [[0,0],   [320,0],  [320,360], [0,360]],
    "Display A":       [[320,0], [640,0],  [640,360], [320,360]],
    "Test Drive Desk": [[960,0], [1280,0], [1280,360],[960,360]],
    ...
}
```

Pixel coordinates match the actual camera resolution.

---

## Camera Configuration

| Source | Value in sidebar |
|--------|-----------------|
| Default webcam | `0` |
| Second webcam | `1` |
| Video file | Upload `.mp4 / .avi / .mkv` |
| RTSP stream | `rtsp://user:pass@192.168.1.1:554/stream1` |

---

## Alert Rules

| Rule | Default threshold |
|------|-------------------|
| Worker idle too long | Score < 20 for > 5 min |
| No worker in showroom | 0 workers for > 2 min |
| Customer ignored | Customer present, no worker for > 3 min |
| High traffic | > 20 simultaneous customers |

All thresholds configurable in `.env`.

---

## Project Structure

```
streamlit_app/
├── app.py                   # Dashboard (entry point)
├── pages/
│   ├── 1_Live_Feed.py
│   ├── 2_Workers.py
│   ├── 3_Customers.py
│   ├── 4_Heatmap.py
│   └── 5_Reports.py
├── core/
│   ├── config.py            # All settings (env vars)
│   ├── database.py          # SQLite schema + queries
│   └── state.py             # Singleton: YOLO engine + analyzers + video thread
├── detection/
│   ├── yolo_engine.py       # YOLOv8 inference + annotation
│   ├── worker_analyzer.py   # Effort score, engagement, zone coverage
│   └── customer_analyzer.py # Dwell, journey, behavior classification
├── services/
│   ├── heatmap.py           # OpenCV heatmap generation
│   └── report.py            # Excel / PDF export
├── data/
│   └── download_roboflow.py # Dataset downloader
├── ml/
│   └── train.py             # YOLOv8 fine-tuning script
├── static/                  # Generated heatmaps + reports
├── .streamlit/config.toml   # Dark theme + server settings
├── requirements.txt
├── .env.example
└── README.md
```

---

## License

MIT
