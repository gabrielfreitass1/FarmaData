#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export COMPOSE_IGNORE_ORPHANS=1
export MSYS_NO_PATHCONV=1
mkdir -p docs/evidencias
exec > >(tee docs/evidencias/etl_reverso.txt) 2>&1

AIRFLOW="farmadata_airflow"
DATABASE="${FARMADATA_DB:-${POSTGRES_DB:-farmadata}}"
PERIODO="${PERIODO_ETL_REVERSO:-202006}"

echo "=== Teste ETL reverso — $(date -Is) ==="
echo "Banco: ${DATABASE} | período: ${PERIODO}"
docker exec "$AIRFLOW" python /opt/farmadata/scripts/test_etl_reverso.py "$PERIODO"
docker exec "$AIRFLOW" python /opt/farmadata/scripts/consumir_fiscalizacao.py "$PERIODO" --saida "/tmp/fiscalizacao_${PERIODO}.csv"
echo "Amostra gerada pelo consumidor:"
docker exec "$AIRFLOW" sh -lc "head -n 4 /tmp/fiscalizacao_${PERIODO}.csv"
echo "=== RESULTADO: equivalência semântica, idempotência e consumidor aprovados ✓ ==="
