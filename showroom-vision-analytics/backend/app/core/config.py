from __future__ import annotations

import json
from typing import List, Optional

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://postgres:password@localhost:5432/showroom"

    # Redis
    REDIS_URL: str = "redis://localhost:6379"

    # Auth
    SECRET_KEY: str = "change-me-in-production-use-openssl-rand-hex-32"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440  # 24 hours

    # YOLO / Detection
    YOLO_MODEL_PATH: str = "yolov8x.pt"
    FRAME_SKIP_RATE: int = 3
    CAMERA_URLS: List[str] = []

    # Alerts
    ALERT_WEBHOOK_URL: Optional[str] = None
    WORKER_IDLE_THRESHOLD_SCORE: float = 20.0
    WORKER_IDLE_DURATION_SECONDS: int = 300
    NO_WORKER_ALERT_SECONDS: int = 120
    CUSTOMER_IGNORED_SECONDS: int = 180
    HIGH_TRAFFIC_THRESHOLD: int = 30
    LOITERING_SECONDS: int = 600

    # CORS
    CORS_ORIGINS: List[str] = ["http://localhost:3000", "http://localhost:80", "http://localhost"]

    # Heatmap
    HEATMAP_REFRESH_SECONDS: int = 300
    HEATMAP_OUTPUT_DIR: str = "static/heatmaps"
    FLOORPLAN_PATH: str = "static/floorplan.png"
    FLOORPLAN_WIDTH: int = 1280
    FLOORPLAN_HEIGHT: int = 720

    # Zone definitions (polygon vertices as [[x,y], ...])
    ZONES: dict = {
        "reception": [[0, 0], [320, 0], [320, 360], [0, 360]],
        "display_zone_a": [[320, 0], [640, 0], [640, 360], [320, 360]],
        "display_zone_b": [[640, 0], [960, 0], [960, 360], [640, 360]],
        "test_drive_desk": [[960, 0], [1280, 0], [1280, 360], [960, 360]],
        "lounge": [[0, 360], [640, 360], [640, 720], [0, 720]],
        "exit": [[640, 360], [1280, 360], [1280, 720], [640, 720]],
    }

    ENTRY_ZONE: List[List[int]] = [[0, 600], [320, 600], [320, 720], [0, 720]]

    # Worker zone for interaction bonus
    INTERACTION_ZONE_NAMES: List[str] = ["display_zone_a", "display_zone_b", "test_drive_desk"]

    @field_validator("CAMERA_URLS", mode="before")
    @classmethod
    def parse_camera_urls(cls, v: object) -> List[str]:
        if isinstance(v, str):
            try:
                return json.loads(v)
            except json.JSONDecodeError:
                return [u.strip() for u in v.split(",") if u.strip()]
        return v

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors(cls, v: object) -> List[str]:
        if isinstance(v, str):
            try:
                return json.loads(v)
            except json.JSONDecodeError:
                return [u.strip() for u in v.split(",") if u.strip()]
        return v


settings = Settings()
