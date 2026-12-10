#!/usr/bin/env bash
set -euo pipefail
if [[ "${CONFIRM_RESTORE:-}" != "YES" ]]; then
  echo "Refusing restore. Set CONFIRM_RESTORE=YES after verifying the target database and backup."
  exit 2
fi
FILE="${1:-}"
if [[ -z "$FILE" || ! -f "$FILE" ]]; then
  echo "Usage: CONFIRM_RESTORE=YES $0 path/to/backup.dump"
  exit 2
fi
if [[ -f "$FILE.sha256" ]]; then
  sha256sum --check "$FILE.sha256"
else
  echo "No checksum file found; verify the backup independently before continuing."
  exit 2
fi
echo "Legacy plaintext restore only; this is NOT the encrypted backup verification path."
echo "This replaces objects in the Universal-OS database. Stop application writes first."
docker compose exec -T postgres pg_restore --clean --if-exists --exit-on-error --single-transaction --no-owner -U universal_os -d universal_os < "$FILE"
echo "Restore command completed. Run migrations and application verification before reopening traffic."
