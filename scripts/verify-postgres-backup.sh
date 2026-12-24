#!/usr/bin/env bash
set -euo pipefail
umask 077

if [[ $# -ne 2 || ! -f "$1" || ! -f "$2" ]]; then
  echo "Usage: $0 backup.dump.age age-identity-file" >&2
  exit 2
fi
archive="$1"
identity="$2"
command -v age >/dev/null
container=""
cleanup() {
  if [[ -n "$container" ]]; then
    docker rm -fv "$container" >/dev/null
  fi
}
trap cleanup EXIT

# This database has no published ports, network access or persistent volume.
# Trust authentication is acceptable only within this disposable container.
container="$(docker run --pull=never --detach --network none \
  --tmpfs /var/lib/postgresql/data:rw \
  -e POSTGRES_HOST_AUTH_METHOD=trust -e POSTGRES_USER=universal_os \
  -e POSTGRES_DB=universal_os postgres:16-alpine)"
ready=false
for _ in $(seq 1 60); do
  if docker exec "$container" pg_isready -h 127.0.0.1 -U universal_os -d universal_os >/dev/null 2>&1; then
    ready=true
    break
  fi
  sleep 1
done
if [[ "$ready" != true ]]; then
  echo "Disposable PostgreSQL did not become ready." >&2
  exit 1
fi

age --decrypt --identity "$identity" "$archive" |
  docker exec -i "$container" pg_restore --exit-on-error --single-transaction \
    --no-owner --no-acl -U universal_os -d universal_os
docker exec "$container" psql -X -v ON_ERROR_STOP=1 -U universal_os -d universal_os -Atc \
  "SELECT 'schema_revision=' || version_num FROM alembic_version; SELECT count(*) FROM tenants; SELECT count(*) FROM fabrication_work_orders;" >/dev/null
revision="$(docker exec "$container" psql -X -v ON_ERROR_STOP=1 -U universal_os -d universal_os -Atc 'SELECT version_num FROM alembic_version ORDER BY version_num;')"
[[ -n "$revision" ]]
printf 'Restored schema revision: %s\n' "$revision"
echo "Disposable restore verification passed."
