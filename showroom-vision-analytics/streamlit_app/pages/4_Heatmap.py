"""
Page 4 — Zone Heatmap Viewer
Worker paths / customer paths / combined — rendered with OpenCV + Plotly.
"""
from __future__ import annotations

import streamlit as st

from core.state import AppState
from services.heatmap import heatmap_to_plotly, render_heatmap

st.set_page_config(page_title="Heatmap · ShowroomVA", page_icon="🗺️", layout="wide")
st.title("🗺️ Zone Heatmap")

state = AppState.get()

# ── Controls ──────────────────────────────────────────────────────────────────
c1, c2, c3 = st.columns([2, 2, 1])
with c1:
    htype = st.selectbox(
        "Heatmap type",
        ["combined", "worker", "customer"],
        format_func=lambda x: {"combined": "🔀 Combined", "worker": "👷 Workers only", "customer": "🛍️ Customers only"}[x],
    )
with c2:
    min_points = st.slider("Min detections to render", 1, 500, 10)
with c3:
    if st.button("🗑️ Clear heatmap data", use_container_width=True):
        state.clear_heatmap()
        st.success("Cleared!")

st.divider()

# ── Render ────────────────────────────────────────────────────────────────────
points = state.get_heatmap_points(htype)

col_info, _ = st.columns([3, 1])
col_info.caption(f"Accumulated detections for **{htype}**: **{len(points):,}** points")

if len(points) < min_points:
    st.info(
        f"Not enough data yet ({len(points)} points, need ≥ {min_points}).\n\n"
        "Run the stream for a while, then refresh this page."
    )
else:
    with st.spinner("Rendering heatmap…"):
        img_bgr = render_heatmap(points, label=htype)
    fig = heatmap_to_plotly(img_bgr)
    st.plotly_chart(fig, use_container_width=True)

    # Save to disk
    from services.heatmap import save_heatmap
    from datetime import datetime, timezone
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    saved = save_heatmap(img_bgr, "cam0", date_str, htype)
    st.caption(f"Saved to `{saved}`")

st.divider()

# ── Legend ────────────────────────────────────────────────────────────────────
st.subheader("Colour Scale")
legend_cols = st.columns(6)
colors_hex = ["#0000ff", "#00bfff", "#00ff00", "#ffff00", "#ff8c00", "#ff0000"]
labels     = ["Very Low", "Low", "Medium", "High", "Very High", "Hotspot"]
for col, color, lbl in zip(legend_cols, colors_hex, labels):
    col.markdown(
        f'<div style="background:{color};height:20px;border-radius:4px;margin-bottom:4px;"></div>'
        f'<div style="font-size:0.72rem;text-align:center;color:#888">{lbl}</div>',
        unsafe_allow_html=True,
    )

st.divider()

# ── Zone definitions ──────────────────────────────────────────────────────────
with st.expander("View Zone Definitions"):
    from core.config import ZONES
    import pandas as pd
    zones_df = pd.DataFrame([
        {"Zone": name, "Polygon vertices": str(poly)}
        for name, poly in ZONES.items()
    ])
    st.dataframe(zones_df, use_container_width=True, hide_index=True)
    st.caption("Edit zone polygons in `core/config.py` → ZONES dict.")
