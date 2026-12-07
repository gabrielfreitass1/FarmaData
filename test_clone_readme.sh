#!/usr/bin/env bash
# Clona o repositório num diretório novo e confere o compose (gera
# docs/evidencias/clone_readme.txt). Sobe só o banco e o dashboard, na porta 5435.
# Não sobe a carga, não roda o dbt e não abre o painel com números.
# Isso se confere à mão, depois que a branch está na main: clonar a main,
# seguir o README com um mês (SNGPC_MESES) e registrar o painel na evidência.
set -euo pipefail
cd "$(dirname "$0")"
export COMPOSE_IGNORE_ORPHANS=1
export COMPOSE_PROJECT_NAME=farmadata_clone
export POSTGRES_PORT=5435
DEST="$(mktemp -d)"
CLONE=""
mkdir -p docs/evidencias
exec > >(tee docs/evidencias/clone_readme.txt) 2>&1
limpar() {
  if [ -n "$CLONE" ] && [ -f "$CLONE/compose.clone.yml" ]; then
    (cd "$CLONE" && docker compose -f docker-compose.yml -f compose.clone.yml down -v) || true
  fi
  rm -rf "$DEST"
}
trap limpar EXIT

echo "=== Clone limpo do README — $(date '+%Y-%m-%dT%H:%M:%S%z') ==="
git clone --local . "$DEST/repo" >/dev/null
cd "$DEST/repo"
CLONE="$DEST/repo"
echo "HEAD $(git rev-parse --short HEAD) em $CLONE"

echo
echo "[1] Arquivos citados para subir o projeto e o painel estático"
falta=0
for f in README.md docker-compose.yml Makefile mkdocs.yml docs/painel/index.html \
         scripts/exportar_metricas.py data/geo/br_uf.geojson dbt/dbt_project.yml; do
  if [ -f "$f" ]; then echo "  ok  $f"; else echo "  falta  $f"; falta=1; fi
done
[ "$falta" = 0 ] || { echo "   ✗ FALHA: arquivo do README ausente no clone"; exit 1; }
echo "   ✓ clone contém o README, o compose, o dbt e o painel estático"

echo
echo "[2] docker compose config"
docker compose config --services
echo "   ✓ o compose do clone é válido"

echo
echo "[3] docker compose up -d db dashboard"
echo "Banco do clone na porta 5435, container farmadata_clone_db."
echo "A porta 5432 e o farmadata_db desta máquina não entram nesse comando."
echo "O serviço carga não sobe: o README usa ele para baixar o SNGPC do ano."
cat > compose.clone.yml << 'EOF'
services:
  db:
    container_name: farmadata_clone_db
    networks:
      default:
        aliases:
          - farmadata_db
  dashboard:
    container_name: farmadata_clone_dashboard
EOF
docker compose -f docker-compose.yml -f compose.clone.yml up -d db dashboard
for _ in 1 2 3 4 5 6 7 8 9 10 11 12; do
  if docker compose -f docker-compose.yml -f compose.clone.yml exec -T db pg_isready -U postgres -d farmadata >/dev/null 2>&1; then
    break
  fi
  sleep 5
done
docker compose -f docker-compose.yml -f compose.clone.yml ps
docker compose -f docker-compose.yml -f compose.clone.yml exec -T db psql -U postgres -d farmadata -c "SELECT count(*) AS tabelas_public FROM information_schema.tables WHERE table_schema = 'public';"
echo "   ✓ o clone subiu o PostgreSQL e o schema inicial"
echo "   containers do clone removidos ao final do teste"

echo
echo "=== RESULTADO: clone com compose válido e banco vazio no ar ✓ ==="
echo "Fora deste script, depois do merge na main: clonar a main, carregar um mês"
echo "(SNGPC_MESES), rodar o dbt e conferir o painel com números. Registrar na evidência."
