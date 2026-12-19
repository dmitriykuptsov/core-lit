"""Train the CoreLit YOLO11 core/tray instance segmentation model."""

import argparse
import shutil
from pathlib import Path

import yaml

from vision.core_runs import train_model


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", help="Path to an Ultralytics segmentation dataset YAML")
    parser.add_argument("--output", default="/models", help="Directory for the deployable checkpoint")
    parser.add_argument("--epochs", type=int, default=100)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=1)
    parser.add_argument("--workers", type=int, default=0)
    parser.add_argument("--device", default=None, help="Ultralytics device, for example 0, cpu, or mps")
    args = parser.parse_args()

    dataset_path = Path(args.dataset)
    if not dataset_path.is_file():
        parser.error(f"Dataset YAML not found: {dataset_path}")
    with dataset_path.open(encoding="utf-8") as stream:
        dataset = yaml.safe_load(stream) or {}
    names = dataset.get("names", [])
    if isinstance(names, dict):
        names = [names[key] for key in sorted(names)]
    if names != ["tray", "core_run"]:
        parser.error("Dataset classes must be ordered exactly as: names: [tray, core_run]")

    output = Path(args.output)
    train_model(dataset_path, output, args.epochs, args.imgsz, args.batch, args.device, args.workers)
    best = output / "core-runs" / "weights" / "best.pt"
    if not best.is_file():
        raise SystemExit(f"Training finished without a best checkpoint at {best}")
    deploy_path = output / "core-runs.pt"
    deploy_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(best, deploy_path)
    print(f"Saved worker checkpoint to {deploy_path}")


if __name__ == "__main__":
    main()
