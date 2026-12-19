"""Safe ZIP replacement for labeled model-training datasets."""

import fcntl
import os
import shutil
import stat
import tempfile
import zipfile
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

from training_datasets import describe_datasets


IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".webp"}
ALLOWED_SUFFIXES = IMAGE_SUFFIXES | {".txt", ".yaml", ".yml", ".json", ".csv", ".md", ".xml"}
MAX_ARCHIVE_FILES = 250_000
MAX_SINGLE_FILE_BYTES = 2 * 1024**3
DISK_RESERVE_BYTES = 256 * 1024**2


class DatasetArchiveError(ValueError):
    pass


@contextmanager
def import_lock(training_root):
    """Ensure only one API process installs a dataset archive at a time."""
    root = Path(training_root)
    root.mkdir(parents=True, exist_ok=True)
    lock_path = root / ".dataset-import.lock"
    with lock_path.open("a+") as lock_file:
        try:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise DatasetArchiveError("Another dataset import is already running. Please wait for it to finish.") from exc
        try:
            yield
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def _archive_relative_path(filename):
    if not filename or "\\" in filename or "\x00" in filename or ":" in filename:
        raise DatasetArchiveError("The ZIP contains an invalid file path.")
    while filename.startswith("./"):
        filename = filename[2:]
    if filename in {"", "."}:
        return None
    path = PurePosixPath(filename)
    if path.is_absolute() or any(part in {"..", "."} for part in filename.rstrip("/").split("/")):
        raise DatasetArchiveError("The ZIP contains a path that escapes the dataset folder.")
    if not path.parts:
        raise DatasetArchiveError("The ZIP contains an empty file path.")
    return Path(*path.parts)


def _ignored_path(relative_path):
    return any(part == "__MACOSX" for part in relative_path.parts) or relative_path.name in {".DS_Store", "Thumbs.db"}


def _validate_member(info, relative_path):
    if info.flag_bits & 1:
        raise DatasetArchiveError("Encrypted ZIP files are not supported.")
    mode = (info.external_attr >> 16) & 0o170000
    if mode == stat.S_IFLNK or mode not in {0, stat.S_IFREG, stat.S_IFDIR}:
        raise DatasetArchiveError("The ZIP contains a symbolic link or a non-regular file.")
    if info.is_dir():
        return
    if info.file_size > MAX_SINGLE_FILE_BYTES:
        raise DatasetArchiveError("A file in the ZIP is larger than the 2 GB per-file limit.")
    suffix = Path(relative_path.name).suffix.lower()
    if suffix not in ALLOWED_SUFFIXES and relative_path.name.upper() not in {"LICENSE", "README"}:
        raise DatasetArchiveError(f"Unsupported file type in dataset ZIP: {relative_path.name}")


def _extract_archive(archive, destination, max_unpacked_bytes):
    infos = archive.infolist()
    if not infos:
        raise DatasetArchiveError("The ZIP archive is empty.")
    if len(infos) > MAX_ARCHIVE_FILES:
        raise DatasetArchiveError(f"The ZIP contains more than {MAX_ARCHIVE_FILES:,} entries.")
    normalized = []
    seen = set()
    expected_unpacked = 0
    for info in infos:
        relative_path = _archive_relative_path(info.filename)
        if relative_path is None:
            continue
        if _ignored_path(relative_path):
            continue
        _validate_member(info, relative_path)
        key = relative_path.as_posix().rstrip("/")
        if key in seen:
            raise DatasetArchiveError(f"The ZIP contains duplicate paths: {key}")
        seen.add(key)
        if not info.is_dir():
            expected_unpacked += info.file_size
        normalized.append((info, relative_path))

    if expected_unpacked > max_unpacked_bytes:
        raise DatasetArchiveError(
            f"The extracted dataset exceeds the {max_unpacked_bytes / 1024**3:.1f} GB limit."
        )
    if shutil.disk_usage(destination).free < expected_unpacked + DISK_RESERVE_BYTES:
        raise DatasetArchiveError("There is not enough free disk space to unpack this dataset safely.")

    written_total = 0
    for info, relative_path in normalized:
        target = destination / relative_path
        if not target.resolve().is_relative_to(destination.resolve()):
            raise DatasetArchiveError("The ZIP contains a path that escapes the dataset folder.")
        if info.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        written_file = 0
        with archive.open(info, "r") as source, target.open("wb") as output:
            while True:
                chunk = source.read(1024 * 1024)
                if not chunk:
                    break
                written_file += len(chunk)
                written_total += len(chunk)
                if written_file > info.file_size or written_total > max_unpacked_bytes:
                    raise DatasetArchiveError("The ZIP expands beyond its declared size limit.")
                output.write(chunk)
        if written_file != info.file_size:
            raise DatasetArchiveError(f"A file in the ZIP is incomplete: {relative_path.as_posix()}")
    return len(normalized), expected_unpacked


def _strip_wrapper_folders(path):
    path = Path(path)
    wrapper_names = {"train", "training", "test", "testing", "images", "labels"}
    while True:
        children = list(path.iterdir())
        files = [item for item in children if item.is_file()]
        directories = [item for item in children if item.is_dir()]
        if files or len(directories) != 1:
            return path
        child = directories[0]
        if child.name.lower() in wrapper_names:
            return path
        if any(item.is_file() and item.suffix.lower() in IMAGE_SUFFIXES for item in child.iterdir()):
            return path
        path = child


def _candidate_dataset_root(extracted, model_type):
    base = _strip_wrapper_folders(extracted)
    if model_type == "core_segmentation":
        yaml_files = [path for path in base.rglob("core_data.yaml") if path.is_file()]
        if len(yaml_files) > 1:
            raise DatasetArchiveError("The ZIP must contain only one core_data.yaml dataset configuration.")
        if yaml_files:
            return yaml_files[0].parent
        candidates = [base, *(path for path in base.rglob("*") if path.is_dir())]
        candidates = [path for path in candidates if (path / "images").is_dir() or (path / "labels").is_dir()]
        if candidates:
            return min(candidates, key=lambda path: len(path.relative_to(base).parts))
        raise DatasetArchiveError("Core ZIP needs core_data.yaml or images/ and labels/ folders at its root.")

    named_roots = [path for path in base.rglob("DCID-512-35") if path.is_dir()]
    if named_roots:
        candidates = [*named_roots, base]
    else:
        candidates = [base, *(path for path in base.rglob("*") if path.is_dir())]
    best = max(candidates, key=lambda path: _lithology_root_score(path))
    if _lithology_root_score(best) == 0:
        raise DatasetArchiveError("Lithology ZIP needs class folders, optionally grouped under train/ and test/.")
    return best


def _lithology_root_score(path):
    path = Path(path)
    if path.name == "DCID-512-35":
        return 100_000 + sum(1 for item in path.rglob("*") if item.is_file() and item.suffix.lower() in IMAGE_SUFFIXES)
    roots = [next((path / name for name in ("train", "Training", "training") if (path / name).is_dir()), path)]
    class_dirs = [item for item in roots[0].iterdir() if item.is_dir()]
    return sum(
        1 for class_dir in class_dirs
        if any(item.is_file() and item.suffix.lower() in IMAGE_SUFFIXES for item in class_dir.rglob("*"))
    )


def _validate_core_labels(dataset):
    imported_images = [path for path in dataset.rglob("*") if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES]
    missing = []
    for image in imported_images:
        relative_parts = list(image.relative_to(dataset).parts)
        image_component = next((index for index in range(len(relative_parts) - 1, -1, -1) if relative_parts[index] == "images"), None)
        if image_component is None:
            missing.append(image.relative_to(dataset).as_posix())
            continue
        label_parts = relative_parts[:]
        label_parts[image_component] = "labels"
        label_parts[-1] = f"{Path(label_parts[-1]).stem}.txt"
        if not (dataset / Path(*label_parts)).is_file():
            missing.append(image.relative_to(dataset).as_posix())
            if len(missing) >= 5:
                break
    if missing:
        sample = ", ".join(missing)
        raise DatasetArchiveError(
            "Every core image needs a matching YOLO label file (empty files are valid negative examples). "
            f"Missing labels for: {sample}"
        )
    return len(imported_images)


def import_dataset_archive(upload, model_type, training_root, max_archive_bytes, max_unpacked_bytes, before_install=None):
    """Replace the selected dataset from a validated ZIP using an atomic directory swap."""
    if model_type not in {"core_segmentation", "lithology"}:
        raise DatasetArchiveError("Choose core segmentation or lithology before uploading a ZIP.")
    filename = (upload.filename or "").strip().lower()
    if not filename.endswith(".zip"):
        raise DatasetArchiveError("Choose a .zip archive.")
    root = Path(training_root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    stream = upload.stream
    try:
        stream.seek(0, os.SEEK_END)
        archive_bytes = stream.tell()
        stream.seek(0)
    except (OSError, AttributeError) as exc:
        raise DatasetArchiveError("The uploaded ZIP could not be read.") from exc
    if archive_bytes > max_archive_bytes:
        raise DatasetArchiveError(f"The ZIP is larger than the {max_archive_bytes / 1024**3:.1f} GB upload limit.")
    if not zipfile.is_zipfile(stream):
        stream.seek(0)
        raise DatasetArchiveError("The selected file is not a valid ZIP archive.")
    stream.seek(0)

    dataset_id = "core_data" if model_type == "core_segmentation" else "DCID-512-35"
    target = root / dataset_id
    if target.is_symlink():
        raise DatasetArchiveError("The destination dataset folder cannot be a symbolic link.")
    replacing_existing = target.exists()
    work = Path(tempfile.mkdtemp(prefix=".dataset-import-", dir=root))
    try:
        extracted = work / "extracted"
        extracted.mkdir()
        try:
            with zipfile.ZipFile(stream, "r") as archive:
                archive_entry_count, _ = _extract_archive(archive, extracted, max_unpacked_bytes)
        except (zipfile.BadZipFile, zipfile.LargeZipFile, RuntimeError) as exc:
            raise DatasetArchiveError("The ZIP archive is damaged or uses an unsupported compression method.") from exc
        source = _candidate_dataset_root(extracted, model_type)
        staged_root = work / "staged"
        staged_root.mkdir()
        staged_target = staged_root / dataset_id
        os.replace(source, staged_target)
        installed_file_count = sum(1 for path in staged_target.rglob("*") if path.is_file())
        if model_type == "core_segmentation":
            _validate_core_labels(staged_target)
        dataset_status = next(item for item in describe_datasets(staged_root) if item["model_type"] == model_type)
        if not dataset_status["ready"]:
            raise DatasetArchiveError(f"The uploaded dataset is not ready: {dataset_status['reason']}")
        if before_install and not before_install():
            raise DatasetArchiveError("Training started during this upload. Wait for training to finish, then retry the import.")

        backup = work / "previous-dataset"
        moved_old = False
        try:
            if target.exists():
                os.replace(target, backup)
                moved_old = True
            os.replace(staged_target, target)
        except Exception:
            if moved_old and backup.exists() and not target.exists():
                os.replace(backup, target)
            raise

        return {
            "dataset": dataset_id,
            "model_type": model_type,
            "replaced_existing": replacing_existing,
            "file_count": installed_file_count,
            "archive_entry_count": archive_entry_count,
            "image_count": dataset_status["image_count"],
            "class_count": dataset_status["class_count"],
        }
    finally:
        shutil.rmtree(work, ignore_errors=True)
