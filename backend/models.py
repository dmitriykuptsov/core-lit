import uuid
from datetime import datetime, timezone

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import JSON

db = SQLAlchemy()


class Analysis(db.Model):
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    original_filename = db.Column(db.String(255), nullable=False)
    image_path = db.Column(db.String(512), nullable=False)
    status = db.Column(db.String(40), nullable=False, default="queued")
    created_at = db.Column(db.DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))
    error = db.Column(db.Text, nullable=True)
    ocr_results = db.Column(JSON, nullable=True, default=list)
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

    def to_dict(self):
        return {
            "id": self.id,
            "filename": self.original_filename,
            "status": self.status,
            "created_at": self.created_at.isoformat(),
            "error": self.error,
            "ocr_results": self.ocr_results or [],
            "tray_box": self.tray_box,
            "core_detection_method": self.core_detection_method,
            "segmentation_overlay_url": f"/api/analyses/{self.id}/segmentation-overlay",
            "image_url": f"/api/analyses/{self.id}/image",
            "intervals": [interval.to_dict() for interval in self.intervals],
            "core_segments": [segment.to_dict() for segment in self.core_segments],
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
    intervals = db.relationship(
        "LithologyInterval", backref="core_segment", order_by="LithologyInterval.sort_order",
    )

    def to_dict(self):
        return {
            "id": self.id,
            "sort_order": self.sort_order,
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
            "pixel_length": self.pixel_length,
            "length_mm": self.length_mm,
            "depth_from": self.depth_from,
            "depth_to": self.depth_to,
            "intervals": [interval.to_dict() for interval in self.intervals],
            "image_url": f"/api/analyses/{self.analysis_id}/segments/{self.id}/image",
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
