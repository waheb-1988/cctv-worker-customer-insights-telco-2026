"""FastAPI application entry point."""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from fastapi.staticfiles import StaticFiles
from jose import JWTError, jwt

from .api import alerts as alerts_router
from .api import analytics as analytics_router
from .api import streams as streams_router
from .core.config import settings
from .core.database import init_db
from .detection import yolo_engine as engine_module

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

# ── Demo credentials (replace with real user store in production) ─────────────
DEMO_USERS = {
    "admin": {
        "username": "admin",
        "hashed_password": "admin123",  # plaintext demo — use bcrypt in production
    }
}

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")


# ── Lifespan ──────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    # Startup
    logger.info("Initialising database…")
    await init_db()

    logger.info("Starting YOLO engine…")
    engine_module.yolo_engine = engine_module.YOLOEngine(
        model_path=settings.YOLO_MODEL_PATH,
        frame_skip=settings.FRAME_SKIP_RATE,
    )
    # Auto-register cameras from env
    for i, url in enumerate(settings.CAMERA_URLS):
        camera_id = f"cam{i}"
        engine_module.yolo_engine.add_camera(camera_id, url)
        logger.info("Registered camera %s → %s", camera_id, url)

    # Ensure static dirs exist
    os.makedirs(settings.HEATMAP_OUTPUT_DIR, exist_ok=True)

    yield

    # Shutdown
    logger.info("Shutting down YOLO engine…")
    if engine_module.yolo_engine:
        engine_module.yolo_engine.shutdown()


# ── App ───────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="Showroom Vision Analytics",
    version="1.0.0",
    description="Real-time CCTV analytics for worker effort and customer behavior.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static files (heatmap PNGs)
if os.path.isdir(settings.HEATMAP_OUTPUT_DIR):
    app.mount("/static", StaticFiles(directory="static"), name="static")

# ── Auth routes ───────────────────────────────────────────────────────────────

@app.post("/auth/token", tags=["auth"])
async def login(form_data: OAuth2PasswordRequestForm = Depends()):
    user = DEMO_USERS.get(form_data.username)
    if not user or user["hashed_password"] != form_data.password:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = jwt.encode(
        {"sub": user["username"]},
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )
    return {"access_token": token, "token_type": "bearer"}


async def get_current_user(token: str = Depends(oauth2_scheme)) -> str:
    credentials_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        username: str | None = payload.get("sub")
        if username is None:
            raise credentials_exc
    except JWTError:
        raise credentials_exc
    return username


# ── Feature routers ───────────────────────────────────────────────────────────

app.include_router(streams_router.router, prefix="/ws", tags=["live streams"])
app.include_router(analytics_router.router, prefix="/api", tags=["analytics"])
app.include_router(alerts_router.router, prefix="/api/alerts", tags=["alerts"])


@app.get("/health", tags=["ops"])
async def health():
    return {"status": "ok"}
