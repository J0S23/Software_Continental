#!/usr/bin/env bash
set -euo pipefail
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")"
umask 077

compose() { docker compose -f docker-compose.prod.yml "$@"; }
fecha=$(date +%Y-%m-%d_%H%M)
mkdir -p copias

compose exec -T postgres pg_dump -U continental -d continental -Fc > "copias/base_$fecha.dump.tmp"
mv "copias/base_$fecha.dump.tmp" "copias/base_$fecha.dump"

compose exec -T app tar -czf - -C /app adjuntos > "copias/adjuntos_$fecha.tar.gz.tmp"
mv "copias/adjuntos_$fecha.tar.gz.tmp" "copias/adjuntos_$fecha.tar.gz"

find copias -type f \( -name 'base_*' -o -name 'adjuntos_*' \) -mtime +14 -delete
echo "Copia terminada: $fecha"