"""Apply an analysis's interval edits, splits and removals in one transaction."""

from math import isfinite

from detection_review import BUSY, ReviewError
from models import LithologyInterval, db


def _edit(interval, segment, data):
    try:
        start = float(data.get("depth_from", interval.depth_from))
        end = float(data.get("depth_to", interval.depth_to))
    except (TypeError, ValueError, OverflowError):
        raise ReviewError("Введите числовые значения начальной и конечной глубины интервала.")
    if not isfinite(start) or not isfinite(end) or start < 0 or end <= start:
        raise ReviewError("Конечная глубина интервала должна быть больше неотрицательной начальной глубины.")
    if segment and segment.depth_from is not None and start < segment.depth_from:
        raise ReviewError("Интервал начинается раньше диапазона глубины этого участка керна.")
    if segment and segment.depth_to is not None and end > segment.depth_to:
        raise ReviewError("Интервал заканчивается позже диапазона глубины этого участка керна.")

    lithology = data.get("lithology", interval.lithology)
    description = data.get("description", interval.description)
    if not isinstance(lithology, str) or not lithology.strip() or len(lithology) > 120:
        raise ReviewError("Название литологии должно содержать от 1 до 120 символов.")
    if not isinstance(description, str):
        raise ReviewError("Описание должно быть текстом.")

    interval.depth_from, interval.depth_to = start, end
    interval.lithology, interval.description = lithology.strip(), description.strip()
    interval.corrected = (
        interval.lithology != interval.predicted_lithology
        or interval.description != (interval.predicted_description or "")
        or (interval.predicted_depth_from is not None and start != interval.predicted_depth_from)
        or (interval.predicted_depth_to is not None and end != interval.predicted_depth_to)
    )


def save_intervals(record, changes, deleted_ids):
    if record.status in BUSY:
        raise ReviewError("Дождитесь завершения обработки снимка.", 409)
    if not isinstance(changes, list) or not isinstance(deleted_ids, list):
        raise ReviewError("Не удалось сохранить изменения интервала.")

    segments = {s.id: s for s in record.core_segments}
    existing = {i.id: i for i in record.intervals}
    affected = set()
    edited = []
    resized = set()

    def take(key):
        if type(key) is not int or key not in existing:
            raise ReviewError("Интервал не найден.", 404)
        return existing.pop(key)

    for key in deleted_ids:
        interval = take(key)
        affected.add(interval.core_segment_id)
        db.session.delete(interval)

    for item in changes:
        if not isinstance(item, dict):
            raise ReviewError("Не удалось сохранить изменения интервала.")
        if "id" in item:
            interval = take(item["id"])
        else:
            key = item.get("core_segment_id")
            if type(key) is not int or key not in segments:
                raise ReviewError("Участок керна не найден.", 404)
            interval = LithologyInterval(analysis_id=record.id, core_segment_id=key,
                                         lithology="Unknown / Unclassified", description="")
            db.session.add(interval)
        before = interval.depth_from, interval.depth_to
        _edit(interval, segments.get(interval.core_segment_id), item)
        if before != (interval.depth_from, interval.depth_to):
            resized.add(interval)
        affected.add(interval.core_segment_id)
        edited.append(interval)

    # Check the final ranges so moving a shared boundary works in either edit order.
    groups = {key: [] for key in affected}
    for interval in [*existing.values(), *edited]:
        if interval.core_segment_id in groups:
            groups[interval.core_segment_id].append(interval)
    for key, intervals in groups.items():
        intervals.sort(key=lambda i: (i.depth_from, i.depth_to))
        # Existing overlaps must not prevent a reviewer deleting or relabeling a row.
        last_end = resized_end = 0
        for index, interval in enumerate(intervals):
            interval.sort_order = index
            limit = last_end if interval in resized else resized_end
            if key is not None and interval.depth_from < limit:
                raise ReviewError("Интервалы одного участка керна не должны пересекаться.")
            last_end = max(last_end, interval.depth_to)
            if interval in resized:
                resized_end = interval.depth_to

    # A deliberately emptied run must stay empty on subsequent measurement saves.
    # Keep the original bands and summary available for review.
    emptied = {key for key, intervals in groups.items() if key is not None and not intervals}
    if emptied:
        orders = {segments[key].sort_order for key in emptied}
        record.lithology_predictions = [
            {**item, "intervals_removed": True}
            if item.get("core_segment_id") in emptied or (
                item.get("core_segment_id") is None and item.get("sort_order") in orders
            ) else item
            for item in record.lithology_predictions
        ]
    db.session.commit()
    return edited
