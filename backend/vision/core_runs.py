"""Tray and whole-run extraction using optical row detection and YOLO."""

import os
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from .tray_rows import detect_tray_rows

_MODEL_CACHE = {}
YOLO_METHOD = "yolo11_instance_segmentation"
ROW_METHOD = "tray_rows_colour"
MERGED_METHOD = "yolo11_merged_runs"


def _pixel_scale():
    try:
        value = float(os.getenv("CORE_MM_PER_PIXEL", ""))
    except ValueError:
        return None
    return value if np.isfinite(value) and value > 0 else None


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


def _yolo_masks(image, model_path):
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
    names = {int(k): v for k, v in names.items()} if isinstance(names, dict) else dict(enumerate(names))
    class_ids = result.boxes.cls.detach().cpu().numpy().astype(int)
    wanted_class = os.getenv("CORE_SEGMENTATION_CORE_CLASS", "core_run").strip().lower()
    tray, runs = None, []
    for class_id, raw in zip(class_ids, result.masks.data.detach().cpu().numpy()):
        name = str(names.get(class_id, "")).strip().lower()
        if name not in ("tray", wanted_class):
            continue
        mask = (raw > 0.5).astype(np.uint8)
        if not cv2.countNonZero(mask):
            continue
        if name == "tray":
            tray = mask if tray is None else cv2.bitwise_or(tray, mask)
        else:
            runs.append(mask)
    return tray, runs


def _merge_overlaps(masks):
    """Join duplicate fragments with shared rock pixels, never bridge an empty gap."""
    groups = []
    for mask in masks:
        x, y, w, h = cv2.boundingRect(mask)
        area = cv2.countNonZero(mask)
        for index in range(len(groups) - 1, -1, -1):
            other, (xx, yy, ww, hh), other_area = groups[index]
            left, right = max(x, xx), min(x + w, xx + ww)
            top, bottom = max(y, yy), min(y + h, yy + hh)
            if left >= right or top >= bottom:
                continue
            # Matching transverse spans keep adjacent rows separate.
            horizontal = w >= h and ww >= hh and bottom - top >= 0.65 * max(h, hh)
            vertical = h > w and hh > ww and right - left >= 0.65 * max(w, ww)
            if not (horizontal or vertical):
                continue
            overlap = np.count_nonzero(mask[top:bottom, left:right] & other[top:bottom, left:right])
            if overlap >= 0.20 * min(area, other_area):
                groups.pop(index)
                mask = cv2.bitwise_or(mask, other)
                x, y, w, h = cv2.boundingRect(mask)
                area += other_area - overlap
        groups.append((mask, (x, y, w, h), area))
    return [group[0] for group in groups]


def _save_masks(image, output_dir, tray, masks):
    """Use original pixels for every crop, including the lithology classifier's input."""
    height, width = image.shape[:2]
    output_dir = Path(output_dir)
    overlay_path = output_dir / "segmentation-overlay.png"
    if tray is None and not masks:
        overlay_path.unlink(missing_ok=True)
        return None, []
    output_dir.mkdir(parents=True, exist_ok=True)
    overlay = np.zeros((height, width, 4), dtype=np.uint8)
    mm_per_pixel = _pixel_scale()

    def full_size(mask):
        if mask.shape == (height, width):
            return mask
        return cv2.resize(mask, (width, height), interpolation=cv2.INTER_NEAREST)

    def box(x, y, w, h):
        return {"x": x / width, "y": y / height, "width": w / width, "height": h / height}

    tray_box = None
    if tray is not None:
        tray = full_size(tray)
        tray_box = box(*cv2.boundingRect(tray))
        overlay[tray != 0] = (93, 146, 130, 35)

    detected = []
    for raw in masks:
        mask = full_size(raw)
        x, y, w, h = cv2.boundingRect(mask)
        if not w or not h:
            continue
        region = np.s_[y:y + h, x:x + w]
        local = mask[region]
        overlay[region][local != 0] = (154, 180, 112, 105)
        contours, _ = cv2.findContours(local, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(overlay, contours, -1, (67, 87, 52, 235), 2, offset=(x, y))
        rgba = cv2.cvtColor(image[region], cv2.COLOR_BGR2RGBA)
        rgba[:, :, 3] = local * 255
        crop_path = output_dir / f"core-run-{len(detected) + 1:03d}.png"
        Image.fromarray(rgba).save(crop_path, compress_level=2)
        length = _major_axis_length(local)
        detected.append({
            **box(x, y, w, h),
            "pixel_length": length,
            "length_mm": length * mm_per_pixel if mm_per_pixel else None,
            "crop_path": str(crop_path),
            "sort_order": len(detected),
        })
    Image.fromarray(overlay).save(overlay_path, compress_level=2)
    return tray_box, detected


def segment_image(image_path, output_dir, model_path=None, mode=None):
    """Return the normalized tray, ordered runs and the method that produced them."""
    mode = (mode or os.getenv("CORE_SEGMENTATION_MODE", "auto")).strip().lower()
    if mode not in {"auto", "rows", "yolo"}:
        raise ValueError("CORE_SEGMENTATION_MODE must be auto, rows or yolo.")
    image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("Не удалось прочитать загруженное изображение.")

    if mode != "yolo":
        layout = detect_tray_rows(image)
        if layout is not None or mode == "rows":
            tray, masks = layout if layout is not None else (None, [])
            return (*_save_masks(image, output_dir, tray, masks), ROW_METHOD)

    tray, masks = _yolo_masks(image, model_path)
    method = YOLO_METHOD
    if mode == "auto" and len(masks) > 1:
        merged = _merge_overlaps(masks)
        if len(merged) < len(masks):
            method = MERGED_METHOD
            masks = merged
    boxes = [cv2.boundingRect(mask) for mask in masks]
    vertical = all(w < h for _, _, w, h in boxes)

    def reading_order(index):
        x, y, _, _ = boxes[index]
        return (x, y) if vertical else (y, x)

    ordered = [masks[i] for i in sorted(range(len(masks)), key=reading_order)]
    return (*_save_masks(image, output_dir, tray, ordered), method)


def extract_core_runs(image_path, output_dir, model_path=None):
    """Compatibility entry point returning just the tray bounds and core runs."""
    tray_box, detected, _ = segment_image(image_path, output_dir, model_path)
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
            # Final checkpoint evaluation can fire this callback after the last epoch.
            if epoch > total_epochs:
                return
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
