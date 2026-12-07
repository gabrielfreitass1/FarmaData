.PHONY: up down logs ps psql carga reset carga-sngpc carga-incremental test-idempotencia test-idempotencia-dimensoes simular-atraso reprocessar-janela lakehouse lakehouse-export lakehouse-compact lakehouse-validate lakehouse-bench modelo-dimensional test-scd2 otimizar-performance benchmark-performance checar-freshness test-dbt catalogo test-freshness test-freshness-airflow airflow-up airflow-demo airflow-down airflow-db-migrate airflow-backfill airflow-falha airflow-sem-falha test-qualidade test-etl-reverso test-etl-reverso-airflow benchmark-etl-reverso dashboard benchmark-painel exportar-metricas painel-estatico medir-painel-estatico test-clone-readme carga-socioeconomico correlacao agregados-painel malhas lgpd-acesso lgpd-senha-painel lgpd-reidentificacao lgpd-descarte test-lgpd test-lgpd-acesso test-lgpd-descarte test-consumo-duplo

# Sobe o banco + roda a carga (build implícito, detached)
up:
	docker compose up -d --build

down:
	docker compose down

# Apaga também o volume de dados (recarrega do zero)
reset:
	docker compose down -v

logs:
	docker compose logs -f

ps:
	docker compose ps

# Console psql dentro do container do banco
psql:
	docker compose exec db psql -U $${POSTGRES_USER:-postgres} -d $${POSTGRES_DB:-farmadata}

# Reexecuta só o serviço de carga (útil após mudar ANO_RECORTE)
carga:
	docker compose up carga

# Camada analítica (Delta Lake/Parquet) — ver docs/CAMADA_ANALITICA.md
LAKE = docker compose --profile lakehouse run --rm lakehouse

lakehouse:
	$(LAKE)

lakehouse-export:
	$(LAKE) python exportar_delta.py

lakehouse-compact:
	$(LAKE) python compactar_delta.py

lakehouse-validate:
	$(LAKE) python validar_duckdb.py

lakehouse-bench:
	$(LAKE) python benchmark_layout.py

# Só a ingestão SNGPC. Ex.: make carga-sngpc MESES=202001,202002 FORCE=1
carga-sngpc:
	docker compose run --rm -e SNGPC_MESES=$(MESES) -e SNGPC_FORCE=$(FORCE) carga \
	  sh -c "npm install --omit=dev --silent pg-copy-streams && node scripts/carregar_sngpc.js"

# Carga incremental: processa apenas o que ainda não está em carga_arquivo
carga-incremental:
	docker compose run --rm carga \
	  sh -c "npm install --omit=dev --silent pg-copy-streams && node scripts/carregar_sngpc.js"

# PIB dos Municípios e renda do Censo 2022 (IBGE) num banco já carregado.
# Aplica o SQL 15 (idempotente) porque o initdb só roda na primeira subida do volume.
carga-socioeconomico:
	docker compose exec -T db psql -U $${POSTGRES_USER:-postgres} -d $${POSTGRES_DB:-farmadata} -v ON_ERROR_STOP=1 -q < sql/15_ibge_socioeconomico.sql
	docker compose run --rm carga node scripts/carregar_ibge_socioeconomico.js

# Prova de idempotência (gera docs/evidencias/idempotencia.txt). Ex.: make test-idempotencia MES=202001
test-idempotencia:
	bash ./test_idempotencia.sh $(or $(MES),202001)

# CSV de fevereiro/2020 com venda de janeiro e venda fora do recorte.
# Evidência em docs/evidencias/dado_atrasado.txt. Não grava no banco farmadata.
simular-atraso:
	bash ./test_dado_atrasado.sh

# Janeiro já carregado; fevereiro traz uma venda de janeiro e é recarregado.
# Evidência em docs/evidencias/reprocessamento_janela.txt. Não grava no banco farmadata.
reprocessar-janela:
	bash ./test_reprocessar_janela.sh

# Modelo dimensional (ver docs/MODELO_DIMENSIONAL.md): sincroniza dim_municipio (SCD2)
# e recarrega fato_venda_medicamento. Requer municipio/venda_medicamento já carregados.
modelo-dimensional:
	docker compose exec -T db psql -U $${POSTGRES_USER:-postgres} -d $${POSTGRES_DB:-farmadata} -v ON_ERROR_STOP=1 -c \
	  "SELECT * FROM aplicar_scd2_municipio(); SELECT carregar_fato_venda_medicamento() AS linhas_carregadas;"
	$(MAKE) agregados-painel

# Agregados do painel (sql/16, sql/17 e sql/18): aplica o SQL (idempotente, para bancos
# criados antes deles) e recalcula a partir da fato em sessões separadas com work_mem
# dedicado para evitar spill em disco. Roda após qualquer reconstrução da fato.
agregados-painel:
	docker compose exec -T db psql -U $${POSTGRES_USER:-postgres} -d $${POSTGRES_DB:-farmadata} -v ON_ERROR_STOP=1 -q < sql/16_agregado_perfil_etario.sql
	docker compose exec -T db psql -U $${POSTGRES_USER:-postgres} -d $${POSTGRES_DB:-farmadata} -v ON_ERROR_STOP=1 -q < sql/17_agregado_portaria_344.sql
	docker compose exec -T db psql -U $${POSTGRES_USER:-postgres} -d $${POSTGRES_DB:-farmadata} -v ON_ERROR_STOP=1 -q < sql/18_agregados_painel_consumo.sql
	docker compose exec -T db psql -U $${POSTGRES_USER:-postgres} -d $${POSTGRES_DB:-farmadata} -v ON_ERROR_STOP=1 -c "SET work_mem = '512MB';" -c "SET maintenance_work_mem = '256MB';" -c "REFRESH MATERIALIZED VIEW agg_antimicrobiano_uf_faixa_sexo;" -c "ANALYZE agg_antimicrobiano_uf_faixa_sexo;" -c "SELECT count(*) AS linhas_agregado_perfil_etario FROM agg_antimicrobiano_uf_faixa_sexo;"
	docker compose exec -T db psql -U $${POSTGRES_USER:-postgres} -d $${POSTGRES_DB:-farmadata} -v ON_ERROR_STOP=1 -c "SET work_mem = '512MB';" -c "SET maintenance_work_mem = '256MB';" -c "REFRESH MATERIALIZED VIEW agg_portaria344_municipio_classe;" -c "ANALYZE agg_portaria344_municipio_classe;" -c "SELECT classe, sum(vendas) AS vendas FROM agg_portaria344_municipio_classe GROUP BY 1 ORDER BY 2 DESC;"
	docker compose exec -T db psql -U $${POSTGRES_USER:-postgres} -d $${POSTGRES_DB:-farmadata} -v ON_ERROR_STOP=1 -c "SET work_mem = '512MB';" -c "SET maintenance_work_mem = '256MB';" -c "REFRESH MATERIALIZED VIEW agg_venda_mensal_municipio;" -c "ANALYZE agg_venda_mensal_municipio;" -c "SELECT count(*) AS linhas_mensal_mun FROM agg_venda_mensal_municipio;"
	docker compose exec -T db psql -U $${POSTGRES_USER:-postgres} -d $${POSTGRES_DB:-farmadata} -v ON_ERROR_STOP=1 -c "SET work_mem = '512MB';" -c "SET maintenance_work_mem = '256MB';" -c "REFRESH MATERIALIZED VIEW agg_principio_ativo_uf;" -c "ANALYZE agg_principio_ativo_uf;" -c "SELECT count(*) AS linhas_principios_uf FROM agg_principio_ativo_uf;"
	docker compose exec -T db psql -U $${POSTGRES_USER:-postgres} -d $${POSTGRES_DB:-farmadata} -v ON_ERROR_STOP=1 -c "SET work_mem = '512MB';" -c "SET maintenance_work_mem = '256MB';" -c "REFRESH MATERIALIZED VIEW agg_cid10_uf;" -c "ANALYZE agg_cid10_uf;" -c "SELECT registrar_build('agregados_painel', (SELECT count(*) FROM agg_venda_mensal_municipio));" -c "SELECT count(*) AS linhas_cid10_uf FROM agg_cid10_uf;"

# Prova de versionamento SCD2 em dim_municipio (gera docs/evidencias/scd2.txt)
test-scd2:
	bash ./test_scd2_municipio.sh

# Suíte estrutural, domínio, volume e anomalia estatística; gera log versionável.
test-qualidade:
	MIN_VENDAS=$(or $(MIN_VENDAS),1000000) bash ./tests/test_qualidade.sh

# Otimização de performance da camada de consumo (issue #28). Reaplica sql/11 (idempotente:
# garante sk_* persistida em periodo/medicamento num banco criado antes da emenda ao ADR-004),
# cria os índices do sql/14 e atualiza o Visibility Map. Não rode durante uma carga
# (CREATE INDEX bloqueia escritas na fato).
otimizar-performance:
	docker compose exec -T db psql -U $${POSTGRES_USER:-postgres} -d $${POSTGRES_DB:-farmadata} -v ON_ERROR_STOP=1 -q < sql/11_dimensional_dim_municipio_scd.sql
	docker compose exec -T db psql -U $${POSTGRES_USER:-postgres} -d $${POSTGRES_DB:-farmadata} -v ON_ERROR_STOP=1 -q < sql/14_otimizacao_performance.sql
	docker compose exec -T db psql -U $${POSTGRES_USER:-postgres} -d $${POSTGRES_DB:-farmadata} -v ON_ERROR_STOP=1 -c "SET max_parallel_maintenance_workers = 0;" -c "VACUUM fato_venda_medicamento;"

# Reproduz planos de execução (docs/performance/explain_before.txt e explain_after.txt).
# O "antes" roda dentro de BEGIN ... ROLLBACK: o banco real não é alterado.
benchmark-performance:
	bash ./scripts/gerar_explain_performance.sh

# Freshness da tabela de consumo (padrão: fato_venda_medicamento). Ex.: make checar-freshness TABELA=fato_venda_medicamento
checar-freshness:
	bash ./scripts/checar_freshness.sh $(TABELA)

# Pipeline dbt em banco temporário: build, linhagem e fato incremental (gera docs/evidencias/dbt.txt)
test-dbt:
	bash ./test_dbt.sh

# Catálogo estático do dbt (dbt docs generate --static -> docs/catalogo/index.html + validação 100%)
catalogo:
	bash ./scripts/gerar_catalogo_dbt.sh

# Prova do atraso induzido (gera docs/evidencias/freshness.txt)
test-freshness:
	bash ./test_freshness.sh

# DAG farmadata_freshness no Airflow da demo: OK -> WARN -> ERRO (painel bloqueado) -> OK (gera docs/evidencias/freshness_airflow.txt)
test-freshness-airflow:
	bash ./test_freshness_airflow.sh

# Publicação operacional, consumidor e comparação com CSV (issue #45)
test-etl-reverso:
	bash ./test_etl_reverso.sh

test-etl-reverso-airflow:
	bash ./test_etl_reverso_airflow.sh

benchmark-etl-reverso:
	mkdir -p docs/evidencias
	bash -o pipefail -c '$(AIRFLOW) exec airflow python /opt/farmadata/scripts/benchmark_etl_reverso.py $(or $(PERIODO_ETL_REVERSO),202006) | tee docs/evidencias/benchmark_etl_reverso.txt'



# Orquestração (Airflow) — ver docs/orchestration/README.md
AIRFLOW = docker compose -f docker-compose.yml -f docker-compose.airflow.yml

airflow-up:
	$(AIRFLOW) up -d --build --wait db airflow

# Demonstração com fixtures num banco de testes (farmadata_orquestracao), sem tocar no farmadata
airflow-demo:
	bash airflow/preparar_banco_demo.sh
	MSYS_NO_PATHCONV=1 FARMADATA_DB=farmadata_orquestracao FARMADATA_DEMO_MODE=1 FARMADATA_SNGPC_DIR=/opt/farmadata/scripts/fixtures/orquestracao \
	  $(AIRFLOW) up -d --build --wait db airflow

airflow-down:
	$(AIRFLOW) stop airflow airflow-metadb

# Reprocessamento histórico. Ex.: make airflow-backfill INICIO=2020-01-01 FIM=2020-06-01 [EXTRA="--reset-dagruns -y"]
airflow-db-migrate:
	$(AIRFLOW) exec -T airflow airflow db migrate
	$(AIRFLOW) exec -T airflow airflow db check-migrations

airflow-backfill: airflow-db-migrate
	$(AIRFLOW) exec airflow airflow dags backfill farmadata_pipeline -s $(or $(INICIO),2020-01-01) -e $(or $(FIM),2020-06-01) $(EXTRA)

# Injeção de falha: verificar_fonte_sngpc falha nas N primeiras tentativas. Ex.: make airflow-falha FALHAS=2
airflow-falha:
	$(AIRFLOW) exec airflow airflow variables set farmadata_falha_injetada '{"task_id": "verificar_fonte_sngpc", "falhas": $(or $(FALHAS),2)}'

airflow-sem-falha:
	$(AIRFLOW) exec airflow airflow variables delete farmadata_falha_injetada

# Painel Analítico e Benchmark (Issue #30)
dashboard:
	docker compose up -d db
	docker compose up dashboard

benchmark-painel:
	docker compose run --rm dashboard sh -c "pip install -q -r src/dashboard/requirements.txt duckdb==1.1.3 && python scripts/benchmark_painel.py"

# Retrato da camada semântica para o painel estático (data/painel).
exportar-metricas:
	docker compose run --rm dashboard sh -c "pip install -q -r src/dashboard/requirements.txt pyarrow && python scripts/exportar_metricas.py"

# Abre o painel estático na raiz do repositório, de onde ele lê data/painel e data/geo.
painel-estatico:
	python3 -m http.server 8088

# Latência e tamanho: warehouse contra o JSON/Parquet (ADR-005).
medir-painel-estatico:
	docker compose run --rm dashboard sh -c "pip install -q -r src/dashboard/requirements.txt pyarrow && python scripts/medir_export_metricas.py"

# Clone limpo: confere o README num diretório novo (gera docs/evidencias/clone_readme.txt).
test-clone-readme:
	bash ./test_clone_readme.sh

# Reconciliação de consumo duplo: painel x dbt_marts.mrt_metricas x sql/18 (gera docs/evidencias/consumo_duplo.txt)
test-consumo-duplo:
	bash ./test_consumo_duplo.sh

# Malhas do IBGE para o mapa do painel (data/geo, versionadas). Só precisa rodar de novo
# se o IBGE mudar a divisão territorial.
malhas:
	docker compose run --rm --no-deps dashboard python -I scripts/baixar_malhas_ibge.py

# Correlação da dispensação per capita com PIB e renda (gera docs/evidencias/correlacao_socioeconomica.txt)
correlacao:
	docker compose run --rm dashboard sh -c "pip install -q -r src/dashboard/requirements.txt && python scripts/correlacao_socioeconomica.py"

# LGPD (issue #47) — ver docs/LGPD.md
# Papéis, RLS, views suprimidas e retenção num banco já criado (idempotente)
lgpd-acesso:
	docker compose exec -T db psql -U $${POSTGRES_USER:-postgres} -d $${POSTGRES_DB:-farmadata} -v ON_ERROR_STOP=1 -q < sql/19_lgpd_acesso.sql
	docker compose exec -T db psql -U $${POSTGRES_USER:-postgres} -d $${POSTGRES_DB:-farmadata} -v ON_ERROR_STOP=1 -q < sql/20_lgpd_retencao.sql

# Senha do painel_publico, digitada no terminal (não passa por arquivo nem pelo histórico)
lgpd-senha-painel:
	docker compose exec db psql -U $${POSTGRES_USER:-postgres} -d $${POSTGRES_DB:-farmadata} -c '\password painel_publico'

# Mede k < 5 na base carregada (gera docs/evidencias/lgpd_reidentificacao.txt)
lgpd-reidentificacao:
	bash ./scripts/lgpd/reidentificacao.sh

# Descarte dos dados fora do prazo. Simula; para descartar de verdade: make lgpd-descarte EXECUTAR=1
lgpd-descarte:
	docker compose run --rm dashboard sh -c "pip install -q -r src/dashboard/requirements.txt && python scripts/lgpd/descartar.py $(if $(filter 1,$(EXECUTAR)),--executar)"

# Acesso permitido/negado por coluna e por linha (gera docs/evidencias/lgpd_acesso.txt)
test-lgpd-acesso:
	bash ./test_lgpd_acesso.sh

# Prazo, simulação, execução e recarga do descarte (gera docs/evidencias/lgpd_descarte.txt)
test-lgpd-descarte:
	bash ./test_lgpd_descarte.sh

test-lgpd: test-lgpd-acesso test-lgpd-descarte
