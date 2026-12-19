# DCID lithology classifier

CoreLit can fine-tune a ResNet-50 image classifier on the DCID-35 512-pixel
image set and run it on each extracted core run. The classifier samples
overlapping square tiles along a run and averages their class probabilities;
it returns the top three classes for review. These are image-level predictions,
not automatically interpreted depth intervals.

## Dataset and license

Use the original `DCID-512-35` image set. It has 35 classes with 1,000 images
per class, split into 800 training and 200 test images. The archive also
contains other resolutions, the 7-class variant, and noise variants; those
should not be mixed into the 35-class evaluation because they can contain
resized or augmented versions of the same source images.

DCID is distributed under CC BY-NC 4.0. Keep attribution and the license with
the dataset and any derived weights, and use the resulting model only for
noncommercial work. See the [dataset card](https://huggingface.co/datasets/168sir/drill-core-image-dataset)
and [project repository](https://github.com/JiayuLi1120/drill-core-image-dataset)
for attribution and citation details.

## Download and prepare

From the project root, create the host Python environment and install the
classifier and dataset download dependencies:

```bash
python3 -m venv backend/.venv
source backend/.venv/bin/activate
python -m pip install --upgrade pip
python -m pip install torch torchvision Pillow huggingface_hub
```

Then download the archive and extract it:

```bash
hf download 168sir/drill-core-image-dataset DCID.zip \
  --repo-type dataset --local-dir training_data
unzip training_data/DCID.zip -d training_data
```

Place the original 512-pixel, 35-class folder here:

```text
training_data/DCID-512-35/
```

The trainer accepts either `train/<class>/*` and `test/<class>/*` directories,
or class directories directly under `DCID-512-35/`. Keep the dataset out of
Git; `training_data/` is ignored.

## Train on the host

With that environment active, run the trainer from `backend/`, pointing it at
the dataset and output path in the project root. PyTorch will use CUDA when
available, Apple MPS on supported Macs, or CPU otherwise.

```bash
cd backend
python -m vision.train_lithology ../training_data/DCID-512-35 \
  --output ../model_weights/lithology-dcid35.pt \
  --epochs 15 --batch 4 --workers 0
```

Use `--device mps` on a supported Apple Silicon Mac, `--device cuda` on an
NVIDIA machine, or `--device cpu` to force CPU training. If omitted, the
trainer selects CUDA, then MPS, then CPU. Start with batch size 4; increase it
if memory allows. The trainer prints setup details, progress every 25 batches,
validation progress, and estimated time remaining. It saves the best checkpoint
after each completed validation epoch to `model_weights/lithology-dcid35.pt`,
so an interruption after an epoch does not discard completed work. The
repository-provided test split is used only for the final reported test
accuracy. Training may download the
ImageNet ResNet-50 initialization the first time it runs. If that download is
unavailable, the script logs a warning and trains from random initialization.

The output folder is mounted into Docker as `/models`. After training, start
or restart the API and worker so they load the checkpoint:

```bash
cd ..
docker compose up -d --force-recreate api worker
```

In an analysis, select **Classify lithology** after core runs have been
detected. Predictions appear on each run card with the top three class
probabilities. The model is a starting point: validate on CoreLit photos and
use reviewed predictions to build a site-specific training set before relying
on it.
