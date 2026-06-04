"""
Showroom CV — entry point.

Usage:
    python main.py analyze   [--video PATH] [--model ID] [--no-video]
    python main.py queue     [--video PATH] [--model ID] [--no-video]
    python main.py dashboard [--port PORT]
"""
from __future__ import annotations

import argparse
import os
import sys

# Ensure the project root is on sys.path regardless of CWD
ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


# ── analyze ───────────────────────────────────────────────────────────────────

def run_analyze(args) -> None:
    import cv2

    from config import (
        VIDEO_PATH, OUTPUT_VIDEO_PATH, MODEL_ID, FPS,
        DB_PATH, REPORT_CSV, REPORT_TXT, HEATMAP_PATH,
    )
    from pipeline.detector       import Detector
    from pipeline.tracker        import Tracker
    from pipeline.zone_manager   import ZoneManager
    from pipeline.role_classifier import RoleClassifier
    from analytics.data_logger    import DataLogger
    from analytics.report_generator import generate_csv, generate_txt_report
    from analytics.heatmap        import HeatmapGenerator
    from utils.video_utils        import open_video, get_video_info, create_writer
    from utils.drawing            import draw_zones, draw_detections, draw_hud

    os.makedirs("input",  exist_ok=True)
    os.makedirs("output", exist_ok=True)

    video_path = args.video or VIDEO_PATH
    model_id   = args.model  or MODEL_ID

    print(f"\n[Analyze] Video   : {video_path}")
    print(f"[Analyze] Model   : {model_id}")

    cap  = open_video(video_path)
    info = get_video_info(cap)
    fps  = info["fps"] or FPS
    print(
        f"[Analyze] {info['width']}x{info['height']}  "
        f"{fps:.1f} fps  {info['total_frames']} frames"
    )

    detector  = Detector(model_id)
    tracker   = Tracker()
    zone_mgr  = ZoneManager()
    role_cls  = RoleClassifier()
    logger    = DataLogger(DB_PATH)
    heatmap   = HeatmapGenerator()

    writer      = None
    frame_shape = (info["height"], info["width"], 3)

    if not args.no_video:
        writer = create_writer(OUTPUT_VIDEO_PATH, fps, info["width"], info["height"])

    frame_count = 0

    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                break
            frame_count += 1

            # Progress every 100 frames
            if frame_count % 100 == 0:
                total = max(info["total_frames"], 1)
                pct   = frame_count / total * 100
                print(f"  Frame {frame_count} / {info['total_frames']}  ({pct:.1f}%)")

            # ── pipeline ──────────────────────────────────────────────────────
            detections = detector.predict(frame)
            detections = tracker.update(detections)

            # Collect heatmap positions
            if detections.tracker_id is not None and len(detections.tracker_id) > 0:
                for bbox in detections.xyxy:
                    cx = float((bbox[0] + bbox[2]) / 2)
                    cy = float((bbox[1] + bbox[3]) / 2)
                    heatmap.collect_positions(cx, cy, frame_shape)

            # Zone events
            events = zone_mgr.update(detections, frame_count)
            for ev in events:
                role = role_cls.classify(ev.track_id)
                logger.log_event(ev, role)

            # ── drawing ───────────────────────────────────────────────────────
            frame = draw_zones(frame)
            frame = draw_detections(frame, detections, role_cls, zone_mgr)
            frame = draw_hud(frame, zone_mgr, frame_count, fps)

            if writer:
                writer.write(frame)

    except KeyboardInterrupt:
        print("\n[Analyze] Interrupted — flushing remaining zone events …")

    finally:
        # Flush people still inside zones at end of video
        for ev in zone_mgr.flush_remaining(frame_count):
            logger.log_event(ev, role_cls.classify(ev.track_id))

        cap.release()
        if writer:
            writer.release()
        print("[Analyze] Video released.")

    # ── post-processing ───────────────────────────────────────────────────────
    print("\n[Analyze] Generating reports …")
    generate_csv(logger)
    generate_txt_report(logger)
    heatmap.save(frame_shape, HEATMAP_PATH)

    summary = logger.get_zone_summary()
    print("\n" + "=" * 50)
    print("  FINAL ZONE SUMMARY")
    print("=" * 50)
    if summary:
        for row in summary:
            avg = f"{row['avg_dwell_all']:.1f}s" if row["avg_dwell_all"] else "N/A"
            print(
                f"  {row['zone_name']:<24}  "
                f"{row['total_visits']:>4} visits  "
                f"avg dwell {avg}"
            )
    else:
        print("  No zone events recorded.")

    print("\n  Output files:")
    if not args.no_video:
        print(f"    Annotated video : {OUTPUT_VIDEO_PATH}")
    print(f"    Database        : {DB_PATH}")
    print(f"    CSV report      : {REPORT_CSV}")
    print(f"    Text report     : {REPORT_TXT}")
    print(f"    Heatmap         : {HEATMAP_PATH}")
    print()


# ── queue ─────────────────────────────────────────────────────────────────────

def run_queue(args) -> None:
    """Queue-time analysis for retail checkout lanes."""
    import cv2

    from config import (
        QUEUE_VIDEO_PATH, QUEUE_OUTPUT_VIDEO, QUEUE_CSV, MODEL_ID, QUEUE_ZONES
    )
    from pipeline.detector        import Detector
    from pipeline.tracker         import Tracker
    from pipeline.queue_analyzer  import QueueAnalyzer
    from utils.video_utils        import open_video, get_video_info, create_writer, reencode_h264

    os.makedirs("output", exist_ok=True)

    video_path = args.video or QUEUE_VIDEO_PATH
    model_id   = args.model  or MODEL_ID

    print(f"\n[Queue] Video  : {video_path}")
    print(f"[Queue] Model  : {model_id}")
    print(f"[Queue] Zones  : {[z['name'] for z in QUEUE_ZONES]}")

    cap  = open_video(video_path)
    info = get_video_info(cap)
    fps  = info["fps"]
    print(f"[Queue] {info['width']}x{info['height']}  {fps:.1f} fps  {info['total_frames']} frames")

    detector = Detector(model_id)
    tracker  = Tracker()
    analyzer = QueueAnalyzer(fps)

    writer = None
    if not args.no_video:
        writer = create_writer(QUEUE_OUTPUT_VIDEO, fps, info["width"], info["height"])

    frame_count = 0
    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                break
            frame_count += 1

            if frame_count % 100 == 0:
                total = max(info["total_frames"], 1)
                print(f"  Frame {frame_count} / {info['total_frames']}  ({frame_count/total*100:.1f}%)")

            detections = detector.predict(frame)
            detections = tracker.update(detections)
            annotated  = analyzer.update(detections, frame, frame_count)

            if writer:
                writer.write(annotated)

    except KeyboardInterrupt:
        print("\n[Queue] Interrupted.")
    finally:
        analyzer.flush(frame_count)
        cap.release()
        if writer:
            writer.release()
        print("[Queue] Video released.")

    # ── results ───────────────────────────────────────────────────────────────
    average = analyzer.save_csv(QUEUE_CSV)
    summary = analyzer.get_summary()

    print("\n" + "=" * 52)
    print("  QUEUE TIME SUMMARY")
    print("=" * 52)
    if summary:
        for zone, s in summary.items():
            print(f"  {zone}")
            print(f"    Visits  : {s['visits']}")
            print(f"    Avg     : {s['avg_s']:.1f}s")
            print(f"    Max     : {s['max_s']:.1f}s")
            print(f"    Min     : {s['min_s']:.1f}s")
    else:
        print("  No queue events recorded.")
    print(f"\n  Overall average wait : {average:.1f}s")

    # Re-encode to H.264 for WhatsApp
    wa_path = QUEUE_OUTPUT_VIDEO.replace(".mp4", "_whatsapp.mp4")
    if not args.no_video and os.path.exists(QUEUE_OUTPUT_VIDEO):
        reencode_h264(QUEUE_OUTPUT_VIDEO, wa_path)

    print(f"\n  Output files:")
    if not args.no_video:
        print(f"    Annotated video (raw)      : {QUEUE_OUTPUT_VIDEO}")
        print(f"    WhatsApp-ready H.264 video : {wa_path}")
    print(f"    CSV report                 : {QUEUE_CSV}")
    print()


# ── dashboard ─────────────────────────────────────────────────────────────────

def run_dashboard(args) -> None:
    from config import FLASK_PORT
    from dashboard.app import create_app

    port = args.port or FLASK_PORT
    app  = create_app()
    print(f"\n[Dashboard] Starting at  http://localhost:{port}")
    print("[Dashboard] Press Ctrl+C to stop.\n")
    app.run(host="0.0.0.0", port=port, debug=False, use_reloader=False)


# ── CLI ───────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        prog="main.py",
        description="Showroom CCTV Analytics",
    )
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")

    # analyze
    ap = sub.add_parser("analyze", help="Run full showroom zone analysis pipeline")
    ap.add_argument("--video",    metavar="PATH", help="Video file / RTSP URL (overrides config)")
    ap.add_argument("--model",    metavar="ID",   help="Roboflow model ID (overrides config)")
    ap.add_argument("--no-video", action="store_true", help="Skip writing annotated output video")

    # queue
    qp = sub.add_parser("queue", help="Run retail checkout queue-time analysis")
    qp.add_argument("--video",    metavar="PATH", help="Video file (overrides QUEUE_VIDEO_PATH)")
    qp.add_argument("--model",    metavar="ID",   help="Roboflow model ID (overrides config)")
    qp.add_argument("--no-video", action="store_true", help="Skip writing annotated output video")

    # dashboard
    dp = sub.add_parser("dashboard", help="Launch Flask analytics dashboard")
    dp.add_argument("--port", type=int, metavar="PORT", help="Port (default: 5050)")

    args = parser.parse_args()

    if args.command == "analyze":
        run_analyze(args)
    elif args.command == "queue":
        run_queue(args)
    elif args.command == "dashboard":
        run_dashboard(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
