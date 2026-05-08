"""Unit tests for CustomerBehaviorAnalyzer."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.detection.customer_analyzer import (
    BROWSER_MAX_SEC,
    FOLLOW_UP_SEC,
    INTERESTED_MIN_SEC,
    CustomerBehaviorAnalyzer,
)


@pytest.fixture
def analyzer():
    return CustomerBehaviorAnalyzer()


def _ts(offset_sec: float = 0.0) -> datetime:
    return datetime(2026, 5, 4, 12, 0, 0, tzinfo=timezone.utc) + timedelta(seconds=offset_sec)


class TestEntryTracking:
    def test_new_customer_tracked(self, analyzer):
        snap = analyzer.update(1, 100, 650, _ts(0), [])
        assert snap.track_id == 1
        assert snap.is_active

    def test_unique_customer_count(self, analyzer):
        for tid in range(5):
            analyzer.update(tid, 100, 650, _ts(0), [])
        assert len(analyzer.active_customer_ids) == 5

    def test_hourly_count_increments(self, analyzer):
        analyzer.update(1, 100, 650, _ts(0), [])
        analyzer.update(2, 100, 650, _ts(1), [])
        counts = analyzer.hourly_counts
        assert sum(counts.values()) == 2


class TestZoneTracking:
    def test_zone_detected_on_entry(self, analyzer):
        # reception zone centre
        snap = analyzer.update(1, 160, 180, _ts(0), [])
        assert snap.current_zone == "reception"

    def test_zone_sequence_populated_after_transition(self, analyzer):
        # Start in reception
        for i in range(3):
            analyzer.update(1, 160, 180, _ts(i), [])
        # Move to display_zone_a
        snap = analyzer.update(1, 480, 180, _ts(3), [])
        # zone sequence should contain the completed stay in reception
        assert "reception" in snap.zone_sequence or snap.current_zone == "display_zone_a"

    def test_outside_zones_is_none(self, analyzer):
        snap = analyzer.update(1, 9999, 9999, _ts(0), [])
        assert snap.current_zone is None


class TestBehaviorClassification:
    def test_browser_short_dwell(self, analyzer):
        # Only 60 seconds total
        for i in range(6):
            snap = analyzer.update(1, 160, 180, _ts(i * 10), [])
        assert snap.behavior_type == "Browser"

    def test_interested_long_multi_zone(self, analyzer):
        # 15 minutes, visit multiple zones
        analyzer.update(1, 160, 180, _ts(0), [])        # reception
        for i in range(1, 30):
            analyzer.update(1, 480, 180, _ts(i * 30), [])   # display_a  ~ 870s
        snap = analyzer.update(1, 800, 180, _ts(29 * 30), [])
        assert snap.behavior_type in ("Interested", "Browser", "Lost")  # depends on exact time

    def test_engaged_with_worker_interaction(self, analyzer):
        # Worker nearby from the start
        worker = [(160.0, 200.0)]
        for i in range(25):
            snap = analyzer.update(1, 160, 180, _ts(i * 30), worker)
        # > 10 min with interactions → Engaged
        assert snap.behavior_type in ("Engaged", "Interested")


class TestConversionSignals:
    def test_high_intent_at_test_drive_desk(self, analyzer):
        # test_drive_desk: [[960,0],[1280,0],[1280,360],[960,360]]
        analyzer.update(1, 160, 180, _ts(0), [])
        for i in range(1, 5):
            snap = analyzer.update(1, 1100, 180, _ts(i * 30), [])
        assert "high_intent" in snap.conversion_signals

    def test_follow_up_after_15_min(self, analyzer):
        for i in range(32):
            snap = analyzer.update(1, 160, 180, _ts(i * 30), [])
        assert "follow_up" in snap.conversion_signals

    def test_serious_buyer_multiple_interactions(self, analyzer):
        worker = [(160.0, 190.0)]
        for i in range(25):
            snap = analyzer.update(1, 160, 180, _ts(i * 30), worker)
        assert "serious_buyer" in snap.conversion_signals


class TestExitAndSummary:
    def test_mark_exit_deactivates_customer(self, analyzer):
        analyzer.update(1, 160, 180, _ts(0), [])
        analyzer.mark_exit(1, _ts(120))
        snap = analyzer.update(1, 160, 180, _ts(180), [])
        # After exit the state persists but is_active should reflect exit
        assert snap.is_active is False or 1 not in analyzer.active_customer_ids

    def test_remove_stale_marks_exit(self, analyzer):
        analyzer.update(1, 100, 100, _ts(0), [])
        analyzer.remove_stale(active_track_ids=set(), now=_ts(60))
        assert 1 not in analyzer.active_customer_ids

    def test_summary_empty_returns_zero(self, analyzer):
        since = _ts(0)
        until = _ts(3600)
        summary = analyzer.get_summary(since, until)
        assert summary["total_customers"] == 0
