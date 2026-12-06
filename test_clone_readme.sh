#!/usr/bin/env bash
# Clona o repositório num diretório novo e confere o que o README manda rodar
# (gera docs/evidencias/clone_readme.txt).
# Não executa `docker compose up`: essa carga baixa o SNGPC do ano inteiro.
set -euo pipefail
cd "$(dirname "$0")"
export COMPOSE_IGNORE_ORPHANS=1
DEST="$(mktemp -d)"
mkdir -p docs/evidencias
exec > >(tee docs/evidencias/clone_readme.txt) 2>&1
limpar() { rm -rf "$DEST"; }
trap limpar EXIT

echo "=== Clone limpo do README — $(date '+%Y-%m-%dT%H:%M:%S%z') ==="
git clone --local . "$DEST/repo" >/dev/null
cd "$DEST/repo"
echo "HEAD $(git rev-parse --short HEAD) em $DEST/repo"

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
echo "[2] docker compose config (não sobe container)"
POSTGRES_PORT=5434 docker compose config --services
echo "   ✓ o compose do clone é válido"

echo
echo "[3] docker compose up não foi executado"
echo "O README pede \`docker compose up\`, que baixa os CSVs de 2020 e leva de 20 a 60 minutos."
echo "O banco deste projeto já está no ar e venda_medicamento local não é recriada por este teste."

echo
echo "=== RESULTADO: um git clone novo abre o README e o compose configura sem erro ✓ ==="
