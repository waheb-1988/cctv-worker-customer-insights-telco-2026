"""Video I/O helpers."""
from __future__ import annotations

import os
import subprocess
from typing import Dict

import cv2


def open_video(path: str) -> cv2.VideoCapture:
    """Open a video file or RTSP stream. Raises IOError if it cannot be opened."""
    # Try int conversion for webcam indices
    src = int(path) if path.isdigit() else path
    cap = cv2.VideoCapture(src)
    if not cap.isOpened():
        raise IOError(
            f"Cannot open video source: '{path}'\n"
            f"  — Check the path/URL in config.py → VIDEO_PATH"
        )
    return cap


def get_video_info(cap: cv2.VideoCapture) -> Dict:
    """Return width, height, fps, and total_frames for an open VideoCapture."""
    return {
        "width":        int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
        "height":       int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)),
        "fps":          cap.get(cv2.CAP_PROP_FPS) or 25.0,
        "total_frames": int(cap.get(cv2.CAP_PROP_FRAME_COUNT)),
    }


def create_writer(
    path: str, fps: float, width: int, height: int
) -> cv2.VideoWriter:
    """Return an mp4v VideoWriter for the given output path."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(path, fourcc, fps, (width, height))
    if not writer.isOpened():
        raise IOError(f"Cannot create video writer at: {path}")
    return writer


def extract_frame(
    video_path: str, output_path: str, frame_number: int = 30
) -> bool:
    """Save a single frame from the video as a JPEG image.

    Falls back to frame 0 if frame_number is beyond the video length.
    Returns True on success.
    """
    cap = open_video(video_path)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    target = min(frame_number, max(total - 1, 0))
    cap.set(cv2.CAP_PROP_POS_FRAMES, target)
    ret, frame = cap.read()

    if not ret:
        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        ret, frame = cap.read()

    cap.release()

    if ret:
        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        cv2.imwrite(output_path, frame)
        print(f"[Video] Frame {target} saved → {output_path}")
    else:
        print(f"[Video] Could not extract frame from: {video_path}")

    return ret


def reencode_h264(input_path: str, output_path: str) -> bool:
    """Re-encode a video as H.264 MP4 (WhatsApp-compatible) using bundled ffmpeg.

    Returns True on success.
    """
    try:
        from imageio_ffmpeg import get_ffmpeg_exe
        ffmpeg = get_ffmpeg_exe()
    except ImportError:
        print("[Video] imageio_ffmpeg not installed — run: pip install imageio[ffmpeg]")
        return False

    cmd = [
        ffmpeg,
        "-y",                       # overwrite output
        "-i", input_path,           # input
        "-c:v", "libx264",          # H.264 video codec
        "-preset", "fast",          # encoding speed/quality trade-off
        "-crf", "23",               # quality (lower = better, 18-28 is typical)
        "-pix_fmt", "yuv420p",      # required for broad compatibility (WhatsApp, iOS)
        "-movflags", "+faststart",  # move metadata to front for streaming/sharing
        "-an",                      # no audio track (CCTV video has none)
        output_path,
    ]

    print(f"[Video] Re-encoding → {output_path}  (H.264, WhatsApp-ready) …")
    result = subprocess.run(cmd, capture_output=True, text=True)

    if result.returncode == 0:
        size_mb = os.path.getsize(output_path) / 1024 / 1024
        print(f"[Video] Done  {size_mb:.1f} MB  → {output_path}")
        return True
    else:
        print(f"[Video] ffmpeg error:\n{result.stderr[-500:]}")
        return False
