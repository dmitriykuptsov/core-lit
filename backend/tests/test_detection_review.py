"""Exercise the same persistence and image endpoints used by the box editor."""

from io import BytesIO
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

with patch.dict(os.environ, CORELIT_INITIALIZE_STORAGE="0", DATABASE_URL="sqlite://"):
    from app import create_app, register_tasks, make_celery
from models import Analysis, CoreSegment, LithologyInterval, Project, Borehole, db
from reset_results import reset_results


class DetectionReviewTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        config = patch.dict(os.environ, CORELIT_INITIALIZE_STORAGE="0", DATABASE_URL="sqlite://",
                            UPLOAD_DIR=temp.name, CORE_MM_PER_PIXEL="0.5")
        config.start()
        self.addCleanup(config.stop)
        self.app = create_app()
        self.app.testing = True
        self.client = self.app.test_client()
        self.path = "/api/analyses/box/detections"
        context = self.app.app_context()
        context.push()
        self.addCleanup(context.pop)
        db.create_all()
        photo = self.folder / "box.png"
        Image.new("RGB", (500, 300), (50, 60, 70)).save(photo)
        self.record = Analysis(id="box", original_filename="box.png", image_path=str(photo), status="failed")
        db.session.add(self.record)
        db.session.commit()
        self.box = dict(x=0.1, y=0.2, width=0.8, height=0.1)
        self.tray = dict(x=0.02, y=0.1, width=0.96, height=0.8)

    def save(self, segments, **extra):
        data = dict(tray_box=self.tray, segments=segments, revision=self.record.detection_revision)
        response = self.client.put(self.path, json={**data, **extra})
        self.assertEqual(response.status_code, 200, response.data)
        return response.json

    def test_draw_resize_delete_and_reload(self):
        result = self.save([self.box])
        first = result["core_segments"][0]
        self.assertEqual((first["pixel_length"], first["length_mm"]), (400, 200))
        self.assertEqual(result["status"], "segmentation_complete")
        with self.client.get(first["image_url"]) as response:
            self.assertEqual(Image.open(BytesIO(response.data)).size, (400, 30))
        result = self.save([{**first, "width": 0.55, "length_mm": 125}], tray_box=None)
        edited = result["core_segments"][0]
        self.assertEqual((edited["id"], edited["pixel_length"], edited["length_mm"]), (first["id"], 275, 125))
        self.assertNotEqual(edited["image_url"], first["image_url"])
        with self.client.get(result["segmentation_overlay_url"]) as response:
            overlay = Image.open(BytesIO(response.data))
            self.assertEqual(overlay.size, (500, 300))
            self.assertEqual(overlay.getpixel((390, 70))[3], 0)
            self.assertGreater(overlay.getpixel((60, 70))[3], 0)
        self.save([], deleted_ids=[first["id"]], tray_box=None)
        saved = self.client.get("/api/analyses/box").json
        self.assertEqual(saved["core_segments"], [])
        self.assertIsNone(saved["tray_box"])

    def test_preserve_untouched_crops_and_classify_only_new_rows(self):
        lower = self.save([{**self.box, "y": 0.6}])["core_segments"][0]
        row = self.record.core_segments[0]
        old_crop = row.crop_path
        row.project = Project(name="Test")
        row.borehole = Borehole(project=row.project, identifier="B1")
        row.depth_from, row.depth_to = 11, 12
        self.record.lithology_predictions = [dict(core_segment_id=row.id, sort_order=0, predictions=[], bands=[])]
        db.session.commit()
        result = self.save([{"id": row.id, **self.box, "y": 0.6}, self.box])
        self.assertEqual(result["core_segments"][1]["borehole"]["identifier"], "B1")
        self.assertEqual(result["core_segments"][1]["depth_from"], 11)
        self.assertEqual(result["lithology_predictions"][0]["sort_order"], 1)
        self.assertEqual(db.session.get(CoreSegment, lower["id"]).crop_path, old_crop)
        _, task = register_tasks(make_celery(self.app), self.app)
        with patch.dict(os.environ, LITHOLOGY_MODEL=self.record.image_path), patch(
            "vision.lithology.classify_core_image", return_value=dict(tiles=[], predictions=[], axis="horizontal")
        ) as classify:
            self.assertEqual(task.run("box")["status"], "complete")
            classify.assert_called_once_with(self.record.core_segments[0].crop_path)
        self.assertEqual(len(self.record.lithology_predictions), 2)

    def test_reviewed_intervals_are_protected(self):
        run = self.save([self.box])["core_segments"][0]
        self.record.lithology_predictions = [dict(core_segment_id=run["id"], sort_order=0)]
        db.session.add(LithologyInterval(analysis_id="box", core_segment_id=run["id"], depth_from=1,
                                        depth_to=2, lithology="Granite", predicted_lithology="Basalt",
                                        description="Field note", corrected=True))
        db.session.commit()
        changed = {**run, "width": 0.4}
        response = self.client.put(self.path, json=dict(tray_box=self.tray, segments=[changed],
                                                       revision=self.record.detection_revision))
        self.assertEqual(response.status_code, 409)
        result = self.save([changed], confirm_intervals=True)
        self.assertEqual(result["lithology_predictions"], [])
        self.assertEqual(result["intervals"][0]["description"], "Field note")
        self.assertIsNone(result["intervals"][0]["predicted_lithology"])
        result = self.save([], deleted_ids=[run["id"]], confirm_intervals=True)
        self.assertEqual(result["intervals"], [])

    def test_reject_invalid_stale_or_busy_changes(self):
        for box in [{**self.box, "x": -0.1}, {**self.box, "width": 1}, {**self.box, "height": 0},
                    {**self.box, "x": float("nan")}, {**self.box, "id": 99}, {**self.box, "length_mm": -1}]:
            response = self.client.put(self.path, json=dict(tray_box=None, segments=[box]))
            self.assertEqual(response.status_code, 400)
        run = self.save([self.box])["core_segments"][0]
        self.assertEqual(self.client.put(self.path, json=dict(tray_box=None, segments=[run])).status_code, 409)
        self.record.status = "classifying_lithology"
        db.session.commit()
        self.assertEqual(self.client.put(self.path, json={}).status_code, 409)

    def test_preview_and_reset_keeps_upload_catalog_and_retry(self):
        segment = self.save([self.box])["core_segments"][0]
        row = self.record.core_segments[0]
        crop = Path(row.crop_path)
        original = Path(self.record.image_path).read_bytes()
        row.project = Project(name="Field work")
        row.borehole = Borehole(project=row.project, identifier="B1")
        self.record.lithology_predictions = [dict(core_segment_id=segment["id"])]
        self.record.status = "complete"
        for key in (segment["id"], None):
            db.session.add(LithologyInterval(analysis_id="box", core_segment_id=key, depth_from=1,
                                            depth_to=2, lithology="Granite", corrected=True))
        db.session.commit()
        self.folder.joinpath("box-classification-crops").mkdir()
        self.folder.joinpath("other-cores").mkdir()

        reset_results(self.folder)
        self.assertTrue(crop.is_file())
        self.assertEqual(len(self.record.intervals), 2)
        self.assertEqual(self.record.status, "complete")
        reset_results(self.folder, "reset-test")
        data = self.client.get("/api/analyses/box").json
        self.assertEqual(data["status"], "ready_for_detection")
        self.assertIsNone(data["tray_box"])
        self.assertIsNone(data["core_detection_method"])
        self.assertIsNone(data["detection_revision"])
        for key in ("intervals", "core_segments", "lithology_predictions"):
            self.assertEqual(data[key], [])
        self.assertEqual(Borehole.query.one().project.name, "Field work")
        self.assertTrue((self.folder / "other-cores").is_dir())
        self.assertTrue((self.folder / ".reset-test" / "box-classification-crops").is_dir())
        self.assertTrue((self.folder / ".reset-test" / "box-cores" / crop.name).is_file())
        self.assertFalse(crop.exists())
        self.assertEqual(self.client.get(data["segmentation_overlay_url"]).status_code, 404)
        with self.client.get(data["image_url"]) as response:
            self.assertEqual(response.data, original)
        with patch("app.segment_core_box.delay") as enqueue:
            self.assertEqual(self.client.post("/api/analyses/box/segment").status_code, 202)
            enqueue.assert_called_once_with("box")

    def test_reset_stops_for_active_jobs_and_rolls_back_files_on_error(self):
        self.save([self.box])
        crop = Path(self.record.core_segments[0].crop_path)
        self.record.status = "segment_queued"
        db.session.commit()
        with self.assertRaises(RuntimeError):
            reset_results(self.folder, "reset-busy")
        self.assertFalse((self.folder / ".reset-busy").exists())
        self.record.status = "segmentation_complete"
        db.session.commit()
        with patch.object(db.session, "commit", side_effect=RuntimeError("commit failed")):
            with self.assertRaisesRegex(RuntimeError, "commit failed"):
                reset_results(self.folder, "reset-rollback")
        self.assertTrue(crop.exists())
        self.assertEqual(CoreSegment.query.count(), 1)
        self.assertEqual(self.record.status, "segmentation_complete")

    def test_delete_photo_or_only_results(self):
        other = self.folder / "other.png"
        other.write_bytes(b"unrelated")
        db.session.add(Analysis(id="other", image_path=str(other), original_filename="other.png", status="complete"))
        db.session.commit()
        for keep in (True, False):
            saved = self.save([self.box])
            crop = Path(self.record.core_segments[0].crop_path)
            self.record.lithology_predictions = [dict(core_segment_id=saved["core_segments"][0]["id"])]
            db.session.add(LithologyInterval(analysis_id="box", core_segment_id=self.record.core_segments[0].id,
                                            depth_from=0, depth_to=1, lithology="Granite"))
            db.session.commit()
            path = "/api/analyses/box"
            response = self.client.delete(path + ("/results" if keep else ""))
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json["photo_deleted"], not keep)
            self.assertEqual((self.folder / "box.png").exists(), keep)
            self.assertFalse(crop.parent.exists())
            self.assertEqual(other.read_bytes(), b"unrelated")
            self.assertEqual(LithologyInterval.query.count(), 0)
            self.assertEqual(CoreSegment.query.count(), 0)
            if keep:
                self.assertEqual(self.client.get(path).json["lithology_predictions"], [])
                self.assertEqual(self.record.status, "ready_for_detection")
        self.assertEqual(Analysis.query.one().id, "other")
        self.assertEqual(self.client.delete(path).status_code, 404)

    def test_cannot_remove_inflight_or_external_photos(self):
        self.record.status = "processing_image"
        db.session.commit()
        for suffix in ("", "/results"):
            self.assertEqual(self.client.delete("/api/analyses/box" + suffix).status_code, 409)
        self.record.image_path = str(self.folder.parent / "external.jpg")
        self.record.status = "complete"
        db.session.commit()
        self.assertEqual(self.client.delete("/api/analyses/box").status_code, 409)
        self.assertEqual(Analysis.query.count(), 1)

    def test_detection_pages_filter_on_individual_cores_and_omit_heavy_details(self):
        project = Project(name="North")
        hole = Borehole(project=project, identifier="A")
        db.session.add_all([CoreSegment(analysis_id="box", sort_order=i, depth_from=i, depth_to=i+1,
                                        project=project, borehole=hole, **self.box) for i in range(1009)])
        db.session.commit()
        def page(**params):
            return self.client.get("/api/analyses/search", query_string=params).json
        result = page(view="cores", page=85)
        self.assertEqual((result["page"], result["total"], result["pages"]), (85, 1009, 85))
        self.assertEqual(len(result["items"]), 1)
        last = result["items"][0]["core_segments"][0]
        self.assertEqual(last["sort_order"], 1008)
        self.assertNotIn("intervals", last)
        self.assertNotIn("lithology_predictions", result["items"][0])
        self.assertEqual(page(view="cores", page=2, per_page=24)["items"][0]["core_segments"][0]["sort_order"], 24)
        filtered = page(view="cores", depth_from=1.5, depth_to=3.5, borehole_id=hole.id, project_id=project.id)
        self.assertEqual([item["core_segments"][0]["sort_order"] for item in filtered["items"]], [1, 2, 3])
        self.assertEqual(page(view="cores", project_id=project.id+1, page=3)["page"], 1)
        self.assertEqual(page(view="trays")["total"], 1)
        db.session.delete(db.session.get(CoreSegment, last["id"]))
        db.session.commit()
        self.assertEqual(page(view="cores", page=85)["page"], 84)
