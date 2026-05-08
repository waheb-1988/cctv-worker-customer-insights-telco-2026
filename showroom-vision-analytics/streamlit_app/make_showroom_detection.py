"""
Takes the real people video (test_video.mp4), runs YOLOv8 person tracking on it,
overlays a telecom-showroom CCTV UI, and writes showroom_detected.mp4.
"""
import os, cv2, numpy as np
from ultralytics import YOLO

INPUT  = os.path.join(os.path.dirname(__file__), "test_video.mp4")
OUTPUT = os.path.join(os.path.dirname(__file__), "showroom_detected.mp4")

CONF        = 0.35
WORKER_IDS  = {0, 1, 2}   # first 3 track-IDs → workers

W_COLOR = (0,  210, 80)    # green  — worker
C_COLOR = (60, 150, 255)   # orange — customer

# Showroom zones (relative, 0-1 coords)
ZONES = [
    ("Reception",       0.00, 0.00, 0.25, 0.50, (255, 200,  50)),
    ("Phones & Plans",  0.25, 0.00, 0.50, 0.50, ( 50, 200, 255)),
    ("Accessories",     0.50, 0.00, 0.75, 0.50, (180,  80, 255)),
    ("Test Drive",      0.75, 0.00, 1.00, 0.50, ( 50, 220, 180)),
    ("Service Desk",    0.00, 0.50, 0.40, 1.00, (200, 200,  50)),
    ("Exit / Lounge",   0.60, 0.50, 1.00, 1.00, (220,  80,  80)),
]


def draw_hud(frame, frame_idx, total, workers, customers, W, H):
    """Overlay CCTV-style showroom UI on frame."""
    overlay = frame.copy()

    # Semi-transparent zone outlines
    for name, x1r, y1r, x2r, y2r, color in ZONES:
        x1, y1 = int(x1r * W), int(y1r * H)
        x2, y2 = int(x2r * W), int(y2r * H)
        cv2.rectangle(overlay, (x1, y1), (x2, y2), color, -1)
        alpha = 0.07
        cv2.addWeighted(overlay, alpha, frame, 1 - alpha, 0, frame)
        cv2.rectangle(frame, (x1 + 1, y1 + 1), (x2 - 1, y2 - 1), color, 1)
        cv2.putText(frame, name, (x1 + 6, y1 + 18),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1, cv2.LINE_AA)

    # Top-left brand bar
    cv2.rectangle(frame, (0, 0), (W, 38), (10, 10, 20), -1)
    cv2.putText(frame, "TELCO SHOWROOM  |  CCTV LIVE",
                (10, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (0, 190, 255), 2, cv2.LINE_AA)

    # Bottom status bar
    cv2.rectangle(frame, (0, H - 34), (W, H), (10, 10, 20), -1)
    import datetime
    ts = datetime.datetime.now().strftime("%Y-%m-%d  %H:%M:%S")
    cv2.putText(frame, f"CAM-01  |  {ts}  |  Frame {frame_idx+1}/{total}",
                (8, H - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (160, 160, 160), 1, cv2.LINE_AA)

    # Top-right KPI panel
    panel_x = W - 220
    cv2.rectangle(frame, (panel_x, 42), (W, 130), (10, 10, 20), -1)
    cv2.putText(frame, f"Workers  : {workers}",
                (panel_x + 8, 65), cv2.FONT_HERSHEY_SIMPLEX, 0.55, W_COLOR, 1, cv2.LINE_AA)
    cv2.putText(frame, f"Customers: {customers}",
                (panel_x + 8, 92), cv2.FONT_HERSHEY_SIMPLEX, 0.55, C_COLOR, 1, cv2.LINE_AA)
    cv2.putText(frame, f"Total    : {workers + customers}",
                (panel_x + 8, 118), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (200, 200, 200), 1, cv2.LINE_AA)

    # REC indicator
    if (frame_idx // 12) % 2 == 0:
        cv2.circle(frame, (W - 30, 20), 8, (0, 0, 230), -1)
        cv2.putText(frame, "REC", (W - 22, 25),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 0, 200), 1, cv2.LINE_AA)

    return frame


def draw_box(frame, x1, y1, x2, y2, track_id, conf, label):
    color = W_COLOR if label == "worker" else C_COLOR
    cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
    tag = f"{label}#{track_id} {conf:.2f}"
    (tw, th), _ = cv2.getTextSize(tag, cv2.FONT_HERSHEY_SIMPLEX, 0.52, 1)
    cv2.rectangle(frame, (x1, y1 - th - 6), (x1 + tw + 6, y1), color, -1)
    cv2.putText(frame, tag, (x1 + 3, y1 - 3),
                cv2.FONT_HERSHEY_SIMPLEX, 0.52, (255, 255, 255), 1, cv2.LINE_AA)


def main():
    model = YOLO("yolov8n.pt")
    print("Model loaded. Processing video …")

    cap   = cv2.VideoCapture(INPUT)
    fps   = cap.get(cv2.CAP_PROP_FPS) or 24
    W     = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    H     = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(OUTPUT, fourcc, fps, (W, H))

    for fi in range(total):
        ret, frame = cap.read()
        if not ret:
            break

        results = model.track(frame, persist=True, classes=[0],
                               conf=CONF, verbose=False)

        n_workers = n_customers = 0
        for r in results:
            if r.boxes is None:
                continue
            for box in r.boxes:
                tid  = int(box.id[0]) if box.id is not None else -1
                x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
                cf   = float(box.conf[0])
                lbl  = "worker" if tid in WORKER_IDS else "customer"
                if lbl == "worker":
                    n_workers += 1
                else:
                    n_customers += 1
                draw_box(frame, x1, y1, x2, y2, tid, cf, lbl)

        frame = draw_hud(frame, fi, total, n_workers, n_customers, W, H)
        writer.write(frame)

        if (fi + 1) % 60 == 0:
            print(f"  {fi+1}/{total} frames …")

    cap.release()
    writer.release()
    sz = os.path.getsize(OUTPUT)
    print(f"\nDone!  {OUTPUT}")
    print(f"Size : {sz/1024/1024:.1f} MB | {total} frames @ {fps:.0f} fps")


if __name__ == "__main__":
    main()
