#!/usr/bin/env bash
# Aciona a mesma callable da DAG de produção numa DAG manual de uma task. Assim
# testa retries reais do scheduler sem refazer a fato dimensional de 68M linhas.
set -euo pipefail
cd "$(dirname "$0")"
export COMPOSE_IGNORE_ORPHANS=1
export MSYS_NO_PATHCONV=1
mkdir -p docs/evidencias
exec > >(tee docs/evidencias/etl_reverso_airflow.txt) 2>&1

AIRFLOW="farmadata_airflow"
METADB="farmadata_airflow_metadb"
DAG="farmadata_etl_reverso_retry_test"
TASK="publicar_fiscalizacao"
PERIODO="${PERIODO_ETL_REVERSO:-202006}"
RUN_ID="etl_reverso_retry_${PERIODO}_$(date -u +%Y%m%dT%H%M%S)"

echo "=== Retry real da publicação operacional — $(date -Is) ==="
echo "DAG de teste manual: ${DAG} | callable de produção | período real: ${PERIODO}"
docker exec "$AIRFLOW" airflow variables set farmadata_destino_falha_injetada "{\"falhas\":2,\"mes\":\"${PERIODO}\"}"
trap 'docker exec "$AIRFLOW" airflow variables delete farmadata_destino_falha_injetada >/dev/null 2>&1 || true' EXIT
docker exec "$AIRFLOW" airflow dags unpause "$DAG" >/dev/null
docker exec "$AIRFLOW" airflow dags trigger "$DAG" --run-id "$RUN_ID" --conf "{\"periodo\":\"${PERIODO}\"}"

inicio=$SECONDS
estado=""
tentativas=0
while (( SECONDS - inicio < 300 )); do
  linha="$(docker exec "$METADB" psql -U airflow -d airflow -tA -c \
    "SELECT coalesce(state,'') || '|' || try_number FROM task_instance WHERE dag_id='${DAG}' AND task_id='${TASK}' AND run_id='${RUN_ID}' ORDER BY map_index LIMIT 1" 2>/dev/null || true)"
  if [[ -n "$linha" ]]; then
    estado="${linha%%|*}"
    tentativas="${linha##*|}"
    echo "Estado observado: ${estado:-pendente} | tentativa: ${tentativas:-0}"
    [[ "$estado" == "success" || "$estado" == "failed" ]] && break
  fi
  sleep 5
done

LOG_DIR="/opt/airflow/logs/dag_id=${DAG}/run_id=${RUN_ID}/task_id=${TASK}"
FALHAS="$(docker exec "$AIRFLOW" sh -lc "grep -R -h -o 'tentativa [0-9][0-9]*/2' '$LOG_DIR' 2>/dev/null | sort -u | wc -l | tr -d ' '")"
echo "Falhas injetadas registradas: ${FALHAS}"
echo "Tentativas registradas no metadatabase: ${tentativas}"
docker exec "$AIRFLOW" sh -lc "grep -R -h -E '\[FALHA INJETADA DESTINO\]|\[ALERTA RETRY\]|Publicação operacional concluída' '$LOG_DIR' 2>/dev/null" || true
[[ "$estado" == "success" ]] || { echo "Task terminou em '${estado:-timeout}', esperado success."; exit 1; }
[[ "$tentativas" -ge 3 ]] || { echo "Esperava no mínimo 3 tentativas; foram ${tentativas}."; exit 1; }
[[ "$FALHAS" -ge 2 ]] || { echo "Esperava duas falhas registradas; encontrei ${FALHAS}."; exit 1; }
echo "=== RESULTADO: duas falhas simuladas, retries do scheduler e publicação concluída ✓ ==="
