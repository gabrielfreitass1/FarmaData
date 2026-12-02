# Linhagem de Dados Ponta a Ponta e Exemplo Trabalhado

Este documento mapeia o fluxo completo dos dados na plataforma **FarmaData**, cobrindo tanto o grafo declarativo do **dbt** (disponível de forma interativa no [Catálogo do dbt](catalogo/index.html)) quanto **todas as etapas fora do dbt**: URLs públicas da Anvisa/IBGE/DATASUS/INMET, scripts de ingestão, tabelas OLTP e views SQL em `sql/01–20`, captura de mudanças (**CDC**), **Lakehouse** em Delta Lake/Parquet, **governança LGPD**, **Painel Streamlit**, **GitHub Pages** e **ETL Reverso**.

---

## 1. Diagrama de Linhagem de Ponta a Ponta

```mermaid
flowchart LR
  subgraph FONTES["1. Fontes Públicas (HTTP / APIs Abertas)"]
    F_SNGPC["Anvisa SNGPC CSVs (dados.anvisa.gov.br)"]
    F_CID["DATASUS CID-10 CSVs (datasus.saude.gov.br / espelho)"]
    F_POP["IBGE Localidades + SIDRA 6579 (População)"]
    F_FX["IBGE Censo 2022 SIDRA 9514 (Faixa Etária)"]
    F_SOC["IBGE SIDRA 5938, 10295, 10061 (PIB, Renda, Escolaridade)"]
    F_GEO["IBGE API Malhas v3 (GeoJSON UF e Municípios)"]
    F_INM["INMET ZIP Anual (Estações — legado)"]
  end

  subgraph INGESTAO["2. Scripts de Carga Idempotente (scripts/)"]
    L_SNGPC["carregar_sngpc.js (DELETE + COPY + ADR-003)"]
    L_CID["carregar_cid10.js"]
    L_POP["carregar_ibge_populacao.js"]
    L_FX["carregar_ibge_faixa_etaria.js"]
    L_SOC["carregar_ibge_socioeconomico.js"]
    L_GEO["baixar_malhas_ibge.py"]
    L_INM["carregar_inmet.js"]
  end

  subgraph OLTP["3. Camada OLTP, Externas e Controle (PostgreSQL public — sql/01..10, 13, 15)"]
    T_VENDA["venda_medicamento (sql/07) + carga_arquivo"]
    T_DIMS["unidade_federativa, municipio, periodo, medicamento, listas (sql/01..04, 06)"]
    T_CID["cid10 (sql/05)"]
    T_POP["ibge_populacao_municipio (sql/08)"]
    T_FX["ibge_populacao_faixa_etaria_municipio (sql/10)"]
    T_SOC["ibge_pib_municipio, ibge_renda_*, ibge_escolaridade_* (sql/15)"]
    T_INM["clima_mensal_uf (sql/09 — sem uso na E4)"]
    T_GEO["data/geo/br_uf.geojson e br_municipios.geojson"]
  end

  subgraph RAMOS["4. Ramos Analíticos Especializados (E2)"]
    CDC_WAL["WAL pgoutput (slot farmadata_slot) -> Debezium 2.7 -> Kafka (farmadata.public.venda_medicamento)"]
    DELTA["exportar_delta.py + compactar_delta.py -> Delta/Parquet ZSTD (ano, mes) -> DuckDB"]
  end

  subgraph SQL_DIM["5A. Camada Dimensional SQL, Agregados e LGPD (sql/11..12, 16..20)"]
    S_DIM["dim_municipio SCD2 + views dim_* (sql/11)"]
    S_FATO["fato_venda_medicamento (sql/12) + controle_build (sql/13)"]
    S_AGG["Views Materializadas: agg_antimicrobiano_uf_faixa_sexo (sql/16), agg_portaria344_municipio_classe (sql/17), agg_venda_mensal_municipio, agg_principio_ativo_uf, agg_cid10_uf (sql/18)"]
    S_LGPD["painel.agg_* k >= 5 complementar + RLS analista_uf (sql/19) + lgpd.descartar_vencidos (sql/20)"]
  end

  subgraph DBT["5B. Pipeline Declarativo dbt (dbt/models/)"]
    D_STG["dbt_staging: 18 views stg_* (stg_clima_mensal_uf sem uso)"]
    D_INT["dbt_intermediate: int_municipio_com_uf, int_venda_classificada, int_venda_mensal_municipio, int_socioeconomico_municipio"]
    D_MARTS["dbt_marts: dim_*, fct_venda_medicamento (incremental), fct_venda_mensal_municipio, fct_socioeconomico_municipio, fct_socioeconomico_uf"]
    D_SEM["dbt_marts.mrt_metricas (Camada Semântica Canônica)"]
  end

  subgraph CONSUMO["6. Consumidores Finais (dbt exposures + Orquestração Airflow)"]
    E_ST["Painel Streamlit — 6 Abas (src/dashboard/queries.py -> app.py)"]
    E_PG["GitHub Pages — Painel Estático + Catálogo dbt (/catalogo/)"]
    E_REV["ETL Reverso — Alerta P95 Antimicrobianos p/ Vigilância Sanitária (DAG Airflow)"]
  end

  F_SNGPC --> L_SNGPC --> T_VENDA
  L_SNGPC --> T_DIMS
  F_CID --> L_CID --> T_CID
  F_POP --> L_POP --> T_POP
  L_POP --> T_DIMS
  F_FX --> L_FX --> T_FX
  F_SOC --> L_SOC --> T_SOC
  F_GEO --> L_GEO --> T_GEO
  F_INM --> L_INM --> T_INM

  T_VENDA --> CDC_WAL
  T_VENDA --> DELTA
  T_DIMS --> DELTA

  T_DIMS --> S_DIM
  T_VENDA --> S_FATO
  S_DIM --> S_FATO
  T_FX --> S_AGG
  T_CID --> S_AGG
  S_FATO --> S_AGG --> S_LGPD

  T_VENDA --> D_STG
  T_DIMS --> D_STG
  T_CID --> D_STG
  T_POP --> D_STG
  T_FX --> D_STG
  T_SOC --> D_STG
  T_INM -.-> D_STG
  D_STG --> D_INT --> D_MARTS --> D_SEM

  S_AGG --> E_ST
  S_LGPD --> E_ST
  T_POP --> E_ST
  T_FX --> E_ST
  T_SOC --> E_ST
  T_GEO --> E_ST
  D_MARTS --> E_ST

  D_SEM --> E_PG
  D_MARTS --> E_PG
  S_LGPD --> E_PG
  T_GEO --> E_PG

  D_SEM --> E_REV
  D_MARTS --> E_REV
```

---

## 2. Etapas fora do dbt (Ingestão, SQL, CDC, Lakehouse, LGPD e Airflow)

O grafo nativo do `dbt docs` enxerga a partir de `sources` (`public.*`, `painel.*`) até `models` e `exposures`. A tabela abaixo completa os elos anteriores e laterais para que nenhum trecho fique sem rastreio:

| Trecho da arquitetura | Entrada | Processamento / Script | Saída física | Destino seguinte |
|---|---|---|---|---|
| **Ingestão SNGPC (Lote)** | `https://dados.anvisa.gov.br/dados/SNGPC/Industrializados/EDA_Industrializados_{AAAAMM}.csv` | `scripts/carregar_sngpc.js` (advisory lock, resolução de dimensões, `DELETE` por `arquivo_origem` + `COPY` em transação única, realocação ADR-003) | `public.municipio`, `public.medicamento`, `public.venda_medicamento`, `public.carga_arquivo` | Star Schema SQL (`sql/11–12`), `dbt_staging.stg_venda_medicamento`, CDC e Lakehouse |
| **Catálogo CID-10** | `CID-10-SUBCATEGORIAS.CSV` e `CID-10-CATEGORIAS.CSV` (DATASUS / espelho GitHub) | `scripts/carregar_cid10.js` → gera `sql/05_carga_catalogo_cid10.sql` | `public.cid10` (14.233 linhas) | Validação FK em `carregar_sngpc.js`, `agg_cid10_uf` (`sql/18`) e `stg_cid10` |
| **Demografia IBGE** | API Localidades v1 + SIDRA `6579` (var. `9324`) e SIDRA `9514` (var. `93`, Censo 2022) | `scripts/carregar_ibge_populacao.js` e `scripts/carregar_ibge_faixa_etaria.js` | `municipio.codigo_ibge`, `ibge_populacao_municipio` (`sql/08`), `ibge_populacao_faixa_etaria_municipio` (`sql/10`) | `agg_antimicrobiano_uf_faixa_sexo` (`sql/16`), `queries.py` e `stg_ibge_populacao_*` |
| **Socioeconômico IBGE (Issue #42)** | API SIDRA `5938` (PIB, var. `37`), `10295` (Renda, var. `13431`, N6 e N3) e `10061` (Instrução 25+, var. `1002667`, cat. `9493` e `99713`, N6 e N3) | `scripts/carregar_ibge_socioeconomico.js` (`make carga-socioeconomico`, `ON CONFLICT DO UPDATE`) | `ibge_pib_municipio`, `ibge_renda_municipio`, `ibge_renda_uf`, `ibge_escolaridade_municipio`, `ibge_escolaridade_uf` (`sql/15`) | `stg_ibge_*` → `fct_socioeconomico_*`, `queries.py` e `scripts/correlacao_socioeconomica.py` |
| **Malhas Cartográficas** | API Malhas v3 do IBGE (`intrarregiao=UF` e `intrarregiao=municipio`) | `scripts/baixar_malhas_ibge.py` (`make malhas`) | `data/geo/br_uf.geojson` e `data/geo/br_municipios.geojson` | Mapas coropléticos nas Abas 1, 2, 3 e 5 do painel (`queries.carregar_malha_geojson`) |
| **CDC (Captura de Mudanças)** | WAL lógico de `public.venda_medicamento` (`wal_level=logical`, `REPLICA IDENTITY FULL`) | Slot `farmadata_slot` (`pgoutput`) → `scripts/cdc/registrar_conector.js` (Debezium 2.7 em `docker-compose.cdc.yml`) | Tópico Apache Kafka `farmadata.public.venda_medicamento` | Consumidor de verificação `scripts/cdc/demo_cdc.js` (`docs/evidencias/cdc_evidencia.txt`). *Ramo terminal atual (sem consumidor Delta em produção — gatilho 2 do ADR-002)* |
| **Lakehouse Aberto** | `public.venda_medicamento` + `periodo`, `municipio`, `unidade_federativa`, `medicamento`, `tipo_receituario`, `unidade_medida`, `unidade_idade` | `scripts/lakehouse/exportar_delta.py` + `compactar_delta.py` (`make lakehouse`) | `data/lakehouse/delta/venda_medicamento/` (`_delta_log/` + Parquet ZSTD particionado por `ano, mes`, alvo 128 MB) | Leitura analítica desacoplada em DuckDB (`validar_duckdb.py` e `benchmark_layout.py`). *Ramo analítico paralelo* |
| **Star Schema SQL + Agregados** | `municipio`, `unidade_federativa`, `venda_medicamento`, `medicamento`, `cid10`, `ibge_populacao_faixa_etaria_municipio` | `aplicar_scd2_municipio()` (`sql/11`), `carregar_fato_venda_medicamento()` (`sql/12`) e `REFRESH MATERIALIZED VIEW` (`sql/16–18`, `make modelo-dimensional`) | `dim_municipio` (SCD2), `fato_venda_medicamento`, `controle_build` e as 5 MVs `agg_*` | Views `painel.agg_*` (`sql/19`) e `src/dashboard/queries.py` (1ª carga em 0,28 s — ADR-005) |
| **Governança LGPD** | `venda_medicamento`, `fato_venda_medicamento`, `dbt_marts.fct_venda_medicamento` e `public.agg_*` | `sql/19_lgpd_acesso.sql` (GRANT por coluna, RLS e supressão $k \ge 5$) e `sql/20_lgpd_retencao.sql` + `scripts/lgpd/descartar.py` (DAG `farmadata_lgpd_descarte`) | Roles `painel_publico` e `analista_uf`, views `painel.agg_*`, `lgpd.historico_perfil` e `lgpd.descarte_log` | Conexão `DATABASE_URL_RESTRITO` do Painel Streamlit e exportação segura para o GitHub Pages |
| **Orquestração Airflow** | Fontes públicas + banco PostgreSQL + modelos dbt | DAGs `farmadata_pipeline.py` (carga + modelo dimensional + suíte de qualidade + ETL reverso), `farmadata_freshness.py` (SLA 24h/48h) e `farmadata_lgpd_descarte.py` | Tabelas atualizadas, carimbo em `controle_build`, alertas JSONL e entrega operacional do ETL reverso | Painel Streamlit (bloqueia exibição se `checar_freshness` = `ERRO`), Pages e Vigilância Sanitária |

### Por que coexistem dois caminhos de transformação (SQL `agg_*` e `dbt`)?

Na arquitetura atual do FarmaData, ambos os caminhos partem exatamente das mesmas tabelas de origem em `public` e são validados para produzir totais idênticos (`68.264.756` dispensações em 2020):

1. **Caminho SQL pré-agregado (`sql/11–12` e `sql/16–18` → `painel.agg_*`):** materializa no próprio banco de inicialização o histórico SCD2 de municípios, a classificação por regex das 8 classes da Portaria 344, o perfil por faixa etária/sexo e os top princípios ativos/CID-10 com supressão LGPD ($k \ge 5$). É lido prioritariamente por `src/dashboard/queries.py` para manter a 1ª carga sem cache em **0,28 s** (ADR-005).
2. **Caminho declarativo dbt (`dbt_staging` → `dbt_intermediate` → `dbt_marts`):** organiza a transformação modular testada (38 testes automatizados), constrói os marts socioeconômicos (`fct_socioeconomico_municipio` e `fct_socioeconomico_uf`, lidos pelo painel quando populados) e consolida a **camada semântica canônica `dbt_marts.mrt_metricas`**, que abastece o **GitHub Pages** e o **ETL Reverso** sem recálculo de razões nos consumidores.

---

## 3. Rastreabilidade por Consumidor e Aba do Painel

| Consumidor / Aba | Indicadores exibidos | Função / Consulta de leitura | Tabela / View lida (prioridade → contingência) | Tabela OLTP de origem (`sql/`) | Script e Fonte Pública |
|---|---|---|---|---|---|
| **Streamlit — Aba 1:** Territorial & Per Capita | Dispensações, embalagens e taxa por 1.000 hab (município, UF e comparador de UFs) + mapa coroplético | `queries.carregar_dados_per_capita()` + `carregar_malha_geojson()` | `agg_venda_mensal_municipio` (`sql/18`) + `ibge_populacao_municipio` *(fallback: `dbt_marts.fct_venda_mensal_municipio` → `fato_venda_medicamento`)* + `data/geo/*.geojson` | `venda_medicamento` (`sql/07`), `municipio` (`sql/02`), `ibge_populacao_municipio` (`sql/08`) | `carregar_sngpc.js` (Anvisa CSV) + `carregar_ibge_populacao.js` (IBGE SIDRA 6579) + `baixar_malhas_ibge.py` |
| **Streamlit — Aba 2:** Renda e consumo | Correlação de Spearman com renda e PIB, dispersão $\log_{10}(\text{renda})$ e mapa de desvio real vs. esperado | `queries.carregar_indicadores_socioeconomicos()` + `carregar_dados_per_capita()` | `dbt_marts.fct_socioeconomico_municipio` e `fct_socioeconomico_uf` *(fallback direto: `ibge_pib_municipio`, `ibge_renda_municipio`, `ibge_renda_uf`)* + `agg_venda_mensal_municipio` | `ibge_pib_municipio`, `ibge_renda_municipio`, `ibge_renda_uf` (`sql/15`) + `venda_medicamento` (`sql/07`) | `carregar_ibge_socioeconomico.js` (IBGE SIDRA 5938 e 10295) + `carregar_sngpc.js` (Anvisa) |
| **Streamlit — Aba 3:** O que explica cada remédio | Antimicrobianos vs. Portaria 344 explicados por renda, idade 60+ e escolaridade + ranking das 8 classes | `carregar_indicadores_socioeconomicos()` + `carregar_portaria344_classes()` + `carregar_perfil_etario()` | `fct_socioeconomico_*` (ou `ibge_escolaridade_*` / `ibge_renda_*`) + `painel.agg_portaria344_municipio_classe` (`sql/17` / `sql/19`) + `ibge_populacao_faixa_etaria_municipio` | `ibge_escolaridade_*` (`sql/15`), `venda_medicamento` (`sql/07`), `medicamento` (`sql/04`), `ibge_populacao_faixa_etaria_municipio` (`sql/10`) | `carregar_ibge_socioeconomico.js` (SIDRA 10061), `carregar_ibge_faixa_etaria.js` (SIDRA 9514) e `carregar_sngpc.js` |
| **Streamlit — Aba 4:** Evolução mensal & Princípios ativos | Série mensal por UF/região/classe e ranking dos princípios ativos mais dispensados | `queries.carregar_evolucao_mensal_uf()` + `carregar_top_principios_uf()` | `agg_venda_mensal_municipio` e `painel.agg_principio_ativo_uf` (`sql/18` / `sql/19`) *(fallback: `fct_venda_mensal_municipio` / `fato_venda_medicamento`)* | `venda_medicamento` (`sql/07`), `medicamento` (`sql/04`), `periodo` (`sql/03`), `ibge_populacao_municipio` (`sql/08`) | `carregar_sngpc.js` (Anvisa) + `carregar_ibge_populacao.js` (SIDRA 6579) |
| **Streamlit — Aba 5:** Idade e sexo | Taxa de antimicrobianos por 1.000 hab por faixa etária/sexo e mapa estadual padronizado por idade | `queries.carregar_perfil_etario()` | `painel.agg_antimicrobiano_uf_faixa_sexo` (`sql/16` / `sql/19`) + `ibge_populacao_faixa_etaria_municipio` (`sql/10`) | `venda_medicamento` (`sql/07`: `idade_paciente`, `sexo_paciente`) + `ibge_populacao_faixa_etaria_municipio` (`sql/10`) | `carregar_sngpc.js` (Anvisa) + `carregar_ibge_faixa_etaria.js` (IBGE SIDRA 9514) |
| **Streamlit — Aba 6:** Diagnósticos (CID-10) | Top códigos e capítulos CID-10 nas dispensações de antimicrobianos por UF | `queries.carregar_top_cid10()` | `painel.agg_cid10_uf` (`sql/18` / `sql/19`) *(fallback: `fato_venda_medicamento` + `cid10`)* | `venda_medicamento` (`sql/07`: `codigo_cid10`) + `cid10` (`sql/05`) | `carregar_sngpc.js` (Anvisa) + `carregar_cid10.js` (DATASUS CID-10) |
| **GitHub Pages** (`painel_github_pages`) | Painel estático público + Catálogo dbt (`/catalogo/`) | Export estático JSON/Parquet + `dbt docs generate --static` | `dbt_marts.mrt_metricas` + `fct_socioeconomico_*` + `painel.agg_*` | Todas as tabelas OLTP acima | Anvisa + IBGE (6579, 9514, 5938, 10295, 10061) + DATASUS |
| **ETL Reverso** (`etl_reverso_vigilancia`) | Lista prioritária de municípios acima do P95 de antimicrobianos per capita | Task push na DAG do Airflow (`WHERE nivel_territorial='municipio' AND nivel_tempo='ano'`) | `dbt_marts.mrt_metricas` (`antimicrobianos_por_100k_hab`) + `dbt_marts.dim_municipio` | `venda_medicamento` (`sql/07`), `municipio` (`sql/02`), `ibge_populacao_municipio` (`sql/08`) | `carregar_sngpc.js` (Anvisa) + `carregar_ibge_populacao.js` (IBGE SIDRA 6579) |

---

## 4. Exemplo Trabalhado de Ponta a Ponta

Para demonstrar que qualquer número exibido no painel pode ser auditado até a fonte pública sem lacunas, rastreamos o indicador do card **"Relação com a renda"** (e os dois vetores numéricos que o formam no gráfico de dispersão logo abaixo) na **Aba 2 — "💰 2. Renda e consumo"** do painel Streamlit (`src/dashboard/app.py`, linha 683).

No recorte padrão nacional de municípios com mais de 30 mil habitantes ($n = 1.134$), o card exibe **`0,69`** (*"forte positiva"* — valor exato `0,689` em `docs/evidencias/correlacao_socioeconomica.txt`; ou **`0,63`** / `0,626` quando o seletor está em *"Estados"*, $n = 27$). Como esse indicador cruza **renda domiciliar per capita** (eixo $X$) com **dispensações por 1.000 habitantes** (eixo $Y$), seguimos os **dois ramos** até as URLs oficiais do **IBGE** e da **Anvisa** — tomando **Rio Grande do Sul (`RS`)** e **Porto Alegre (`codigo_ibge = 4314902`)** como linha concreta de conferência.

### Passo 1 — Visualização no Painel Streamlit (`src/dashboard/app.py`)

Na Aba 2 (`src/dashboard/app.py`, linhas 612–688), o painel junta o DataFrame de consumo (`df_pc_reg`) ao socioeconômico (`df_mun_socio` / `df_uf_renda`), calcula `disp_mil` e `renda_pc` e renderiza o card:

```python
# src/dashboard/app.py (linhas 619-688)
base["disp_mil"] = base["volume_ativo"] * 1000.0 / base["populacao"]
base["renda_pc"] = pd.to_numeric(base["renda_media_per_capita"], errors="coerce")
...
r_renda = spearman(d["renda_pc"], d["disp_mil"])  # = 0,689 (municípios > 30k) | 0,626 (UFs)
k1.metric("Relação com a renda", num(r_renda), leitura_correlacao(r_renda).split(":")[0])
```

Para o estado do **RS** (1º colocado do ranking nacional na evidência `docs/evidencias/correlacao_socioeconomica.txt`, linha 37):
- `renda_pc` = **`R$ 2.042,10`**
- `disp_mil` = **`572,8` dispensações / 1.000 hab**

---

### Passo 2 — Consulta do Painel ao Warehouse (`src/dashboard/queries.py`)

1. **`renda_media_per_capita`** é lida por `carregar_indicadores_socioeconomicos()` (`src/dashboard/queries.py`, linhas 323–400):
   - Quando o pipeline dbt foi executado, consulta `dbt_marts.fct_socioeconomico_municipio` e `dbt_marts.fct_socioeconomico_uf`:
     ```sql
     SELECT f.id_municipio, mu.codigo_ibge, f.regiao, f.pib_mil_reais,
            f.renda_media_per_capita, f.pct_sem_instrucao, f.pct_superior
     FROM dbt_marts.fct_socioeconomico_municipio f
     JOIN municipio mu ON mu.id_municipio = f.id_municipio
     WHERE f.ano = 2020;
     ```
   - Caso os marts dbt não estejam materializados, executa o fallback equivalente direto em `public.ibge_renda_municipio` e `public.ibge_renda_uf` (linhas 361–394).
2. **`volume_ativo` (`dispensacoes`) e `populacao`** são lidos por `carregar_dados_per_capita()` (`src/dashboard/queries.py`, linhas 159–184) sobre a view materializada `public.agg_venda_mensal_municipio` (`sql/18`) em `LEFT JOIN` com `public.ibge_populacao_municipio` (`sql/08`).

---

### Passo 3 — Transformações no dbt e no SQL (`dbt/models/` e `sql/11–18`)

#### Ramo A — Renda Domiciliar per Capita (no dbt)
1. **Mart (`dbt/models/marts/fct_socioeconomico_municipio.sql` e `fct_socioeconomico_uf.sql`):** projeta `renda_media_per_capita` (e `ano_renda = 2022`) ao lado de `dispensacoes_por_mil_habitantes` e `antimicrobianos_por_mil_habitantes`.
2. **Intermediate (`dbt/models/intermediate/int_socioeconomico_municipio.sql`):** seleciona a edição mais recente do Censo em `stg_ibge_renda_municipio` e faz `LEFT JOIN` por `id_municipio` com as vendas anuais somadas de `int_venda_mensal_municipio`.
3. **Staging (`dbt/models/staging/stg_ibge_renda_municipio.sql` e `stg_ibge_renda_uf.sql`):** projeta `id_municipio` (ou `trim(sigla_uf)`), `ano` e `renda_media_per_capita::numeric` a partir de `{{ source('farmadata', 'ibge_renda_municipio') }}` e `{{ source('farmadata', 'ibge_renda_uf') }}`.

#### Ramo B — Dispensações per Capita (no SQL e na Camada Semântica `mrt_metricas`)
1. **View materializada (`sql/18_agregados_painel_consumo.sql`):** `agg_venda_mensal_municipio` agrupa `public.fato_venda_medicamento` × `public.dim_municipio` por `(id_municipio, id_periodo)` contando `COUNT(*)::bigint AS dispensacoes`.
2. **Fato dimensional (`sql/12_dimensional_fato_venda.sql`):** `carregar_fato_venda_medicamento()` copia as 68.264.756 dispensações de `public.venda_medicamento` resolvendo a chave `sk_municipio` vigente em `public.dim_municipio` (`sql/11`).
3. **Convergência com o ETL Reverso (`dbt_marts.mrt_metricas`):** em paralelo, `stg_venda_medicamento` → `int_venda_classificada` → `int_venda_mensal_municipio` → `fct_venda_mensal_municipio` → `mrt_metricas` calcula exatamente a mesma razão (na escala por 100.000 habitantes: `dispensacoes_por_100k_hab` = $100 \times \text{disp\_mil}$), cuja variante `antimicrobianos_por_100k_hab` alimenta o filtro de **percentil 95 municipal** do **ETL Reverso**.

---

### Passo 4 — Tabelas OLTP de Origem no PostgreSQL (`sql/07`, `sql/08` e `sql/15`)

- `public.ibge_renda_municipio` (`sql/15_ibge_socioeconomico.sql`): armazena `(id_municipio, ano = 2022, renda_media_per_capita)` com `CHECK (renda_media_per_capita >= 0)`; e `public.ibge_renda_uf` armazena `(sigla_uf = 'RS', ano = 2022, renda_media_per_capita = 2042.11)`.
- `public.ibge_populacao_municipio` (`sql/08_ibge_populacao_municipio.sql`): armazena `(id_municipio, ano = 2020, populacao)` — ex.: Porto Alegre (`codigo_ibge = 4314902`) com `1.488.252` habitantes em 2020.
- `public.venda_medicamento` (`sql/07_venda_medicamento.sql`): armazena uma linha por dispensação carregada dos 12 arquivos `EDA_Industrializados_202001.csv` … `202012.csv`.

---

### Passo 5 — Scripts de Ingestão (`scripts/carregar_*.js`)

1. **`scripts/carregar_ibge_socioeconomico.js`:** lê o mapa `codigo_ibge → id_municipio` em `public.municipio` (preenchido antes por `scripts/carregar_ibge_populacao.js`), requisita o JSON da API SIDRA v3 para a tabela `10295` / variável `13431`, descarta valores não numéricos (`"-"`, `".."`, `"..."`, `"X"`) e executa `INSERT INTO ibge_renda_municipio ... ON CONFLICT (id_municipio, ano) DO UPDATE` (e o análogo para `ibge_renda_uf`).
2. **`scripts/carregar_ibge_populacao.js`:** casa `(nome_municipio, sigla_uf)` contra a API de Localidades do IBGE para gravar `municipio.codigo_ibge` e consulta a tabela `6579` / variável `9324` para gravar `ibge_populacao_municipio`.
3. **`scripts/carregar_sngpc.js`:** baixa cada CSV mensal da Anvisa para `tmp/`, valida `NU_ANO_VENDA`, `NU_MES_VENDA`, `SG_UF_VENDA`, `NO_MUNICIPIO_VENDA`, `DS_PRINCIPIO_ATIVO`, `DS_DESCRICAO_APRESENTACAO` e `QTD_VENDIDA`, e carrega atomicamente em `public.venda_medicamento`.

---

### Passo 6 — URLs Públicas Oficiais (Auditoria Externa Direta)

Qualquer pessoa pode abrir diretamente no navegador ou via `curl` as três URLs públicas abaixo para conferir os valores brutos na origem governamental:

1. **Renda domiciliar per capita — IBGE / SIDRA (Censo 2022, Tabela 10295, Variável 13431):**
   - Todos os municípios (N6):
     `https://servicodados.ibge.gov.br/api/v3/agregados/10295/periodos/2022/variaveis/13431?localidades=N6[all]`
   - Consulta pontual de Porto Alegre (`N6[4314902]`) ou Rio Grande do Sul (`N3[43]`):
     `https://servicodados.ibge.gov.br/api/v3/agregados/10295/periodos/2022/variaveis/13431?localidades=N3[43]`
     *(retorna `"serie": {"2022": "2042.11"}` em R$/mês, arredondado para `2042.1` no ranking da evidência)*
   - Interface web SIDRA: `https://sidra.ibge.gov.br/tabela/10295`

2. **População estimada — IBGE / SIDRA (Estimativas de População 2020, Tabela 6579, Variável 9324):**
   - Todos os municípios (N6):
     `https://servicodados.ibge.gov.br/api/v3/agregados/6579/periodos/2020/variaveis/9324?localidades=N6[all]`
   - Consulta pontual de Porto Alegre (`N6[4314902]`):
     `https://servicodados.ibge.gov.br/api/v3/agregados/6579/periodos/2020/variaveis/9324?localidades=N6[4314902]`

3. **Dispensações de medicamentos — Anvisa / SNGPC (Dados Abertos, CSVs mensais de 2020):**
   - Arquivos brutos (`01` a `12`):
     `https://dados.anvisa.gov.br/dados/SNGPC/Industrializados/EDA_Industrializados_202001.csv` *(até `202012.csv`)*
   - Catálogo oficial no Portal Brasileiro de Dados Abertos:
     `https://dados.gov.br/dados/conjuntos-dados/venda-de-medicamentos-controlados-e-antimicrobianos---medicamentos-industrializados`
