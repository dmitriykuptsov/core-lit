"""Regression tests for whole-run extraction. No model or field photos needed."""

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from vision.core_runs import HYBRID_METHOD, MERGED_METHOD, ROW_METHOD, YOLO_METHOD, extract_core_runs, segment_image
from vision.tray_rows import detect_tray_rows


def tray_photo(occupied=range(5), rows=5):
    """Light rails, dark channels, fractured rock, paper labels and bright margins."""
    rng = np.random.default_rng(7)
    image = np.full((96 + rows * 72, 960, 3), 28, dtype=np.uint8)
    image[:32] = 238
    image[-32:] = 195
    image[48:-48, 74:886] = (132, 178, 204)
    for row in range(rows):
        y = 54 + row * 72
        band = image[y:y + 60, 88:872]
        band[:] = (56, 64, 77)
        if row in occupied:
            band[:] = rng.integers(48, 136, (*band.shape[:2], 1))
            band[:, 280:290] = 5
            band[:, 560:605] = (148, 185, 212)
    return image


class TrayRowsTest(unittest.TestCase):
    def test_occupied_rows_only(self):
        for occupied in ((), (1,), (0, 1, 3, 4), tuple(range(5))):
            with self.subTest(occupied=occupied):
                tray, masks = detect_tray_rows(tray_photo(occupied))
                self.assertEqual(len(masks), len(occupied))
                self.assertFalse(tray[:32].any() or tray[-32:].any())
                for index, mask in zip(occupied, masks):
                    y = 84 + 72 * index
                    self.assertTrue(mask[y, 120] and mask[y, 810])
                    self.assertFalse(mask[y, 373] or mask[y, 670])
                    self.assertFalse(mask[tray == 0].any())
                    self.assertFalse(mask[:y - 30].any() or mask[y + 30:].any())

    def test_partial_run_does_not_extend_to_the_end_of_the_tray(self):
        image = tray_photo()
        image[54:114, 482:872] = (56, 64, 77)
        _, masks = detect_tray_rows(image)
        self.assertEqual(len(masks), 5)
        self.assertTrue(masks[0][84, 460])
        self.assertFalse(masks[0][:, 510:].any())

    def test_textured_shadows_at_both_ends_do_not_set_the_run_length(self):
        image = tray_photo()
        rng = np.random.default_rng(22)
        for start, end in [(88, 124), (837, 872)]:
            noise = rng.integers(0, 24, (60, end - start, 1))
            image[54:114, start:end] = (20, 47, 62) + noise
        _, masks = detect_tray_rows(image)
        first, second = masks[:2]
        self.assertTrue(first[84, 125] and first[84, 835])
        self.assertFalse(first[:, :112].any() or first[:, 850:].any())
        self.assertTrue(second[156, 100] and second[156, 858])

    def test_orientation_exposure_and_roll(self):
        image = tray_photo()
        rotated = cv2.warpAffine(image, cv2.getRotationMatrix2D((480, 228), 4, 1),
                                 (960, 456), borderMode=cv2.BORDER_REPLICATE)
        for photo in (image // 2, rotated, cv2.transpose(image)):
            tray, masks = detect_tray_rows(photo)
            self.assertEqual(tray.shape, photo.shape[:2])
            self.assertEqual(len(masks), 5)
            self.assertLessEqual(np.sum(masks, axis=0).max(), 1)
        self.assertTrue(masks[0][120, 84])
        self.assertTrue(masks[-1][120, 372])

    def test_spacing_infers_row_count_independently_of_occupancy(self):
        for count in (3, 4, 5, 6, 7, 8, 10):
            with self.subTest(count=count):
                occupied = [i for i in range(count) if i != 1]
                _, masks = detect_tray_rows(tray_photo(occupied, rows=count))
                self.assertEqual(len(masks), len(occupied))
                self.assertLessEqual(np.sum(masks, axis=0).max(), 1)
                for row, mask in zip(occupied, masks):
                    self.assertTrue(mask[84 + 72 * row, 130])

    def test_uncertain_layouts_abstain(self):
        for photo in (tray_photo(rows=1), tray_photo(rows=2), np.zeros((320, 640, 3), np.uint8)):
            self.assertIsNone(detect_tray_rows(photo))


class SegmentationTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "photo.png"
        self.output = Path(temp.name) / "runs"

    @patch.dict(os.environ, CORE_MM_PER_PIXEL="0.25", CORE_SEGMENTATION_MODE="auto")
    def test_preserves_source_pixels_and_scale_without_weights(self):
        photo = cv2.resize(tray_photo(), None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST)
        cv2.imwrite(str(self.path), photo)
        tray, runs, method = segment_image(self.path, self.output, self.path.with_suffix(".pt"))
        self.assertEqual(method, ROW_METHOD)
        self.assertEqual([r["sort_order"] for r in runs], list(range(5)))
        self.assertGreater(tray["width"], 0.8)
        overlay = cv2.imread(str(self.output / "segmentation-overlay.png"), cv2.IMREAD_UNCHANGED)
        self.assertEqual(overlay.shape, (*photo.shape[:2], 4))
        for run in runs:
            crop = cv2.imread(run["crop_path"], cv2.IMREAD_UNCHANGED)
            x, y = round(run["x"] * photo.shape[1]), round(run["y"] * photo.shape[0])
            h, w = crop.shape[:2]
            self.assertEqual(w, round(run["width"] * photo.shape[1]))
            self.assertEqual(h, round(run["height"] * photo.shape[0]))
            np.testing.assert_array_equal(crop[:, :, :3], photo[y:y + h, x:x + w])
            self.assertIn(0, crop[:, :, 3])
            self.assertIn(255, crop[:, :, 3])
            self.assertAlmostEqual(run["pixel_length"], 1550, delta=30)
            self.assertEqual(run["length_mm"], run["pixel_length"] * 0.25)

    @patch("vision.core_runs._yolo_masks")
    def test_hybrid_recovers_misses_and_rejects_false_and_duplicate_masks(self, predict):
        photo = tray_photo((0, 1, 3, 5), rows=6)
        cv2.imwrite(str(self.path), photo)
        masks = []
        # Duplicates, an empty channel, a reference card and a divider.
        for x, y, width, height in [(90, 55, 460, 58), (240, 55, 570, 58),
                                    (100, 200, 660, 50), (0, 0, 900, 30), (90, 115, 740, 10)]:
            mask = np.zeros(photo.shape[:2], np.uint8)
            mask[y:y + height, x:x + width] = 1
            masks.append(mask)
        predict.return_value = (None, masks)
        checkpoint = self.path.with_suffix(".pt")
        checkpoint.touch()
        _, runs, method = segment_image(self.path, self.output, checkpoint, mode="auto")
        predict.assert_called_once()
        self.assertEqual(method, HYBRID_METHOD)
        self.assertEqual(len(runs), 4)
        for run, row in zip(runs, (0, 1, 3, 5)):
            self.assertAlmostEqual((run["y"] + run["height"] / 2) * len(photo), 84 + 72 * row, delta=5)
            self.assertGreater(run["width"], 0.78)

    @patch("vision.core_runs._yolo_masks")
    def test_yolo_evidence_can_recover_short_textured_run(self, predict):
        photo = tray_photo((0, 1))
        photo[54:114, 220:872] = (56, 64, 77)
        cv2.imwrite(str(self.path), photo)
        mask = np.zeros(photo.shape[:2], np.uint8)
        mask[54:114, 90:220] = 1
        predict.return_value = (None, [mask])
        self.assertEqual(len(detect_tray_rows(photo)[1]), 1)
        _, runs, method = segment_image(self.path, self.output, mode="hybrid")
        self.assertEqual(method, HYBRID_METHOD)
        self.assertEqual(len(runs), 2)
        self.assertAlmostEqual(runs[0]["width"] * 960, 132, delta=10)

    @patch("vision.core_runs._yolo_masks")
    def test_fallback_removes_specks_nested_duplicates_and_shared_pixels(self, predict):
        photo = np.zeros((160, 400, 3), np.uint8)
        cv2.imwrite(str(self.path), photo)
        masks = []
        for x, y, w, h in [(10, 30, 370, 40), (15, 60, 370, 40),
                           (80, 45, 200, 10), (20, 110, 21, 21), (220, 20, 20, 3)]:
            mask = np.zeros(photo.shape[:2], np.uint8)
            mask[y:y + h, x:x + w] = 1
            masks.append(mask)
        masks[0][150, 398] = 1
        for vertical in (False, True):
            with self.subTest(vertical=vertical):
                cv2.imwrite(str(self.path), cv2.transpose(photo) if vertical else photo)
                predict.return_value = (None, [m.T.copy() if vertical else m.copy() for m in masks])
                _, runs, method = segment_image(self.path, self.output, mode="hybrid")
                self.assertEqual(method, MERGED_METHOD)
                self.assertEqual(len(runs), 2)
                pos, cross, length = ("x", "width", "height") if vertical else ("y", "height", "width")
                self.assertAlmostEqual(runs[0][pos] + runs[0][cross], runs[1][pos])
                self.assertAlmostEqual(runs[0][length] * 400, 370)

    @patch("vision.core_runs._yolo_masks")
    def test_yolo_cannot_fill_smooth_empty_tray(self, predict):
        photo = tray_photo((), rows=4)
        cv2.imwrite(str(self.path), photo)
        mask = np.zeros(photo.shape[:2], np.uint8)
        mask[126:186, 90:870] = 1
        predict.return_value = (None, [mask])
        tray, runs, method = segment_image(self.path, self.output, mode="hybrid")
        self.assertIsNotNone(tray)
        self.assertEqual((runs, method), ([], HYBRID_METHOD))

    @patch("vision.core_runs._yolo_masks")
    def test_merges_shared_pixels_only_in_auto_mode(self, predict):
        photo = np.zeros((160, 400, 3), np.uint8)
        cv2.imwrite(str(self.path), photo)
        masks = []
        for x, y in [(15, 70), (260, 30), (100, 30), (15, 30)]:
            mask = np.zeros(photo.shape[:2], np.uint8)
            mask[y:y + 30, x:x + 130] = 1
            masks.append(mask)
        predict.return_value = (None, masks)
        _, runs, method = segment_image(self.path, self.output, mode="auto")
        self.assertEqual(method, MERGED_METHOD)
        self.assertEqual([r["width"] for r in runs], [215 / 400, 130 / 400, 130 / 400])
        _, runs, method = segment_image(self.path, self.output, mode="yolo")
        self.assertEqual(method, YOLO_METHOD)
        self.assertEqual(len(runs), 4)

    @patch.dict(os.environ, CORE_SEGMENTATION_MODE="rows")
    def test_rows_only_abstains_and_auto_requests_missing_checkpoint(self):
        cv2.imwrite(str(self.path), tray_photo(rows=1))
        self.assertEqual(extract_core_runs(self.path, self.output), (None, []))
        with self.assertRaises(FileNotFoundError):
            segment_image(self.path, self.output, self.path.with_suffix(".pt"), mode="auto")
