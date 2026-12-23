"""Exercise interval review against the real Flask routes and an in-memory database."""

from io import BytesIO
import os
import unittest
from unittest.mock import patch

from openpyxl import load_workbook

with patch.dict(os.environ, CORELIT_INITIALIZE_STORAGE="0", DATABASE_URL="sqlite://"):
    from app import create_app
from models import Analysis, CoreSegment, LithologyInterval, db


class LithologyReviewTest(unittest.TestCase):
    def setUp(self):
        with patch.dict(os.environ, CORELIT_INITIALIZE_STORAGE="0", DATABASE_URL="sqlite://"):
            app = create_app()
        app.testing = True
        self.client = app.test_client()
        context = app.app_context()
        context.push()
        self.addCleanup(context.pop)
        self.addCleanup(db.engine.dispose)
        self.addCleanup(db.session.remove)
        db.create_all()
        self.path = "/api/analyses/test"
        self.record = Analysis(id="test", original_filename="box.png", image_path="", status="complete")
        self.run = CoreSegment(analysis=self.record, x=0, y=0, width=1, height=0.2)
        db.session.add(self.record)
        db.session.flush()
        self.record.lithology_predictions = [{
            "core_segment_id": self.run.id, "axis": "horizontal",
            "bands": [dict(position_from=0, position_to=1, lithology="Granite", confidence=0.9)],
        }]
        db.session.commit()
        self.segment_path = f"{self.path}/segments/{self.run.id}"
        result = self.client.put(self.segment_path, json=dict(depth_from=10, depth_to=12))
        self.first = result.json["intervals"][0]

    def test_split_remove_refill_and_export(self):
        changes = [
            dict(core_segment_id=self.run.id, depth_from=11, depth_to=12, lithology="Basalt"),
            dict(id=self.first["id"], depth_to=11),
        ]
        result = self.client.patch(self.path + "/intervals", json=dict(intervals=changes))
        self.assertEqual(result.status_code, 200, result.data)
        left, right = result.json["core_segments"][0]["intervals"]
        self.assertEqual((left["depth_to"], left["predicted_depth_to"]), (11, 12))
        self.assertTrue(left["corrected"])
        self.assertIsNone(right["predicted_lithology"])
        result = self.client.patch(self.path + "/intervals", json=dict(deleted_ids=[left["id"]]))
        self.assertEqual(result.json["intervals"][0]["sort_order"], 0)
        result = self.client.post(self.segment_path + "/intervals", json=dict(depth_from=10, depth_to=11))
        self.assertEqual(result.status_code, 201)
        self.assertEqual(result.json["sort_order"], 0)
        result = self.client.get(self.path).json
        self.assertEqual([i["depth_from"] for i in result["core_segments"][0]["intervals"]], [10, 11])
        workbook = load_workbook(BytesIO(self.client.get(self.path + "/export.xlsx").data))
        self.assertEqual([row[3:6] for row in list(workbook.active.values)[1:]], [(1, 10, 11), (2, 11, 12)])

    def test_empty_review_stays_empty_on_measurement_change(self):
        url = f"{self.path}/intervals/{self.first['id']}"
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertEqual(self.client.delete(url).status_code, 404)
        result = self.client.put(self.segment_path, json=dict(depth_from=0, depth_to=1, length_mm=900))
        self.assertEqual(result.json["intervals"], [])
        self.assertEqual(result.json["core_segments"][0]["intervals"], [])
        self.assertEqual(result.json["lithology_predictions"][0]["bands"][0]["lithology"], "Granite")
        self.assertEqual(self.client.get(self.path + "/export.xlsx").status_code, 409)

    def test_clear_only_one_core_then_map_another_prediction(self):
        second = CoreSegment(analysis=self.record, sort_order=1, x=0, y=0.5, width=1, height=0.2)
        db.session.add(second)
        db.session.flush()
        other_prediction = {**self.record.lithology_predictions[0], "core_segment_id": second.id}
        self.record.lithology_predictions = [*self.record.lithology_predictions, other_prediction]
        db.session.commit()
        response = self.client.patch(self.path + "/intervals", json=dict(deleted_ids=[self.first["id"]]))
        self.assertEqual(response.json["lithology_predictions"][1], other_prediction)
        response = self.client.put(f"{self.path}/segments/{second.id}", json=dict(depth_from=20, depth_to=21))
        first, other = response.json["core_segments"]
        self.assertEqual(first["intervals"], [])
        self.assertEqual(other["intervals"][0]["depth_from"], 20)
        self.assertEqual(other["intervals"][0]["predicted_lithology"], "Granite")

    def test_reject_bad_ranges_and_roll_back_whole_save(self):
        url = f"{self.path}/intervals/{self.first['id']}"
        for end in (10, 13, "nan", "inf"):
            self.assertEqual(self.client.put(url, json={"depth_to": end}).status_code, 400)
        new = dict(core_segment_id=self.run.id, depth_from=10, depth_to=11)
        for changes in [dict(intervals=[new]), dict(deleted_ids=[self.first["id"]], intervals=[new, new])]:
            self.assertEqual(self.client.patch(self.path + "/intervals", json=changes).status_code, 400)
            self.assertEqual(self.client.get(self.path).json["intervals"], [self.first])

    def test_delete_is_scoped_and_blocked_while_classifying(self):
        other = Analysis(id="other", original_filename="other.png", image_path="", status="complete")
        db.session.add(other)
        db.session.commit()
        url = f"/intervals/{self.first['id']}"
        self.assertEqual(self.client.delete("/api/analyses/other" + url).status_code, 404)
        self.record.status = "classifying_lithology"
        db.session.commit()
        self.assertEqual(self.client.delete(self.path + url).status_code, 409)
        self.assertEqual(LithologyInterval.query.count(), 1)
