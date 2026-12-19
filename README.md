# CoreLit

CoreLit is a geological core image workspace for uploading core-box photos,
detecting trays and continuous core runs, entering depths, and reviewing
length estimates and lithology predictions.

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

## Provision a DigitalOcean Ubuntu droplet

Create an Ubuntu 22.04, 24.04, or 26.04 droplet with enough disk for the model
checkpoints and training data. Point the domain's DNS `A` record
`core-lit.stragebit.io` at the droplet's public IPv4 address. Allow inbound TCP
ports 22, 80, and 443 in the DigitalOcean firewall (and UDP 443 if you want
HTTP/3).

On the droplet, open the CoreLit directory. If you received a production
archive, extract it in your home directory with
`tar -xzf core-lit-production.tar.gz` first. Install Docker once on a fresh
Ubuntu host. Skip the installation if Docker Engine and Compose are available.

```sh
cd ~/core-lit
bash scripts/setup_docker_droplet.sh
```

If the installer added you to the Docker group, reconnect over SSH first.
For segmentation, use `model_weights/best.pt`. To enable lithology predictions,
place `lithology-dcid35.pt` in the same directory or train it later in the UI.
Start the application from an interactive SSH session.

```sh
cd ~/core-lit
bash scripts/start_production.sh
```

On first launch, choose the browser password for `corelit-admin`. The script
stores its hash and two generated MySQL passwords in a private
`.env.production` file. Keep this file with your backups. If you already have
a production database, restore its matching `.env.production` before starting.
The script reuses existing settings on every subsequent launch.

For manual setup, use `.env.production.example` as a template and replace both
MySQL passwords with separate values from `openssl rand -hex 32`. Generate the
web password hash with `docker run --rm -it caddy:2-alpine caddy hash-password`
and enclose the result in single quotes in `CADDY_BASIC_AUTH_HASH`. With
`.env.production` configured, the equivalent launch command is

```sh
docker compose --env-file .env.production -f docker-compose.production.yml up -d --build --wait
```

The frontend and API are served behind Caddy. Caddy requests and renews the
domain's HTTPS certificate automatically; plain HTTP at
`http://core-lit.stragebit.io` redirects to HTTPS. DNS must already resolve to
the droplet and ports 80/443 must be reachable before Caddy can issue the
certificate. MySQL and Redis are private to the Docker network. Uploaded images,
training datasets, checkpoints, database data, and Caddy certificates are kept
in persistent volumes or the `training_data/` and `model_weights/` folders.

Open <https://core-lit.stragebit.io> and sign in. The API health check
prompts for the same password and should return `{"status":"ok"}`. Use
the following commands to inspect the stack and recent logs.

```sh
docker compose --env-file .env.production -f docker-compose.production.yml ps
curl -fsS --user corelit-admin https://core-lit.stragebit.io/api/health
docker compose --env-file .env.production -f docker-compose.production.yml logs --tail=80 api caddy worker training-worker
```

For updates, deploy the changed source files and rerun
`bash scripts/start_production.sh` from the same directory. Keep the existing
`.env.production`, `model_weights/`, `training_data/` and Docker volumes.

## Image pipeline

1. Flask stores the uploaded image and creates an analysis record.
2. The Celery worker runs YOLO11 instance segmentation to detect the tray and
   each whole core run. A fractured but continuous run is labeled as one instance.
3. CoreLit saves each mask-isolated run crop and reports its pixel length along
   the mask's major axis. It converts that to millimetres only when
   `CORE_MM_PER_PIXEL` is calibrated for the image setup.
4. Enter the start and end depth in metres for each run and save its measurements.
   You can also enter the measured length in millimetres.
5. Run lithology classification or add intervals manually. If you classified a
   run before entering its depths, saving both depths maps the stored predictions
   to intervals. The analysis API returns predictions in `lithology_predictions`.

Training images are supplied separately. If the segmentation checkpoint is
missing, the image stays in the archive. Install the checkpoint and retry
segmentation from the review screen.

## Train and install a model

The **Обучение AI / AI o‘qitish** screen can schedule YOLO core segmentation
or DCID lithology training and show live progress. Keep labeled datasets under
`training_data/`, or upload a ZIP directly from that screen. The API extracts
the archive into a fresh staging folder, checks the dataset layout and labels,
then replaces the selected dataset folder. A failed import leaves the current
dataset in place. ZIP uploads are limited to 8 GB compressed and 30 GB unpacked
by default; the droplet also needs enough free disk space for extraction.

For core segmentation, the ZIP root should contain `core_data.yaml` plus
`images/train`, `images/val`, `labels/train`, and `labels/val` with the YOLO
layout and `tray`, `core_run` polygon labels described in
[`backend/vision/README.md`](backend/vision/README.md). For lithology, use
one class folder per lithology, optionally grouped under `train/` and `test/`.
The upload replaces only the dataset chosen in the UI. Segmentation images
need matching YOLO labels; images without labels cannot be used for supervised
retraining.

The UI runs one training job at a time through the dedicated `training-worker`
queue. It uses conservative CPU settings and publishes the new checkpoint only
after training completes, so an interrupted run leaves the current model in
place. The deployment paths are `model_weights/best.pt` for segmentation and
`model_weights/lithology-dcid35.pt` for lithology. Versioned checkpoints are
kept under `model_weights/registry/`; the `model_artifact` table stores the
model name, dataset summary, training settings, metrics, and active selection.
Use the model library to switch versions or delete them. Restart the application with
`docker compose up -d --build` after pulling changes that add the training UI.

To run training manually instead, use the Compose profile:

```sh
docker compose --profile training run --rm trainer
docker compose --profile training run --rm lithology-trainer
```

For local Python training, from `backend/` run:

```sh
python -m vision.train /path/to/core_data.yaml --output /path/to/model_weights --imgsz 640 --batch 1
```

The local development stack expects `/models/best.pt` in Docker. Override it with
`CORE_SEGMENTATION_MODEL`. Tune inference using `CORE_SEGMENTATION_CONFIDENCE`
and `CORE_SEGMENTATION_IMAGE_SIZE`. Set `CORE_MM_PER_PIXEL` only after
calibrating the pixel scale for the camera and tray setup.

CoreBreakout publishes labeled BGS core imagery and a Mask R-CNN checkpoint,
which can bootstrap training. The included LabelMe converter maps its core
columns to whole-run masks and derives tray polygons from the source annotations.
Review those masks and fine-tune on your own camera images. See the
[CoreBreakout setup](backend/vision/README.md#convert-corebreakout-labels).

## Database setup

The API creates missing SQLAlchemy tables at startup, which initializes a new
DigitalOcean database automatically. Existing databases keep their data; the
API also adds the nullable project and borehole references to older
`core_segment` tables. Back up `mysql_data` before upgrading a deployed system.

The common lithology vocabulary is stored in the additive `lithology_class`
table. The API creates this table and inserts any missing default classes at
startup; the review UI loads choices from `GET /api/lithology-classes`. The
training queue uses its own additive `training_job` table, which the API also
creates on startup.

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
