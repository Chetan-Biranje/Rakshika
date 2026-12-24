#!/usr/bin/env bash
set -euo pipefail

# Run Universal OS PostgreSQL integration tests using a disposable local Docker container
# (zero paid services) or an already-configured local uos_integration_test database.

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${ROOT_DIR}"

PYTHON_BIN="${PYTHON_BIN:-}"
if [[ -z "${PYTHON_BIN}" ]]; then
  if [[ -x "${ROOT_DIR}/.venv/bin/python" ]]; then
    PYTHON_BIN="${ROOT_DIR}/.venv/bin/python"
  elif [[ -x "/home/shadex/Projects/Universal-OS/.venv/bin/python" ]]; then
    PYTHON_BIN="/home/shadex/Projects/Universal-OS/.venv/bin/python"
  else
    PYTHON_BIN="$(command -v python3)"
  fi
fi

CONTAINER_NAME="uos-postgres-test-$$"
PORT="${UOS_TEST_PG_PORT:-5432}"
DB_NAME="uos_integration_test"
DB_USER="${UOS_TEST_PG_USER:-uos_test}"
DB_PASS="${UOS_TEST_PG_PASSWORD:-uos_test}"
STARTED_CONTAINER=0

cleanup() {
  if [[ "${STARTED_CONTAINER}" -eq 1 ]]; then
    docker rm -f "${CONTAINER_NAME}" >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT

if [[ -z "${UNIVERSAL_OS_TEST_POSTGRES_URL:-}" ]]; then
  if ! command -v docker >/dev/null 2>&1; then
    echo "ERROR: Neither UNIVERSAL_OS_TEST_POSTGRES_URL nor docker is available." >&2
    exit 1
  fi
  if ! docker info >/dev/null 2>&1; then
    echo "ERROR: Docker daemon is not accessible/running." >&2
    echo "Start it with: sudo systemctl start docker (and ensure your user can access /var/run/docker.sock)" >&2
    exit 1
  fi

  echo "Starting disposable postgres:16-alpine container on 127.0.0.1:${PORT}..."
  docker run -d --rm \
    --name "${CONTAINER_NAME}" \
    -e "POSTGRES_USER=${DB_USER}" \
    -e "POSTGRES_PASSWORD=${DB_PASS}" \
    -e "POSTGRES_DB=${DB_NAME}" \
    -p "127.0.0.1:${PORT}:5432" \
    postgres:16-alpine >/dev/null
  STARTED_CONTAINER=1

  for _ in $(seq 1 30); do
    if docker exec "${CONTAINER_NAME}" pg_isready -U "${DB_USER}" -d "${DB_NAME}" >/dev/null 2>&1; then
      break
    fi
    sleep 1
  done

  if ! docker exec "${CONTAINER_NAME}" pg_isready -U "${DB_USER}" -d "${DB_NAME}" >/dev/null 2>&1; then
    echo "ERROR: PostgreSQL container did not become ready within 30s." >&2
    exit 1
  fi

  export UNIVERSAL_OS_TEST_POSTGRES_URL="postgresql+psycopg://${DB_USER}:${DB_PASS}@127.0.0.1:${PORT}/${DB_NAME}"
fi

export DATABASE_URL="${UNIVERSAL_OS_TEST_POSTGRES_URL}"

echo "Running PostgreSQL integration and migration test suites..."
PYTHONPATH=src:commercial/src "${PYTHON_BIN}" -m pytest -v \
  tests/test_postgres_queue_concurrency.py \
  tests/test_worker_postgres.py \
  tests/test_identity_postgres.py \
  tests/test_migration_states_postgres.py \
  tests/test_attendance_proof_postgres.py
