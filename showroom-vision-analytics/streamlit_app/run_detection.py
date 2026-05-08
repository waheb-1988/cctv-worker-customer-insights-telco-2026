"""
Run YOLOv8 detection + tracking on test_video.mp4
and write an annotated output video: test_video_detected.mp4
"""
import os
import cv2
import numpy as np
from ultralytics import YOLO

INPUT  = os.path.join(os.path.dirname(__file__), "test_video.mp4")
OUTPUT = os.path.join(os.path.dirname(__file__), "test_video_detected.mp4")

CONF   = 0.35
CLASSES = [0]          # person only
WORKER_IDS = {0, 1}    # first two track IDs will be coloured as workers

COLORS = {
    "worker":   (0,  200, 60),
    "customer": (60, 140, 255),
}

model = YOLO("yolov8n.pt")
print("Model loaded. Running detection ...")

cap = cv2.VideoCapture(INPUT)
fps   = cap.get(cv2.CAP_PROP_FPS) or 24
w     = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
h     = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

fourcc = cv2.VideoWriter_fourcc(*"mp4v")
out = cv2.VideoWriter(OUTPUT, fourcc, fps, (w, h))

frame_idx = 0
while True:
    ret, frame = cap.read()
    if not ret:
        break

    results = model.track(
        frame,
        persist=True,
        classes=CLASSES,
        conf=CONF,
        verbose=False,
    )

    for r in results:
        if r.boxes is None:
            continue
        for box in r.boxes:
            track_id = int(box.id[0]) if box.id is not None else -1
            x1, y1, x2, y2 = map(int, box.xyxy[0].tolist())
            conf_val = float(box.conf[0])
            label    = "worker" if track_id in WORKER_IDS else "customer"
            color    = COLORS[label]

            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            tag = f"{label}#{track_id} {conf_val:.2f}"
            (tw, th), _ = cv2.getTextSize(tag, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 1)
            cv2.rectangle(frame, (x1, y1 - th - 6), (x1 + tw + 4, y1), color, -1)
            cv2.putText(frame, tag, (x1 + 2, y1 - 4),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)

    # HUD
    cv2.putText(frame, f"Showroom Vision Analytics | frame {frame_idx+1}/{total}",
                (10, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (200, 200, 200), 2)

    out.write(frame)
    frame_idx += 1
    if frame_idx % 30 == 0:
        print(f"  {frame_idx}/{total} frames processed …")

cap.release()
out.release()

size_mb = os.path.getsize(OUTPUT) / 1024 / 1024
print(f"\nDone! Output: {OUTPUT}")
print(f"Size: {size_mb:.1f} MB | {frame_idx} frames @ {fps:.1f} fps")
