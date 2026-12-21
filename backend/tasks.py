import os
import shutil
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

from model_registry import deployment_path, model_root, publish_active_checkpoint, registry_lock, remove_artifact_files, resolve_managed_path, store_checkpoint
from models import Analysis, CoreSegment, LithologyInterval, ModelArtifact, TrainingJob, db


def register_tasks(celery, flask_app):
    """Register image analysis and queued model-training tasks."""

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

        crop_dir = Path(flask_app.config["UPLOAD_DIR"]) / f"{analysis_id}-cores"
        try:
            from vision.core_runs import YOLO_METHOD, segment_image

            tray_box, core_runs, method = segment_image(analysis.image_path, crop_dir)
        except FileNotFoundError as exc:
            analysis.tray_box = None
            analysis.core_detection_method = YOLO_METHOD
            analysis.status = "awaiting_segmentation_model"
            analysis.error = str(exc)
            db.session.commit()
            return {"status": analysis.status, "error": str(exc)}
        except Exception as exc:
            db.session.rollback()
            analysis = db.session.get(Analysis, analysis_id)
            if analysis:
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
        analysis.lithology_predictions = []
        analysis.detection_revision = None
        analysis.tray_box = tray_box
        analysis.core_detection_method = method
        analysis.core_segments.extend(CoreSegment(analysis_id=analysis_id, **run) for run in core_runs)
        analysis.status = "segmentation_complete" if core_runs else "failed"
        analysis.error = None if core_runs else "Модель не обнаружила участки керна."
        db.session.commit()
        return {
            "status": analysis.status,
            "core_runs": len(core_runs),
            "tray_detected": tray_box is not None,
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

            existing = analysis.predictions_by_segment
            predictions = []
            for segment in analysis.core_segments:
                if segment.id in existing:
                    predictions.append(existing[segment.id])
                    continue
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
            analysis.lithology_predictions = predictions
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

    @celery.task(name="tasks.train_model")
    def train_model(training_job_id):
        job = db.session.get(TrainingJob, training_job_id)
        if not job:
            return {"status": "not_found"}
        if job.status not in {"queued", "running"}:
            return {"status": job.status}

        job.status = "running"
        job.started_at = job.started_at or datetime.now(timezone.utc)
        job.error = None
        job.progress = {
            "stage": "starting", "percent": 0, "epoch": 0,
            "epochs": job.config.get("epochs", 0),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        job.log_tail = _append_log(job.log_tail, "Training worker started.")
        db.session.commit()

        training_root = Path(os.getenv("TRAINING_DATA_DIR", "/data"))
        weights_root = model_root()
        stage_root = weights_root / "training-jobs" / job.id
        last_write = [0.0]
        last_marker = [None]

        def report(progress):
            marker = (progress.get("stage"), progress.get("epoch"))
            now = time.monotonic()
            # Keep the DB responsive while still exposing useful batch movement.
            if marker == last_marker[0] and now - last_write[0] < 2:
                return
            last_marker[0] = marker
            last_write[0] = now
            try:
                current = db.session.get(TrainingJob, training_job_id)
                if not current or current.status != "running":
                    return
                current.progress = {**progress, "updated_at": datetime.now(timezone.utc).isoformat()}
                message = progress.get("message")
                if message:
                    current.log_tail = _append_log(current.log_tail, message)
                db.session.commit()
            except Exception:
                db.session.rollback()

        try:
            config = job.config or {}
            metrics = {}
            initial_model_path = None
            initial_model_id = config.get("initial_model_id")
            if initial_model_id:
                initial_model = db.session.get(ModelArtifact, initial_model_id)
                if initial_model and initial_model.model_type == job.model_type:
                    try:
                        initial_model_path = resolve_managed_path(initial_model.artifact_path)
                    except ValueError:
                        initial_model_path = None
            stage_root.mkdir(parents=True, exist_ok=True)
            if job.model_type == "core_segmentation":
                from vision.core_runs import train_model as train_core_model
                from training_datasets import prepare_segmentation_yaml

                dataset_yaml = prepare_segmentation_yaml(training_root, stage_root / "core_data.yaml")
                report({"stage": "training", "percent": 0, "epoch": 0, "epochs": config["epochs"], "message": "Starting YOLO segmentation training."})
                training_result = train_core_model(
                    dataset_yaml=dataset_yaml,
                    output_dir=stage_root,
                    epochs=config["epochs"],
                    image_size=640,
                    batch=config["batch_size"],
                    workers=0,
                    progress_callback=report,
                    base_model=str(initial_model_path) if initial_model_path else None,
                )
                checkpoint = stage_root / "core-runs" / "weights" / "best.pt"
                metrics = _training_metrics(training_result)
            elif job.model_type == "lithology":
                from vision.lithology import train_classifier

                dataset = training_root / "DCID-512-35"
                checkpoint = stage_root / "lithology-dcid35.pt"
                report({"stage": "training", "percent": 0, "epoch": 0, "epochs": config["epochs"], "message": "Starting DCID lithology training."})
                metrics = train_classifier(
                    dataset_root=dataset,
                    output_path=checkpoint,
                    epochs=config["epochs"],
                    batch_size=config["batch_size"],
                    image_size=224,
                    workers=0,
                    progress_callback=report,
                    initial_checkpoint=str(initial_model_path) if initial_model_path else None,
                )
            else:
                raise ValueError(f"Unsupported model type: {job.model_type}")

            artifact_id = str(uuid.uuid4())
            archived_checkpoint = None
            previous_checkpoint = None
            with registry_lock():
                try:
                    previous = ModelArtifact.query.filter_by(model_type=job.model_type, active=True).first()
                    if previous:
                        try:
                            previous_checkpoint = resolve_managed_path(previous.artifact_path)
                        except ValueError:
                            previous_checkpoint = None
                    archived_checkpoint = store_checkpoint(checkpoint, artifact_id)
                    target = publish_active_checkpoint(archived_checkpoint, job.model_type)
                    for item in ModelArtifact.query.filter_by(model_type=job.model_type).all():
                        item.active = False
                    artifact = ModelArtifact(
                        id=artifact_id,
                        name=config.get("model_name") or f"{job.model_type} {job.id[:8]}",
                        model_type=job.model_type,
                        dataset_id=job.dataset_id,
                        dataset_info=config.get("dataset_info") or {},
                        training_config={key: value for key, value in config.items() if key != "dataset_info"},
                        metrics=metrics or {},
                        artifact_path=str(archived_checkpoint),
                        training_job_id=job.id,
                        active=True,
                    )
                    db.session.add(artifact)
                    current = db.session.get(TrainingJob, training_job_id)
                    if current:
                        current.status = "succeeded"
                        current.progress = {
                            **(current.progress or {}),
                            "stage": "complete",
                            "percent": 100,
                            "epoch": config.get("epochs", 0),
                            "epochs": config.get("epochs", 0),
                            "metrics": metrics or {},
                        }
                        current.checkpoint_path = str(archived_checkpoint)
                        current.completed_at = datetime.now(timezone.utc)
                        current.log_tail = _append_log(current.log_tail, f"Training complete. Published model {artifact.name}.")
                    db.session.commit()
                except Exception:
                    db.session.rollback()
                    if previous_checkpoint and previous_checkpoint.is_file():
                        publish_active_checkpoint(previous_checkpoint, job.model_type)
                    else:
                        deployment_path(job.model_type).unlink(missing_ok=True)
                    if archived_checkpoint:
                        remove_artifact_files(str(archived_checkpoint))
                    raise
            shutil.rmtree(stage_root, ignore_errors=True)
            return {"status": "succeeded", "checkpoint": str(target), "model_id": artifact_id}
        except Exception as exc:
            db.session.rollback()
            current = db.session.get(TrainingJob, training_job_id)
            if current:
                current.status = "failed"
                current.error = str(exc)[:4000]
                current.completed_at = datetime.now(timezone.utc)
                current.log_tail = _append_log(current.log_tail, f"Training failed: {exc}")
                db.session.commit()
            return {"status": "failed", "error": str(exc)}

    flask_app.extensions["corelit_training_task"] = train_model
    return segment_core_box, classify_core_segments


def _append_log(existing, message, limit=12000):
    lines = (existing or "").splitlines()
    lines.append(str(message))
    return "\n".join(lines)[-limit:]


def _training_metrics(result):
    values = result if isinstance(result, dict) else getattr(result, "results_dict", {})
    if not isinstance(values, dict):
        return {}
    metrics = {}
    for key, value in values.items():
        try:
            numeric = float(value)
        except (TypeError, ValueError):
            continue
        if numeric == numeric and abs(numeric) != float("inf"):
            metrics[str(key)] = round(numeric, 6)
    return metrics
