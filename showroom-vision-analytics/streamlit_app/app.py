"""
Showroom Vision Analytics — Main Dashboard
Run with:  streamlit run app.py
"""
from __future__ import annotations

import time
from datetime import datetime, timezone

import cv2
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from core.config import DASHBOARD_REFRESH_SEC, DEFAULT_VIDEO_SOURCE
from core.database import get_recent_alerts, init_db
from core.state import AppState

# ── Page config (must be first Streamlit call) ────────────────────────────────
st.set_page_config(
    page_title="Showroom Vision Analytics",
    page_icon="📹",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── CSS ───────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
  [data-testid="stMetricValue"] { font-size: 2rem !important; font-weight: 700; }
  .alert-high   { background:#3d1a1a; border-left:3px solid #ef4444; padding:8px 12px; border-radius:6px; margin:4px 0; font-size:0.85rem; }
  .alert-medium { background:#3d2e1a; border-left:3px solid #f59e0b; padding:8px 12px; border-radius:6px; margin:4px 0; font-size:0.85rem; }
  .alert-info   { background:#1a2a3d; border-left:3px solid #3b82f6; padding:8px 12px; border-radius:6px; margin:4px 0; font-size:0.85rem; }
  .badge-high   { background:#16a34a22; color:#4ade80; padding:2px 8px; border-radius:12px; font-size:0.75rem; font-weight:600; }
  .badge-medium { background:#ca8a0422; color:#fbbf24; padding:2px 8px; border-radius:12px; font-size:0.75rem; font-weight:600; }
  .badge-low    { background:#dc262622; color:#f87171; padding:2px 8px; border-radius:12px; font-size:0.75rem; font-weight:600; }
</style>
""", unsafe_allow_html=True)

# ── Init ──────────────────────────────────────────────────────────────────────
init_db()
state = AppState.get()

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.image("https://img.icons8.com/color/96/cctv.png", width=60)
    st.markdown("## Showroom Vision Analytics")
    st.caption("YOLOv8 · ByteTrack · SQLite")
    st.divider()

    st.subheader("📷 Video Source")
    src_type = st.radio("Source type", ["Webcam / Index", "Video File", "RTSP Stream"], index=0)
    if src_type == "Webcam / Index":
        cam_idx = st.number_input("Camera index", min_value=0, max_value=10, value=0, step=1)
        video_src = str(int(cam_idx))
    elif src_type == "Video File":
        uploaded = st.file_uploader("Upload video", type=["mp4", "avi", "mkv", "mov"])
        if uploaded:
            tmp = f"/tmp/{uploaded.name}"
            with open(tmp, "wb") as f:
                f.write(uploaded.read())
            video_src = tmp
        else:
            video_src = DEFAULT_VIDEO_SOURCE
    else:
        video_src = st.text_input("RTSP URL", placeholder="rtsp://user:pass@192.168.1.1:554/stream")

    col1, col2 = st.columns(2)
    with col1:
        if st.button("▶ Start", use_container_width=True, type="primary"):
            state.start_stream(video_src)
            st.success("Stream started")
    with col2:
        if st.button("⏹ Stop", use_container_width=True):
            state.stop_stream()
            st.info("Stream stopped")

    st.divider()
    st.subheader("🔧 Worker IDs")
    worker_ids_input = st.text_input(
        "Track IDs classified as workers",
        value=", ".join(str(i) for i in sorted(state.engine._worker_ids)) if state.engine._worker_ids else "",
        placeholder="e.g. 0, 2, 5",
    )
    if st.button("Apply worker IDs"):
        ids = {int(x.strip()) for x in worker_ids_input.split(",") if x.strip().isdigit()}
        state.engine.set_worker_ids(ids)
        st.success(f"Worker IDs: {ids}")

    st.divider()
    running_badge = "🟢 Running" if state.is_running() else "🔴 Stopped"
    st.caption(f"Status: **{running_badge}**")
    st.caption(f"Frame #{state.frame_number:,}")


# ── Main content ───────────────────────────────────────────────────────────────
st.title("📊 Live Dashboard")

frame, detections = state.get_frame()
now = datetime.now(timezone.utc)

worker_dets  = [d for d in detections if d["label"] == "worker"]
customer_dets = [d for d in detections if d["label"] == "customer"]

# Worker summaries from in-memory analyzer
worker_summaries = [
    s for tid in state.worker_az.active_worker_ids
    if (s := state.worker_az.get_summary(tid)) is not None
]
avg_score = (sum(s["average_score"] for s in worker_summaries) / len(worker_summaries)
             if worker_summaries else 0.0)

# ── KPI row ───────────────────────────────────────────────────────────────────
k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("🟢 Active Workers",   len(worker_dets))
k2.metric("🔵 Customers Visible", len(customer_dets))
k3.metric("📈 Avg Effort Score",  f"{avg_score:.1f} / 100")
k4.metric("⚠️  Alerts Today",
          len([a for a in state.get_alerts(200)
               if a["ts"][:10] == now.strftime("%Y-%m-%d")]))
k5.metric("🎞 Frame",            f"{state.frame_number:,}")

st.divider()

# ── Live feed + alert panel ───────────────────────────────────────────────────
feed_col, alert_col = st.columns([3, 1])

with feed_col:
    st.subheader("Live Feed")
    feed_placeholder = st.empty()
    if frame is not None:
        feed_placeholder.image(
            cv2.cvtColor(frame, cv2.COLOR_BGR2RGB),
            caption=f"Detections: {len(detections)} · workers: {len(worker_dets)} · customers: {len(customer_dets)}",
            use_container_width=True,
        )
    else:
        feed_placeholder.info("▶ Start a stream from the sidebar to see the live feed.")

with alert_col:
    st.subheader("Recent Alerts")
    alerts = state.get_alerts(12)
    if not alerts:
        st.caption("No alerts yet — everything looks good ✅")
    for a in reversed(alerts[-12:]):
        rule = a["rule_name"].replace("_", " ").title()
        ts_str = a["ts"][11:19]
        sev_class = "alert-high" if "no_worker" in a["rule_name"] or "loiter" in a["rule_name"] else "alert-medium"
        st.markdown(
            f'<div class="{sev_class}"><b>{rule}</b><br><span style="color:#888;font-size:0.75rem">{ts_str} · val={a["value"]:.1f}</span></div>',
            unsafe_allow_html=True,
        )

st.divider()

# ── Worker effort bar chart ───────────────────────────────────────────────────
if worker_summaries:
    st.subheader("Worker Effort Scores")
    fig = go.Figure()
    for s in worker_summaries:
        color = "#22c55e" if s["status"] == "HIGH" else ("#f59e0b" if s["status"] == "MEDIUM" else "#ef4444")
        fig.add_trace(go.Bar(
            name=f"Worker #{s['worker_id']}",
            x=[f"Worker #{s['worker_id']}"],
            y=[s["average_score"]],
            marker_color=color,
            text=[f"{s['average_score']:.1f}"],
            textposition="outside",
        ))
    fig.add_hline(y=75, line_dash="dash", line_color="#22c55e", annotation_text="HIGH threshold")
    fig.add_hline(y=40, line_dash="dash", line_color="#f59e0b", annotation_text="MEDIUM threshold")
    fig.update_layout(
        yaxis=dict(range=[0, 110], title="Effort Score"),
        showlegend=False,
        height=280,
        margin=dict(t=20, b=20),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font_color="#ccc",
    )
    st.plotly_chart(fig, use_container_width=True)
else:
    st.info("No worker data yet — detections will appear once the stream runs.")

# ── Auto-refresh ──────────────────────────────────────────────────────────────
time.sleep(DASHBOARD_REFRESH_SEC)
st.rerun()
