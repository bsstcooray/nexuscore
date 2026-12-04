#!/usr/bin/env bash
# Point-in-time recovery drill:  restore a base backup + replay archived WAL up to a chosen timestamp.
#   ./ops/restore_pitr.sh /backups/base/20261129_101500 "2026-11-29 10:42:00+05:30" /var/lib/postgresql/restore
# Then start PostgreSQL on the restored directory; it stops replaying at the target time and promotes.
set -euo pipefail
BASE="${1:?base backup directory}"; TARGET="${2:?recovery_target_time}"; OUT="${3:?empty directory to restore into}"
WAL="${WAL_ARCHIVE_DIR:-/backups/wal}"
mkdir -p "$OUT"; chmod 700 "$OUT"
tar -xzf "$BASE/base.tar.gz" -C "$OUT"
[ -f "$BASE/pg_wal.tar.gz" ] && tar -xzf "$BASE/pg_wal.tar.gz" -C "$OUT/pg_wal"
cat >> "$OUT/postgresql.auto.conf" <<CONF
restore_command = 'cp $WAL/%f %p'
recovery_target_time = '$TARGET'
recovery_target_action = 'promote'
CONF
touch "$OUT/recovery.signal"
echo "ready. Start PostgreSQL with:  pg_ctl -D $OUT start   - it will recover to $TARGET and promote."
echo "Then run:  SELECT * FROM fn_verify_audit_chain();   to prove the ledger is intact at that moment."
