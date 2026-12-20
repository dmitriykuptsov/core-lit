#!/usr/bin/env bash
# Run from the production directory, either as a file or via SSH and bash -s.
set -euo pipefail

compose=(docker compose --env-file .env.production -f docker-compose.production.yml)
services=(api worker training-worker)
pin='kombu[redis]==5.6.2'
versions='from importlib.metadata import version
print(" ".join(f"{pkg}={version(pkg)}" for pkg in ("celery", "kombu", "redis")))'

check_queue() {
  local service failed=0
  for service in "${services[@]}"; do
    printf '%s  ' "$service"
    "${compose[@]}" exec -T "$service" python -c "$versions" || failed=1
  done
  # Exercise the actual Kombu transport. A redis-cli PING alone misses version errors.
  "${compose[@]}" exec -T api python - <<'PY'
import os
import time
from celery import Celery
from kombu.exceptions import VersionMismatch

app = Celery("corelit_check", broker=os.environ["CELERY_BROKER_URL"])
try:
    with app.connection_for_write(connect_timeout=4) as connection:
        connection.ensure_connection(max_retries=0)
        connection.channel()
except VersionMismatch as exc:
    raise SystemExit(f"{exc}\nRun bash scripts/training_queue.sh --repair for Celery 5.4.0.")
print("Kombu connected to Redis.")

for _ in range(10):
    inspector = app.control.inspect(timeout=1)
    queues = inspector.active_queues() or {}
    consumers = [node for node, items in queues.items() if any(q["name"] == "training" for q in items)]
    if consumers:
        tasks = inspector.registered() or {}
        for node in consumers:
            if "tasks.train_model" in tasks.get(node, []):
                print(f"Training queue ready on {node} (tasks.train_model).")
                raise SystemExit(0)
    time.sleep(1)
raise SystemExit("No worker confirmed tasks.train_model on the training queue. Check training-worker logs.")
PY
  return "$failed"
}

repair_queue() {
  local api image running installed req=backend/requirements.txt
  api=$("${compose[@]}" ps -q api)
  [[ -n "$api" ]] || { echo "No running CoreLit API in this directory." >&2; exit 1; }
  image=$(docker inspect --format '{{.Config.Image}}' "$api")
  [[ "$image" == corelit-backend:* && -f "$req" ]] || { echo "Unexpected backend image or directory." >&2; exit 1; }
  running=$(docker inspect --format '{{.Image}}' "$api")
  printf 'Running API (%s)  ' "${running:7:12}"
  "${compose[@]}" exec -T api python -c "$versions"
  if ! docker image inspect "$image" >/dev/null 2>&1; then
    echo "Restoring the missing local tag $image from the running API."
    docker image tag "$running" "$image"
  fi
  installed=$(docker run --rm --pull never --network none "$image" python -c "$versions")
  echo "Local $image  $installed"
  if [[ "$installed" != 'celery=5.4.0 '* ]] || ! grep -Fxq 'celery[redis]==5.4.0' "$req"; then
    echo "This repair applies only to CoreLit with Celery 5.4.0." >&2
    exit 1
  fi
  if ! grep -Fxq "$pin" "$req"; then
    if grep -Ei '^kombu([[:space:]]|\[|[=><!~]|$)' "$req"; then
      echo "Review the existing Kombu requirement before changing it." >&2
      exit 1
    fi
    printf '\n%s\n' "$pin" >> "$req"
    echo "Added $pin to $req for future builds."
  fi
  if [[ "$installed" != *' kombu=5.6.2 '* ]]; then
    # Reuse the ML layers. Docker updates the tag only after the build succeeds.
    docker build --progress=plain --pull=false -t "$image" - <<EOF
FROM $image
RUN python -m pip install --no-cache-dir 'celery[redis]==5.4.0' '$pin' && python -m pip check
EOF
  fi
  "${compose[@]}" up -d --no-build --pull never --no-deps --wait --wait-timeout 180 "${services[@]}"
}

case "${1:---check}" in
  --check) ;;
  --repair) repair_queue </dev/null ;;
  *) echo "Usage: bash scripts/training_queue.sh [--check|--repair]" >&2; exit 2 ;;
esac
check_queue </dev/null
