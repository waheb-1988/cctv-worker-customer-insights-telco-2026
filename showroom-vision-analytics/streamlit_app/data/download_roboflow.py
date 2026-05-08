#!/usr/bin/env python
"""
Download a public person-detection dataset from Roboflow Universe.

Default dataset : roboflow-100 / people-detection-general  (v1)
Requires        : pip install roboflow
API key         : set ROBOFLOW_API_KEY in .env  (free tier is fine)

Usage
-----
    python data/download_roboflow.py                        # default dataset
    python data/download_roboflow.py --project my-project   # custom project
    python data/download_roboflow.py --list-public          # show popular alternatives
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

PUBLIC_DATASETS = [
    {
        "name": "people-detection-general (roboflow-100) — recommended",
        "workspace": "roboflow-100",
        "project": "people-detection-general",
        "version": 1,
    },
    {
        "name": "pedestrian-detection (nickalbury)",
        "workspace": "nickalbury",
        "project": "pedestrian-detection",
        "version": 1,
    },
    {
        "name": "person-detection-retail (open-images subset)",
        "workspace": "roboflow-100",
        "project": "persons-detection",
        "version": 2,
    },
    {
        "name": "mall-crowd-detection",
        "workspace": "crowd-counting-bmjlu",
        "project": "mall-crowd",
        "version": 1,
    },
]


def list_public() -> None:
    print("\nPopular public Roboflow person-detection datasets:\n")
    for i, ds in enumerate(PUBLIC_DATASETS, 1):
        print(f"  {i}. {ds['name']}")
        print(f"     workspace={ds['workspace']}  project={ds['project']}  version={ds['version']}\n")


def download(
    api_key: str,
    workspace: str,
    project: str,
    version: int,
    fmt: str,
    dest: Path,
) -> Path:
    try:
        from roboflow import Roboflow  # type: ignore
    except ImportError:
        sys.exit("roboflow package not installed. Run:  pip install roboflow")

    print(f"Connecting to Roboflow → {workspace}/{project} v{version}…")
    rf = Roboflow(api_key=api_key)
    proj = rf.workspace(workspace).project(project)
    ds = proj.version(version).download(fmt, location=str(dest))
    print(f"\nDataset saved to: {dest}")
    return dest


def main() -> None:
    parser = argparse.ArgumentParser(description="Download Roboflow dataset")
    parser.add_argument("--api-key",   default=os.getenv("ROBOFLOW_API_KEY", ""))
    parser.add_argument("--workspace", default=os.getenv("ROBOFLOW_WORKSPACE", "roboflow-100"))
    parser.add_argument("--project",   default=os.getenv("ROBOFLOW_PROJECT",   "people-detection-general"))
    parser.add_argument("--version",   default=int(os.getenv("ROBOFLOW_VERSION", "1")), type=int)
    parser.add_argument("--format",    default="yolov8", choices=["yolov8", "yolov5", "coco", "voc"])
    parser.add_argument("--dest",      default=str(ROOT / "data" / "dataset"))
    parser.add_argument("--list-public", action="store_true")
    args = parser.parse_args()

    if args.list_public:
        list_public()
        return

    if not args.api_key:
        print(
            "\n⚠  No ROBOFLOW_API_KEY found.\n"
            "   Get a free key at https://roboflow.com  then add it to .env:\n"
            "   ROBOFLOW_API_KEY=your_key_here\n"
            "\n   Alternative: use pretrained YOLOv8 weights (no dataset needed).\n"
            "   The app will auto-download yolov8n.pt on first launch.\n"
        )
        sys.exit(1)

    dest = Path(args.dest)
    dest.mkdir(parents=True, exist_ok=True)

    download(
        api_key=args.api_key,
        workspace=args.workspace,
        project=args.project,
        version=args.version,
        fmt=args.format,
        dest=dest,
    )

    # Write a data.yaml pointer so train.py can find it automatically
    yaml_path = ROOT / "data" / "active_dataset.yaml"
    yaml_path.write_text(f"path: {dest}\n")
    print(f"Dataset pointer written to {yaml_path}")


if __name__ == "__main__":
    main()
