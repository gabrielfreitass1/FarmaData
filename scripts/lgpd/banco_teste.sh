# Banco temporário dos testes LGPD (issue #47). Incluído por test_lgpd_acesso.sh e
# test_lgpd_descarte.sh; não executar direto. Não grava no banco farmadata.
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
PGD="farmadata_sim_lgpd"

ADMIN() { docker compose exec -T db psql -U "$PGU" -d "$PGD" -v ON_ERROR_STOP=1 -q "$@"; }
Q() { ADMIN -tA -c "$1"; }

falha() { echo "   ✗ FALHA: $1"; exit 1; }
confere() {  # $1 = descrição, $2 = esperado, $3 = obtido
  [ "$2" = "$3" ] || falha "$1: esperado '$2', veio '$3'"
  echo "   ✓ $1: $3"
}

limpar_banco() {
  docker compose exec -T db psql -U "$PGU" -d postgres -q \
    -c "DROP DATABASE IF EXISTS ${PGD} WITH (FORCE);" >/dev/null 2>&1 || true
  # Os logins de teste são do cluster, não do banco: precisam sair à parte.
  docker compose exec -T db psql -U "$PGU" -d postgres -q \
    -c "DROP ROLE IF EXISTS lgpd_teste_df; " -c "DROP ROLE IF EXISTS lgpd_teste_sp;" \
    -c "DROP ROLE IF EXISTS lgpd_teste_sem_uf;" >/dev/null 2>&1 || true
}

criar_banco() {
  docker compose up -d --wait db >/dev/null 2>&1
  limpar_banco
  docker compose exec -T db psql -U "$PGU" -d postgres -v ON_ERROR_STOP=1 -q -c "CREATE DATABASE ${PGD};"
  local f
  for f in sql/0[1-9]_*.sql sql/1[0-9]_*.sql sql/20_*.sql; do
    [ "$f" = sql/05_carga_catalogo_cid10.sql ] && continue
    ADMIN < "$f" >/dev/null 2>&1 || falha "ao aplicar $f"
  done
  ADMIN < tests/fixture_lgpd.sql >/dev/null
  # Idempotência e concessão em carga_arquivo, que só existe depois da fixture.
  ADMIN < sql/19_lgpd_acesso.sql >/dev/null 2>&1 || falha "sql/19 não é reaplicável"
  ADMIN < sql/20_lgpd_retencao.sql >/dev/null 2>&1 || falha "sql/20 não é reaplicável"
}
