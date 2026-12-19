"""Versioned model artifact storage and active-checkpoint publishing."""

import fcntl
import os
import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path


MODEL_TYPES = {"core_segmentation", "lithology"}


def model_root():
    return Path(os.getenv("MODEL_DIR", "/models")).resolve()


def registry_root():
    return model_root() / "registry"


def deployment_path(model_type):
    if model_type == "core_segmentation":
        return Path(os.getenv("CORE_SEGMENTATION_MODEL", str(model_root() / "best.pt")))
    if model_type == "lithology":
        return Path(os.getenv("LITHOLOGY_MODEL", str(model_root() / "lithology-dcid35.pt")))
    raise ValueError(f"Unsupported model type: {model_type}")


@contextmanager
def registry_lock():
    root = model_root()
    root.mkdir(parents=True, exist_ok=True)
    lock_path = root / ".model-registry.lock"
    with lock_path.open("a+") as lock_file:
        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def store_checkpoint(source, artifact_id):
    source = Path(source)
    if not source.is_file():
        raise FileNotFoundError(f"Model checkpoint not found: {source}")
    destination = registry_root() / artifact_id / "model.pt"
    destination.parent.mkdir(parents=True, exist_ok=False)
    temporary = destination.with_name(f".{destination.name}.{artifact_id}.tmp")
    try:
        shutil.copy2(source, temporary)
        os.replace(temporary, destination)
    except Exception:
        temporary.unlink(missing_ok=True)
        shutil.rmtree(destination.parent, ignore_errors=True)
        raise
    return destination


def publish_active_checkpoint(source, model_type):
    source = Path(source)
    if not source.is_file():
        raise FileNotFoundError(f"Model checkpoint not found: {source}")
    destination = deployment_path(model_type)
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{destination.name}.", suffix=".tmp", dir=destination.parent)
    os.close(descriptor)
    temporary = Path(temporary_name)
    try:
        shutil.copyfile(source, temporary)
        # Inference caches key models by the deployment file's modification time.
        os.utime(temporary, None)
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
    return destination


def resolve_managed_path(path):
    """Resolve a database path and ensure it points inside the artifact store."""
    resolved = Path(path).resolve()
    root = registry_root().resolve()
    if not resolved.is_relative_to(root) or not resolved.is_file():
        raise ValueError("The registered model checkpoint is missing or outside the model registry.")
    return resolved


def remove_artifact_files(path):
    resolved = Path(path).resolve()
    root = registry_root().resolve()
    if not resolved.is_relative_to(root):
        raise ValueError("The registered model checkpoint is outside the model registry.")
    if resolved.parent.exists():
        shutil.rmtree(resolved.parent)
