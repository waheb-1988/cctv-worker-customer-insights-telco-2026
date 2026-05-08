"""Shared pytest fixtures."""
from __future__ import annotations

import os
import pytest
from datetime import datetime, timezone

# Set minimal env before any imports load settings
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://postgres:test@localhost:5432/test_showroom")
os.environ.setdefault("SECRET_KEY", "test-secret-key")


@pytest.fixture
def now() -> datetime:
    return datetime.now(timezone.utc)
