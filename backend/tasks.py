import os
import re
from pathlib import Path

import cv2
from PIL import Image

from models import Analysis, CoreSegment, LithologyInterval, db


DEPTH_RANGE = re.compile(r"(?<!\d)(\d+(?:[.,]\d+)?)\s*(?:-|–|—|to)\s*(\d+(?:[.,]\d+)?)(?!\d)", re.I)
DEPTH_NUMBER = re.compile(r"(?<![A-Za-z0-9])(\d{1,5}(?:[.,]\d{1,3})?)(?![A-Za-z0-9])")


def _as_depth(value):
    return float(value.replace(",", "."))


def read_box_markings(tray_image, tray_bounds, full_shape):
    """Read tray text and extract candidate depths, preserving coordinates for review."""
    import cv2
    import pytesseract
    from pytesseract import Output

    rgb = cv2.cvtColor(tray_image, cv2.COLOR_BGR2RGB)
    image = Image.fromarray(rgb)
    tray_height, tray_width = tray_image.shape[:2]
    data = pytesseract.image_to_data(image, output_type=Output.DICT, config="--psm 11")
    coordinate_scale = 1
    has_usable_words = any(
        text.strip() and float(confidence) >= 0
        for text, confidence in zip(data["text"], data["conf"])
    )
    crop_offset_x = 0
    if not has_usable_words:
        gray = cv2.cvtColor(tray_image, cv2.COLOR_BGR2GRAY)
        fallback_data = None
        fallback_score = 0
        fallback_offset = 0
        for offset, end in ((0, int(tray_width * 0.55)), (int(tray_width * 0.45), tray_width)):
            candidate = pytesseract.image_to_data(gray[:, offset:end], output_type=Output.DICT, config="--psm 6")
            score = sum(
                1 for text, confidence in zip(candidate["text"], candidate["conf"])
                if text.strip() and float(confidence) >= 0
            )
            if score > fallback_score:
                fallback_data, fallback_score, fallback_offset = candidate, score, offset
        if fallback_data is not None:
            data = fallback_data
            crop_offset_x = fallback_offset
        else:
            enlarged = cv2.resize(gray, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
            data = pytesseract.image_to_data(enlarged, output_type=Output.DICT, config="--psm 6")
            coordinate_scale = 2
    full_height, full_width = full_shape[:2]
    x0, y0, _, _ = tray_bounds

    grouped = {}
    for index, raw_text in enumerate(data["text"]):
        text = " ".join(raw_text.split())
        try:
            confidence = float(data["conf"][index])
        except (TypeError, ValueError):
            confidence = -1
        if not text or confidence < 0:
            continue

        tx = crop_offset_x + int(data["left"][index] / coordinate_scale)
        ty = int(data["top"][index] / coordinate_scale)
        tw, th = int(data["width"][index] / coordinate_scale), int(data["height"][index] / coordinate_scale)
        global_box = {
            "x": (x0 + tx) / full_width,
            "y": (y0 + ty) / full_height,
            "width": tw / full_width,
            "height": th / full_height,
        }
        grouped.setdefault((data["block_num"][index], data["par_num"][index], data["line_num"][index]), []).append({
            "text": text, "confidence": confidence, "box": global_box,
        })

    detections, labels, ranges = [], [], []
    for words in grouped.values():
        text = " ".join(word["text"] for word in words)
        confidence = round(sum(word["confidence"] for word in words) / len(words), 1)
        box = {
            "x": min(word["box"]["x"] for word in words),
            "y": min(word["box"]["y"] for word in words),
            "width": max(word["box"]["x"] + word["box"]["width"] for word in words) - min(word["box"]["x"] for word in words),
            "height": max(word["box"]["y"] + word["box"]["height"] for word in words) - min(word["box"]["y"] for word in words),
        }
        detections.append({"text": text, "confidence": confidence, "box": box})

        range_match = DEPTH_RANGE.search(text)
        numbers = [match.group(1) for match in DEPTH_NUMBER.finditer(text)]
        if range_match:
            start, end = _as_depth(range_match.group(1)), _as_depth(range_match.group(2))
            ranges.append({"from": start, "to": end, "text": range_match.group(0), "confidence": confidence, "box": box})
            numbers = [range_match.group(1)]
        for number in numbers:
            depth = _as_depth(number)
            if depth >= 0:
                labels.append({"depth": depth, "text": text, "confidence": confidence, "box": box})

    # Treat multiple OCR hits on the same row as one row label; keep the clearest reading.
    labels.sort(key=lambda item: (item["box"]["y"], item["box"]["x"]))
    row_tolerance = max(0.012, (tray_height / full_height) * 0.035)
    row_labels = []
    for candidate in labels:
        if row_labels and abs(candidate["box"]["y"] - row_labels[-1]["box"]["y"]) <= row_tolerance:
            if candidate["confidence"] > row_labels[-1]["confidence"]:
                row_labels[-1] = candidate
        else:
            row_labels.append(candidate)
    return {"engine": "tesseract", "detections": detections, "depth_ranges": ranges, "depth_labels": row_labels}


def _assign_depth_markers(core_runs, ocr_result):
    """Assign ordered OCR depth marks to ordered core rows when counts align."""
    markers = sorted(
        ocr_result.get("depth_labels") or [],
        key=lambda marker: marker.get("box", {}).get("y", 0),
    )
    ranges = ocr_result.get("depth_ranges") or []
    if markers and len(markers) >= len(core_runs):
        for index, run in enumerate(core_runs):
            run["depth_from"] = markers[index]["depth"]
            if index + 1 < len(markers):
                run["depth_to"] = markers[index + 1]["depth"]
    for run in core_runs:
        run.pop("confidence", None)
        center_y = run.pop("center_y", None)
        if not ranges or center_y is None:
            continue
        closest = min(ranges, key=lambda item: abs(item.get("box", {}).get("y", 0) - center_y))
        if abs(closest.get("box", {}).get("y", 0) - center_y) <= 0.08:
            run["depth_from"] = closest["from"]
            run["depth_to"] = closest["to"]


def register_tasks(celery, flask_app):
    """Register core-run segmentation and the DCID lithology classifier."""

    class FlaskContextTask(celery.Task):
        def __call__(self, *args, **kwargs):
            with flask_app.app_context():
                return self.run(*args, **kwargs)

    celery.Task = FlaskContextTask

    @celery.task(name="tasks.segment_core_box")
    def segment_core_box(analysis_id):
        analysis = db.session.get(Analysis, analysis_id)
        if not analysis:
            return {"status": "not_found"}
        analysis.status = "processing_image"
        analysis.error = None
        db.session.commit()

        image = cv2.imread(analysis.image_path)
        if image is None:
            analysis.status = "failed"
            analysis.error = "Не удалось прочитать загруженное изображение."
            db.session.commit()
            return {"status": analysis.status}

        height, width = image.shape[:2]
        try:
            ocr_result = read_box_markings(image, (0, 0, width, height), image.shape)
        except Exception as exc:
            ocr_result = {"engine": "Tesseract OCR", "detections": [], "depth_ranges": [], "depth_labels": [], "error": f"Не удалось запустить OCR: {exc}"}

        crop_dir = Path(flask_app.config["UPLOAD_DIR"]) / f"{analysis_id}-cores"
        try:
            from vision.core_runs import extract_core_runs

            tray_box, core_runs = extract_core_runs(analysis.image_path, crop_dir)
        except FileNotFoundError as exc:
            analysis.ocr_results = ocr_result
            analysis.tray_box = None
            analysis.core_detection_method = "yolo11_instance_segmentation"
            analysis.status = "awaiting_segmentation_model"
            analysis.error = str(exc)
            db.session.commit()
            return {"status": analysis.status, "error": str(exc)}
        except Exception as exc:
            db.session.rollback()
            analysis = db.session.get(Analysis, analysis_id)
            if analysis:
                analysis.ocr_results = ocr_result
                analysis.status = "failed"
                analysis.error = f"Не удалось сегментировать керн: {exc}"
                db.session.commit()
            return {"status": "failed", "error": str(exc)}

        analysis = db.session.get(Analysis, analysis_id)
        if not analysis:
            return {"status": "not_found"}
        if any(segment.intervals for segment in analysis.core_segments):
            analysis.status = "failed"
            analysis.error = "Нельзя заменять участки керна после классификации интервалов литологии."
            db.session.commit()
            return {"status": analysis.status}

        analysis.core_segments.clear()
        analysis.ocr_results = ocr_result
        analysis.tray_box = tray_box
        analysis.core_detection_method = "yolo11_instance_segmentation"
        _assign_depth_markers(core_runs, ocr_result)
        analysis.core_segments.extend(CoreSegment(analysis_id=analysis_id, **run) for run in core_runs)
        analysis.status = "segmentation_complete" if core_runs else "failed"
        analysis.error = ocr_result.get("error") if core_runs else "Модель не обнаружила участки керна."
        db.session.commit()
        return {
            "status": analysis.status,
            "core_runs": len(core_runs),
            "tray_detected": tray_box is not None,
            "depth_markers": len(ocr_result.get("depth_labels", [])),
        }

    @celery.task(name="tasks.classify_core_segments")
    def classify_core_segments(analysis_id):
        analysis = db.session.get(Analysis, analysis_id)
        if not analysis:
            return {"status": "not_found"}
        analysis.status = "classifying_lithology"
        analysis.error = None
        db.session.commit()
        model_path = Path(os.getenv("LITHOLOGY_MODEL", "/models/lithology-dcid35.pt"))
        if not model_path.is_file():
            analysis.status = "awaiting_lithology_model"
            analysis.error = f"Не найдены веса классификатора литологии: {model_path}. Сначала обучите классификатор DCID."
            db.session.commit()
            return {"status": analysis.status, "error": analysis.error}

        try:
            from vision.lithology import classify_core_image, intervals_for_depth, make_lithology_bands

            predictions = []
            for segment in analysis.core_segments:
                crop_path = segment.crop_path
                if not crop_path or not Path(crop_path).is_file():
                    crop_dir = Path(flask_app.config["UPLOAD_DIR"]) / f"{analysis_id}-classification-crops"
                    crop_dir.mkdir(parents=True, exist_ok=True)
                    crop_path = crop_dir / f"core-{segment.sort_order + 1:03d}.png"
                    with Image.open(analysis.image_path) as source:
                        image = source.convert("RGB")
                        bounds = (
                            round(segment.x * image.width), round(segment.y * image.height),
                            round((segment.x + segment.width) * image.width),
                            round((segment.y + segment.height) * image.height),
                        )
                        image.crop(bounds).save(crop_path)
                classification = classify_core_image(crop_path)
                bands = make_lithology_bands(classification["tiles"])
                prediction = {
                    "core_segment_id": segment.id,
                    "sort_order": segment.sort_order,
                    "predictions": classification["predictions"],
                    "bands": bands,
                    "axis": classification["axis"],
                }
                predictions.append(prediction)
                if segment.depth_from is not None and segment.depth_to is not None and not segment.intervals:
                    interval_data = intervals_for_depth(bands, segment.depth_from, segment.depth_to)
                    segment.intervals.extend(
                        LithologyInterval(analysis_id=analysis_id, core_segment_id=segment.id, **interval)
                        for interval in interval_data
                    )

            analysis = db.session.get(Analysis, analysis_id)
            results = dict(analysis.ocr_results) if isinstance(analysis.ocr_results, dict) else {}
            results["lithology_predictions"] = predictions
            analysis.ocr_results = results
            analysis.status = "complete"
            analysis.error = None
            db.session.commit()
            return {"status": analysis.status, "classified_core_runs": len(predictions)}
        except Exception as exc:
            db.session.rollback()
            analysis = db.session.get(Analysis, analysis_id)
            if analysis:
                analysis.status = "failed"
                analysis.error = f"Не удалось классифицировать литологию: {exc}"
                db.session.commit()
            return {"status": "failed", "error": str(exc)}

    return segment_core_box, classify_core_segments
