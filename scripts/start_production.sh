#!/usr/bin/env bash
set -euo pipefail

report() {
  printf '[%s UTC] %s\n' "$(date -u +%T)" "$*"
}

# Sample the host directly so a busy Docker daemon cannot block progress reports.
storage_paths=(/)
find_storage() {
  local root=/var/lib/docker
  if command -v timeout >/dev/null; then
    root="$(timeout -k 1 4 docker info --format '{{.DockerRootDir}}' 2>/dev/null)" || root=/var/lib/docker
  fi
  if [[ -d "$root" ]]; then storage_paths+=("$root"); fi
  if [[ -d /var/lib/containerd ]]; then storage_paths+=(/var/lib/containerd); fi
  report "Checking filesystems for ${storage_paths[*]}"
}

previous_sample=""
host_snapshot() {
  local disk sample stats="" daemon_cpu
  disk="$(df -Ph "${storage_paths[@]}" 2>/dev/null | awk '
    NR > 1 && !seen[$1]++ {
      printf " | %s free on %s (%s used)", $4, $NF, $5
      if ($5+0 >= 95) printf " [low disk space]"
    }
  ')" || disk=" | disk space unavailable"

  if [[ -r /proc/stat && -r /proc/meminfo && -r /proc/vmstat ]]; then
    daemon_cpu="$(ps -C dockerd,buildkitd,containerd -o times= 2>/dev/null |
      awk '{sum += $1} END {if (NR) printf "%.0f", sum}')" || daemon_cpu=""
    sample="$(awk -v last="$previous_sample" -v daemon="$daemon_cpu" '
      $1 == "cpu" {total = $2+$3+$4+$5+$6+$7+$8+$9; idle = $5; io = $6}
      $1 == "MemAvailable:" {ram = $2}
      $1 == "SwapTotal:" {swap = $2}
      $1 == "SwapFree:" {free_swap = $2}
      $1 == "pgpgout" {written = $2}
      END {
        # Keep the raw counters for the next sample. Host writes cover all workloads.
        printf "%.0f %.0f %.0f %.0f %s\n", total, idle, io, written, daemon
        split(last, prev)
        ticks = total - prev[1]
        if (last != "" && ticks > 0) {
          waiting = io - prev[3]
          busy = ticks - (idle - prev[2]) - waiting
          printf " | host CPU %.0f%%, I/O wait %.0f%%", 100*busy/ticks, 100*waiting/ticks
          printf " | host writes +%.1f MiB", (written-prev[4])/1024
          if (daemon != "" && prev[5] != "" && daemon >= prev[5])
            printf " | Docker CPU +%ds", daemon-prev[5]
        }
        printf " | RAM available %.0f MiB, swap used %.0f/%.0f MiB", ram/1024, (swap-free_swap)/1024, swap/1024
      }
    ' /proc/stat /proc/meminfo /proc/vmstat)" || sample=$'\n | host counters unavailable'
    previous_sample="${sample%%$'\n'*}"
    stats="${sample#*$'\n'}"
  fi
  report "$1$stats$disk"
}

case "${1:-}" in
  --monitor)
    report "Monitoring every 5s. Host writes cover all processes. Docker CPU sums dockerd, containerd and buildkitd."
    report "Counters show changes since the previous sample. Press Ctrl+C to stop monitoring."
    find_storage
    while true; do
      host_snapshot "Host monitor"
      sleep 5
    done
    ;;
  "") ;;
  *) echo "Usage: bash scripts/start_production.sh [--monitor]" >&2; exit 2 ;;
esac

cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [[ ! -e .env.production ]]; then
  read -r -s -p "Choose the web password for corelit-admin: " web_password
  printf '\n'
  read -r -s -p "Repeat the web password: " confirmation
  printf '\n'
  if [[ -z "$web_password" || "$web_password" != "$confirmation" ]]; then
    echo "Enter the same nonempty password twice." >&2
    exit 1
  fi

  password_hash="$(printf '%s' "$web_password" | docker run --rm -i caddy:2-alpine caddy hash-password)"
  unset web_password confirmation
  mysql_password="$(openssl rand -hex 32)"
  root_password="$(openssl rand -hex 32)"
  (
    umask 077
    set -C
    cat > .env.production <<EOF
MYSQL_DATABASE=corelit
MYSQL_USER=corelit_app
MYSQL_PASSWORD=$mysql_password
MYSQL_ROOT_PASSWORD=$root_password
CADDY_BASIC_AUTH_USER=corelit-admin
CADDY_BASIC_AUTH_HASH='$password_hash'
EOF
  )
  unset mysql_password root_password password_hash
  echo "Created .env.production. Keep it with your database backups."
fi

if grep -qE 'replace_with_a_|replace_this_with_a_real_caddy_password_hash' .env.production; then
  echo "Replace the example passwords and Caddy hash in .env.production before starting." >&2
  exit 1
fi

compose=(docker compose --ansi never --progress plain --env-file .env.production -f docker-compose.production.yml)
mkdir -p logs
log_file="$(mktemp "logs/deploy-$(date -u +%Y%m%d-%H%M%S)-XXXXXX")"
exec > >(tee -a "$log_file") 2>&1
report "Deployment log: $PWD/$log_file"

# Read Docker output in the foreground. A timed read keeps reporting during
# long exports and exits on EOF without leaving a background monitor running.
stream_progress() {
  local phase="$1" start=$SECONDS last=$SECONDS next=$((SECONDS + 15))
  local line remaining status export_start="" elapsed
  host_snapshot "$phase"
  # Older Bash releases return the same status for a timeout and EOF.
  if (( BASH_VERSINFO[0] < 4 )); then cat; return; fi
  while true; do
    remaining=$((next - SECONDS))
    if (( remaining <= 0 )); then
      elapsed="$((SECONDS - start))s elapsed"
      if [[ -n "$export_start" ]]; then
        elapsed="$elapsed, exporting layers for $((SECONDS - export_start))s"
      fi
      host_snapshot "$phase | $elapsed | last Docker output $((SECONDS - last))s ago"
      next=$((SECONDS + 15))
      continue
    fi
    if IFS= read -r -t "$remaining" line; then
      printf '%s\n' "$line"
      last=$SECONDS
      if [[ "$line" == *"exporting layers" && -z "$export_start" ]]; then
        export_start=$SECONDS
        report "Docker is packaging image layers. It may stay quiet until export finishes."
      elif [[ "$line" == *"exporting layers"*done* ]]; then
        export_start=""
      fi
    else
      status=$?
      if [[ -n "${line:-}" ]]; then printf '%s\n' "$line"; fi
      if (( status <= 128 )); then return 0; fi
    fi
  done
}

run_phase() {
  local phase="$1" start=$SECONDS status
  shift
  "$@" 2>&1 | stream_progress "$phase" || {
    status=$?
    report "$phase failed after $((SECONDS - start))s (exit $status). See $log_file"
    host_snapshot "Failure"
    return "$status"
  }
  report "$phase finished in $((SECONDS - start))s"
}

find_storage
report "Activity counters show changes since the previous sample. Docker CPU includes dockerd, containerd and buildkitd."
deployment_start=$SECONDS
run_phase "1/6 Validate production configuration" "${compose[@]}" config --quiet
run_phase "2/6 Start Caddy on ports 80 and 443" "${compose[@]}" up -d --no-build --no-deps caddy
run_phase "3/6 Build backend for the API and both workers" "${compose[@]}" build api
run_phase "4/6 Build frontend" "${compose[@]}" build frontend
run_phase "5/6 Start services and wait for health checks" "${compose[@]}" up -d --no-build --wait || {
  status=$?
  if command -v timeout >/dev/null; then
    timeout -k 1 8 "${compose[@]}" ps --all || true
  fi
  exit "$status"
}
run_phase "6/6 Verify Redis transport and training queue" bash scripts/training_queue.sh --check
report "Compose finished in $((SECONDS - deployment_start))s"
"${compose[@]}" ps --all
"${compose[@]}" images
