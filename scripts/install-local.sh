#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
command -v docker >/dev/null
docker compose version >/dev/null
if [ ! -e .env ]; then
  command -v openssl >/dev/null
  db_secret="$(openssl rand -hex 32)"
  jwt_secret="$(openssl rand -hex 32)"
  (set -o noclobber; printf 'POSTGRES_PASSWORD=%s\nJWT_SECRET_KEY=%s\n' "$db_secret" "$jwt_secret" > .env)
  unset db_secret jwt_secret
fi
docker compose config --quiet
docker compose up -d postgres --wait
docker compose build api web
docker compose run --rm api alembic upgrade head
docker compose up -d api web --wait
printf 'Local console: http://127.0.0.1:8080\nFollow docs/production-deployment.md for first-admin bootstrap.\n'
