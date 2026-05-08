"""
Page 5 — Reports & Export
Date-range Excel / PDF download + historical KPI table.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pandas as pd
import plotly.express as px
import streamlit as st

from core.database import get_customer_daily_summary, get_worker_summaries
from services.report import build_customer_df, build_worker_df, export_excel, export_pdf

st.set_page_config(page_title="Reports · ShowroomVA", page_icon="📄", layout="wide")
st.title("📄 Reports & Export")

# ── Date range picker ─────────────────────────────────────────────────────────
now   = datetime.now(timezone.utc)
today = now.date()

col_s, col_e, col_gap = st.columns([2, 2, 3])
with col_s:
    start_date = st.date_input("Start date", value=today - timedelta(days=7), max_value=today)
with col_e:
    end_date = st.date_input("End date",   value=today, min_value=start_date, max_value=today)

since = datetime(start_date.year, start_date.month, start_date.day, tzinfo=timezone.utc)
until = datetime(end_date.year,   end_date.month,   end_date.day,   tzinfo=timezone.utc) + timedelta(days=1)
since_ts, until_ts = since.timestamp(), until.timestamp()

st.divider()

# ── Export buttons ────────────────────────────────────────────────────────────
exp_left, exp_right, _ = st.columns([2, 2, 3])

with exp_left:
    st.markdown("#### 📊 Excel (.xlsx)")
    st.caption("Workers + Customers + Summary sheets")
    if st.button("⬇ Download Excel", use_container_width=True, type="primary"):
        with st.spinner("Building Excel report…"):
            xlsx_bytes = export_excel(since, until)
        st.download_button(
            label="Click to save",
            data=xlsx_bytes,
            file_name=f"showroom_report_{start_date}_{end_date}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )

with exp_right:
    st.markdown("#### 📑 PDF")
    st.caption("Formatted tables with branded header")
    if st.button("⬇ Download PDF", use_container_width=True):
        try:
            with st.spinner("Building PDF report…"):
                pdf_bytes = export_pdf(since, until)
            st.download_button(
                label="Click to save",
                data=pdf_bytes,
                file_name=f"showroom_report_{start_date}_{end_date}.pdf",
                mime="application/pdf",
                use_container_width=True,
            )
        except RuntimeError as e:
            st.error(str(e))

st.divider()

# ── Preview: Worker data ───────────────────────────────────────────────────────
st.subheader("Worker Data Preview")
w_df = build_worker_df(since_ts, until_ts)
if not w_df.empty:
    # Colour-code status
    def _status_color(v):
        return "color: #4ade80" if v == "HIGH" else ("color: #fbbf24" if v == "MEDIUM" else "color: #f87171")

    st.dataframe(
        w_df.style.applymap(_status_color, subset=["status"]),
        use_container_width=True, hide_index=True,
    )

    fig_w = px.bar(
        w_df, x="track_id", y="avg_score",
        color="status",
        color_discrete_map={"HIGH": "#22c55e", "MEDIUM": "#f59e0b", "LOW": "#ef4444"},
        labels={"track_id": "Worker Track ID", "avg_score": "Avg Effort Score"},
        title="Average Effort Score per Worker",
        text="avg_score",
    )
    fig_w.update_traces(texttemplate="%{text:.1f}", textposition="outside")
    fig_w.update_layout(
        height=300, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font_color="#ccc", showlegend=True,
    )
    st.plotly_chart(fig_w, use_container_width=True)
else:
    st.caption("No worker records in this date range.")

st.divider()

# ── Preview: Customer data ─────────────────────────────────────────────────────
st.subheader("Customer Data Preview")
c_df = build_customer_df(since_ts, until_ts)
if not c_df.empty:
    st.dataframe(c_df.head(50), use_container_width=True, hide_index=True)

    fig_c = px.histogram(
        c_df, x="dwell_min", nbins=20,
        labels={"dwell_min": "Dwell time (min)", "count": "Customers"},
        title="Customer Dwell Time Distribution",
        color_discrete_sequence=["#8b5cf6"],
    )
    fig_c.update_layout(
        height=280, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font_color="#ccc", bargap=0.05,
    )
    st.plotly_chart(fig_c, use_container_width=True)
else:
    st.caption("No customer records in this date range.")

st.divider()
st.caption(
    f"Report covers **{start_date}** → **{end_date}** · "
    f"Generated {now.strftime('%Y-%m-%d %H:%M')} UTC"
)
