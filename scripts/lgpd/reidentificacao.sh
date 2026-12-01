#!/usr/bin/env bash
# Mede o risco de reidentificação na base carregada (issue #47) e grava
# docs/evidencias/lgpd_reidentificacao.txt. Requer a carga, make modelo-dimensional e make lgpd-acesso.
# LGPD_DB escolhe outro banco; CSV aponta o CSV bruto usado no item [9] (opcional).
set -euo pipefail
cd "$(dirname "$0")/../.."
export COMPOSE_IGNORE_ORPHANS=1
PGU="${POSTGRES_USER:-postgres}"
PGD="${LGPD_DB:-${POSTGRES_DB:-farmadata}}"
CSV="${CSV:-tmp/EDA_Industrializados_202001.csv}"
if [ -z "$(docker compose exec -T db psql -U "$PGU" -d "$PGD" -tAc "SELECT 1 FROM venda_medicamento LIMIT 1")" ]; then
  echo "Banco $PGD sem vendas: nada a medir (a evidência existente foi mantida)."; exit 1
fi
mkdir -p docs/evidencias
exec > >(tee docs/evidencias/lgpd_reidentificacao.txt) 2>&1

echo "=== Reidentificação — base SNGPC real — $(date '+%Y-%m-%dT%H:%M:%S%z') ==="
docker compose exec -T db psql -U "$PGU" -d "$PGD" -q -f - < scripts/lgpd/reidentificacao.sql

echo "[9] O conselho do prescritor não é carregado no banco. E se fosse? ($(basename "$CSV"), CSV bruto)"
if [ -f "$CSV" ]; then
  LC_ALL=C awk -F';' -f scripts/lgpd/conselho.awk "$CSV"
else
  echo "   CSV ausente (descartado ou não baixado): medição pulada"
fi
