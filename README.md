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

## Provision a DigitalOcean Ubuntu droplet

Create an Ubuntu 22.04, 24.04, or 26.04 droplet with enough disk for the model
checkpoints and training data. Point the domain's DNS `A` record
`core-lit.stragebit.io` at the droplet's public IPv4 address. Allow inbound TCP
ports 22, 80, and 443 in the DigitalOcean firewall (and UDP 443 if you want
HTTP/3).

From your local checkout, copy the setup script to the droplet and run it over
SSH:

```sh
scp scripts/setup_docker_droplet.sh <ssh-user>@<droplet-ip>:/tmp/
ssh <ssh-user>@<droplet-ip> 'sudo bash /tmp/setup_docker_droplet.sh'
```

The script installs Git, Docker Engine, Buildx, and the Compose plugin from
Docker's official Ubuntu package repository. Clone the application, create the
production environment file, and set two different long random hexadecimal
passwords:

```sh
git clone <your-corelit-repository-url>
cd core-lit
cp .env.production.example .env.production
nano .env.production
```

Before starting the stack, replace the Caddy password hash in
`.env.production`. Generate it with:

```sh
docker run --rm -it caddy:2-alpine caddy hash-password
```

It reads the password without echoing it. Paste the output as a single-quoted
`CADDY_BASIC_AUTH_HASH` value. Caddy's HTTP Basic Auth protects the UI and API
with one login while the app's own account system is not available. Then start
the stack:

```sh
docker compose --env-file .env.production -f docker-compose.production.yml up -d --build
```

The frontend and API are served behind Caddy. Caddy requests and renews the
domain's HTTPS certificate automatically; plain HTTP at
`http://core-lit.stragebit.io` redirects to HTTPS. DNS must already resolve to
the droplet and ports 80/443 must be reachable before Caddy can issue the
certificate. MySQL and Redis are private to the Docker network. Uploaded images,
training datasets, checkpoints, database data, and Caddy certificates are kept
in persistent volumes or the `training_data/` and `model_weights/` folders.

Check service startup and logs with:

```sh
docker compose --env-file .env.production -f docker-compose.production.yml ps
docker compose --env-file .env.production -f docker-compose.production.yml logs -f api caddy
```

Python, OCR, and model dependencies are installed in the application image
during its build.

`model_weights/` is excluded from Git. If you already have trained checkpoints,
copy them from your workstation to the droplet's `core-lit/model_weights/`
folder before starting the stack. Otherwise, train a model from the UI after
installing its dataset ZIP.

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
