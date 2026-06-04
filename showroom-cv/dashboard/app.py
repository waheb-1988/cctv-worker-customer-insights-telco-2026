"""Flask dashboard — REST API + HTML UI."""
from __future__ import annotations

import os
import sys
from datetime import datetime, timezone

from flask import Flask, jsonify, render_template, send_file

# Ensure project root is importable
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def create_app() -> Flask:
    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static",
    )

    from config import DB_PATH, HEATMAP_PATH
    from analytics.data_logger import DataLogger

    db = DataLogger(DB_PATH)

    # ── pages ─────────────────────────────────────────────────────────────────

    @app.route("/")
    def index():
        return render_template("index.html")

    # ── API ───────────────────────────────────────────────────────────────────

    @app.route("/api/summary")
    def api_summary():
        """Per-zone aggregated stats."""
        return jsonify(db.get_zone_summary())

    @app.route("/api/events")
    def api_events():
        """Last 50 zone events."""
        return jsonify(db.get_all()[:50])

    @app.route("/api/heatmap")
    def api_heatmap():
        """Serve the heatmap PNG if it exists."""
        if os.path.exists(HEATMAP_PATH):
            return send_file(
                os.path.abspath(HEATMAP_PATH),
                mimetype="image/png",
            )
        return "", 404

    @app.route("/api/status")
    def api_status():
        return jsonify({
            "status":       "ready",
            "last_updated": datetime.now(timezone.utc).isoformat(),
        })

    return app
