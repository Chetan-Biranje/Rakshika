#!/usr/bin/env bash
set -euo pipefail
umask 077

: "${BACKUP_RECIPIENT:?Set BACKUP_RECIPIENT to the trusted age public recipient}"
if [[ ! "$BACKUP_RECIPIENT" =~ ^age1[0-9a-z]+$ ]]; then
  echo "Expected a native age public recipient." >&2
  exit 2
fi
command -v age >/dev/null
backup_dir="${BACKUP_DIR:-./backups}"
mkdir -p -- "$backup_dir"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
pending="$(mktemp "$backup_dir/.universal-os-$stamp.XXXXXXXX")"
trap 'rm -f -- "$pending"' EXIT

# Never write an unencrypted database dump to host storage.
docker compose exec -T postgres pg_dump -U universal_os -d universal_os -Fc |
  age --encrypt --recipient "$BACKUP_RECIPIENT" > "$pending"

# A hard link publishes the completed ciphertext without replacing an existing backup.
suffix="${pending##*.}"
file="$backup_dir/universal_os-$stamp-$suffix.dump.age"
ln -- "$pending" "$file"
printf '%s\n' "$file"
