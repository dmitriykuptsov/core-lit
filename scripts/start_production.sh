#!/usr/bin/env bash
set -euo pipefail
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

exec docker compose --env-file .env.production -f docker-compose.production.yml up -d --build --wait
