"""
Page 2 — Worker Effort Analytics
Effort gauges, score timeline, engagement events, zone coverage.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from core.database import get_worker_summaries, get_worker_timeline
from core.state import AppState

st.set_page_config(page_title="Workers · ShowroomVA", page_icon="👷", layout="wide")
st.title("👷 Worker Effort Analytics")

state = AppState.get()
now = datetime.now(timezone.utc)
today_start_ts = now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()

# ── Controls ──────────────────────────────────────────────────────────────────
hours_back = st.sidebar.slider("Hours to analyse", 1, 24, 8)
auto_refresh = st.sidebar.checkbox("Auto-refresh (5 s)", value=True)

since_ts = (now - timedelta(hours=hours_back)).timestamp()

# ── Live summaries (in-memory) ─────────────────────────────────────────────────
live_summaries = [
    s for tid in state.worker_az.active_worker_ids
    if (s := state.worker_az.get_summary(tid)) is not None
]

# ── Historical summaries (DB) ─────────────────────────────────────────────────
db_rows = get_worker_summaries(since_ts)
db_df = pd.DataFrame([dict(r) for r in db_rows]) if db_rows else pd.DataFrame()

# ── KPI row ───────────────────────────────────────────────────────────────────
if live_summaries:
    avg_live = sum(s["average_score"] for s in live_summaries) / len(live_summaries)
    n_high   = sum(1 for s in live_summaries if s["status"] == "HIGH")
    n_idle   = sum(1 for s in live_summaries if s["average_score"] < 40)
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Active Workers",    len(live_summaries))
    k2.metric("Avg Effort Score",  f"{avg_live:.1f}")
    k3.metric("HIGH performance",  n_high)
    k4.metric("LOW / Idle",        n_idle)
    st.divider()
else:
    st.info("No live worker data yet — start the stream from the Dashboard.")

# ── Gauge cards ───────────────────────────────────────────────────────────────
if live_summaries:
    st.subheader("Effort Gauges (live)")
    cols = st.columns(min(len(live_summaries), 4))
    for i, s in enumerate(live_summaries):
        with cols[i % 4]:
            score = s["average_score"]
            color = "#22c55e" if s["status"] == "HIGH" else ("#f59e0b" if s["status"] == "MEDIUM" else "#ef4444")
            fig = go.Figure(go.Indicator(
                mode="gauge+number+delta",
                value=score,
                delta={"reference": 50, "valueformat": ".1f"},
                gauge={
                    "axis": {"range": [0, 100]},
                    "bar":  {"color": color},
                    "steps": [
                        {"range": [0, 40],  "color": "#1f2937"},
                        {"range": [40, 75], "color": "#292524"},
                        {"range": [75, 100],"color": "#14532d"},
                    ],
                    "threshold": {"line": {"color": color, "width": 3}, "value": score},
                },
                title={"text": f"Worker #{s['worker_id']}<br><span style='font-size:0.7em'>{s['status']}</span>"},
            ))
            fig.update_layout(height=250, margin=dict(t=60, b=10, l=20, r=20),
                              paper_bgcolor="rgba(0,0,0,0)", font_color="#ccc")
            st.plotly_chart(fig, use_container_width=True)
            st.caption(
                f"Engagements: **{s['engagement_count']}** · "
                f"Zones: {len(s['zones_visited'])} · "
                f"Dist: {s['total_distance_px']:.0f}px"
            )

st.divider()

# ── Timeline chart ────────────────────────────────────────────────────────────
st.subheader(f"Hourly Score Timeline (last {hours_back}h)")
if not db_df.empty:
    selected_id = st.selectbox("Select Worker", db_df["track_id"].tolist(),
                               format_func=lambda x: f"Worker #{x}")
    tl_rows = get_worker_timeline(int(selected_id), since_ts)
    if tl_rows:
        tl_df = pd.DataFrame([dict(r) for r in tl_rows])
        tl_df["hour"] = pd.to_datetime(tl_df["hour_ts"], unit="s", utc=True).dt.strftime("%H:%M")
        fig2 = px.line(
            tl_df, x="hour", y="avg_score",
            markers=True,
            title=f"Worker #{selected_id} — Hourly Avg Effort Score",
            labels={"avg_score": "Avg Score", "hour": "Hour"},
            color_discrete_sequence=["#3b82f6"],
        )
        fig2.add_hrect(y0=75, y1=100, fillcolor="#22c55e", opacity=0.08, line_width=0)
        fig2.add_hrect(y0=40, y1=75, fillcolor="#f59e0b", opacity=0.06, line_width=0)
        fig2.add_hrect(y0=0,  y1=40, fillcolor="#ef4444", opacity=0.06, line_width=0)
        fig2.update_layout(
            yaxis=dict(range=[0, 105]),
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            font_color="#ccc", height=320,
        )
        st.plotly_chart(fig2, use_container_width=True)
    else:
        st.caption("No hourly data for this worker in the selected range.")
else:
    st.caption("No historical worker data in database yet.")

st.divider()

# ── Summary table ─────────────────────────────────────────────────────────────
st.subheader("Worker Summary Table")
if not db_df.empty:
    db_df["status"] = db_df["avg_score"].apply(
        lambda s: "HIGH" if s >= 75 else ("MEDIUM" if s >= 40 else "LOW")
    )
    db_df.rename(columns={
        "track_id": "Track ID", "avg_score": "Avg Score", "peak_score": "Peak Score",
        "n_events": "Events", "engagements": "Engagements", "status": "Status",
    }, inplace=True)
    st.dataframe(
        db_df[["Track ID", "Avg Score", "Peak Score", "Status", "Events", "Engagements"]],
        use_container_width=True, hide_index=True,
    )
else:
    st.caption("No data yet.")

# ── Auto-refresh ──────────────────────────────────────────────────────────────
if auto_refresh:
    time.sleep(5)
    st.rerun()
