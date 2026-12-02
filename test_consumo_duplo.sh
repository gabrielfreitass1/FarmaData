#!/usr/bin/env bash
# Prova de reconciliação contra consumo duplo (Issue #43 / #41):
# Sobe banco descartável com massa sintética multi-UF (incluindo município com 0 vendas),
# executa `dbt build` + views de `sql/18` + `sql/19_lgpd_acesso.sql`, valida os loaders
# de `src/dashboard/queries.py` contra `dbt_marts.mrt_metricas` e `agg_venda_mensal_municipio`,
# verifica acesso do role `painel_publico` à camada semântica e confirma detecção de falha
# quando uma divergência é injetada de propósito. Gera `docs/evidencias/consumo_duplo.txt`.
set -euo pipefail
cd "$(dirname "$0")"
export COMPOSE_IGNORE_ORPHANS=1
export MSYS_NO_PATHCONV=1

if [ -f .env ]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi

PGU="${POSTGRES_USER:-postgres}"
PGP="${POSTGRES_PASSWORD:-postgres}"
PGD="farmadata_sim_consumo_duplo"
C_DBT="farmadata_dbt_consumo_duplo"
mkdir -p docs/evidencias
exec > >(tee docs/evidencias/consumo_duplo.txt) 2>&1

Q() { docker compose exec -T db psql -U "$PGU" -d "$PGD" -v ON_ERROR_STOP=1 -tA -c "$1"; }
ADMIN() { docker compose exec -T db psql -U "$PGU" -d "$PGD" -v ON_ERROR_STOP=1 -q "$@"; }

limpar() {
  docker rm -f "$C_DBT" >/dev/null 2>&1 || true
  docker compose exec -T db psql -U "$PGU" -d postgres -c \
    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='${PGD}' AND pid <> pg_backend_pid();" >/dev/null 2>&1 || true
  docker compose exec -T db psql -U "$PGU" -d postgres -c "DROP DATABASE IF EXISTS ${PGD};" >/dev/null 2>&1 || true
}
trap limpar EXIT
falha() { echo "   ✗ FALHA: $1"; exit 1; }

echo "=== Teste de Consumo Duplo (Painel x mrt_metricas x sql/18) — $(date '+%Y-%m-%dT%H:%M:%S%z') ==="
docker compose up -d --wait db >/dev/null
limpar
docker compose exec -T db psql -U "$PGU" -d postgres -v ON_ERROR_STOP=1 -q -c "CREATE DATABASE ${PGD};"

for f in sql/0[1-9]_*.sql sql/1[0-9]_*.sql; do
  [ "$f" = sql/05_carga_catalogo_cid10.sql ] && continue
  ADMIN < "$f" >/dev/null 2>&1 || falha "ao aplicar $f"
done

echo "[1] Carregando massa sintética multi-UF (DF + SP com município de 0 vendas)"
ADMIN <<'SQL'
INSERT INTO municipio (id_municipio, nome_municipio, sigla_uf, codigo_ibge) VALUES
  (999001, 'Brasilia Teste', 'DF', 5300108),
  (999002, 'Sao Paulo Teste', 'SP', 3550308),
  (999003, 'Campinas Sem Venda', 'SP', 3509502)
ON CONFLICT (id_municipio) DO NOTHING;

INSERT INTO ibge_populacao_municipio (id_municipio, ano, populacao) VALUES
  (999001, 2020, 300000),
  (999002, 2020, 500000),
  (999003, 2020, 200000)
ON CONFLICT (id_municipio, ano) DO UPDATE SET populacao = EXCLUDED.populacao;

INSERT INTO medicamento (id_medicamento, principio_ativo, descricao_apresentacao) VALUES
  (999001, 'AMOXICILINA TESTE', '500 MG CAP'),
  (999002, 'CLONAZEPAM TESTE', '2 MG COMP')
ON CONFLICT (id_medicamento) DO NOTHING;

SELECT aplicar_scd2_municipio();

INSERT INTO venda_medicamento (id_periodo, data_venda, id_municipio, id_medicamento, quantidade_vendida, eh_antimicrobiano, arquivo_origem) VALUES
  (202001, '2020-01-10', 999001, 999001, 2, TRUE,  'fixture-cd'),
  (202001, '2020-01-11', 999001, 999002, 1, FALSE, 'fixture-cd'),
  (202002, '2020-02-10', 999001, 999001, 3, TRUE,  'fixture-cd'),
  (202001, '2020-01-12', 999002, 999001, 4, TRUE,  'fixture-cd'),
  (202001, '2020-01-15', 999002, 999002, 2, FALSE, 'fixture-cd'),
  (202002, '2020-02-20', 999002, 999002, 5, FALSE, 'fixture-cd');

SELECT carregar_fato_venda_medicamento();
REFRESH MATERIALIZED VIEW agg_venda_mensal_municipio;
REFRESH MATERIALIZED VIEW agg_principio_ativo_uf;
REFRESH MATERIALIZED VIEW agg_cid10_uf;
SQL

echo "[2] Materializando dbt_marts.mrt_metricas"
REDE="$(docker inspect farmadata_db -f '{{range $k, $v := .NetworkSettings.Networks}}{{$k}}{{end}}')"
docker rm -f "$C_DBT" >/dev/null 2>&1 || true
docker run -d --name "$C_DBT" --network "$REDE" -e POSTGRES_PASSWORD="$PGP" \
  -v "$PWD/dbt":/src:ro python:3.12-slim sleep infinity >/dev/null
docker exec "$C_DBT" sh -c "pip install -q --root-user-action=ignore -r /src/requirements.txt >/dev/null 2>&1 \
  && cp -r /src /w && rm -rf /w/target /w/logs \
  && sed -e 's/host: localhost/host: farmadata_db/' -e 's/user: postgres/user: ${PGU}/' \
         -e 's/dbname: farmadata/dbname: ${PGD}/' /w/profiles.yml.example > /w/profiles.yml"
SAIDA_DBT="$(docker exec -w /w "$C_DBT" dbt --no-use-colors build --profiles-dir . 2>&1)" || { echo "$SAIDA_DBT"; falha "dbt build falhou"; }
echo "$SAIDA_DBT" | grep -E "Done\." | sed 's/^[0-9:]* *//'
echo "$SAIDA_DBT" | grep -q "ERROR=0" || falha "dbt build reportou erros"

echo "[3] Reaplicando sql/19_lgpd_acesso.sql e checando acesso de painel_publico a dbt_marts.mrt_metricas"
ADMIN < sql/19_lgpd_acesso.sql >/dev/null || falha "sql/19_lgpd_acesso.sql falhou após dbt build"
N_PAINEL="$(docker compose exec -T db psql -h 127.0.0.1 -U painel_publico -d "$PGD" -v ON_ERROR_STOP=1 -qtA -c "SELECT count(*) FROM dbt_marts.mrt_metricas;")" || falha "painel_publico sem leitura em dbt_marts.mrt_metricas"
echo "   ✓ painel_publico leu ${N_PAINEL} linhas de dbt_marts.mrt_metricas"
if docker compose exec -T db psql -h 127.0.0.1 -U painel_publico -d "$PGD" -v ON_ERROR_STOP=1 -qtA -c "SELECT count(*) FROM dbt_marts.fct_venda_medicamento;" >/dev/null 2>&1; then
  falha "painel_publico conseguiu ler dbt_marts.fct_venda_medicamento (violação LGPD)"
fi
echo "   ✓ painel_publico bloqueado em dbt_marts.fct_venda_medicamento (LGPD)"

echo "[4] Reconciliação positiva (painel x dbt_marts.mrt_metricas x agg_venda_mensal_municipio)"
docker compose run --rm --no-deps \
  -e DATABASE_URL="postgresql+psycopg2://${PGU}:${PGP}@farmadata_db:5432/${PGD}" \
  -e ANO_RECORTE=2020 \
  dashboard sh -c "pip install -q -r src/dashboard/requirements.txt >/dev/null 2>&1 && python tests/test_consumo_duplo.py" \
  || falha "reconciliação positiva falhou"

echo "[5] Prova negativa: injetando divergência (+1 dispensação em brasil/ano) para confirmar detecção"
Q "UPDATE dbt_marts.mrt_metricas SET dispensacoes_total = dispensacoes_total + 1 WHERE nivel_territorial = 'brasil' AND nivel_tempo = 'ano';" >/dev/null
if docker compose run --rm --no-deps \
  -e DATABASE_URL="postgresql+psycopg2://${PGU}:${PGP}@farmadata_db:5432/${PGD}" \
  -e ANO_RECORTE=2020 \
  dashboard sh -c "pip install -q -r src/dashboard/requirements.txt >/dev/null 2>&1 && python tests/test_consumo_duplo.py"; then
  falha "teste negativo NÃO detectou divergência injetada em mrt_metricas!"
else
  echo "   ✓ divergência injetada (+1 dispensação) foi detectada e bloqueada pelo teste"
fi

echo
echo "=== Sucesso: reconciliação completa de consumo duplo aprovada ==="
