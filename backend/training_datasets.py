"""Readiness checks for the two supported, locally mounted training datasets."""

from pathlib import Path, PurePosixPath

import yaml


IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".webp"}
DATASETS = {
    "core_runs": {
        "model_type": "core_segmentation",
        "name": "Core tray and run segmentation",
        "relative_path": Path("core_data"),
        "description": "YOLO segmentation labels for tray and core_run.",
    },
    "dcid_lithology": {
        "model_type": "lithology",
        "name": "DCID lithology classifier",
        "relative_path": Path("DCID-512-35"),
        "description": "Class folders containing labeled lithology images.",
    },
}


def _contained(path, root):
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _image_files(folder):
    return [path for path in folder.rglob("*") if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES]


def _segmentation_status(dataset_root, training_root):
    yaml_path = next((candidate for candidate in (dataset_root / "core_data.yaml", training_root / "core_data.yaml") if candidate.is_file()), dataset_root / "core_data.yaml")
    result = {"ready": False, "image_count": 0, "class_count": 0, "classes": [], "reason": "Dataset YAML not found."}
    if not yaml_path.is_file():
        return result
    try:
        config = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        result["reason"] = f"Could not read core_data.yaml: {exc}"
        return result
    if not isinstance(config, dict):
        result["reason"] = "core_data.yaml must contain a mapping of dataset settings."
        return result

    names = config.get("names", [])
    if isinstance(names, dict):
        try:
            names = [names[key] for key in sorted(names, key=lambda key: int(key))]
        except (TypeError, ValueError):
            names = list(names.values())
    result["classes"] = names if isinstance(names, list) else []
    result["class_count"] = len(result["classes"])
    if result["classes"] != ["tray", "core_run"]:
        result["reason"] = "Classes must be ordered exactly as tray, core_run."
        return result

    safe_root = training_root.resolve()
    configured_path = config.get("path")
    if configured_path is not None and not isinstance(configured_path, str):
        result["reason"] = "The dataset path in core_data.yaml must be a string."
        return result
    if configured_path and "\\" in configured_path:
        configured_root = yaml_path.parent
    else:
        configured_root = Path(configured_path or yaml_path.parent)
    if configured_path and len(configured_path) > 2 and configured_path[1] == ":":
        configured_root = yaml_path.parent
    if not configured_root.is_absolute():
        configured_root = yaml_path.parent / configured_root
    configured_root = configured_root.resolve()
    # Older Compose files mounted training_data directly at /data/core_data.
    # In that layout, preserve the dataset YAML's own folder as the data root.
    if not _contained(configured_root, safe_root):
        configured_root = yaml_path.parent.resolve()
    if not _contained(configured_root, safe_root):
        result["reason"] = "Dataset path must stay inside the mounted training_data folder."
        return result

    labeled_count = 0
    for split in ("train", "val"):
        image_value = config.get(split)
        if not isinstance(image_value, str) or not image_value.strip():
            result["reason"] = f"The {split} image folder is missing from core_data.yaml."
            return result
        portable_image_value = image_value.replace("\\", "/")
        image_parts = PurePosixPath(portable_image_value).parts
        windows_absolute = len(portable_image_value) > 2 and portable_image_value[1] == ":" and portable_image_value[2] == "/"
        if windows_absolute:
            image_component = next((index for index, part in enumerate(image_parts) if part == "images"), None)
            if image_component is None:
                result["reason"] = f"The {split} image folder is missing or outside training_data."
                return result
            image_dir = configured_root / Path(*image_parts[image_component:])
        else:
            image_dir = Path(portable_image_value)
        if not image_dir.is_absolute():
            image_dir = configured_root / image_dir
        image_dir = image_dir.resolve()
        if not _contained(image_dir, safe_root):
            parts = list(image_dir.parts)
            image_component = next((index for index, part in enumerate(parts) if part == "images"), None)
            if image_component is not None:
                image_dir = (configured_root / Path(*parts[image_component:])).resolve()
        if not _contained(image_dir, safe_root) or not image_dir.is_dir():
            result["reason"] = f"The {split} image folder is missing or outside training_data."
            return result
        images = _image_files(image_dir)
        if not images:
            result["reason"] = f"Add images to the {split} split."
            return result
        result["image_count"] += len(images)

        parts = list(image_dir.parts)
        image_component = next((index for index in range(len(parts) - 1, -1, -1) if parts[index] == "images"), None)
        if image_component is None:
            result["reason"] = f"The {split} path should use an images/<split> folder with matching labels."
            return result
        parts[image_component] = "labels"
        label_dir = Path(*parts)
        if not label_dir.is_dir():
            result["reason"] = f"Matching labels/{split} annotations are missing."
            return result
        label_files = [path for path in label_dir.rglob("*.txt") if path.is_file()]
        labeled_count += sum(1 for path in label_files if path.stat().st_size > 0)

    if labeled_count == 0:
        result["reason"] = "No polygon labels found. Add YOLO segmentation annotations before training."
        return result
    result.update(ready=True, reason="Ready to train.", annotation_count=labeled_count)
    return result


def _lithology_status(dataset_root):
    result = {"ready": False, "image_count": 0, "class_count": 0, "classes": [], "reason": "DCID-512-35 folder not found."}
    if not dataset_root.is_dir():
        return result
    train_root = next((dataset_root / name for name in ("train", "Training", "training") if (dataset_root / name).is_dir()), None)
    test_root = next((dataset_root / name for name in ("test", "Testing", "testing") if (dataset_root / name).is_dir()), None)
    class_root = train_root or dataset_root
    class_dirs = sorted((path for path in class_root.iterdir() if path.is_dir()), key=lambda path: path.name.lower())
    classes = [path.name for path in class_dirs if _image_files(path)]
    counts = {path.name: len(_image_files(path)) for path in class_dirs if path.name in classes}
    result["classes"] = classes
    result["class_count"] = len(classes)
    result["image_count"] = sum(counts.values())
    if len(classes) < 2:
        result["reason"] = "Add at least two class folders with labeled images."
        return result
    if any(counts[name] < 2 for name in classes):
        result["reason"] = "Each class needs at least two training images for a validation split."
        return result
    if test_root:
        test_classes = sorted((path.name for path in test_root.iterdir() if path.is_dir()), key=str.lower)
        if test_classes != sorted(classes, key=str.lower):
            result["reason"] = "Train and test folders must contain the same class folders."
            return result
        result["image_count"] += sum(len(_image_files(test_root / name)) for name in test_classes)
    result.update(ready=True, reason="Ready to train.")
    return result


def describe_datasets(training_root):
    """Return user-safe readiness summaries without exposing arbitrary paths."""
    root = Path(training_root).resolve()
    items = []
    for dataset_id, definition in DATASETS.items():
        dataset_root = (root / definition["relative_path"]).resolve()
        status = (
            _segmentation_status(dataset_root, root)
            if definition["model_type"] == "core_segmentation"
            else _lithology_status(dataset_root)
        )
        items.append({
            "id": dataset_id,
            "model_type": definition["model_type"],
            "name": definition["name"],
            "description": definition["description"],
            **status,
        })
    return items


def dataset_path(training_root, dataset_id, model_type):
    """Resolve only a known dataset identifier and reject model/type mismatches."""
    definition = DATASETS.get(dataset_id)
    if not definition or definition["model_type"] != model_type:
        raise ValueError("Select a supported training dataset for this model.")
    return Path(training_root).resolve() / definition["relative_path"]


def prepare_segmentation_yaml(training_root, output_path):
    """Copy the trusted dataset spec and normalize old absolute data paths."""
    root = Path(training_root).resolve()
    source = next((candidate for candidate in (root / "core_data" / "core_data.yaml", root / "core_data.yaml") if candidate.is_file()), None)
    if not source:
        raise FileNotFoundError("core_data.yaml was not found in training_data/core_data/ or training_data/.")
    config = yaml.safe_load(source.read_text(encoding="utf-8")) or {}
    if not isinstance(config, dict):
        raise ValueError("core_data.yaml must contain a mapping of dataset settings.")
    configured_path = config.get("path")
    if configured_path and ("\\" in configured_path or (len(configured_path) > 2 and configured_path[1] == ":")):
        configured_path = None
    data_root = Path(configured_path or source.parent)
    if not data_root.is_absolute():
        data_root = source.parent / data_root
    data_root = data_root.resolve()
    if not _contained(data_root, root):
        data_root = source.parent.resolve()
    for split in ("train", "val"):
        raw_candidate = str(config[split]).replace("\\", "/")
        candidate = Path(raw_candidate)
        windows_absolute = len(raw_candidate) > 2 and raw_candidate[1] == ":" and raw_candidate[2] == "/"
        if windows_absolute:
            parts = PurePosixPath(raw_candidate).parts
            image_component = next((index for index, part in enumerate(parts) if part == "images"), None)
            if image_component is None:
                raise ValueError(f"The {split} image path must be inside training_data.")
            config[split] = str(Path(*parts[image_component:]))
            continue
        if candidate.is_absolute() and not _contained(candidate.resolve(), root):
            parts = list(candidate.parts)
            image_component = next((index for index, part in enumerate(parts) if part == "images"), None)
            if image_component is None:
                raise ValueError(f"The {split} image path must be inside training_data.")
            config[split] = str(Path(*parts[image_component:]))
        elif candidate.is_absolute():
            try:
                config[split] = str(candidate.resolve().relative_to(data_root))
            except ValueError:
                config[split] = str(candidate.resolve())
    config["path"] = str(data_root)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")
    return output_path
