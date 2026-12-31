#!/usr/bin/env bash
# Nightly backup of the quote database. Keeps 30 days. Run by veltro-backup.timer as user veltro.
set -euo pipefail
DATA_DIR="${DATA_DIR:-/var/lib/veltro}"
[ -f "$DATA_DIR/veltro.db" ] || exit 0
sqlite3 -init /dev/null "$DATA_DIR/veltro.db" ".backup '$DATA_DIR/backups/veltro-$(date +%Y-%m-%d).db'"
find "$DATA_DIR/backups" -name 'veltro-*.db' -mtime +30 -delete
