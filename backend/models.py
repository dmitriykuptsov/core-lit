import uuid
from datetime import datetime, timezone

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import JSON, UniqueConstraint

db = SQLAlchemy()


class Analysis(db.Model):
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    original_filename = db.Column(db.String(255), nullable=False)
    image_path = db.Column(db.String(512), nullable=False)
    status = db.Column(db.String(40), nullable=False, default="queued")
    created_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    error = db.Column(db.Text, nullable=True)
    # Keep the original SQL column name so existing classifications remain readable.
    _results = db.Column("ocr_results", JSON, nullable=True, default=dict)
    tray_box = db.Column(JSON, nullable=True)
    core_detection_method = db.Column(db.String(40), nullable=True)
    intervals = db.relationship(
        "LithologyInterval", backref="analysis", cascade="all, delete-orphan",
        order_by="LithologyInterval.sort_order",
    )
    core_segments = db.relationship(
        "CoreSegment", backref="analysis", cascade="all, delete-orphan",
        order_by="CoreSegment.sort_order",
    )

    @property
    def lithology_predictions(self):
        if not isinstance(self._results, dict):
            return []
        return self._results.get("lithology_predictions") or []

    @lithology_predictions.setter
    def lithology_predictions(self, predictions):
        results = self._results if isinstance(self._results, dict) else {}
        self._results = {**results, "lithology_predictions": predictions}

    @property
    def detection_revision(self):
        return self._results.get("detection_revision") if isinstance(self._results, dict) else None

    @detection_revision.setter
    def detection_revision(self, revision):
        results = self._results if isinstance(self._results, dict) else {}
        self._results = {**results, "detection_revision": revision}

    @property
    def predictions_by_segment(self):
        # Older records used only sort_order. Resolve those before reordering rows.
        ids = {s.sort_order: s.id for s in self.core_segments}
        return {
            item.get("core_segment_id") or ids.get(item.get("sort_order")): item
            for item in self.lithology_predictions
        }

    def to_dict(self):
        return {
            "id": self.id,
            "filename": self.original_filename,
            "status": self.status,
            "created_at": self.created_at.isoformat(),
            "error": self.error,
            "lithology_predictions": self.lithology_predictions,
            "tray_box": self.tray_box,
            "core_detection_method": self.core_detection_method,
            "detection_revision": self.detection_revision,
            "segmentation_overlay_url": f"/api/analyses/{self.id}/segmentation-overlay",
            "image_url": f"/api/analyses/{self.id}/image",
            "intervals": [interval.to_dict() for interval in self.intervals],
            "core_segments": [segment.to_dict(self.detection_revision) for segment in self.core_segments],
        }


class Project(db.Model):
    """User-managed exploration project containing one or more boreholes."""
    __tablename__ = "projects"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(160), nullable=False, unique=True)
    created_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    boreholes = db.relationship(
        "Borehole", back_populates="project", cascade="all, delete-orphan",
        order_by="Borehole.identifier",
    )

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "created_at": self.created_at.isoformat(),
            "boreholes": [borehole.to_dict() for borehole in self.boreholes],
        }


class Borehole(db.Model):
    """A borehole identifier within a project."""
    __tablename__ = "boreholes"
    __table_args__ = (UniqueConstraint("project_id", "identifier", name="uq_borehole_project_identifier"),)

    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    identifier = db.Column(db.String(120), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    project = db.relationship("Project", back_populates="boreholes")

    def to_dict(self):
        return {
            "id": self.id,
            "project_id": self.project_id,
            "identifier": self.identifier,
            "created_at": self.created_at.isoformat(),
        }


class CoreSegment(db.Model):
    """One independently tracked core/run crop detected inside a box image."""
    id = db.Column(db.Integer, primary_key=True)
    analysis_id = db.Column(db.String(36), db.ForeignKey("analysis.id"), nullable=False, index=True)
    sort_order = db.Column(db.Integer, nullable=False, default=0)
    x = db.Column(db.Float, nullable=False)
    y = db.Column(db.Float, nullable=False)
    width = db.Column(db.Float, nullable=False)
    height = db.Column(db.Float, nullable=False)
    pixel_length = db.Column(db.Float, nullable=True)
    length_mm = db.Column(db.Float, nullable=True)
    crop_path = db.Column(db.String(512), nullable=True)
    depth_from = db.Column(db.Float, nullable=True)
    depth_to = db.Column(db.Float, nullable=True)
    project_id = db.Column(db.Integer, db.ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True)
    borehole_id = db.Column(db.Integer, db.ForeignKey("boreholes.id", ondelete="SET NULL"), nullable=True, index=True)
    project = db.relationship("Project", backref="core_segments")
    borehole = db.relationship("Borehole", backref="core_segments")
    intervals = db.relationship(
        "LithologyInterval", backref="core_segment", order_by="LithologyInterval.sort_order",
    )

    def archive_summary(self, revision=None):
        url = f"/api/analyses/{self.analysis_id}/segments/{self.id}/image"
        return {
            "id": self.id,
            "sort_order": self.sort_order,
            "pixel_length": self.pixel_length,
            "length_mm": self.length_mm,
            "depth_from": self.depth_from,
            "depth_to": self.depth_to,
            "project_id": self.project_id,
            "project": {"id": self.project.id, "name": self.project.name} if self.project else None,
            "borehole_id": self.borehole_id,
            "borehole": self.borehole.to_dict() if self.borehole else None,
            "image_url": f"{url}?v={revision}" if revision else url,
        }

    def to_dict(self, revision=None):
        return {
            **self.archive_summary(revision),
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
            "intervals": [interval.to_dict() for interval in self.intervals],
        }


class LithologyInterval(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    analysis_id = db.Column(db.String(36), db.ForeignKey("analysis.id"), nullable=False, index=True)
    core_segment_id = db.Column(db.Integer, db.ForeignKey("core_segment.id"), nullable=True, index=True)
    sort_order = db.Column(db.Integer, nullable=False, default=0)
    depth_from = db.Column(db.Float, nullable=False)
    depth_to = db.Column(db.Float, nullable=False)
    predicted_depth_from = db.Column(db.Float, nullable=True)
    predicted_depth_to = db.Column(db.Float, nullable=True)
    predicted_lithology = db.Column(db.String(120), nullable=True)
    lithology = db.Column(db.String(120), nullable=False)
    predicted_description = db.Column(db.Text, nullable=True)
    description = db.Column(db.Text, nullable=False, default="")
    confidence = db.Column(db.Float, nullable=True)
    corrected = db.Column(db.Boolean, nullable=False, default=False)
    updated_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    def to_dict(self):
        return {
            "id": self.id,
            "core_segment_id": self.core_segment_id,
            "sort_order": self.sort_order,
            "depth_from": self.depth_from,
            "depth_to": self.depth_to,
            "predicted_depth_from": self.predicted_depth_from,
            "predicted_depth_to": self.predicted_depth_to,
            "predicted_lithology": self.predicted_lithology,
            "lithology": self.lithology,
            "predicted_description": self.predicted_description,
            "description": self.description,
            "confidence": self.confidence,
            "corrected": self.corrected,
        }


class LithologyClass(db.Model):
    """Selectable lithology vocabulary used by the review interface."""
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False, unique=True)
    category = db.Column(db.String(60), nullable=False, index=True)
    sort_order = db.Column(db.Integer, nullable=False, default=0)
    active = db.Column(db.Boolean, nullable=False, default=True)

    def to_dict(self):
        # Import at call time to avoid a module cycle: the catalog uses this model.
        from lithology_catalog import CATEGORY_RU, CATEGORY_UZ, LITHOLOGY_RU, LITHOLOGY_UZ

        return {
            "id": self.id,
            "name": self.name,
            "name_ru": LITHOLOGY_RU.get(self.name, self.name),
            "name_uz": LITHOLOGY_UZ.get(self.name, self.name),
            "category": self.category,
            "category_ru": CATEGORY_RU.get(self.category, self.category),
            "category_uz": CATEGORY_UZ.get(self.category, self.category),
            "sort_order": self.sort_order,
        }


class TrainingJob(db.Model):
    """A GUI-scheduled model training run and its live progress summary."""
    __tablename__ = "training_job"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    model_type = db.Column(db.String(40), nullable=False, index=True)
    dataset_id = db.Column(db.String(80), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="queued", index=True)
    config = db.Column(JSON, nullable=False, default=dict)
    progress = db.Column(JSON, nullable=False, default=dict)
    log_tail = db.Column(db.Text, nullable=False, default="")
    checkpoint_path = db.Column(db.String(512), nullable=True)
    celery_task_id = db.Column(db.String(80), nullable=True)
    error = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    started_at = db.Column(db.DateTime, nullable=True)
    completed_at = db.Column(db.DateTime, nullable=True)

    def to_dict(self):
        return {
            "id": self.id,
            "model_type": self.model_type,
            "dataset_id": self.dataset_id,
            "status": self.status,
            "config": self.config or {},
            "progress": self.progress or {},
            "log_tail": self.log_tail or "",
            "checkpoint": self.checkpoint_path.rsplit("/", 1)[-1] if self.checkpoint_path else None,
            "error": self.error,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
        }


class ModelArtifact(db.Model):
    """A versioned, selectable model checkpoint and its training data record."""
    __tablename__ = "model_artifact"

    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = db.Column(db.String(160), nullable=False)
    model_type = db.Column(db.String(40), nullable=False, index=True)
    dataset_id = db.Column(db.String(80), nullable=False)
    dataset_info = db.Column(JSON, nullable=False, default=dict)
    training_config = db.Column(JSON, nullable=False, default=dict)
    metrics = db.Column(JSON, nullable=False, default=dict)
    artifact_path = db.Column(db.String(512), nullable=False)
    training_job_id = db.Column(db.String(36), nullable=True, index=True)
    active = db.Column(db.Boolean, nullable=False, default=False, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "model_type": self.model_type,
            "dataset_id": self.dataset_id,
            "dataset_info": self.dataset_info or {},
            "training_config": self.training_config or {},
            "metrics": self.metrics or {},
            "checkpoint": self.artifact_path.rsplit("/", 1)[-1],
            "training_job_id": self.training_job_id,
            "active": self.active,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
