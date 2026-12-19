#!/usr/bin/env bash
set -Eeuo pipefail

log() {
  printf '\n[corelit setup] %s\n' "$*"
}

fail() {
  printf '\n[corelit setup] ERROR: %s\n' "$*" >&2
  exit 1
}

if [[ "${EUID}" -ne 0 ]]; then
  command -v sudo >/dev/null 2>&1 || fail "Run this script as root or install sudo first."
  exec sudo -E bash "$0" "$@"
fi

[[ -r /etc/os-release ]] || fail "Cannot identify this Linux distribution."
# shellcheck disable=SC1091
source /etc/os-release

[[ "${ID:-}" == "ubuntu" ]] || fail "This script supports Ubuntu droplets. Detected: ${PRETTY_NAME:-unknown}."
case "${VERSION_ID:-}" in
  22.04|24.04|26.04) ;;
  *) fail "Supported Ubuntu versions are 22.04, 24.04, and 26.04. Detected: ${VERSION_ID:-unknown}." ;;
esac
CODENAME="${UBUNTU_CODENAME:-${VERSION_CODENAME:-}}"
[[ -n "$CODENAME" ]] || fail "Ubuntu release codename was not found in /etc/os-release."

ARCHITECTURE="$(dpkg --print-architecture)"
case "$ARCHITECTURE" in
  amd64|arm64) ;;
  *) fail "Unsupported architecture for this setup script: $ARCHITECTURE" ;;
esac

legacy_packages=(docker.io docker-compose docker-compose-v2 docker-doc podman-docker containerd runc)
installed_legacy=()
for package in "${legacy_packages[@]}"; do
  if dpkg-query -W -f='${db:Status-Status}' "$package" 2>/dev/null | grep -qx 'installed'; then
    installed_legacy+=("$package")
  fi
done
if ((${#installed_legacy[@]})); then
  fail "Conflicting Docker packages are installed: ${installed_legacy[*]}. Review Docker's migration instructions, remove them, then rerun this script."
fi

log "Installing Git and tools needed to configure Docker's official package repository."
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y ca-certificates curl git gnupg unzip

log "Adding Docker's official Ubuntu repository ($CODENAME, $ARCHITECTURE)."
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
chmod a+r /etc/apt/keyrings/docker.asc

cat > /etc/apt/sources.list.d/docker.sources <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: ${CODENAME}
Components: stable
Architectures: ${ARCHITECTURE}
Signed-By: /etc/apt/keyrings/docker.asc
EOF

apt-get update
log "Installing Docker Engine, Buildx, and Docker Compose."
apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
systemctl enable --now docker

TARGET_USER="${DOCKER_USER:-${SUDO_USER:-}}"
if [[ -n "$TARGET_USER" && "$TARGET_USER" != "root" ]]; then
  id "$TARGET_USER" >/dev/null 2>&1 || fail "Requested Docker user does not exist: $TARGET_USER"
  getent group docker >/dev/null 2>&1 || groupadd docker
  usermod -aG docker "$TARGET_USER"
  log "Added $TARGET_USER to the docker group. Log out and reconnect before using Docker without sudo."
else
  log "No non-root login user was detected; root can run Docker directly. Set DOCKER_USER=username to add another existing account."
fi

log "Installed versions:"
docker --version
docker compose version
docker buildx version

log "Setup complete. For DigitalOcean deployment, configure .env.production and run: docker compose --env-file .env.production -f docker-compose.production.yml up -d --build"
log "Docker group access is root-equivalent; only add trusted users to that group."
