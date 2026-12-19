"""Convert LabelMe core/tray polygons to an Ultralytics segmentation dataset."""

import argparse
import json
import random
import shutil
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


def _polygon(points, shape_type):
    points = np.asarray(points, dtype=np.float32)
    if shape_type == "rectangle" and len(points) == 2:
        (x1, y1), (x2, y2) = points
        points = np.asarray([[x1, y1], [x2, y1], [x2, y2], [x1, y2]], dtype=np.float32)
    if len(points) < 3:
        return None
    # LabelMe can represent one fractured continuous core as multiple polygons
    # with the same instance label. A hull gives YOLO one whole-run mask.
    return cv2.convexHull(points).reshape(-1, 2)


def convert(input_dir, output_dir, validation_fraction=0.2, seed=42):
    input_dir, output_dir = Path(input_dir), Path(output_dir)
    pairs = []
    for annotation_path in sorted(input_dir.rglob("*.json")):
        image_path = next(
            (annotation_path.parent / f"{annotation_path.stem}{suffix}" for suffix in (".jpg", ".jpeg", ".png", ".tif", ".tiff")
             if (annotation_path.parent / f"{annotation_path.stem}{suffix}").is_file()),
            None,
        )
        if image_path:
            pairs.append((image_path, annotation_path))
    if len(pairs) < 2:
        raise ValueError("Provide at least two paired LabelMe image and JSON files.")
    if not 0.05 <= validation_fraction < 0.5:
        raise ValueError("Validation fraction must be from 0.05 up to (but not including) 0.5.")

    random.Random(seed).shuffle(pairs)
    validation_count = max(1, round(len(pairs) * validation_fraction))
    split_pairs = {"val": pairs[:validation_count], "train": pairs[validation_count:]}
    for split, items in split_pairs.items():
        (output_dir / "images" / split).mkdir(parents=True, exist_ok=True)
        (output_dir / "labels" / split).mkdir(parents=True, exist_ok=True)
        for image_path, annotation_path in items:
            sample_name = "__".join(image_path.relative_to(input_dir).with_suffix("").parts)
            with Image.open(image_path) as image:
                width, height = image.size
            annotation = json.loads(annotation_path.read_text(encoding="utf-8"))
            instances = defaultdict(list)
            tray_points = []
            for shape in annotation.get("shapes", []):
                label = str(shape.get("label", "")).strip()
                low = label.lower()
                if low.startswith("col"):
                    class_id = 1
                    instance_id = label
                elif low.startswith("tray"):
                    polygon = _polygon(shape.get("points", []), shape.get("shape_type"))
                    if polygon is not None:
                        tray_points.extend(polygon.tolist())
                    continue
                else:
                    continue
                polygon = _polygon(shape.get("points", []), shape.get("shape_type"))
                if polygon is not None:
                    instances[(class_id, instance_id)].extend(polygon.tolist())
                    tray_points.extend(polygon.tolist())

            labels = []
            if tray_points:
                tray_hull = cv2.convexHull(np.asarray(tray_points, dtype=np.float32)).reshape(-1, 2)
                normalized_tray = []
                for x, y in tray_hull:
                    normalized_tray.extend((min(1.0, max(0.0, float(x) / width)), min(1.0, max(0.0, float(y) / height))))
                if len(normalized_tray) >= 6:
                    labels.append("0 " + " ".join(f"{value:.6f}" for value in normalized_tray))
            for (class_id, _instance_id), points in instances.items():
                polygon = cv2.convexHull(np.asarray(points, dtype=np.float32)).reshape(-1, 2)
                normalized = []
                for x, y in polygon:
                    normalized.extend((min(1.0, max(0.0, float(x) / width)), min(1.0, max(0.0, float(y) / height))))
                if len(normalized) >= 6:
                    labels.append(str(class_id) + " " + " ".join(f"{value:.6f}" for value in normalized))

            copied_image = output_dir / "images" / split / f"{sample_name}{image_path.suffix.lower()}"
            extension = image_path.suffix.lower()
            if extension not in {".jpg", ".jpeg", ".png"}:
                copied_image = copied_image.with_suffix(".png")
                with Image.open(image_path) as image:
                    image.convert("RGB").save(copied_image)
            else:
                shutil.copy2(image_path, copied_image)
            label_path = output_dir / "labels" / split / f"{sample_name}.txt"
            label_path.write_text("\n".join(labels) + ("\n" if labels else ""), encoding="utf-8")

    yaml_path = output_dir / "core_data.yaml"
    yaml_path.write_text(
        "train: images/train\nval: images/val\nnames: [tray, core_run]\n",
        encoding="utf-8",
    )
    print(f"Converted {len(pairs)} images to {yaml_path}")
    print("LabelMe col* instances became whole core_run masks; the hull of col*/tray* marks became a tray mask.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="Flat directory containing LabelMe JSON files and matching images")
    parser.add_argument("output", help="Directory to create the YOLO dataset in")
    parser.add_argument("--val-fraction", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    convert(args.input, args.output, args.val_fraction, args.seed)


if __name__ == "__main__":
    main()
