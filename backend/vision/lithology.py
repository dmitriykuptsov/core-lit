"""DCID-trained lithology classification for extracted core runs."""

import os
import time
import warnings
from pathlib import Path

from PIL import Image

_MODEL_CACHE = {}


def _load_model(model_path):
    import torch
    from torchvision import models, transforms

    model_path = Path(model_path)
    if not model_path.is_file():
        raise FileNotFoundError(
            f"Не найдены веса классификатора литологии: {model_path}. Обучите классификатор DCID "
            "командой `python -m vision.train_lithology`."
        )
    cache_key = (str(model_path), model_path.stat().st_mtime_ns)
    if cache_key not in _MODEL_CACHE:
        checkpoint = torch.load(model_path, map_location="cpu", weights_only=True)
        classes = checkpoint["classes"]
        model = models.resnet50(weights=None)
        model.fc = torch.nn.Linear(model.fc.in_features, len(classes))
        model.load_state_dict(checkpoint["state_dict"])
        model.eval()
        _MODEL_CACHE[cache_key] = (
            model,
            classes,
            transforms.Compose([
                transforms.Resize(256),
                transforms.CenterCrop(224),
                transforms.ToTensor(),
                transforms.Normalize(mean=(0.485, 0.456, 0.406), std=(0.229, 0.224, 0.225)),
            ]),
        )
    return _MODEL_CACHE[cache_key]


def classify_core_image(image_path, model_path=None, top_k=3):
    """Classify overlapping windows and return depth-order tiles plus a run summary."""
    import torch

    model_path = model_path or os.getenv("LITHOLOGY_MODEL", "/models/lithology-dcid35.pt")
    model, classes, transform = _load_model(model_path)
    with Image.open(image_path) as source:
        image = source.convert("RGBA")
    background = Image.new("RGBA", image.size, (255, 255, 255, 255))
    background.alpha_composite(image)
    image = background.convert("RGB")
    # DCID consists of square texture patches. Sample overlapping square tiles
    # along the long axis of each extracted core run instead of stretching it.
    tile_size = max(1, min(image.size))
    stride = max(1, tile_size // 2)
    if image.width >= image.height:
        axis_size = image.width
        starts = list(range(0, max(1, axis_size - tile_size + 1), stride))
        starts.append(max(0, axis_size - tile_size))
        starts = sorted(set(starts))
        crops = [image.crop((left, 0, left + tile_size, tile_size)) for left in starts]
    else:
        axis_size = image.height
        starts = list(range(0, max(1, axis_size - tile_size + 1), stride))
        starts.append(max(0, axis_size - tile_size))
        starts = sorted(set(starts))
        crops = [image.crop((0, top, tile_size, top + tile_size)) for top in starts]
    tensors = torch.stack([transform(tile) for tile in crops])
    with torch.inference_mode():
        tile_probabilities = torch.cat([
            model(batch).softmax(dim=1)
            for batch in tensors.split(16)
        ])
    probabilities = tile_probabilities.mean(dim=0)
    count = min(max(1, int(top_k)), len(classes))
    scores, indices = probabilities.topk(count)
    summary = [
        {"lithology": classes[index], "confidence": round(float(score), 5)}
        for score, index in zip(scores.tolist(), indices.tolist())
    ]
    centers = [(start + tile_size / 2) / axis_size for start in starts]
    boundaries = [0.0]
    boundaries.extend((left + right) / 2 for left, right in zip(centers, centers[1:]))
    boundaries.append(1.0)
    tile_results = []
    for index, tile_prob in enumerate(tile_probabilities):
        tile_scores, tile_indices = tile_prob.topk(count)
        tile_results.append({
            "position_from": round(boundaries[index], 6),
            "position_to": round(boundaries[index + 1], 6),
            "predictions": [
                {"lithology": classes[class_id], "confidence": round(float(score), 5)}
                for score, class_id in zip(tile_scores.tolist(), tile_indices.tolist())
            ],
        })
    return {"predictions": summary, "tiles": tile_results, "axis": "horizontal" if image.width >= image.height else "vertical"}


def make_lithology_bands(tile_results):
    """Merge consecutive tile winners into normalized lithology intervals."""
    bands = []
    for tile in tile_results:
        candidates = tile.get("predictions") or []
        if not candidates:
            continue
        winner = candidates[0]
        label = winner["lithology"]
        if bands and bands[-1]["lithology"] == label:
            band = bands[-1]
            band["position_to"] = tile["position_to"]
            band["_confidence_sum"] += float(winner["confidence"])
            band["_count"] += 1
            band["confidence"] = round(band["_confidence_sum"] / band["_count"], 5)
        else:
            bands.append({
                "position_from": tile["position_from"],
                "position_to": tile["position_to"],
                "lithology": label,
                "confidence": float(winner["confidence"]),
                "_confidence_sum": float(winner["confidence"]),
                "_count": 1,
            })
    for band in bands:
        band.pop("_confidence_sum", None)
        band.pop("_count", None)
    return bands


def intervals_for_depth(bands, depth_from, depth_to):
    """Convert normalized model bands into editable meter-depth interval records."""
    span = float(depth_to) - float(depth_from)
    if depth_from < 0 or span <= 0:
        return []
    from lithology_catalog import LITHOLOGY_RU

    intervals = []
    for order, band in enumerate(bands):
        start = float(depth_from) + span * float(band["position_from"])
        end = float(depth_from) + span * float(band["position_to"])
        label = str(band["lithology"])
        display_label = LITHOLOGY_RU.get(label, label)
        predicted_description = f"Классификатор изображений DCID-35 определил этот интервал как «{display_label}»."
        intervals.append({
            "sort_order": order,
            "depth_from": round(start, 4),
            "depth_to": round(end, 4),
            "predicted_depth_from": round(start, 4),
            "predicted_depth_to": round(end, 4),
            "predicted_lithology": label,
            "lithology": label,
            "predicted_description": predicted_description,
            "description": f"{predicted_description} Проверьте визуальные признаки и при необходимости отредактируйте описание.",
            "confidence": float(band["confidence"]),
            "corrected": False,
        })
    return intervals


def train_classifier(dataset_root, output_path, epochs=15, batch_size=32, image_size=224, workers=2, device=None, progress_callback=None, initial_checkpoint=None):
    """Fine-tune ResNet-50 using DCID's class-folder layout."""
    import torch
    from torch import nn
    from torch.utils.data import DataLoader
    from torchvision import datasets, models, transforms

    root = Path(dataset_root)
    train_root = next((candidate for candidate in (root / "train", root / "Training", root / "training") if candidate.is_dir()), None)
    test_root = next((candidate for candidate in (root / "test", root / "Testing", root / "testing") if candidate.is_dir()), None)
    transform_train = transforms.Compose([
        transforms.Resize((image_size, image_size)),
        transforms.RandomHorizontalFlip(),
        transforms.RandomVerticalFlip(),
        transforms.RandomRotation(15),
        transforms.ColorJitter(brightness=0.15, contrast=0.15, saturation=0.12),
        transforms.ToTensor(),
        transforms.Normalize(mean=(0.485, 0.456, 0.406), std=(0.229, 0.224, 0.225)),
    ])
    transform_eval = transforms.Compose([
        transforms.Resize((image_size, image_size)),
        transforms.ToTensor(),
        transforms.Normalize(mean=(0.485, 0.456, 0.406), std=(0.229, 0.224, 0.225)),
    ])
    if train_root:
        train_data = datasets.ImageFolder(train_root, transform=transform_train)
        classes = train_data.classes
        if test_root:
            test_data = datasets.ImageFolder(test_root, transform=transform_eval)
            if test_data.classes != classes:
                raise ValueError("DCID train and test folders have different class directories.")
            val_data = datasets.ImageFolder(train_root, transform=transform_eval)
            train_data, val_data = _stratified_split_with_eval(train_data, val_data, torch)
        else:
            val_data = datasets.ImageFolder(train_root, transform=transform_eval)
            train_data, val_data = _stratified_split_with_eval(train_data, val_data, torch)
            test_data = None
    else:
        # ImageFolder over DCID-512-35 often has class folders at the dataset root.
        all_data = datasets.ImageFolder(root, transform=transform_train)
        classes = all_data.classes
        eval_data = datasets.ImageFolder(root, transform=transform_eval)
        train_data, val_data = _stratified_split_with_eval(all_data, eval_data, torch)
        test_data = None

    resolved_device = device or ("cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu")
    train_loader = DataLoader(train_data, batch_size=batch_size, shuffle=True, num_workers=workers)
    val_loader = DataLoader(val_data, batch_size=batch_size, shuffle=False, num_workers=workers)
    test_loader = DataLoader(test_data, batch_size=batch_size, shuffle=False, num_workers=workers) if test_data else None

    print(
        f"DCID classifier setup: dataset={root.resolve()} classes={len(classes)} "
        f"train={len(train_data):,} validation={len(val_data):,} "
        f"test={len(test_data) if test_data else 0:,} batch={batch_size} "
        f"image_size={image_size} device={resolved_device} workers={workers}",
        flush=True,
    )
    initial_state = None
    if initial_checkpoint and Path(initial_checkpoint).is_file():
        try:
            previous = torch.load(initial_checkpoint, map_location="cpu", weights_only=True)
            if previous.get("classes") == classes and isinstance(previous.get("state_dict"), dict):
                initial_state = previous["state_dict"]
                print(f"Continuing from active lithology model: {initial_checkpoint}", flush=True)
            else:
                print("Active lithology model classes differ from this dataset; using ImageNet initialization.", flush=True)
        except Exception as exc:
            warnings.warn(f"Could not load active lithology checkpoint ({exc}); using ImageNet initialization.", stacklevel=2)
    if initial_state is not None:
        model = models.resnet50(weights=None)
    else:
        print("Loading ResNet-50 ImageNet initialization (may download weights on first run)…", flush=True)
        try:
            model = models.resnet50(weights=models.ResNet50_Weights.DEFAULT)
        except Exception as exc:
            # Remain trainable offline when ImageNet weights are not cached, but
            # make the lower-quality initialization visible in the training log.
            warnings.warn(f"Could not load ImageNet ResNet-50 weights ({exc}); training from random initialization.", stacklevel=2)
            model = models.resnet50(weights=None)
    model.fc = nn.Linear(model.fc.in_features, len(classes))
    if initial_state is not None:
        model.load_state_dict(initial_state)
    model.to(resolved_device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=2e-4, weight_decay=1e-4)
    criterion = nn.CrossEntropyLoss()
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    best_accuracy = -1.0
    best_state = None
    for epoch in range(epochs):
        epoch_started = time.perf_counter()
        print(f"Epoch {epoch + 1}/{epochs}: training {len(train_loader):,} batches…", flush=True)
        model.train()
        running_loss = 0.0
        for batch_index, (images, targets) in enumerate(train_loader, start=1):
            images, targets = images.to(resolved_device), targets.to(resolved_device)
            optimizer.zero_grad(set_to_none=True)
            loss = criterion(model(images), targets)
            loss.backward()
            optimizer.step()
            running_loss += loss.detach()
            if batch_index == 1 or batch_index % 25 == 0 or batch_index == len(train_loader):
                elapsed = time.perf_counter() - epoch_started
                batches_per_second = batch_index / max(elapsed, 1e-9)
                remaining_seconds = (len(train_loader) - batch_index) / max(batches_per_second, 1e-9)
                print(
                    f"  batch {batch_index:,}/{len(train_loader):,} "
                    f"({batch_index / len(train_loader):.0%}) "
                    f"loss={running_loss.item() / batch_index:.4f} "
                    f"elapsed={elapsed / 60:.1f}m eta={remaining_seconds / 60:.1f}m",
                    flush=True,
                )
                if progress_callback:
                    progress_callback({
                        "stage": "training",
                        "percent": round(min(99, ((epoch + batch_index / len(train_loader)) / epochs) * 100), 1),
                        "epoch": epoch + 1,
                        "epochs": epochs,
                        "batch": batch_index,
                        "batches": len(train_loader),
                    })
        print(f"Epoch {epoch + 1}/{epochs}: validating…", flush=True)
        if progress_callback:
            progress_callback({
                "stage": "validating",
                "percent": round(min(99, (epoch + 0.95) / epochs * 100), 1),
                "epoch": epoch + 1,
                "epochs": epochs,
            })
        accuracy = _accuracy(model, val_loader, resolved_device, torch, stage="validation")
        print(
            f"Epoch {epoch + 1}/{epochs}: validation_accuracy={accuracy:.4f} "
            f"duration={(time.perf_counter() - epoch_started) / 60:.1f}m",
            flush=True,
        )
        if progress_callback:
            progress_callback({
                "stage": "training",
                "percent": round(min(99, ((epoch + 1) / epochs) * 100), 1),
                "epoch": epoch + 1,
                "epochs": epochs,
                "message": f"Lithology epoch {epoch + 1}/{epochs}: validation accuracy {accuracy:.1%}.",
                "validation_accuracy": round(accuracy, 5),
            })
        if accuracy > best_accuracy:
            best_accuracy = accuracy
            best_state = {key: value.detach().cpu().clone() for key, value in model.state_dict().items()}
            torch.save({
                "state_dict": best_state,
                "classes": classes,
                "architecture": "resnet50",
                "input_size": image_size,
                "dataset": "DCID-512-35",
                "validation_accuracy": best_accuracy,
                "test_accuracy": None,
            }, output_path)
            print(f"  saved new best validation checkpoint: {output_path}", flush=True)
    model.load_state_dict(best_state)
    if test_loader:
        print("Evaluating the held-out DCID test split…", flush=True)
    test_accuracy = _accuracy(model, test_loader, resolved_device, torch, stage="test") if test_loader else None
    torch.save({
        "state_dict": best_state,
        "classes": classes,
        "architecture": "resnet50",
        "input_size": image_size,
        "dataset": "DCID-512-35",
        "validation_accuracy": best_accuracy,
        "test_accuracy": test_accuracy,
    }, output_path)
    print(f"saved {output_path}; validation_accuracy={best_accuracy:.4f}; test_accuracy={test_accuracy}", flush=True)
    return {
        "validation_accuracy": round(float(best_accuracy), 6),
        "test_accuracy": round(float(test_accuracy), 6) if test_accuracy is not None else None,
        "class_count": len(classes),
    }


def _stratified_split_with_eval(train_dataset, eval_dataset, torch):
    """Keep the repository's test set for final evaluation and split train for validation."""
    import random
    from torch.utils.data import Subset

    by_class = {}
    for index, (_, target) in enumerate(train_dataset.samples):
        by_class.setdefault(target, []).append(index)
    rng = random.Random(41)
    fit_indices, val_indices = [], []
    for indices in by_class.values():
        rng.shuffle(indices)
        if len(indices) < 2:
            fit_indices.extend(indices)
            continue
        split = max(1, int(len(indices) * 0.9))
        fit_indices.extend(indices[:split])
        val_indices.extend(indices[split:])
    if not val_indices:
        raise ValueError("Need at least two training images per class to create a validation set.")
    # Return separate dataset instances so validation never applies random augmentation.
    eval_train = type(train_dataset)(train_dataset.root, transform=eval_dataset.transform)
    return Subset(train_dataset, fit_indices), Subset(eval_train, val_indices)


def _accuracy(model, loader, device, torch, stage="evaluation"):
    model.eval()
    correct = total = 0
    with torch.inference_mode():
        for batch_index, (images, targets) in enumerate(loader, start=1):
            predictions = model(images.to(device)).argmax(dim=1).cpu()
            correct += int((predictions == targets).sum())
            total += len(targets)
            if batch_index == 1 or batch_index % 25 == 0 or batch_index == len(loader):
                print(
                    f"  {stage} batch {batch_index:,}/{len(loader):,} "
                    f"({batch_index / len(loader):.0%}) accuracy={correct / total:.4f}",
                    flush=True,
                )
    return correct / total if total else 0.0


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Train CoreLit lithology classifier on DCID image folders")
    parser.add_argument("dataset", help="Extracted DCID-512-35 folder, with class directories (optionally train/test)")
    parser.add_argument("--output", default="/models/lithology-dcid35.pt")
    parser.add_argument("--epochs", type=int, default=15)
    parser.add_argument("--batch", type=int, default=32)
    parser.add_argument("--imgsz", type=int, default=224)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--device", default=None)
    args = parser.parse_args()
    train_classifier(args.dataset, args.output, args.epochs, args.batch, args.imgsz, args.workers, args.device)


if __name__ == "__main__":
    main()
