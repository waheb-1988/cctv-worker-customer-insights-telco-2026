"""
Zone setup helper — extracts a frame from your video and opens the PolygonZone tool.

Run:
    python setup_zones.py

Then:
  1. Upload 'frame_for_zones.jpg' to the tool
  2. Draw each zone polygon
  3. Copy the coords back into config.py → ZONE_CONFIGS → 'coords'
"""
import os
import sys
import webbrowser

sys.path.insert(0, os.path.dirname(__file__))
from config import VIDEO_PATH, ZONE_CONFIGS
from utils.video_utils import extract_frame

FRAME_OUTPUT  = "frame_for_zones.jpg"
ZONE_TOOL_URL = "https://roboflow.github.io/polygonzone/"


def main():
    print("=" * 62)
    print("  Showroom CV — Zone Setup Helper")
    print("=" * 62)
    print()

    if os.path.exists(VIDEO_PATH):
        success = extract_frame(VIDEO_PATH, FRAME_OUTPUT, frame_number=30)
        if success:
            print(f"\n  Frame saved → {os.path.abspath(FRAME_OUTPUT)}")
            print(f"  Upload this image to: {ZONE_TOOL_URL}")
        else:
            print("  Frame extraction failed — check VIDEO_PATH in config.py")
    else:
        print(f"  Video not found: '{VIDEO_PATH}'")
        print("  Steps:")
        print("    1. Place your showroom video at that path")
        print("    2. Re-run this script")
        print()

    print("\n  Zones to draw (draw them in this order):")
    for i, zc in enumerate(ZONE_CONFIGS, start=1):
        print(f"    {i}. {zc['name']}")

    print(f"\n  Opening PolygonZone tool → {ZONE_TOOL_URL}")
    webbrowser.open(ZONE_TOOL_URL)

    print()
    print("  After drawing zones:")
    print("    1. Copy each zone's coordinate array from the tool")
    print("    2. Paste into config.py → ZONE_CONFIGS → 'coords'")
    print("    3. Run:  python main.py analyze")
    print()


if __name__ == "__main__":
    main()
