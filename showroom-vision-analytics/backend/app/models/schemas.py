from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


# ─── Camera ───────────────────────────────────────────────────────────────────

class CameraCreate(BaseModel):
    name: str
    rtsp_url: str
    location: Optional[str] = None
    is_active: bool = True


class CameraOut(CameraCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: datetime


# ─── Auth ─────────────────────────────────────────────────────────────────────

class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class LoginIn(BaseModel):
    username: str
    password: str


# ─── Detection ────────────────────────────────────────────────────────────────

class BoundingBox(BaseModel):
    x1: float
    y1: float
    x2: float
    y2: float


class DetectionResult(BaseModel):
    track_id: int
    bbox: BoundingBox
    confidence: float
    class_id: int
    class_name: str
    label: str  # "worker" | "customer" | "person"
    cx: float
    cy: float


class FrameMetadata(BaseModel):
    camera_id: str
    timestamp: datetime
    frame_number: int
    detections: List[DetectionResult]
    worker_count: int
    customer_count: int
    active_alerts: List[str] = Field(default_factory=list)


# ─── Worker ───────────────────────────────────────────────────────────────────

class WorkerEffortSnapshot(BaseModel):
    worker_id: int
    track_id: int
    activity_score: float
    status: str  # HIGH | MEDIUM | LOW
    zone: Optional[str]
    engagement_count: int
    total_engagement_time: float
    velocity_px_per_sec: float
    is_idle: bool
    timestamp: datetime


class WorkerSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    worker_id: int
    average_score: float
    peak_score: float
    status: str
    total_active_seconds: float
    total_idle_seconds: float
    engagement_count: int
    avg_engagement_duration: float
    customers_per_hour: float
    zones_visited: List[str]


class WorkerTimeline(BaseModel):
    worker_id: int
    hour: str  # "2024-01-01T10:00"
    avg_score: float
    engagement_count: int
    idle_minutes: float


# ─── Customer ─────────────────────────────────────────────────────────────────

class CustomerJourney(BaseModel):
    customer_id: int
    track_id: int
    entry_time: datetime
    exit_time: Optional[datetime]
    total_dwell_seconds: float
    zone_sequence: List[str]
    behavior_type: str  # Browser | Interested | Engaged | Lost
    conversion_signals: List[str]
    worker_interactions: int


class ZoneDwellStat(BaseModel):
    zone_name: str
    avg_dwell_seconds: float
    visit_count: int
    unique_customers: int
    hot_rank: int


class CustomerSummary(BaseModel):
    date: str
    total_customers: int
    avg_dwell_seconds: float
    browser_count: int
    interested_count: int
    engaged_count: int
    lost_count: int
    conversion_rate: float
    hourly_counts: Dict[str, int]
    zone_stats: List[ZoneDwellStat]


# ─── Heatmap ──────────────────────────────────────────────────────────────────

class HeatmapMeta(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    camera_id: int
    date: datetime
    type: str
    file_path: str


# ─── Alerts ───────────────────────────────────────────────────────────────────

class AlertRuleCreate(BaseModel):
    rule_name: str
    threshold: float
    camera_id: Optional[int] = None
    extra_config: Optional[Dict[str, Any]] = None


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    camera_id: Optional[int]
    rule_name: str
    triggered_at: datetime
    value: float
    threshold: float
    resolved_at: Optional[datetime]
    extra_json: Optional[Dict[str, Any]]


# ─── Dashboard KPIs ───────────────────────────────────────────────────────────

class DashboardKPIs(BaseModel):
    active_workers: int
    customers_today: int
    avg_dwell_seconds: float
    engagement_rate: float
    worker_avg_score: float
    alert_count_today: int
    top_zone: Optional[str]
    timestamp: datetime


# ─── Report ───────────────────────────────────────────────────────────────────

class ReportRequest(BaseModel):
    start_date: datetime
    end_date: datetime
    include_workers: bool = True
    include_customers: bool = True
    format: str = "xlsx"  # xlsx | pdf


# ─── WebSocket messages ───────────────────────────────────────────────────────

class WSMessage(BaseModel):
    type: str  # frame_metadata | alert | ping
    payload: Any
