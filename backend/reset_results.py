"""Remove one tray or reset results. For bulk resets use scripts/reset_results.sh."""

import argparse
import logging
from pathlib import Path
import re
import shutil
import tempfile

from detection_review import BUSY, ReviewError
from models import Analysis, CoreSegment, LithologyInterval, db


def _result_folders(root, row):
    for suffix in ("cores", "classification-crops"):
        folder = root / f"{row.id}-{suffix}"
        if folder.parent != root or folder.is_symlink() or (folder.exists() and not folder.is_dir()):
            raise RuntimeError(f"Unexpected results path for analysis {row.id}")
        if folder.is_dir():
            yield folder


def _clear_record(row):
    row.tray_box = None
    row.core_detection_method = None
    row.lithology_predictions = []
    row.detection_revision = None
    row.error = None
    row.status = "ready_for_detection"


def _commit_with_files(paths, archive):
    """Stage same-volume renames so a database failure can restore the files."""
    moved = []
    try:
        db.session.flush()
        for path in paths:
            path.rename(archive / path.name)
            moved.append(path)
        db.session.commit()
    except Exception:
        db.session.rollback()
        for path in reversed(moved):
            (archive / path.name).rename(path)
        raise


def remove_analysis_results(row, upload_dir, *, delete_photo):
    if row.status in BUSY:
        raise ReviewError("Дождитесь завершения обработки снимка.", 409)
    root = Path(upload_dir).resolve(strict=True)
    paths = list(_result_folders(root, row))
    original = Path(row.image_path)
    if delete_photo:
        if (original.parent.resolve() != root or original.is_symlink()
                or (original.exists() and not original.is_file())
                or Analysis.query.filter(Analysis.image_path == row.image_path, Analysis.id != row.id).first()):
            raise ReviewError("Не удалось удалить снимок.", 409)
        if original.is_file():
            paths.append(original)
    elif not original.is_file() or original.resolve().parent != root:
        raise ReviewError("Исходный снимок не найден.", 409)

    staging = Path(tempfile.mkdtemp(prefix=".removing-", dir=root))
    try:
        LithologyInterval.query.filter_by(analysis_id=row.id).delete(synchronize_session=False)
        CoreSegment.query.filter_by(analysis_id=row.id).delete(synchronize_session=False)
        if delete_photo:
            Analysis.query.filter_by(id=row.id).delete(synchronize_session=False)
        else:
            _clear_record(row)
        _commit_with_files(paths, staging)
    except Exception:
        db.session.rollback()
        if not any(staging.iterdir()):
            staging.rmdir()
        raise
    try:
        shutil.rmtree(staging)
    except OSError:
        logging.exception("Could not clean staged results in %s", staging)


def reset_results(upload_dir, backup_name=None):
    """Preview by default. Move derived files aside before committing the database reset."""
    root = Path(upload_dir).resolve(strict=True)
    if backup_name and not re.fullmatch(r"reset-[A-Za-z0-9-]+", backup_name):
        raise ValueError("Invalid backup name.")
    records = Analysis.query.order_by(Analysis.id).all()
    busy = [row.id for row in records if row.status in BUSY]
    if busy:
        raise RuntimeError(f"Wait for queued or active analyses to finish before resetting: {busy[:5]}")

    folders = []
    for row in records:
        original = Path(row.image_path)
        if not original.is_file() or original.resolve().parent != root:
            raise RuntimeError(f"Original is missing or outside the uploads folder: {row.id}")
        folders.extend(_result_folders(root, row))

    reviewed = LithologyInterval.query.filter(
        db.or_(LithologyInterval.corrected.is_(True), LithologyInterval.predicted_lithology.is_(None))
    ).count()
    print(f"Keep {len(records)} original photos. Clear {CoreSegment.query.count()} cores, "
          f"{sum(len(row.lithology_predictions) for row in records)} prediction records and "
          f"{LithologyInterval.query.count()} intervals ({reviewed} manual or corrected).")
    print(f"Archive {len(folders)} crop and overlay folders. Per-core measurements and assignments will be cleared.")
    if not backup_name:
        return

    archive = root / f".{backup_name}"
    archive.mkdir(mode=0o700)
    # Intervals may also be attached directly to an analysis with no segment.
    LithologyInterval.query.delete(synchronize_session=False)
    CoreSegment.query.delete(synchronize_session=False)
    for row in records:
        _clear_record(row)
    _commit_with_files(folders, archive)
    print(f"Cleared results. Previous crops and overlays are in the uploads volume at {archive}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backup-name", help="Apply the reset after the wrapper has backed up MySQL")
    args = parser.parse_args()
    from app import app

    with app.app_context():
        reset_results(app.config["UPLOAD_DIR"], args.backup_name)
