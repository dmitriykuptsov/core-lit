"""Manual tray and core corrections in the coordinate system of the original photo."""

from math import isclose, isfinite
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageOps

from models import CoreSegment, db
from vision.core_runs import _pixel_scale

BUSY = {"queued", "segment_queued", "processing_image", "classification_queued", "classifying_lithology"}
FIELDS = ("x", "y", "width", "height")


class ReviewError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def _number(value):
    return type(value) in (float, int) and abs(value) < 1e30 and isfinite(value)


def _box(item):
    if not isinstance(item, dict) or not all(_number(item.get(key)) for key in FIELDS):
        raise ReviewError("Проверьте границы на снимке.")
    x, y, w, h = (item[key] for key in FIELDS)
    if min(x, y) < 0 or min(w, h) <= 0 or x + w > 1.000001 or y + h > 1.000001:
        raise ReviewError("Проверьте границы на снимке.")
    return {key: item[key] for key in FIELDS}


def _pixels(box, size):
    w, h = size
    x, y, width, height = (box[k] for k in FIELDS)
    bounds = round(x * w), round(y * h), min(w, round((x + width) * w)), min(h, round((y + height) * h))
    if bounds[0] >= bounds[2] or bounds[1] >= bounds[3]:
        raise ReviewError("Проверьте границы на снимке.")
    return bounds


def _validate(record, payload):
    if record.status in BUSY:
        raise ReviewError("Дождитесь завершения обработки снимка.", 409)
    if not isinstance(payload, dict) or not isinstance(payload.get("segments"), list) or "tray_box" not in payload:
        raise ReviewError("Проверьте границы на снимке.")
    if payload.get("revision") != record.detection_revision:
        raise ReviewError("Разметка изменилась. Откройте анализ заново.", 409)
    tray = _box(payload["tray_box"]) if payload["tray_box"] is not None else None
    existing = {s.id: s for s in record.core_segments}
    deleted = payload.get("deleted_ids", [])
    if not isinstance(deleted, list) or not all(type(i) is int and i in existing for i in deleted):
        raise ReviewError("Участок керна не найден.")
    seen = set(deleted)
    plans = []
    for item in payload["segments"]:
        box = _box(item)
        key = item.get("id")
        if key is not None:
            if type(key) is not int or key in seen or key not in existing:
                raise ReviewError("Участок керна не найден.")
            seen.add(key)
        length = item.get("length_mm")
        if length is not None and (not _number(length) or length <= 0):
            raise ReviewError("Длина керна должна быть больше нуля.")
        segment = existing.get(key)
        changed = not segment or any(abs(getattr(segment, k) - box[k]) > 1e-7 for k in FIELDS)
        plans.append((segment, box, item, changed))
    if seen != existing.keys():
        raise ReviewError("Разметка изменилась. Откройте анализ заново.", 409)
    # Bound the work of regenerating crops without limiting the number of rows.
    if sum(box["width"] * box["height"] for _, box, _, changed in plans if changed) > 4:
        raise ReviewError("Слишком большая суммарная площадь рамок.")
    removed = [existing[i] for i in set(deleted)]
    affected = removed + [s for s, _, _, changed in plans if s and changed]
    if any(s.intervals for s in affected) and payload.get("confirm_intervals") is not True:
        raise ReviewError("Подтвердите изменение участков с интервалами.", 409)
    return tray, plans, removed


def _invalidate_intervals(segment):
    # Keep the entire logged depth sequence when any part was reviewed by a human.
    if any(i.corrected or not i.predicted_lithology for i in segment.intervals):
        for interval in segment.intervals:
            interval.predicted_lithology = interval.predicted_description = None
            interval.predicted_depth_from = interval.predicted_depth_to = None
            interval.confidence = None
            interval.corrected = True
    else:
        for interval in segment.intervals:
            db.session.delete(interval)


def _overlay(path, size, tray, segments):
    overlay = Image.new("RGBA", size)
    if tray:
        overlay.paste((93, 146, 130, 35), _pixels(tray, size))
    for segment in segments:
        bounds = _pixels(vars(segment), size)
        alpha = None
        if segment.crop_path and Path(segment.crop_path).is_file():
            with Image.open(segment.crop_path) as crop:
                if "A" in crop.getbands():
                    alpha = crop.getchannel("A")
                    dims = bounds[2] - bounds[0], bounds[3] - bounds[1]
                    if alpha.size != dims:
                        alpha = alpha.resize(dims, Image.Resampling.NEAREST)
        overlay.paste((154, 180, 112, 105), bounds, alpha)
    overlay.save(path, compress_level=2)


def _discard(paths, folder):
    for path in paths:
        if path.parent == folder:
            try:
                path.unlink(missing_ok=True)
            except OSError:
                # The committed filenames are unique, so an orphan cannot replace a live crop.
                pass


def save_detections(record, payload, upload_dir):
    tray, plans, removed = _validate(record, payload)
    predictions = record.predictions_by_segment
    folder = Path(upload_dir) / f"{record.id}-cores"
    geometry = bool(removed) or tray != record.tray_box or any(changed for *_, changed in plans)
    revision = uuid4().hex
    created, obsolete, segments = [], [], []
    source = None
    try:
        if geometry:
            folder.mkdir(parents=True, exist_ok=True)
            with Image.open(record.image_path) as image:
                source = ImageOps.exif_transpose(image).convert("RGB")
            if tray:
                _pixels(tray, source.size)
        scale = _pixel_scale()
        for order, (segment, box, item, changed) in enumerate(plans):
            if segment is None:
                segment = CoreSegment(analysis_id=record.id)
            if changed:
                bounds = _pixels(box, source.size)
                crop = source.crop(bounds)
                path = folder / f"edit-{revision}-{order}.png"
                created.append(path)
                crop.save(path, compress_level=2)
                if segment.crop_path:
                    obsolete.append(Path(segment.crop_path))
                if segment.id is not None:
                    predictions.pop(segment.id, None)
                    _invalidate_intervals(segment)
                # Keep explicit physical measurements. Refresh a calibrated estimate.
                old_auto = scale and segment.pixel_length and isclose(
                    segment.length_mm or 0, scale * segment.pixel_length, rel_tol=1e-5
                )
                segment.crop_path = str(path)
                segment.pixel_length = max(crop.size)
                if segment.length_mm is None or old_auto:
                    segment.length_mm = scale * segment.pixel_length if scale else None
                for key, value in box.items():
                    setattr(segment, key, value)
            if "length_mm" in item:
                segment.length_mm = item["length_mm"]
            segments.append(segment)

        for segment in removed:
            if segment.crop_path:
                obsolete.append(Path(segment.crop_path))
            for interval in segment.intervals:
                db.session.delete(interval)
            db.session.delete(segment)

        if geometry:
            w, h = source.size
            vertical = all(s.width * w < s.height * h for s in segments)
            segments.sort(key=lambda s: (s.x + s.width / 2, s.y) if vertical else (s.y + s.height / 2, s.x))
            if record.detection_revision:
                obsolete.append(folder / f"overlay-{record.detection_revision}.png")
            path = folder / f"overlay-{revision}.png"
            created.append(path)
            _overlay(path, source.size, tray, segments)
            record.detection_revision = revision
            record.tray_box = tray
            record.core_detection_method = "manual_review"
            record.error = None
            kept = []
            for order, segment in enumerate(segments):
                segment.sort_order = order
                if segment.id in predictions:
                    kept.append({**predictions[segment.id], "sort_order": order, "core_segment_id": segment.id})
                db.session.add(segment)
            record.lithology_predictions = kept
            record.status = "complete" if kept and len(kept) == len(segments) else "segmentation_complete"
        db.session.commit()
    except Exception:
        db.session.rollback()
        _discard(created, folder)
        raise
    finally:
        if source:
            source.close()
    _discard(obsolete, folder)
