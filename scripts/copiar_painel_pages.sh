#!/usr/bin/env bash
# Copia a malha e o export para junto da página. O workflow chama este script
# no job de build e no de deploy: cada job faz o próprio checkout.
set -euo pipefail
cp data/geo/br_uf.geojson docs/painel/br_uf.geojson
if [ -f data/painel/mrt_metricas.json ]; then
  cp data/painel/mrt_metricas.json docs/painel/mrt_metricas.json
fi
if [ -f data/painel/quanto_explica.json ]; then
  cp data/painel/quanto_explica.json docs/painel/quanto_explica.json
fi
