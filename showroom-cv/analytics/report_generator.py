"""Generate CSV and plain-text summary reports from the SQLite database."""
from __future__ import annotations

import pandas as pd

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from config import REPORT_CSV, REPORT_TXT


def generate_csv(db) -> None:
    """Write all zone events to OUTPUT_CSV."""
    rows = db.get_all()
    if not rows:
        print("[Report] No data to export — CSV skipped.")
        return

    df = pd.DataFrame(rows)
    df = df.rename(columns={
        "track_id":  "Person ID",
        "role":      "Role",
        "zone_name": "Zone",
        "entry_s":   "Entry (s)",
        "exit_s":    "Exit (s)",
        "dwell_s":   "Dwell Time (s)",
    })
    cols = ["Person ID", "Role", "Zone", "Entry (s)", "Exit (s)", "Dwell Time (s)"]
    df[cols].to_csv(REPORT_CSV, index=False)
    print(f"[Report] CSV saved → {REPORT_CSV}  ({len(df)} rows)")


def generate_txt_report(db) -> None:
    """Write a human-readable per-zone summary to OUTPUT_TXT."""
    summary = db.get_zone_summary()

    lines = [
        "=" * 60,
        "  SHOWROOM CCTV ANALYTICS — SUMMARY REPORT",
        "=" * 60,
        "",
    ]

    if not summary:
        lines.append("  No events recorded yet.")
    else:
        for row in summary:
            def fmt(val):
                return f"{val:.1f}s" if val is not None else "N/A"

            lines += [
                f"Zone : {row['zone_name']}",
                f"  Total visits      : {row['total_visits']}",
                f"  Customer visits   : {row['customer_visits']}",
                f"  Worker visits     : {row['worker_visits']}",
                f"  Avg dwell (all)   : {fmt(row['avg_dwell_all'])}",
                f"  Avg dwell (cust.) : {fmt(row['avg_dwell_customers'])}",
                f"  Avg dwell (work.) : {fmt(row['avg_dwell_workers'])}",
                f"  Max dwell         : {fmt(row['max_dwell'])}",
                f"  Min dwell         : {fmt(row['min_dwell'])}",
                "",
            ]

    text = "\n".join(lines)
    with open(REPORT_TXT, "w", encoding="utf-8") as fh:
        fh.write(text)
    print(f"[Report] Text report saved → {REPORT_TXT}")
