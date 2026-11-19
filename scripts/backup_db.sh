#!/usr/bin/env bash
set -euo pipefail

# Uso: ./scripts/backup_db.sh
# En crontab (todos los días a las 03:00):
# 0 3 * * * /ruta/a/BotSpanish/scripts/backup_db.sh >> /ruta/a/BotSpanish/backups/backup.log 2>&1

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
BACKUP_DIR="$PROJECT_DIR/backups"
RETENTION_DAYS=14

mkdir -p "$BACKUP_DIR"

if [[ ! -f "$PROJECT_DIR/.env" ]]; then
  echo "[ERROR] No se encontró $PROJECT_DIR/.env"
  exit 1
fi

set -a
# shellcheck disable=SC1091
source "$PROJECT_DIR/.env"
set +a

TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
OUT_FILE="$BACKUP_DIR/botspanish_${TIMESTAMP}.dump"

PGPASSWORD="$DB_PASSWORD" pg_dump \
  -h "${DB_HOST:-localhost}" \
  -p "${DB_PORT:-5432}" \
  -U "$DB_USER" \
  -d "$DB_NAME" \
  -F c \
  -f "$OUT_FILE"

echo "[OK] Backup creado: $OUT_FILE ($(du -h "$OUT_FILE" | cut -f1))"

# Rotar backups más antiguos de RETENTION_DAYS días
find "$BACKUP_DIR" -name "botspanish_*.dump" -type f -mtime +"$RETENTION_DAYS" -delete
