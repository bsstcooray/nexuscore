#!/usr/bin/env bash
# Logical backup (pg_dump custom format) + integrity check. Run nightly from cron / a scheduled task.
#   BACKUP_DATABASE_URL=postgresql://backup_user:***@host/nexuscore ./ops/backup.sh
set -euo pipefail
: "${BACKUP_DATABASE_URL:?set BACKUP_DATABASE_URL (a dedicated backup role, not the application role)}"
DIR="${BACKUP_DIR:-$(dirname "$0")/backups}"; mkdir -p "$DIR"
FILE="$DIR/nexuscore_$(date +%Y%m%d_%H%M%S).dump"
pg_dump --format=custom --no-owner --file="$FILE" "$BACKUP_DATABASE_URL"
pg_restore --list "$FILE" > /dev/null          # fails if the archive is corrupt
sha256sum "$FILE" > "$FILE.sha256" 2>/dev/null || shasum -a 256 "$FILE" > "$FILE.sha256"
echo "backup ok: $FILE ($(du -h "$FILE" | cut -f1))"
find "$DIR" -name 'nexuscore_*.dump*' -mtime +14 -delete      # keep 14 days
