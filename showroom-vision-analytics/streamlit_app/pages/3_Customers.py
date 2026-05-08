"""
Page 3 — Customer Behavior Analytics
Dwell time, zone heatmap, journey table, behavior classification.
"""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from core.database import get_customer_daily_summary, get_customer_journeys, get_zone_stats
from core.state import AppState

st.set_page_config(page_title="Customers · ShowroomVA", page_icon="🛍️", layout="wide")
st.title("🛍️ Customer Behavior Analytics")

state = AppState.get()
now   = datetime.now(timezone.utc)
today = now.replace(hour=0, minute=0, second=0, microsecond=0)

# ── Sidebar ───────────────────────────────────────────────────────────────────
auto_refresh = st.sidebar.checkbox("Auto-refresh (10 s)", value=True)
day_offset = st.sidebar.number_input("Days back (0 = today)", 0, 30, 0)
ref_day = today - timedelta(days=int(day_offset))
day_start_ts = ref_day.timestamp()
day_end_ts   = (ref_day + timedelta(days=1)).timestamp()

# ── Live state (in-memory) ─────────────────────────────────────────────────────
active_ids = state.customer_az.active_customer_ids
live_journeys = [
    state.customer_az.get_customer_journey(tid, now)
    for tid in active_ids
    if state.customer_az.get_customer_journey(tid, now) is not None
]

behavior_counts = {"Browser": 0, "Interested": 0, "Engaged": 0, "Lost": 0}
for j in live_journeys:
    bt = j.get("behavior_type", "Browser")
    behavior_counts[bt] = behavior_counts.get(bt, 0) + 1

conversion_rate = (
    behavior_counts["Engaged"] / len(live_journeys) * 100 if live_journeys else 0.0
)
avg_live_dwell = (
    sum(j["total_dwell_seconds"] for j in live_journeys) / len(live_journeys)
    if live_journeys else 0.0
)

# ── DB summary ────────────────────────────────────────────────────────────────
db_summary = get_customer_daily_summary(day_start_ts, day_end_ts)

# ── KPI row ───────────────────────────────────────────────────────────────────
k1, k2, k3, k4 = st.columns(4)
k1.metric("Total Customers Today",  db_summary["total"])
k2.metric("Live in Showroom",       len(active_ids))
k3.metric("Avg Dwell (live)",       f"{avg_live_dwell/60:.1f} min")
k4.metric("Engagement Rate",        f"{conversion_rate:.1f}%")
st.divider()

# ── Behavior distribution ─────────────────────────────────────────────────────
left, right = st.columns(2)

with left:
    st.subheader("Behavior Classification (live)")
    if any(behavior_counts.values()):
        fig_pie = px.pie(
            names=list(behavior_counts.keys()),
            values=list(behavior_counts.values()),
            color=list(behavior_counts.keys()),
            color_discrete_map={
                "Browser":    "#3b82f6",
                "Interested": "#8b5cf6",
                "Engaged":    "#22c55e",
                "Lost":       "#ef4444",
            },
            hole=0.42,
        )
        fig_pie.update_traces(textposition="inside", textinfo="percent+label")
        fig_pie.update_layout(
            showlegend=True, height=300, margin=dict(t=20, b=20),
            paper_bgcolor="rgba(0,0,0,0)", font_color="#ccc",
        )
        st.plotly_chart(fig_pie, use_container_width=True)
    else:
        st.info("No live customers detected yet.")

with right:
    st.subheader("Hourly Arrivals (today from DB)")
    hourly = db_summary.get("hourly", {})
    if hourly:
        hours = list(range(24))
        counts = [hourly.get(h, 0) for h in hours]
        fig_bar = px.bar(
            x=[f"{h:02d}:00" for h in hours],
            y=counts,
            labels={"x": "Hour", "y": "Customers"},
            color_discrete_sequence=["#3b82f6"],
        )
        fig_bar.update_layout(
            height=300, margin=dict(t=20, b=20),
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            font_color="#ccc",
        )
        st.plotly_chart(fig_bar, use_container_width=True)
    else:
        st.caption("No arrival data in database for this day.")

st.divider()

# ── Zone dwell times ──────────────────────────────────────────────────────────
st.subheader("Zone Dwell Time Analysis")
zone_rows = get_zone_stats(day_start_ts, day_end_ts)
if zone_rows:
    zone_df = pd.DataFrame([dict(r) for r in zone_rows])
    zone_df["avg_dwell_min"] = (zone_df["avg_dwell"] / 60).round(2)
    fig_zone = px.bar(
        zone_df, x="zone", y="avg_dwell_min",
        color="avg_dwell_min",
        color_continuous_scale="Blues",
        text="avg_dwell_min",
        labels={"zone": "Zone", "avg_dwell_min": "Avg Dwell (min)"},
        hover_data=["visits", "unique_customers"],
    )
    fig_zone.update_traces(texttemplate="%{text:.1f}m", textposition="outside")
    fig_zone.update_layout(
        height=320, showlegend=False,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font_color="#ccc", coloraxis_showscale=False,
        xaxis_tickangle=-30,
    )
    st.plotly_chart(fig_zone, use_container_width=True)
else:
    st.caption("No zone data yet in database for this day.")

st.divider()

# ── Dwell time histogram (live) ───────────────────────────────────────────────
if live_journeys:
    dwells_min = [j["total_dwell_seconds"] / 60 for j in live_journeys]
    st.subheader("Dwell Time Distribution (live visitors)")
    fig_hist = px.histogram(
        x=dwells_min, nbins=20,
        labels={"x": "Dwell time (min)", "y": "Customers"},
        color_discrete_sequence=["#8b5cf6"],
    )
    fig_hist.update_layout(
        height=250, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font_color="#ccc", bargap=0.05,
    )
    st.plotly_chart(fig_hist, use_container_width=True)
    st.divider()

# ── Journey table ─────────────────────────────────────────────────────────────
st.subheader("Recent Customer Journeys (DB)")
jrn_rows = get_customer_journeys(limit=30)
if jrn_rows:
    jrn_df = pd.DataFrame([dict(r) for r in jrn_rows])
    jrn_df["entry_time"] = pd.to_datetime(jrn_df["entry_ts"], unit="s", utc=True).dt.strftime("%H:%M:%S")
    jrn_df["dwell_min"]  = ((jrn_df["last_ts"] - jrn_df["entry_ts"]) / 60).round(1)
    jrn_df.rename(columns={"track_id": "Track ID", "entry_time": "Entry", "zones": "Zones visited"}, inplace=True)
    st.dataframe(
        jrn_df[["Track ID", "Entry", "dwell_min", "Zones visited"]].rename(columns={"dwell_min": "Dwell (min)"}),
        use_container_width=True, hide_index=True,
    )
else:
    st.caption("No journey records in database yet.")

# ── Conversion signals ────────────────────────────────────────────────────────
if live_journeys:
    signals_flat = [sig for j in live_journeys for sig in j.get("conversion_signals", [])]
    if signals_flat:
        st.divider()
        st.subheader("🚀 Conversion Signals (live)")
        sig_counts = pd.Series(signals_flat).value_counts().reset_index()
        sig_counts.columns = ["Signal", "Count"]
        signal_labels = {"high_intent": "🎯 High Intent (visited Test Drive Desk)",
                         "follow_up":   "📞 Follow-Up (>15 min dwell)",
                         "serious_buyer": "💰 Serious Buyer (>1 worker interaction)"}
        for _, row in sig_counts.iterrows():
            label = signal_labels.get(row["Signal"], row["Signal"])
            st.success(f"{label} — **{row['Count']}** customer(s)")

# ── Auto-refresh ──────────────────────────────────────────────────────────────
if auto_refresh:
    time.sleep(10)
    st.rerun()
