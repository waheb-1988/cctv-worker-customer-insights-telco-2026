#!/usr/bin/env python
"""
Fine-tune YOLOv8 on a Roboflow-downloaded person-detection dataset.

Quickstart
----------
    # 1. Download dataset first:
    python data/download_roboflow.py

    # 2. Train (defaults use GPU if available, nano model for speed):
    python ml/train.py

    # 3. Full-accuracy run:
    python ml/train.py --model yolov8x.pt --epochs 100 --imgsz 1280

Output
------
    runs/detect/showroom_v1/weights/best.pt   ← use this as YOLO_MODEL_PATH
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))


def find_dataset_yaml() -> Path:
    # 1. Explicit env var
    if env := os.getenv("DATASET_YAML"):
        p = Path(env)
        if p.exists():
            return p

    # 2. Pointer written by download_roboflow.py
    pointer = ROOT / "data" / "active_dataset.yaml"
    if pointer.exists():
        import yaml  # type: ignore
        content = yaml.safe_load(pointer.read_text())
        if isinstance(content, dict) and "path" in content:
            candidate = Path(content["path"])
        else:
            candidate = Path(str(content).strip())
        # Look for data.yaml inside the dataset folder
        for name in ["data.yaml", "dataset.yaml"]:
            p = candidate / name
            if p.exists():
                return p

    # 3. Fallback: search data/ directory
    for p in (ROOT / "data").rglob("data.yaml"):
        return p

    sys.exit(
        "No dataset YAML found.\n"
        "Run:  python data/download_roboflow.py  first,\n"
        "or set DATASET_YAML=/path/to/data.yaml"
    )


def train(args: argparse.Namespace) -> None:
    try:
        from ultralytics import YOLO  # type: ignore
    except ImportError:
        sys.exit("ultralytics not installed. Run:  pip install ultralytics")

    dataset_yaml = find_dataset_yaml()
    print(f"Dataset : {dataset_yaml}")
    print(f"Model   : {args.model}")
    print(f"Epochs  : {args.epochs}  |  Batch: {args.batch}  |  Imgsz: {args.imgsz}")
    print(f"Device  : {args.device}\n")

    model = YOLO(args.model)
    results = model.train(
        data=str(dataset_yaml),
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=args.device,
        project=str(ROOT / "runs" / "detect"),
        name=args.run_name,
        exist_ok=True,
        patience=args.patience,
        workers=args.workers,
        augment=True,
        # Showroom-specific augmentations
        hsv_h=0.015,
        hsv_s=0.7,
        hsv_v=0.4,
        degrees=10,
        translate=0.1,
        scale=0.5,
        flipud=0.0,
        fliplr=0.5,
        mosaic=1.0,
    )

    best_weights = ROOT / "runs" / "detect" / args.run_name / "weights" / "best.pt"
    print(f"\nTraining complete.")
    print(f"Best weights : {best_weights}")
    print(f"\nTo use this model update your .env:")
    print(f"  YOLO_MODEL_PATH={best_weights}")

    # Validate
    model.val()

    # Quick export to ONNX for deployment
    if args.export_onnx:
        model.export(format="onnx", imgsz=args.imgsz)
        print("ONNX model exported alongside weights.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Fine-tune YOLOv8 on showroom data")
    parser.add_argument("--model",       default="yolov8n.pt",
                        help="Base weights: yolov8n/s/m/l/x.pt or path to custom .pt")
    parser.add_argument("--epochs",      type=int, default=50)
    parser.add_argument("--imgsz",       type=int, default=640)
    parser.add_argument("--batch",       type=int, default=16)
    parser.add_argument("--patience",    type=int, default=15,
                        help="Early-stopping patience epochs")
    parser.add_argument("--workers",     type=int, default=4)
    parser.add_argument("--device",      default="0" if _gpu_available() else "cpu")
    parser.add_argument("--run-name",    default="showroom_v1")
    parser.add_argument("--export-onnx", action="store_true")
    args = parser.parse_args()
    train(args)


def _gpu_available() -> bool:
    try:
        import torch
        return torch.cuda.is_available()
    except ImportError:
        return False


if __name__ == "__main__":
    main()
