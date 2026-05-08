"""
Page 1 — Live Feed
Full-screen annotated video with real-time detection stats and per-track table.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone

import cv2
import pandas as pd
import streamlit as st

from core.state import AppState

st.set_page_config(page_title="Live Feed · ShowroomVA", page_icon="📹", layout="wide")
st.title("📹 Live Detection Feed")

state = AppState.get()

# ── Controls ──────────────────────────────────────────────────────────────────
ctl_left, ctl_right = st.columns([2, 1])
with ctl_left:
    target_fps = st.slider("Display FPS", 1, 30, 15)
with ctl_right:
    show_raw = st.checkbox("Show raw (no annotations)", value=False)

st.divider()

# ── Live video loop ───────────────────────────────────────────────────────────
frame_ph   = st.empty()
stats_ph   = st.empty()
table_ph   = st.empty()

if not state.is_running():
    st.warning("Stream is not running. Start it from the **Dashboard** sidebar.")
    st.stop()

interval = 1.0 / max(target_fps, 1)

while True:
    frame, dets = state.get_frame()

    if frame is None:
        frame_ph.info("Waiting for first frame…")
        time.sleep(0.5)
        continue

    display = state.get_raw_frame() if show_raw else frame
    frame_ph.image(
        cv2.cvtColor(display, cv2.COLOR_BGR2RGB),
        use_container_width=True,
        caption=f"Frame #{state.frame_number:,}  ·  {datetime.now(timezone.utc).strftime('%H:%M:%S')} UTC",
    )

    # Per-frame stats
    workers   = [d for d in dets if d["label"] == "worker"]
    customers = [d for d in dets if d["label"] == "customer"]
    c1, c2, c3 = stats_ph.columns(3)
    c1.metric("Workers visible",   len(workers))
    c2.metric("Customers visible", len(customers))
    c3.metric("Total detections",  len(dets))

    # Detection table
    if dets:
        rows = [
            {
                "Track ID": d["track_id"],
                "Label":    d["label"],
                "Conf":     f"{d['conf']:.2f}",
                "Center X": f"{d['cx']:.0f}",
                "Center Y": f"{d['cy']:.0f}",
                "Zone":     state.worker_az._zone_of((d["cx"], d["cy"])) or "—"
                            if d["label"] == "worker"
                            else state.customer_az._zone_of((d["cx"], d["cy"])) or "—",
            }
            for d in dets
        ]
        table_ph.dataframe(
            pd.DataFrame(rows),
            use_container_width=True,
            hide_index=True,
        )
    else:
        table_ph.caption("No detections in current frame.")

    time.sleep(interval)
