#!/usr/bin/env bash
# Physical base backup for point-in-time recovery (needs a replication-capable role and WAL archiving ON).
#   docker compose exec db /ops/take_base_backup.sh
set -euo pipefail
DEST="${BASE_BACKUP_DIR:-/backups/base}/$(date +%Y%m%d_%H%M%S)"
mkdir -p "$DEST"
pg_basebackup -U "${POSTGRES_USER:-postgres}" -D "$DEST" -Ft -z -X stream -P
echo "base backup written to $DEST  (WAL archive: ${WAL_ARCHIVE_DIR:-/backups/wal})"
