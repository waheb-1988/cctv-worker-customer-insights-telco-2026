# Showroom CV — CCTV Behavior Analytics

Real-time computer vision system for retail/telecom showrooms. Detects and tracks workers and customers from CCTV footage using **RF-DETR** (Roboflow Inference) and **supervision**, monitors zone entries/exits with dwell-time measurement, and presents analytics in a **Flask** dashboard with **Chart.js** visualisations.

---

## Installation

```bash
pip install -r requirements.txt
```

> **Note:** The `inference` package from Roboflow will download the RF-DETR model weights on first run (~100 MB). A free Roboflow account and `ROBOFLOW_API_KEY` environment variable are required for custom models; the default `rfdetr-base` runs locally without authentication.

---

## Quick Start

### Step 1 — Configure zones

Place your showroom video at `input/showroom.mp4`, then:

```bash
python setup_zones.py
```

This extracts a reference frame (`frame_for_zones.jpg`) and opens the **PolygonZone** drawing tool at <https://roboflow.github.io/polygonzone/>. Draw each zone polygon, copy the coordinates, and paste them into `config.py → ZONE_CONFIGS → "coords"`.

### Step 2 — Run analysis

```bash
python main.py analyze
```

Options:

| Flag | Description |
|---|---|
| `--video PATH` | Override `VIDEO_PATH` from config |
| `--model ID`   | Override `MODEL_ID` from config |
| `--no-video`   | Skip writing annotated output video (faster) |

### Step 3 — View dashboard

```bash
python main.py dashboard
```

Open <http://localhost:5050> in your browser.

---

## Zone Configuration

1. Run `python setup_zones.py` to extract a reference frame.
2. Upload `frame_for_zones.jpg` to <https://roboflow.github.io/polygonzone/>.
3. Draw a polygon for each zone listed in `config.py`.
4. Copy the coordinate array and paste it into the matching `"coords"` field:

```python
# config.py
ZONE_CONFIGS = [
    {
        "name":   "Entrance",
        "color":  (0, 255, 255),
        "coords": [[10, 500], [300, 500], [300, 720], [10, 720]],  # ← paste here
    },
    ...
]
```

Zones with empty `coords` are silently skipped.

---

## Identifying Worker IDs

1. Run the first analysis pass with `KNOWN_WORKER_IDS = set()`.
2. Open `output/annotated.mp4` and note the green bounding-box track IDs of your staff (e.g. `#1`, `#3`).
3. Update `config.py`:

```python
KNOWN_WORKER_IDS = {1, 3}
```

4. Re-run `python main.py analyze` — workers are now coloured red, customers green.

---

## Output Files

| File | Description |
|---|---|
| `output/annotated.mp4` | Video with bounding boxes, zone overlays, HUD |
| `output/showroom_data.db` | SQLite database with all zone events |
| `output/analytics.csv` | CSV: person ID, role, zone, entry/exit/dwell times |
| `output/summary_report.txt` | Human-readable per-zone summary |
| `output/heatmap.png` | COLORMAP_JET density heatmap of all detections |

---

## Upgrading to a Custom Model

1. Train a worker/customer detection model on [Roboflow](https://roboflow.com).
2. Copy the model ID (e.g. `my-workspace/showroom-model/3`).
3. Update `config.py`:

```python
MODEL_ID = "my-workspace/showroom-model/3"
```

4. In `pipeline/role_classifier.py`, extend `classify()` to use the class name returned by the model instead of (or in addition to) `KNOWN_WORKER_IDS` — the detector already exposes `class_id` through `sv.Detections`.
