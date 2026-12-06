=== Clone limpo do README — 2026-12-02T06:00:19-0300 ===
Cloning into '/var/folders/jx/w82646_s5t774mpx814v893w0000gn/T/tmp.RLK7cTzpNT/repo'...
done.
HEAD 7db394f em /var/folders/jx/w82646_s5t774mpx814v893w0000gn/T/tmp.RLK7cTzpNT/repo

[1] Arquivos citados para subir o projeto e o painel estático
  ok  README.md
  ok  docker-compose.yml
  ok  Makefile
  ok  mkdocs.yml
  ok  docs/painel/index.html
  ok  scripts/exportar_metricas.py
  ok  data/geo/br_uf.geojson
  ok  dbt/dbt_project.yml
   ✓ clone contém o README, o compose, o dbt e o painel estático

[2] docker compose config (não sobe container)
db
carga
dashboard
   ✓ o compose do clone é válido

[3] docker compose up não foi executado
O README pede `docker compose up`, que baixa os CSVs de 2020 e leva de 20 a 60 minutos.
O banco deste projeto já está no ar e venda_medicamento local não é recriada por este teste.

=== RESULTADO: um git clone novo abre o README e o compose configura sem erro ✓ ===
