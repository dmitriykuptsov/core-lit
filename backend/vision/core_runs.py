"""YOLO instance segmentation for tray and whole-core-run extraction."""

import os
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

_MODEL_CACHE = {}


def _pixel_scale():
    try:
        value = float(os.getenv("CORE_MM_PER_PIXEL", ""))
    except ValueError:
        return None
    return value if value > 0 else None


def _major_axis_length(mask):
    contours, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    if not contours:
        return 0.0
    points = np.concatenate(contours, axis=0).reshape(-1, 2).astype(np.float32)
    if len(points) < 2:
        return 0.0
    centered = points - points.mean(axis=0)
    eigenvalues, eigenvectors = np.linalg.eigh(np.cov(centered, rowvar=False))
    major_axis = eigenvectors[:, int(np.argmax(eigenvalues))]
    projection = centered @ major_axis
    return float(projection.max() - projection.min())


def _mask_bounds(mask):
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def extract_core_runs(image_path, output_dir, model_path=None):
    """Return detected tray bounds and whole-run crops made from instance masks.

    The model dataset must use the class names ``tray`` and ``core_run``.
    A whole fractured run is annotated as one core_run instance.
    """
    model_path = Path(model_path or os.getenv("CORE_SEGMENTATION_MODEL", "/models/core-runs.pt"))
    if not model_path.is_file():
        raise FileNotFoundError(
            f"Не найдены веса сегментации керна: {model_path}. "
            "Обучите модель командой backend/vision/train.py и поместите туда файл best.pt."
        )

    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise RuntimeError("Установите ML-зависимости backend для запуска сегментации YOLO.") from exc

    image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("Не удалось прочитать загруженное изображение.")
    height, width = image.shape[:2]
    model_key = (str(model_path), model_path.stat().st_mtime_ns)
    model = _MODEL_CACHE.get(model_key)
    if model is None:
        model = YOLO(str(model_path))
        _MODEL_CACHE[model_key] = model
    result = model.predict(
        source=image,
        conf=float(os.getenv("CORE_SEGMENTATION_CONFIDENCE", "0.25")),
        imgsz=int(os.getenv("CORE_SEGMENTATION_IMAGE_SIZE", "1024")),
        retina_masks=True,
        verbose=False,
    )[0]

    if result.masks is None or result.boxes is None:
        return None, []

    names = result.names
    names = {int(key): value for key, value in names.items()} if isinstance(names, dict) else dict(enumerate(names))
    confidence = result.boxes.conf.detach().cpu().numpy()
    class_ids = result.boxes.cls.detach().cpu().numpy().astype(int)
    masks = result.masks.data.detach().cpu().numpy()
    tray_masks, detected = [], []
    overlay = np.zeros((height, width, 4), dtype=np.uint8)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    wanted_core_class = os.getenv("CORE_SEGMENTATION_CORE_CLASS", "core_run").strip().lower()
    mm_per_pixel = _pixel_scale()

    for index, raw_mask in enumerate(masks):
        class_name = str(names.get(int(class_ids[index]), "")).strip().lower()
        mask = (raw_mask > 0.5).astype(np.uint8)
        if mask.shape != (height, width):
            mask = cv2.resize(mask, (width, height), interpolation=cv2.INTER_NEAREST)
        bounds = _mask_bounds(mask)
        if not bounds:
            continue
        if class_name == "tray":
            tray_masks.append(mask)
            overlay[mask > 0] = (93, 146, 130, 35)
            continue
        if class_name != wanted_core_class:
            continue

        x0, y0, x1, y1 = bounds
        overlay[mask > 0] = (154, 180, 112, 105)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(overlay, contours, -1, (67, 87, 52, 235), 2)
        local_mask = mask[y0:y1, x0:x1]
        rgba = cv2.cvtColor(image[y0:y1, x0:x1], cv2.COLOR_BGR2RGBA)
        rgba[:, :, 3] = local_mask * 255
        crop_path = output_dir / f"core-run-{len(detected) + 1:03d}.png"
        Image.fromarray(rgba).save(crop_path, format="PNG")

        pixel_length = _major_axis_length(mask)
        detected.append({
            "x": x0 / width,
            "y": y0 / height,
            "width": (x1 - x0) / width,
            "height": (y1 - y0) / height,
            "pixel_length": pixel_length,
            "length_mm": pixel_length * mm_per_pixel if mm_per_pixel else None,
            "crop_path": str(crop_path),
            "confidence": float(confidence[index]),
            "center_y": (y0 + y1) / 2,
        })

    detected.sort(key=lambda item: (item["y"], item["x"]))
    for order, item in enumerate(detected):
        item["sort_order"] = order

    tray_box = None
    if tray_masks:
        union = np.maximum.reduce(tray_masks)
        bounds = _mask_bounds(union)
        if bounds:
            tray_fill = (union > 0) & (overlay[:, :, 3] == 0)
            overlay[tray_fill] = (93, 146, 130, 35)
            x0, y0, x1, y1 = bounds
            tray_box = {
                "x": x0 / width, "y": y0 / height,
                "width": (x1 - x0) / width, "height": (y1 - y0) / height,
            }
    if detected or tray_masks:
        Image.fromarray(overlay, mode="RGBA").save(output_dir / "segmentation-overlay.png", format="PNG")
    return tray_box, detected


def train_model(dataset_yaml, output_dir, epochs=100, image_size=640, batch=1, device=None, workers=0, progress_callback=None, base_model=None):
    """Fine-tune the pretrained YOLO11 segmentation model on a labeled dataset."""
    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise RuntimeError("Install the backend ML requirements before training.") from exc

    model = YOLO(str(base_model or os.getenv("CORE_BASE_MODEL", "yolo11n-seg.pt")))
    if progress_callback:
        def on_train_batch_end(trainer):
            total_batches = max(1, int(getattr(trainer, "nb", 1)))
            batch_index = min(total_batches, int(getattr(trainer, "batch_i", 0)) + 1)
            total_epochs = max(1, int(getattr(trainer, "epochs", epochs)))
            epoch = int(getattr(trainer, "epoch", 0)) + 1
            percent = min(99, ((epoch - 1 + batch_index / total_batches) / total_epochs) * 100)
            progress_callback({
                "stage": "training",
                "percent": round(percent, 1),
                "epoch": epoch,
                "epochs": total_epochs,
                "batch": batch_index,
                "batches": total_batches,
            })

        def on_fit_epoch_end(trainer):
            epoch = int(getattr(trainer, "epoch", 0)) + 1
            total_epochs = max(1, int(getattr(trainer, "epochs", epochs)))
            progress_callback({
                "stage": "validating",
                "percent": round(min(99, epoch / total_epochs * 100), 1),
                "epoch": epoch,
                "epochs": total_epochs,
                "message": f"YOLO epoch {epoch}/{total_epochs} validation finished.",
            })

        model.add_callback("on_train_batch_end", on_train_batch_end)
        model.add_callback("on_fit_epoch_end", on_fit_epoch_end)
    options = {
        "data": str(dataset_yaml), "epochs": epochs, "imgsz": image_size,
        "batch": batch, "workers": workers, "cache": False,
        "project": str(output_dir), "name": "core-runs",
        "exist_ok": True, "patience": 20,
    }
    if device:
        options["device"] = device
    return model.train(**options)
