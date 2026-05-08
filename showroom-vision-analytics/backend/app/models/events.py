from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.database import Base


class Camera(Base):
    __tablename__ = "cameras"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    rtsp_url: Mapped[str] = mapped_column(String(500), nullable=False)
    location: Mapped[str | None] = mapped_column(String(200))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    persons: Mapped[list[Person]] = relationship("Person", back_populates="camera")
    alerts: Mapped[list[Alert]] = relationship("Alert", back_populates="camera")
    heatmaps: Mapped[list[Heatmap]] = relationship("Heatmap", back_populates="camera")


class Person(Base):
    __tablename__ = "persons"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    track_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    camera_id: Mapped[int] = mapped_column(Integer, ForeignKey("cameras.id"), index=True)
    type: Mapped[str] = mapped_column(String(20), nullable=False)  # worker | customer
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    camera: Mapped[Camera] = relationship("Camera", back_populates="persons")
    worker_events: Mapped[list[WorkerEvent]] = relationship("WorkerEvent", back_populates="worker")
    customer_events: Mapped[list[CustomerEvent]] = relationship("CustomerEvent", back_populates="customer")
    zone_visits: Mapped[list[ZoneVisit]] = relationship("ZoneVisit", back_populates="customer")


class WorkerEvent(Base):
    __tablename__ = "worker_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    worker_id: Mapped[int] = mapped_column(Integer, ForeignKey("persons.id"), index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    activity_score: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # HIGH | MEDIUM | LOW
    zone: Mapped[str | None] = mapped_column(String(100))
    engagement_duration: Mapped[float] = mapped_column(Float, default=0.0)

    worker: Mapped[Person] = relationship("Person", back_populates="worker_events")


class CustomerEvent(Base):
    __tablename__ = "customer_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(Integer, ForeignKey("persons.id"), index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)  # entry | exit | zone_change | behavior
    zone: Mapped[str | None] = mapped_column(String(100))
    dwell_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    metadata_json: Mapped[dict | None] = mapped_column(JSON)

    customer: Mapped[Person] = relationship("Person", back_populates="customer_events")


class ZoneVisit(Base):
    __tablename__ = "zone_visits"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    customer_id: Mapped[int] = mapped_column(Integer, ForeignKey("persons.id"), index=True)
    zone_name: Mapped[str] = mapped_column(String(100), nullable=False)
    entry_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    exit_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dwell_seconds: Mapped[float] = mapped_column(Float, default=0.0)
    revisit_count: Mapped[int] = mapped_column(Integer, default=0)

    customer: Mapped[Person] = relationship("Person", back_populates="zone_visits")


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    camera_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("cameras.id"), index=True)
    rule_name: Mapped[str] = mapped_column(String(100), nullable=False)
    triggered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    threshold: Mapped[float] = mapped_column(Float, nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    extra_json: Mapped[dict | None] = mapped_column(JSON)

    camera: Mapped[Camera | None] = relationship("Camera", back_populates="alerts")


class Heatmap(Base):
    __tablename__ = "heatmaps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    camera_id: Mapped[int] = mapped_column(Integer, ForeignKey("cameras.id"), index=True)
    date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    type: Mapped[str] = mapped_column(String(20), nullable=False)  # worker | customer | combined
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)

    camera: Mapped[Camera] = relationship("Camera", back_populates="heatmaps")
