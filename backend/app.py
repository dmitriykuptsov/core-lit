import os
import uuid
from math import isfinite
from io import BytesIO
from pathlib import Path

from celery import Celery
from flask import Flask, abort, jsonify, request, send_file
from flask_cors import CORS
from flask_migrate import Migrate
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from sqlalchemy import Index, and_, func, inspect, text
from sqlalchemy.exc import IntegrityError
from werkzeug.utils import secure_filename
from PIL import Image

from lithology_catalog import LITHOLOGY_RU, LITHOLOGY_UZ, seed_common_lithologies
from models import Analysis, Borehole, CoreSegment, LithologyClass, LithologyInterval, Project, db
from tasks import register_tasks

migrate = Migrate()
ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "tif", "tiff"}


def ensure_core_metadata_schema():
    """Add project/borehole tables and nullable links to existing core segments."""
    engine = db.engine
    Project.__table__.create(bind=engine, checkfirst=True)
    Borehole.__table__.create(bind=engine, checkfirst=True)

    inspector = inspect(engine)
    if "core_segment" not in inspector.get_table_names():
        return
    existing_columns = {column["name"] for column in inspector.get_columns("core_segment")}
    dialect = engine.dialect.name
    new_columns = {
        "project_id": "projects",
        "borehole_id": "boreholes",
    }
    for column_name, target_table in new_columns.items():
        if column_name in existing_columns:
            continue
        if dialect == "mysql":
            statement = f"ALTER TABLE core_segment ADD COLUMN IF NOT EXISTS {column_name} INTEGER NULL"
        elif dialect == "sqlite":
            statement = (
                f"ALTER TABLE core_segment ADD COLUMN {column_name} INTEGER NULL "
                f"REFERENCES {target_table}(id) ON DELETE SET NULL"
            )
        else:
            statement = f"ALTER TABLE core_segment ADD COLUMN {column_name} INTEGER NULL"
        with engine.begin() as connection:
            connection.execute(text(statement))

    if dialect == "mysql":
        foreign_keys = inspect(engine).get_foreign_keys("core_segment")
        existing_links = {
            (tuple(item.get("constrained_columns") or []), item.get("referred_table"))
            for item in foreign_keys
        }
        for column_name, target_table in new_columns.items():
            link = ((column_name,), target_table)
            if link in existing_links:
                continue
            with engine.begin() as connection:
                connection.execute(text(
                    f"ALTER TABLE core_segment ADD CONSTRAINT fk_core_segment_{column_name} "
                    f"FOREIGN KEY ({column_name}) REFERENCES {target_table}(id) ON DELETE SET NULL"
                ))

    Index("ix_core_segment_project_id", CoreSegment.project_id).create(bind=engine, checkfirst=True)
    Index("ix_core_segment_borehole_id", CoreSegment.borehole_id).create(bind=engine, checkfirst=True)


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
    with app.app_context():
        # Create only this additive catalog table; existing tables remain migration-managed.
        LithologyClass.__table__.create(bind=db.engine, checkfirst=True)
        ensure_core_metadata_schema()
        seed_common_lithologies()

    @app.get("/api/health")
    def health():
        return jsonify({"status": "ok"})

    @app.get("/api/projects")
    def list_projects():
        projects = Project.query.order_by(func.lower(Project.name), Project.id).all()
        return jsonify([project.to_dict() for project in projects])

    @app.post("/api/projects")
    def create_project():
        payload = request.get_json(silent=True) or {}
        name = payload.get("name")
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 160:
            return jsonify({"error": "Название проекта должно содержать от 1 до 160 символов."}), 400
        name = name.strip()
        if Project.query.filter(func.lower(Project.name) == name.casefold()).first():
            return jsonify({"error": "Проект с таким названием уже существует."}), 409
        project = Project(name=name)
        db.session.add(project)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return jsonify({"error": "Проект с таким названием уже существует."}), 409
        return jsonify(project.to_dict()), 201

    @app.put("/api/projects/<int:project_id>")
    def update_project(project_id):
        project = db.session.get(Project, project_id)
        if not project:
            return jsonify({"error": "Проект не найден."}), 404
        payload = request.get_json(silent=True) or {}
        name = payload.get("name")
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 160:
            return jsonify({"error": "Название проекта должно содержать от 1 до 160 символов."}), 400
        name = name.strip()
        duplicate = Project.query.filter(
            func.lower(Project.name) == name.casefold(), Project.id != project.id,
        ).first()
        if duplicate:
            return jsonify({"error": "Проект с таким названием уже существует."}), 409
        project.name = name
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return jsonify({"error": "Проект с таким названием уже существует."}), 409
        return jsonify(project.to_dict())

    @app.delete("/api/projects/<int:project_id>")
    def delete_project(project_id):
        project = db.session.get(Project, project_id)
        if not project:
            return jsonify({"error": "Проект не найден."}), 404
        CoreSegment.query.filter_by(project_id=project.id).update(
            {CoreSegment.project_id: None, CoreSegment.borehole_id: None},
            synchronize_session=False,
        )
        db.session.delete(project)
        db.session.commit()
        return jsonify({"deleted": True})

    @app.post("/api/projects/<int:project_id>/boreholes")
    def create_borehole(project_id):
        project = db.session.get(Project, project_id)
        if not project:
            return jsonify({"error": "Проект не найден."}), 404
        payload = request.get_json(silent=True) or {}
        identifier = payload.get("identifier")
        if not isinstance(identifier, str) or not identifier.strip() or len(identifier.strip()) > 120:
            return jsonify({"error": "Идентификатор скважины должен содержать от 1 до 120 символов."}), 400
        identifier = identifier.strip()
        duplicate = Borehole.query.filter(
            Borehole.project_id == project.id,
            func.lower(Borehole.identifier) == identifier.casefold(),
        ).first()
        if duplicate:
            return jsonify({"error": "Такая скважина уже есть в этом проекте."}), 409
        borehole = Borehole(project_id=project.id, identifier=identifier)
        db.session.add(borehole)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return jsonify({"error": "Такая скважина уже есть в этом проекте."}), 409
        return jsonify(borehole.to_dict()), 201

    @app.put("/api/boreholes/<int:borehole_id>")
    def update_borehole(borehole_id):
        borehole = db.session.get(Borehole, borehole_id)
        if not borehole:
            return jsonify({"error": "Скважина не найдена."}), 404
        payload = request.get_json(silent=True) or {}
        identifier = payload.get("identifier")
        if not isinstance(identifier, str) or not identifier.strip() or len(identifier.strip()) > 120:
            return jsonify({"error": "Идентификатор скважины должен содержать от 1 до 120 символов."}), 400
        identifier = identifier.strip()
        duplicate = Borehole.query.filter(
            Borehole.project_id == borehole.project_id,
            func.lower(Borehole.identifier) == identifier.casefold(),
            Borehole.id != borehole.id,
        ).first()
        if duplicate:
            return jsonify({"error": "Такая скважина уже есть в этом проекте."}), 409
        borehole.identifier = identifier
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return jsonify({"error": "Такая скважина уже есть в этом проекте."}), 409
        return jsonify(borehole.to_dict())

    @app.delete("/api/boreholes/<int:borehole_id>")
    def delete_borehole(borehole_id):
        borehole = db.session.get(Borehole, borehole_id)
        if not borehole:
            return jsonify({"error": "Скважина не найдена."}), 404
        CoreSegment.query.filter_by(borehole_id=borehole.id).update(
            {CoreSegment.borehole_id: None}, synchronize_session=False,
        )
        db.session.delete(borehole)
        db.session.commit()
        return jsonify({"deleted": True})

    @app.get("/api/lithology-classes")
    def list_lithology_classes():
        classes = LithologyClass.query.filter_by(active=True).order_by(
            LithologyClass.sort_order, LithologyClass.name,
        ).all()
        return jsonify([item.to_dict() for item in classes])

    @app.post("/api/analyses")
    def create_analysis():
        image = request.files.get("image")
        if not image or not image.filename:
            return jsonify({"error": "Выберите файл изображения."}), 400
        safe_name = secure_filename(image.filename)
        extension = safe_name.rsplit(".", 1)[-1].lower() if "." in safe_name else ""
        if extension not in ALLOWED_EXTENSIONS:
            return jsonify({"error": "Поддерживаемые форматы: JPG, PNG и TIFF."}), 415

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

    @app.get("/api/analyses/search")
    def search_analyses():
        """Filter stored tray images by assigned project, borehole, and depth."""
        try:
            page = max(1, int(request.args.get("page", 1)))
            per_page = min(60, max(1, int(request.args.get("per_page", 12))))
            project_id = int(request.args["project_id"]) if request.args.get("project_id") else None
            borehole_id = int(request.args["borehole_id"]) if request.args.get("borehole_id") else None
            depth_from = float(request.args["depth_from"]) if request.args.get("depth_from") else None
            depth_to = float(request.args["depth_to"]) if request.args.get("depth_to") else None
        except (TypeError, ValueError):
            return jsonify({"error": "Проверьте параметры поиска и номер страницы."}), 400

        if (project_id is not None and project_id < 1) or (borehole_id is not None and borehole_id < 1):
            return jsonify({"error": "Выберите корректный проект и идентификатор скважины."}), 400
        if (depth_from is not None and (not isfinite(depth_from) or depth_from < 0)) or (
            depth_to is not None and (not isfinite(depth_to) or depth_to < 0)
        ):
            return jsonify({"error": "Глубина поиска должна быть неотрицательным числом."}), 400
        if depth_from is not None and depth_to is not None and depth_from > depth_to:
            return jsonify({"error": "Начальная глубина поиска должна быть меньше конечной."}), 400

        def matches_depth(segment):
            if depth_from is None and depth_to is None:
                return True
            if depth_from is None or depth_to is None:
                point = depth_from if depth_from is not None else depth_to
                return (
                    segment.depth_from is not None and segment.depth_from <= point
                    and segment.depth_to is not None and segment.depth_to >= point
                )
            return (
                segment.depth_from is not None and segment.depth_from <= depth_to
                and segment.depth_to is not None and segment.depth_to >= depth_from
            )

        segment_filters = []
        if project_id is not None:
            segment_filters.append(CoreSegment.project_id == project_id)
        if borehole_id is not None:
            segment_filters.append(CoreSegment.borehole_id == borehole_id)
        if (depth_from is None) != (depth_to is None):
            search_depth = depth_from if depth_from is not None else depth_to
            segment_filters.extend((
                CoreSegment.depth_from <= search_depth,
                CoreSegment.depth_to >= search_depth,
            ))
        else:
            if depth_from is not None:
                segment_filters.append(CoreSegment.depth_to >= depth_from)
            if depth_to is not None:
                segment_filters.append(CoreSegment.depth_from <= depth_to)

        query = Analysis.query
        if segment_filters:
            query = query.filter(Analysis.core_segments.any(and_(*segment_filters)))
        pagination = query.order_by(Analysis.created_at.desc(), Analysis.id).paginate(
            page=page, per_page=per_page, error_out=False,
        )
        if pagination.pages and page > pagination.pages:
            page = pagination.pages
            pagination = query.order_by(Analysis.created_at.desc(), Analysis.id).paginate(
                page=page, per_page=per_page, error_out=False,
            )
        elif not pagination.pages:
            page = 1
        items = []
        for record in pagination.items:
            serialized = record.to_dict()
            serialized["matched_core_segment_ids"] = [
                segment.id for segment in record.core_segments
                if (project_id is None or segment.project_id == project_id)
                and (borehole_id is None or segment.borehole_id == borehole_id)
                and matches_depth(segment)
            ]
            items.append(serialized)
        return jsonify({
            "items": items,
            "page": page,
            "per_page": pagination.per_page,
            "total": pagination.total,
            "pages": pagination.pages,
        })

    @app.get("/api/analyses/<analysis_id>")
    def get_analysis(analysis_id):
        record = db.session.get(Analysis, analysis_id)
        if not record:
            return jsonify({"error": "Анализ не найден."}), 404
        return jsonify(record.to_dict())

    @app.get("/api/analyses/<analysis_id>/export.xlsx")
    def export_lithology_excel(analysis_id):
        record = db.session.get(Analysis, analysis_id)
        if not record:
            return jsonify({"error": "Анализ не найден."}), 404

        intervals = LithologyInterval.query.filter_by(analysis_id=record.id).all()
        intervals.sort(key=lambda item: (
            item.core_segment.sort_order if item.core_segment else 1_000_000,
            item.depth_from,
            item.sort_order,
        ))
        if not intervals:
            return jsonify({"error": "Нет интервалов литологии для экспорта."}), 409

        language = request.args.get("lang", "ru").lower()
        if language not in {"ru", "uz"}:
            language = "ru"
        headers = (
            [
                "Loyiha", "Quduq", "Kern bo‘lagi", "Interval №", "Chuqurlikdan (m)",
                "Chuqurlikkacha (m)", "Interval uzunligi (m)", "Litologiya", "Litologiya sinfi (EN)",
                "Litologiya tavsifi", "Model ishonchliligi",
            ] if language == "uz" else [
                "Проект", "Скважина", "Участок керна", "№ интервала", "Глубина от (м)",
                "Глубина до (м)", "Длина интервала (м)", "Литология", "Класс литологии (EN)",
                "Описание литологии", "Уверенность модели",
            ]
        )

        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Litologiya" if language == "uz" else "Литология"
        sheet.sheet_view.showGridLines = False
        sheet.sheet_properties.tabColor = "761F34"
        sheet.append(headers)
        for cell in sheet[1]:
            cell.fill = PatternFill("solid", fgColor="123B55")
            cell.font = Font(name="Arial", size=10, bold=True, color="FFFFFF")
            cell.alignment = Alignment(vertical="center", wrap_text=True)
        sheet.row_dimensions[1].height = 32

        lithology_names = LITHOLOGY_UZ if language == "uz" else LITHOLOGY_RU
        for interval in intervals:
            segment = interval.core_segment
            project = (segment.project or (segment.borehole.project if segment and segment.borehole else None)) if segment else None
            borehole = segment.borehole if segment else None
            if segment:
                segment_label = (
                    f"Kern {segment.sort_order + 1:02d}" if language == "uz"
                    else f"Керн {segment.sort_order + 1:02d}"
                )
            else:
                segment_label = "Biriktirilmagan" if language == "uz" else "Без участка"
            sheet.append([
                project.name if project else "",
                borehole.identifier if borehole else "",
                segment_label,
                interval.sort_order + 1,
                interval.depth_from,
                interval.depth_to,
                interval.depth_to - interval.depth_from,
                lithology_names.get(interval.lithology, interval.lithology),
                interval.lithology,
                interval.description or "",
                interval.confidence,
            ])

        widths = [24, 20, 20, 13, 18, 18, 22, 26, 28, 72, 22]
        for index, width in enumerate(widths, start=1):
            sheet.column_dimensions[chr(64 + index)].width = width
        for row_number, row in enumerate(sheet.iter_rows(min_row=2), start=2):
            if row_number % 2 == 0:
                for cell in row:
                    cell.fill = PatternFill("solid", fgColor="F3F7F9")
            for cell in row:
                cell.alignment = Alignment(vertical="top", wrap_text=cell.column in {1, 2, 3, 8, 9, 10})
            for column in (5, 6, 7):
                row[column - 1].number_format = "0.00"
            row[10].number_format = "0%"
            row[9].alignment = Alignment(vertical="top", wrap_text=True)
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions

        output = BytesIO()
        workbook.save(output)
        output.seek(0)
        base_name = secure_filename(Path(record.original_filename).stem) or f"analysis-{record.id[:8]}"
        return send_file(
            output,
            mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            as_attachment=True,
            download_name=f"{base_name}-lithology.xlsx",
        )

    @app.get("/api/analyses/<analysis_id>/image")
    def get_analysis_image(analysis_id):
        record = db.session.get(Analysis, analysis_id)
        if not record:
            return jsonify({"error": "Анализ не найден."}), 404
        if not Path(record.image_path).is_file():
            abort(404)
        return send_file(record.image_path, download_name=record.original_filename)

    @app.get("/api/analyses/<analysis_id>/segmentation-overlay")
    def get_segmentation_overlay(analysis_id):
        record = db.session.get(Analysis, analysis_id)
        if not record:
            return jsonify({"error": "Анализ не найден."}), 404
        overlay_path = Path(app.config["UPLOAD_DIR"]) / f"{analysis_id}-cores" / "segmentation-overlay.png"
        if not overlay_path.is_file():
            abort(404)
        return send_file(overlay_path, mimetype="image/png", download_name="segmentation-overlay.png")

    @app.post("/api/analyses/<analysis_id>/segment")
    def retry_core_segmentation(analysis_id):
        record = db.session.get(Analysis, analysis_id)
        if not record:
            return jsonify({"error": "Анализ не найден."}), 404
        if any(segment.intervals for segment in record.core_segments):
            return jsonify({"error": "Нельзя заменять участки керна после классификации интервалов литологии."}), 409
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
            return jsonify({"error": "Анализ не найден."}), 404
        payload = request.get_json(silent=True) or {}
        segments = payload.get("segments")
        if not isinstance(segments, list) or not segments:
            return jsonify({"error": "Добавьте хотя бы один распознанный участок керна."}), 400
        if any(segment.intervals for segment in record.core_segments):
            return jsonify({"error": "Нельзя заменять участки керна после классификации интервалов литологии."}), 409

        parsed = []
        for order, item in enumerate(segments):
            try:
                x, y = float(item["x"]), float(item["y"])
                width, height = float(item["width"]), float(item["height"])
                depth_from = float(item["depth_from"]) if item.get("depth_from") is not None else None
                depth_to = float(item["depth_to"]) if item.get("depth_to") is not None else None
            except (KeyError, TypeError, ValueError):
                return jsonify({"error": f"У участка {order + 1} указаны неверные координаты или глубина."}), 400
            if x < 0 or y < 0 or width <= 0 or height <= 0 or x + width > 1 or y + height > 1:
                return jsonify({"error": f"Участок {order + 1} должен находиться в пределах изображения."}), 400
            if (depth_from is None) != (depth_to is None) or (depth_from is not None and (depth_from < 0 or depth_to <= depth_from)):
                return jsonify({"error": f"Для участка {order + 1} указан неверный диапазон глубины."}), 400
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
            return jsonify({"error": "Участок керна не найден."}), 404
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

    @app.put("/api/analyses/<analysis_id>/segments/<int:segment_id>")
    def update_core_segment(analysis_id, segment_id):
        """Save user-corrected depth endpoints and measured physical core length."""
        record = db.session.get(Analysis, analysis_id)
        segment = db.session.get(CoreSegment, segment_id)
        if not record or not segment or segment.analysis_id != record.id:
            return jsonify({"error": "Участок керна не найден."}), 404

        payload = request.get_json(silent=True) or {}
        try:
            raw_from = payload.get("depth_from", segment.depth_from)
            raw_to = payload.get("depth_to", segment.depth_to)
            raw_length = payload.get("length_mm", segment.length_mm)
            depth_from = float(raw_from) if raw_from not in (None, "") else None
            depth_to = float(raw_to) if raw_to not in (None, "") else None
            length_mm = float(raw_length) if raw_length not in (None, "") else None
        except (TypeError, ValueError):
            return jsonify({"error": "Глубина и длина керна должны быть числами."}), 400
        if depth_from is not None and depth_from < 0:
            return jsonify({"error": "Начальная глубина не может быть отрицательной."}), 400
        if depth_to is not None and (depth_from is None or depth_to <= depth_from):
            return jsonify({"error": "Конечная глубина должна быть больше неотрицательной начальной глубины."}), 400
        if length_mm is not None and length_mm <= 0:
            return jsonify({"error": "Длина керна должна быть больше нуля."}), 400
        if segment.intervals and (depth_from is None or depth_to is None):
            return jsonify({"error": "Для участка с интервалами литологии необходимо указать начальную и конечную глубину."}), 400

        old_from, old_to = segment.depth_from, segment.depth_to
        if segment.intervals and (old_from is None or old_to is None):
            if any(interval.depth_from < depth_from or interval.depth_to > depth_to for interval in segment.intervals):
                return jsonify({"error": "Новый диапазон глубины должен включать сохранённые интервалы литологии."}), 400
        segment.depth_from = depth_from
        segment.depth_to = depth_to
        segment.length_mm = length_mm

        if depth_from is not None and depth_to is not None:
            if old_from is not None and old_to is not None and old_to > old_from and segment.intervals and (
                abs(old_from - depth_from) > 1e-8 or abs(old_to - depth_to) > 1e-8
            ):
                old_span, new_span = old_to - old_from, depth_to - depth_from
                for interval in segment.intervals:
                    start_ratio = (interval.depth_from - old_from) / old_span
                    end_ratio = (interval.depth_to - old_from) / old_span
                    interval.depth_from = depth_from + new_span * start_ratio
                    interval.depth_to = depth_from + new_span * end_ratio
                    interval.corrected = (
                        interval.lithology != (interval.predicted_lithology or "")
                        or interval.description != (interval.predicted_description or "")
                        or interval.depth_from != (interval.predicted_depth_from if interval.predicted_depth_from is not None else interval.depth_from)
                        or interval.depth_to != (interval.predicted_depth_to if interval.predicted_depth_to is not None else interval.depth_to)
                    )
            elif not segment.intervals:
                ocr_results = record.ocr_results if isinstance(record.ocr_results, dict) else {}
                prediction = next((item for item in ocr_results.get("lithology_predictions", []) if item.get("core_segment_id") == segment.id), None)
                if prediction and prediction.get("bands"):
                    from vision.lithology import intervals_for_depth

                    interval_data = intervals_for_depth(prediction["bands"], depth_from, depth_to)
                    segment.intervals.extend(
                        LithologyInterval(analysis_id=record.id, core_segment_id=segment.id, **interval)
                        for interval in interval_data
                    )

        db.session.commit()
        return jsonify(record.to_dict())

    @app.put("/api/analyses/<analysis_id>/segments/<int:segment_id>/metadata")
    def update_core_segment_metadata(analysis_id, segment_id):
        """Assign this extracted core image to a project and, optionally, a borehole."""
        record = db.session.get(Analysis, analysis_id)
        segment = db.session.get(CoreSegment, segment_id)
        if not record or not segment or segment.analysis_id != record.id:
            return jsonify({"error": "Участок керна не найден."}), 404

        payload = request.get_json(silent=True) or {}
        raw_project_id = payload.get("project_id")
        raw_borehole_id = payload.get("borehole_id")
        try:
            project_id = int(raw_project_id) if raw_project_id not in (None, "") else None
            borehole_id = int(raw_borehole_id) if raw_borehole_id not in (None, "") else None
        except (TypeError, ValueError):
            return jsonify({"error": "Выберите корректный проект и идентификатор скважины."}), 400

        project = db.session.get(Project, project_id) if project_id is not None else None
        borehole = db.session.get(Borehole, borehole_id) if borehole_id is not None else None
        if project_id is not None and project is None:
            return jsonify({"error": "Проект не найден."}), 404
        if borehole_id is not None and borehole is None:
            return jsonify({"error": "Скважина не найдена."}), 404
        if borehole and project is None:
            project = borehole.project
            project_id = project.id
        if borehole and borehole.project_id != project_id:
            return jsonify({"error": "Выбранная скважина относится к другому проекту."}), 400

        segment.project_id = project_id
        segment.borehole_id = borehole_id
        db.session.commit()
        return jsonify(record.to_dict())

    @app.post("/api/analyses/<analysis_id>/segments/<int:segment_id>/intervals")
    def create_manual_interval(analysis_id, segment_id):
        """Add a user-entered lithology interval to one extracted core run."""
        record = db.session.get(Analysis, analysis_id)
        segment = db.session.get(CoreSegment, segment_id)
        if not record or not segment or segment.analysis_id != record.id:
            return jsonify({"error": "Участок керна не найден."}), 404

        payload = request.get_json(silent=True) or {}
        try:
            depth_from = float(payload.get("depth_from"))
            depth_to = float(payload.get("depth_to"))
        except (TypeError, ValueError):
            return jsonify({"error": "Введите числовые значения начальной и конечной глубины интервала."}), 400
        if depth_from < 0 or depth_to <= depth_from:
            return jsonify({"error": "Конечная глубина интервала должна быть больше неотрицательной начальной глубины."}), 400
        if segment.depth_from is not None and depth_from < segment.depth_from:
            return jsonify({"error": "Интервал начинается раньше диапазона глубины этого участка керна."}), 400
        if segment.depth_to is not None and depth_to > segment.depth_to:
            return jsonify({"error": "Интервал заканчивается позже диапазона глубины этого участка керна."}), 400

        lithology = payload.get("lithology", "Unknown / Unclassified")
        description = payload.get("description", "")
        if not isinstance(lithology, str) or not lithology.strip() or len(lithology) > 120:
            return jsonify({"error": "Название литологии должно содержать от 1 до 120 символов."}), 400
        if not isinstance(description, str):
            return jsonify({"error": "Описание должно быть текстом."}), 400

        interval = LithologyInterval(
            analysis_id=record.id,
            core_segment_id=segment.id,
            sort_order=max((item.sort_order for item in segment.intervals), default=-1) + 1,
            depth_from=depth_from,
            depth_to=depth_to,
            lithology=lithology.strip(),
            description=description.strip(),
            corrected=True,
        )
        db.session.add(interval)
        db.session.commit()
        return jsonify(interval.to_dict()), 201

    @app.post("/api/analyses/<analysis_id>/classify")
    def classify_segments(analysis_id):
        record = db.session.get(Analysis, analysis_id)
        if not record:
            return jsonify({"error": "Анализ не найден."}), 404
        if not record.core_segments:
            return jsonify({"error": "Перед классификацией литологии необходимо распознать участки керна."}), 409
        ocr_results = record.ocr_results if isinstance(record.ocr_results, dict) else {}
        if ocr_results.get("lithology_predictions"):
            return jsonify({"error": "Эти участки керна уже классифицированы. Измените прогнозы на панели проверки."}), 409
        record.status = "classification_queued"
        db.session.commit()
        classify_core_segments.delay(analysis_id)
        return jsonify(record.to_dict()), 202

    @app.put("/api/analyses/<analysis_id>/intervals/<int:interval_id>")
    def update_interval(analysis_id, interval_id):
        record = db.session.get(Analysis, analysis_id)
        if not record:
            return jsonify({"error": "Анализ не найден."}), 404
        interval = db.session.get(LithologyInterval, interval_id)
        if not interval or interval.analysis_id != record.id:
            return jsonify({"error": "Интервал не найден."}), 404

        payload = request.get_json(silent=True) or {}
        try:
            depth_from = float(payload.get("depth_from", interval.depth_from))
            depth_to = float(payload.get("depth_to", interval.depth_to))
        except (TypeError, ValueError):
            return jsonify({"error": "Значения глубины должны быть числами."}), 400
        if depth_from < 0 or depth_to <= depth_from:
            return jsonify({"error": "Интервал глубины должен начинаться с неотрицательного значения и иметь больший конец."}), 400

        lithology = payload.get("lithology", interval.lithology)
        description = payload.get("description", interval.description)
        if not isinstance(lithology, str) or not lithology.strip() or len(lithology) > 120:
            return jsonify({"error": "Название литологии должно содержать от 1 до 120 символов."}), 400
        if not isinstance(description, str):
            return jsonify({"error": "Описание должно быть текстом."}), 400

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
        return jsonify({"error": "Размер изображения не должен превышать 25 МБ."}), 413

    return app


app = create_app()
celery = make_celery(app)
segment_core_box, classify_core_segments = register_tasks(celery, app)
