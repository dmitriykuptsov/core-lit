#!/usr/bin/env bash
# Clear inference results on an existing production installation. Preview by default.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
if (( $# > 1 )) || [[ -n "${1:-}" && "$1" != --apply ]]; then
  echo "Usage: bash scripts/reset_results.sh [--apply]" >&2
  exit 2
fi

compose=(docker compose --env-file .env.production -f docker-compose.production.yml)
"${compose[@]}" exec -T -e CORELIT_INITIALIZE_STORAGE=0 api python reset_results.py
if [[ "${1:-}" != --apply ]]; then
  echo "Preview only. Use --apply to back up and clear results for ALL trays."
  exit 0
fi

umask 077
mkdir -p backups
backup="$(mktemp -d "backups/reset-$(date -u +%Y%m%d-%H%M%S)-XXXXXX")"
resume_services() {
  echo "Restarting the API and detection worker."
  "${compose[@]}" start --wait api worker
}
trap resume_services EXIT
"${compose[@]}" stop -t 120 api worker
echo "Backing up MySQL to $PWD/$backup"
"${compose[@]}" exec -T mysql sh -ec '
  export MYSQL_PWD="$MYSQL_ROOT_PASSWORD"
  exec mysqldump -uroot --single-transaction --quick --no-tablespaces --set-gtid-purged=OFF "$MYSQL_DATABASE"
' | gzip > "$backup/database.sql.gz.partial"
gzip -t "$backup/database.sql.gz.partial"
gzip -dc "$backup/database.sql.gz.partial" | grep 'CREATE TABLE `analysis`' >/dev/null
mv "$backup/database.sql.gz.partial" "$backup/database.sql.gz"

# The one-off worker has the same database and uploads mount, with startup writes disabled.
"${compose[@]}" run --rm -T --no-deps worker python reset_results.py --backup-name "${backup##*/}"
