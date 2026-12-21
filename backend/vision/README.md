# Core and tray segmentation

## Inference

Set `CORE_SEGMENTATION_MODE` in the worker environment. Both Compose files
default to `auto`. Recreate the worker after changing this setting.

| Mode | How CoreLit extracts runs |
| --- | --- |
| `auto` | Try the five-row detector first. If the dividers do not fit, use YOLO and combine aligned masks that share a substantial area of rock. |
| `rows` | Use the five-row detector alone, without a checkpoint. An uncertain layout returns no runs. |
| `yolo` | Use the selected YOLO checkpoint alone. Keep each predicted mask separate. |

For the five-row detector, frame the whole tray with all four dividers visible.
The detector corrects small camera rotations on a thumbnail, then searches for
evenly spaced strips using brightness and the yellow–blue channel in Lab colour
space. It fits both edges of each strip and estimates local contrast along the
tray. A row needs enough textured material to be counted. A recognised tray
with no occupied rows returns no runs, even in automatic mode.

Each occupied row produces one mask, including detached fragments. The mask
maps back to the original photograph so the saved PNG keeps the source colours
and resolution. Rows are ordered top to bottom, or left to right for vertical
runs. Check the masks before classifying. Pale, smooth rock can be missed,
textured tray floors can resemble rock and paper tags can leave gaps. Use
`yolo` for trays with separate runs that must stay distinct within one row.
Pixel length measures the visible span along the major axis, including gaps.
It does not measure recovered rock volume or infer depth from the label.

Run the regression tests from `backend/` with
`python -m unittest discover -s tests -v`. These tests use synthetic trays and
do not require weights. To compare methods on a field photo, use separate
output directories so each set of crops and overlays is preserved.

```python
from vision.core_runs import segment_image

for mode in ("auto", "yolo"):
    tray, runs, method = segment_image(
        "photo.jpg", f"results/{mode}", model_path="../model_weights/best.pt", mode=mode
    )
    print(method, len(runs), tray)
```

## YOLO annotations

CoreLit uses one YOLO instance segmentation model with two classes, in this
order: `tray`, `core_run`. A `core_run` annotation covers one continuous run in
a tray row, including visible fractures. Annotate separate runs as separate
masks. The tray polygon should cover the useful interior of the tray.

## Dataset layout

Use the Ultralytics segmentation format:

```text
core_data/
  images/train/
  images/val/
  labels/train/
  labels/val/
  core_data.yaml
```

Each label text file has one line per object: class ID followed by normalized
polygon coordinates. Class `0` is `tray`; class `1` is `core_run`. The tray
image and labels must share the same basename.

Example `core_data.yaml`:

```yaml
path: /data/training_data/core_data
train: images/train
val: images/val
names: [tray, core_run]
```

Split by drillhole or acquisition batch so near-duplicate photos do not land in
both training and validation sets. Label empty trays and images without cores
as negative examples where applicable.

## Convert CoreBreakout labels

CoreBreakout provides BGS core-box photos with LabelMe polygon annotations.
Download `assets.zip` from the [CoreBreakout v0.2 release](https://github.com/rgmyr/corebreakout/releases/tag/v0.2),
then convert the extracted annotation tree:

```bash
python -m vision.convert_labelme /path/to/corebreakout/assets/data /data/core_data
```

The converter maps each `col*` instance to one whole `core_run` mask. It merges
the extents of `tray*` and `col*` annotations into a convex tray-area mask.
Review those derived tray masks and add labeled images from your own camera and
tray setup for fine-tuning. BGS core photographs are released under the Open
Government Licence; retain the required BGS attribution if you redistribute a
derived dataset.

## Train

Install `backend/requirements.txt`, then run from the `backend` directory:

```bash
python -m vision.train /data/training_data/core_data/core_data.yaml --output /models --epochs 100 --imgsz 640 --batch 1
```

The trainer fine-tunes the pretrained `yolo11n-seg.pt` model and copies the
best checkpoint to `/models/best.pt`. The GUI training queue publishes its
best checkpoint atomically to the configured deployment path. Conservative defaults (`640`
pixels, batch size `1`, zero data-loader workers, no image cache) suit machines
with limited memory. Override the base model with `CORE_BASE_MODEL` or set
`--device` to `0`, `cpu`, or `mps`.

The worker loads `/models/core-runs.pt` by default in a local Python setup.
Docker Compose points `CORE_SEGMENTATION_MODEL` at `/models/best.pt` by default
to use a checkpoint saved directly into `model_weights/`. Override
`CORE_SEGMENTATION_MODEL` if needed. A physical length in
millimetres is returned only when `CORE_MM_PER_PIXEL` has been calibrated for
the image setup. Otherwise CoreLit reports mask-axis length in pixels.

## DCID lithology classifier

See [DCID.md](DCID.md) for the dataset license, download layout, training, and
inference workflow. The classifier uses the 512-pixel, 35-class DCID set and
stores top-three image-level predictions for each extracted core run.

## Ultralytics licensing

Ultralytics publishes YOLO under AGPL-3.0 and offers an Enterprise license for
closed-source commercial use. Check the [current Ultralytics license terms](https://www.ultralytics.com/license)
before deploying this implementation in a proprietary product or service.
