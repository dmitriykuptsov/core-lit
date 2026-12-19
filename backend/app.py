import os
import uuid
from io import BytesIO
from pathlib import Path

from celery import Celery
from flask import Flask, abort, jsonify, request, send_file
from flask_cors import CORS
from flask_migrate import Migrate
from werkzeug.utils import secure_filename
from PIL import Image

from models import Analysis, CoreSegment, LithologyInterval, db
from tasks import register_tasks

migrate = Migrate()
ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "tif", "tiff"}


def make_celery(app):
    celery = Celery(
        app.import_name,
        broker=app.config["CELERY_BROKER_URL"],
        backend=app.config["CELERY_BROKER_URL"],
    )
    celery.conf.update(task_track_started=True, broker_connection_retry_on_startup=True)

    return celery


def create_app():
    app = Flask(__name__)
    app.config.update(
        MAX_CONTENT_LENGTH=25 * 1024 * 1024,
        SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL", "sqlite:///corelit-dev.db"),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        CELERY_BROKER_URL=os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0"),
        UPLOAD_DIR=os.getenv("UPLOAD_DIR", str(Path(app.instance_path) / "uploads")),
    )
    CORS(app, resources={r"/api/*": {"origins": "*"}})
    db.init_app(app)
    migrate.init_app(app, db)
    Path(app.config["UPLOAD_DIR"]).mkdir(parents=True, exist_ok=True)

    @app.get("/api/health")
    def health():
        return jsonify({"status": "ok"})

    @app.post("/api/analyses")
    def create_analysis():
        image = request.files.get("image")
        if not image or not image.filename:
            return jsonify({"error": "Choose an image file."}), 400
        safe_name = secure_filename(image.filename)
        extension = safe_name.rsplit(".", 1)[-1].lower() if "." in safe_name else ""
        if extension not in ALLOWED_EXTENSIONS:
            return jsonify({"error": "Supported formats are JPG, PNG, and TIFF."}), 415

        analysis_id = str(uuid.uuid4())
        stored_name = f"{analysis_id}.{extension}"
        image_path = Path(app.config["UPLOAD_DIR"]) / stored_name
        image.save(image_path)
        record = Analysis(
            id=analysis_id,
            original_filename=safe_name[:255],
            image_path=str(image_path),
            status="segment_queued",
        )
        db.session.add(record)
        db.session.commit()
        segment_core_box.delay(analysis_id)
        return jsonify(record.to_dict()), 202

    @app.get("/api/analyses")
    def list_analyses():
        records = Analysis.query.order_by(Analysis.created_at.desc()).all()
        return jsonify([record.to_dict() for record in records])

    @app.get("/api/analyses/<analysis_id>")
    def get_analysis(analysis_id):
        record = db.session.get(Analysis, analysis_id)
        if not record:
            return jsonify({"error": "Analysis not found."}), 404
        return jsonify(record.to_dict())

    @app.get("/api/analyses/<analysis_id>/image")
    def get_analysis_image(analysis_id):
        record = db.session.get(Analysis, analysis_id)
        if not record:
            return jsonify({"error": "Analysis not found."}), 404
        if not Path(record.image_path).is_file():
            abort(404)
        return send_file(record.image_path, download_name=record.original_filename)

    @app.get("/api/analyses/<analysis_id>/segmentation-overlay")
    def get_segmentation_overlay(analysis_id):
        record = db.session.get(Analysis, analysis_id)
        if not record:
            return jsonify({"error": "Analysis not found."}), 404
        overlay_path = Path(app.config["UPLOAD_DIR"]) / f"{analysis_id}-cores" / "segmentation-overlay.png"
        if not overlay_path.is_file():
            abort(404)
        return send_file(overlay_path, mimetype="image/png", download_name="segmentation-overlay.png")

    @app.post("/api/analyses/<analysis_id>/segment")
    def retry_core_segmentation(analysis_id):
        record = db.session.get(Analysis, analysis_id)
        if not record:
            return jsonify({"error": "Analysis not found."}), 404
        if any(segment.intervals for segment in record.core_segments):
            return jsonify({"error": "Core segments cannot be replaced after lithology intervals have been classified."}), 409
        record.status = "segment_queued"
        record.error = None
        db.session.commit()
        segment_core_box.delay(analysis_id)
        return jsonify(record.to_dict()), 202

    @app.post("/api/analyses/<analysis_id>/segments")
    def save_core_segments(analysis_id):
        """Persist normalized core boxes returned by the segmentation stage."""
        record = db.session.get(Analysis, analysis_id)
        if not record:
            return jsonify({"error": "Analysis not found."}), 404
        payload = request.get_json(silent=True) or {}
        segments = payload.get("segments")
        if not isinstance(segments, list) or not segments:
            return jsonify({"error": "Provide at least one detected core segment."}), 400
        if any(segment.intervals for segment in record.core_segments):
            return jsonify({"error": "Core segments cannot be replaced after lithology intervals have been classified."}), 409

        parsed = []
        for order, item in enumerate(segments):
            try:
                x, y = float(item["x"]), float(item["y"])
                width, height = float(item["width"]), float(item["height"])
                depth_from = float(item["depth_from"]) if item.get("depth_from") is not None else None
                depth_to = float(item["depth_to"]) if item.get("depth_to") is not None else None
            except (KeyError, TypeError, ValueError):
                return jsonify({"error": f"Segment {order + 1} has invalid coordinates or depth."}), 400
            if x < 0 or y < 0 or width <= 0 or height <= 0 or x + width > 1 or y + height > 1:
                return jsonify({"error": f"Segment {order + 1} must fit within normalized image bounds."}), 400
            if (depth_from is None) != (depth_to is None) or (depth_from is not None and (depth_from < 0 or depth_to <= depth_from)):
                return jsonify({"error": f"Segment {order + 1} has an invalid depth range."}), 400
            parsed.append(CoreSegment(
                sort_order=order, x=x, y=y, width=width, height=height,
                depth_from=depth_from, depth_to=depth_to,
            ))

        record.core_segments.clear()
        record.core_segments.extend(parsed)
        record.status = "segmentation_complete"
        db.session.commit()
        return jsonify(record.to_dict()), 201

    @app.get("/api/analyses/<analysis_id>/segments/<int:segment_id>/image")
    def get_core_segment_image(analysis_id, segment_id):
        record = db.session.get(Analysis, analysis_id)
        segment = db.session.get(CoreSegment, segment_id)
        if not record or not segment or segment.analysis_id != record.id:
            return jsonify({"error": "Core segment not found."}), 404
        if segment.crop_path and Path(segment.crop_path).is_file():
            return send_file(segment.crop_path, mimetype="image/png", download_name=f"core-{segment.sort_order + 1}.png")
        with Image.open(record.image_path) as source:
            image = source.convert("RGB")
            left = round(segment.x * image.width)
            top = round(segment.y * image.height)
            right = round((segment.x + segment.width) * image.width)
            bottom = round((segment.y + segment.height) * image.height)
            crop = image.crop((left, top, right, bottom))
            buffer = BytesIO()
            crop.save(buffer, format="JPEG", quality=92)
            buffer.seek(0)
        return send_file(buffer, mimetype="image/jpeg", download_name=f"core-{segment.sort_order + 1}.jpg")

    @app.post("/api/analyses/<analysis_id>/classify")
    def classify_segments(analysis_id):
        record = db.session.get(Analysis, analysis_id)
        if not record:
            return jsonify({"error": "Analysis not found."}), 404
        if not record.core_segments:
            return jsonify({"error": "Core segments are required before lithology classification."}), 409
        record.status = "classification_queued"
        db.session.commit()
        classify_core_segments.delay(analysis_id)
        return jsonify(record.to_dict()), 202

    @app.put("/api/analyses/<analysis_id>/intervals/<int:interval_id>")
    def update_interval(analysis_id, interval_id):
        record = db.session.get(Analysis, analysis_id)
        if not record:
            return jsonify({"error": "Analysis not found."}), 404
        interval = db.session.get(LithologyInterval, interval_id)
        if not interval or interval.analysis_id != record.id:
            return jsonify({"error": "Interval not found."}), 404

        payload = request.get_json(silent=True) or {}
        try:
            depth_from = float(payload.get("depth_from", interval.depth_from))
            depth_to = float(payload.get("depth_to", interval.depth_to))
        except (TypeError, ValueError):
            return jsonify({"error": "Depths must be numbers."}), 400
        if depth_from < 0 or depth_to <= depth_from:
            return jsonify({"error": "Depth interval must have a non-negative start and a larger end."}), 400

        lithology = payload.get("lithology", interval.lithology)
        description = payload.get("description", interval.description)
        if not isinstance(lithology, str) or not lithology.strip() or len(lithology) > 120:
            return jsonify({"error": "Lithology must be 1–120 characters."}), 400
        if not isinstance(description, str):
            return jsonify({"error": "Description must be text."}), 400

        interval.depth_from = depth_from
        interval.depth_to = depth_to
        interval.lithology = lithology.strip()
        interval.description = description.strip()
        interval.corrected = (
            interval.depth_from != (interval.predicted_depth_from if interval.predicted_depth_from is not None else interval.depth_from)
            or interval.depth_to != (interval.predicted_depth_to if interval.predicted_depth_to is not None else interval.depth_to)
            or interval.lithology != (interval.predicted_lithology or "")
            or interval.description != (interval.predicted_description or "")
        )
        db.session.commit()
        return jsonify(interval.to_dict())

    @app.errorhandler(413)
    def too_large(_error):
        return jsonify({"error": "Image must be smaller than 25 MB."}), 413

    return app


app = create_app()
celery = make_celery(app)
segment_core_box, classify_core_segments = register_tasks(celery, app)
