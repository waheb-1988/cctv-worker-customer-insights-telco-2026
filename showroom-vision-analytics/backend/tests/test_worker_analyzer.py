"""Unit tests for WorkerEffortAnalyzer."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.detection.worker_analyzer import SCORE_HIGH, SCORE_LOW, WorkerEffortAnalyzer


@pytest.fixture
def analyzer():
    return WorkerEffortAnalyzer()


def _ts(offset_sec: float = 0.0) -> datetime:
    return datetime(2026, 5, 4, 10, 0, 0, tzinfo=timezone.utc) + timedelta(seconds=offset_sec)


class TestActivityScore:
    def test_initial_score_is_midrange(self, analyzer):
        snap = analyzer.update(track_id=1, cx=100, cy=100, timestamp=_ts(), customer_centers=[])
        assert 0 <= snap.activity_score <= 100

    def test_moving_worker_scores_higher_than_stationary(self, analyzer):
        # Stationary
        for i in range(5):
            analyzer.update(1, 100, 100, _ts(i), [])
        still_snap = analyzer.update(1, 100, 100, _ts(5), [])

        az2 = WorkerEffortAnalyzer()
        for i in range(5):
            az2.update(2, 100 + i * 30, 100 + i * 20, _ts(i), [])
        moving_snap = az2.update(2, 100 + 5 * 30, 100 + 5 * 20, _ts(5), [])

        assert moving_snap.activity_score > still_snap.activity_score

    def test_long_idle_reduces_score(self, analyzer):
        # Make worker idle for 60 seconds
        for i in range(70):
            snap = analyzer.update(1, 200, 200, _ts(i), [])
        assert snap.activity_score < 50

    def test_engagement_boosts_score(self, analyzer):
        customer_pos = [(250.0, 210.0)]  # close to worker at (200, 200)
        for i in range(3):
            snap_engage = analyzer.update(1, 200, 200, _ts(i), customer_pos)
        snap_no_engage = WorkerEffortAnalyzer().update(1, 200, 200, _ts(0), [])
        assert snap_engage.activity_score > snap_no_engage.activity_score

    def test_score_clamped_0_to_100(self, analyzer):
        for i in range(200):
            snap = analyzer.update(1, 100, 100, _ts(i), [])
        assert 0 <= snap.activity_score <= 100


class TestEffortStatus:
    @pytest.mark.parametrize("score,expected", [
        (85, "HIGH"),
        (75, "HIGH"),
        (74, "MEDIUM"),
        (40, "MEDIUM"),
        (39, "LOW"),
        (0, "LOW"),
    ])
    def test_status_thresholds(self, score, expected):
        from app.detection.worker_analyzer import WorkerEffortAnalyzer
        assert WorkerEffortAnalyzer._status(score) == expected


class TestSummary:
    def test_summary_returns_none_for_unknown_id(self, analyzer):
        assert analyzer.get_summary(999) is None

    def test_summary_contains_required_keys(self, analyzer):
        for i in range(5):
            analyzer.update(1, 100 + i * 10, 200, _ts(i), [])
        summary = analyzer.get_summary(1)
        assert summary is not None
        required = {"worker_id", "average_score", "peak_score", "status", "engagement_count"}
        assert required.issubset(summary.keys())

    def test_engagement_count_increments(self, analyzer):
        cpos = [(160.0, 200.0)]
        # Move away first so no engagement
        analyzer.update(1, 500, 500, _ts(0), [])
        # Now bring close
        for i in range(1, 4):
            analyzer.update(1, 150, 200, _ts(i), cpos)
        summary = analyzer.get_summary(1)
        assert summary["engagement_count"] >= 1


class TestZoneDetection:
    def test_worker_zone_tracked(self, analyzer):
        # reception zone: [[0,0],[320,0],[320,360],[0,360]]
        snap = analyzer.update(1, 160, 180, _ts(0), [])
        assert snap.zone == "reception"

    def test_worker_outside_zones_returns_none(self, analyzer):
        snap = analyzer.update(1, 9999, 9999, _ts(0), [])
        assert snap.zone is None


class TestVelocity:
    def test_stationary_velocity_is_zero(self, analyzer):
        for i in range(15):
            snap = analyzer.update(1, 200, 200, _ts(i), [])
        assert snap.velocity_px_per_sec == pytest.approx(0.0, abs=0.1)

    def test_moving_velocity_positive(self, analyzer):
        for i in range(15):
            snap = analyzer.update(1, float(i * 20), float(i * 15), _ts(i), [])
        assert snap.velocity_px_per_sec > 0
