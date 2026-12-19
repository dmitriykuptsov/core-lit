"""DCID-trained lithology classification for extracted core runs."""

import os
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
            f"Lithology weights are missing at {model_path}. Train the DCID classifier "
            "with `python -m vision.train_lithology`."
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
    """Return top class probabilities for one masked core-run crop."""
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
        starts = list(range(0, max(1, image.width - tile_size + 1), stride))
        starts.append(max(0, image.width - tile_size))
        tiles = [image.crop((left, 0, left + tile_size, tile_size)) for left in sorted(set(starts))]
    else:
        starts = list(range(0, max(1, image.height - tile_size + 1), stride))
        starts.append(max(0, image.height - tile_size))
        tiles = [image.crop((0, top, tile_size, top + tile_size)) for top in sorted(set(starts))]
    tensor = torch.stack([transform(tile) for tile in tiles])
    with torch.inference_mode():
        probabilities = model(tensor).softmax(dim=1).mean(dim=0)
    count = min(max(1, int(top_k)), len(classes))
    scores, indices = probabilities.topk(count)
    return [
        {"lithology": classes[index], "confidence": round(float(score), 5)}
        for score, index in zip(scores.tolist(), indices.tolist())
    ]


def train_classifier(dataset_root, output_path, epochs=15, batch_size=32, image_size=224, workers=2, device=None):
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

    try:
        model = models.resnet50(weights=models.ResNet50_Weights.DEFAULT)
    except Exception as exc:
        # Remain trainable offline when ImageNet weights are not cached, but
        # make the lower-quality initialization visible in the training log.
        warnings.warn(f"Could not load ImageNet ResNet-50 weights ({exc}); training from random initialization.")
        model = models.resnet50(weights=None)
    model.fc = nn.Linear(model.fc.in_features, len(classes))
    model.to(resolved_device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=2e-4, weight_decay=1e-4)
    criterion = nn.CrossEntropyLoss()
    best_accuracy = -1.0
    best_state = None
    for epoch in range(epochs):
        model.train()
        for images, targets in train_loader:
            images, targets = images.to(resolved_device), targets.to(resolved_device)
            optimizer.zero_grad(set_to_none=True)
            loss = criterion(model(images), targets)
            loss.backward()
            optimizer.step()
        accuracy = _accuracy(model, val_loader, resolved_device, torch)
        print(f"epoch {epoch + 1}/{epochs}: validation_accuracy={accuracy:.4f}", flush=True)
        if accuracy > best_accuracy:
            best_accuracy = accuracy
            best_state = {key: value.detach().cpu().clone() for key, value in model.state_dict().items()}
    model.load_state_dict(best_state)
    test_accuracy = _accuracy(model, test_loader, resolved_device, torch) if test_loader else None
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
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


def _accuracy(model, loader, device, torch):
    model.eval()
    correct = total = 0
    with torch.inference_mode():
        for images, targets in loader:
            predictions = model(images.to(device)).argmax(dim=1).cpu()
            correct += int((predictions == targets).sum())
            total += len(targets)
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
