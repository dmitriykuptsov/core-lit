# CoreLit

CoreLit is a geological core image workspace for uploading core-box photos,
detecting trays and continuous core runs, reading depth markings, and reviewing
the extracted runs and length estimates.

## Start locally

```sh
docker compose up --build
```

Open <http://localhost:5173>. The Flask API is at <http://localhost:5000>.
Uploads and MySQL data are stored in Docker volumes. The included database
credentials are for local development only.

## Image pipeline

1. Flask stores the uploaded image and creates an analysis record.
2. Celery reads visible depth markings with Tesseract OCR.
3. A YOLO11 instance segmentation model predicts the tray mask and each whole
   core-run mask. A fractured but continuous run is labeled as one instance.
4. CoreLit saves each mask-isolated run crop and reports its pixel length along
   the mask's major axis. It converts that to millimetres only when
   `CORE_MM_PER_PIXEL` is calibrated for the image setup.
5. The review screen shows the core crops and OCR readings. Depth markers are
   assigned to runs by image order when enough labels are found; verify those
   readings before using them.

The previous vendor code, reference CSV, and equal-width slicing logic have
been removed. No trained checkpoint or training images are bundled. Until a
checkpoint is installed, uploads are saved and OCR is available, while core
segmentation reports that it is awaiting the model.

## Train and install a model

Prepare the YOLO segmentation dataset described in
[`backend/vision/README.md`](backend/vision/README.md). Use the classes `tray`
and `core_run`, in that order. The trainer starts from the pretrained
`yolo11n-seg.pt` checkpoint, fine-tunes on your annotated photos, and writes
`model_weights/core-runs.pt` for the worker.

With Docker Compose, put the dataset in `training_data/` and run:

```sh
docker compose --profile training run --rm trainer
```

For local Python training, from `backend/` run:

```sh
python -m vision.train /path/to/core_data.yaml --output /path/to/model_weights
```

The worker expects `/models/core-runs.pt`. Override it with
`CORE_SEGMENTATION_MODEL`. Tune inference using `CORE_SEGMENTATION_CONFIDENCE`
and `CORE_SEGMENTATION_IMAGE_SIZE`. Set `CORE_MM_PER_PIXEL` only after
calibrating the pixel scale for the camera and tray setup.

CoreBreakout publishes labeled BGS core imagery and a Mask R-CNN checkpoint,
which can bootstrap training. The included LabelMe converter maps its core
columns to whole-run masks and derives tray polygons from the source annotations.
Review those masks and fine-tune on your own camera images. See the
[CoreBreakout setup](backend/vision/README.md#convert-corebreakout-labels).

## Database migrations

Database schema changes use Flask-Migrate/Alembic. Initialize the migration
repository once with `docker compose exec api flask db init`, create the first
revision with `docker compose exec api flask db migrate -m "initial schema"`,
then apply it with `docker compose exec api flask db upgrade`. For an existing
database, generate and apply a revision for the current schema before using the
updated application.
