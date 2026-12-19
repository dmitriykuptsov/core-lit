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

On a memory-constrained Mac, build the API and frontend serially instead of
running `docker compose up --build` while model training is using host memory:

```sh
docker compose build api
docker compose build frontend
docker compose up -d --no-build
```

The API and worker share one backend image to avoid building the PyTorch vision
environment twice. Docker Desktop's memory limit can be adjusted under
**Settings → Resources** if the machine has spare RAM.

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
python -m vision.train /path/to/core_data.yaml --output /path/to/model_weights --imgsz 640 --batch 1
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

The common lithology vocabulary is stored in the additive `lithology_class`
table. The API creates this table and inserts any missing default classes at
startup; the review UI loads choices from `GET /api/lithology-classes`.

Projects and boreholes are stored in `projects` and `boreholes`. The API adds
nullable project and borehole references to existing `core_segment` rows at
startup, so existing extracted cores remain available without metadata. Each
extracted core image can be assigned independently. Deleting a borehole clears
that borehole assignment while retaining its project; deleting a project clears
both assignments. The project manager paginates the project list and supports
creating, renaming, and deleting projects and boreholes.

The stored-image archive supports project, borehole, and overlapping depth-range
search. Its results are paginated by the API (12 images per page by default),
and each result shows matching core crops with their assigned metadata. The
shared interface uses a white, marine-blue, and dark-red palette with rounded
catalog and confirmation dialogs.

Lithology review can export the saved intervals for an analysis as an Excel
workbook from `GET /api/analyses/<analysis_id>/export.xlsx`. The workbook
includes project and borehole, core segment, interval number, depth start/end,
interval length, localized lithology, source class, description, and model
confidence. Save pending corrections in the review screen before exporting.
