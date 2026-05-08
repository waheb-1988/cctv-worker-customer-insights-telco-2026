FROM python:3.11-slim

# System dependencies for OpenCV + Torch
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 libglib2.0-0 libsm6 libxext6 libxrender-dev \
    ffmpeg git curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python deps first (layer cache)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# App source
COPY . .

# Create static output dirs
RUN mkdir -p static/heatmaps static/reports

# Default YOLO model download (cached in image layer)
RUN python -c "from ultralytics import YOLO; YOLO('yolov8x.pt')" || true

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
