#!/usr/bin/env bash
# Gera o catálogo estático do dbt (docs/catalogo/index.html) em banco temporário isolado
# e valida 100% de cobertura de descrições e exposures (gera docs/evidencias/catalogo_dbt.txt).
set -euo pipefail
cd "$(dirname "$0")/.."
export COMPOSE_IGNORE_ORPHANS=1
PGU="${POSTGRES_USER:-postgres}"
PGP="${POSTGRES_PASSWORD:-postgres}"
PGD="farmadata_catalogo_tmp"
C="farmadata_dbt_catalogo"

mkdir -p docs/catalogo docs/evidencias
exec > >(tee docs/evidencias/catalogo_dbt.txt) 2>&1

limpar() {
  docker rm -f "$C" >/dev/null 2>&1 || true
  docker compose exec -T db psql -U "$PGU" -d postgres -c \
    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='${PGD}' AND pid <> pg_backend_pid();" >/dev/null 2>&1 || true
  docker compose exec -T db psql -U "$PGU" -d postgres -c "DROP DATABASE IF EXISTS ${PGD};" >/dev/null 2>&1 || true
}
trap limpar EXIT

echo "=== Geração e validação do catálogo dbt — $(date '+%Y-%m-%dT%H:%M:%S%z') ==="
docker compose up -d --wait db
docker compose exec -T db psql -U "$PGU" -d postgres -c "DROP DATABASE IF EXISTS ${PGD};" >/dev/null
docker compose exec -T db psql -U "$PGU" -d postgres -c "CREATE DATABASE ${PGD};" >/dev/null

echo "[1] Aplicando esquemas SQL (sql/01 a sql/20) em banco temporário vazio (zero dados pessoais)"
for f in 01_geografia_uf 02_geografia_municipio 03_tempo_periodo 04_medicamento 05_cid10 \
         06_prescritor_listas 07_venda_medicamento 08_ibge_populacao_municipio \
         09_clima_mensal_uf 10_ibge_populacao_faixa_etaria_municipio \
         11_dimensional_dim_municipio_scd 12_dimensional_fato_venda 13_controle_build \
         15_ibge_socioeconomico 16_agregado_perfil_etario 17_agregado_portaria_344 \
         18_agregados_painel_consumo 19_lgpd_acesso 20_lgpd_retencao; do
  docker compose exec -T db psql -U "$PGU" -d "$PGD" -v ON_ERROR_STOP=1 -q < "sql/${f}.sql" >/dev/null
done

REDE="$(docker inspect farmadata_db -f '{{range $k, $v := .NetworkSettings.Networks}}{{$k}}{{end}}')"
docker rm -f "$C" >/dev/null 2>&1 || true
docker run -d --name "$C" --network "$REDE" -e POSTGRES_PASSWORD="$PGP" \
  -v "$PWD/dbt":/src:ro \
  -v "$PWD/scripts/checar_catalogo_dbt.py":/checar.py:ro \
  python:3.12-slim sleep infinity >/dev/null

docker exec "$C" sh -c "pip install -q --root-user-action=ignore -r /src/requirements.txt >/dev/null 2>&1 \
  && cp -r /src /w && rm -rf /w/target /w/logs \
  && sed -e 's/host: localhost/host: farmadata_db/' -e 's/user: postgres/user: ${PGU}/' \
         -e 's/dbname: farmadata/dbname: ${PGD}/' /w/profiles.yml.example > /w/profiles.yml"
docker exec "$C" dbt --version 2>/dev/null | grep -E "installed|postgres:" | sed 's/^ *//'

echo
echo "[2] Materializando modelos dbt (staging, intermediate e marts) para introspecção de tipos"
docker exec -w /w "$C" dbt --no-use-colors run --profiles-dir . | grep -E "Done\." | sed 's/^[0-9:]* *//'

echo
echo "[3] Executando dbt docs generate --static"
docker exec -w /w "$C" dbt --no-use-colors docs generate --static --profiles-dir . | tail -n 5 | sed 's/^[0-9:]* *//'

echo
echo "[4] Validando cobertura de descrições e exposures (manifest.json + catalog.json)"
docker exec -w /w "$C" python /checar.py /w/target

docker cp "$C:/w/target/static_index.html" docs/catalogo/index.html
TAMANHO="$(wc -c < docs/catalogo/index.html | tr -d ' ')"
echo
echo "[5] Artefato exportado: docs/catalogo/index.html (${TAMANHO} bytes)"
echo "=== RESULTADO: catálogo dbt estático gerado e 100% documentado ✓ ==="
