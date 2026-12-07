# FarmaData

> Projeto da disciplina Sistemas de Bancos de Dados 2 — UnB.  
> Análise de venda de medicamentos controlados e antimicrobianos no Brasil (SNGPC/Anvisa, ano configurável).

**Pergunta de gestão:** Quais princípios ativos, classes terapêuticas e municípios concentram o maior volume de dispensações no Brasil, e de que forma indicadores demográficos per capita (IBGE População e Faixa Etária), condições clínicas diagnósticas (DATASUS CID-10) e fatores socioeconômicos (IBGE PIB dos Municípios e renda e escolaridade do Censo 2022) explicam as diferenças de consumo entre municípios e entre estados?

> Na E4 a hipótese de sazonalidade climática (INMET) foi retirada: a correlação com temperatura não se sustentou. Medição e substituição em [`docs/CORRELACOES.md`](CORRELACOES.md).

**[📊 Abrir o painel público (2020)](painel/)**: mapa por estado, série mensal por região e o que explica cada remédio, sem precisar instalar nada.

<center>
<table style="width: 100%;">
    <tr>
        <td align="center" style="width: 25%;">
            <a href="https://github.com/gabrielfreitass1">
                <img style="border-radius: 50%;" src="https://github.com/gabrielfreitass1.png" width="100px;" alt="Gabriel Freitas Balbino"/>
                <br />
                <sub><b>Gabriel Freitas Balbino</b></sub>
            </a>
            <br />
            <sub><b>180075462</b></sub>
        </td>
        <td align="center" style="width: 25%;">
            <a href="https://github.com/Edumorais08">
                <img style="border-radius: 50%;" src="https://github.com/Edumorais08.png" width="100px;" alt="Eduardo de Almeida Morais"/>
                <br />
                <sub><b>Eduardo de Almeida Morais</b></sub>
            </a>
            <br />
            <sub><b>231011275</b></sub>
        </td>
        <td align="center" style="width: 25%;">
            <a href="https://github.com/Ruan-Carvalho">
                <img style="border-radius: 50%;" src="https://github.com/Ruan-Carvalho.png" width="100px;" alt="Ruan Sobreira Carvalho"/>
                <br />
                <sub><b>Ruan Sobreira Carvalho</b></sub>
            </a>
            <br />
            <sub><b>211043763</b></sub>
        </td>
        <td align="center" style="width: 25%;">
            <a href="https://github.com/JoaoPedro2206">
                <img style="border-radius: 50%;" src="https://github.com/JoaoPedro2206.png" width="100px;" alt="João Pedro Ferreira Moraes"/>
                <br />
                <sub><b>João Pedro Ferreira Moraes</b></sub>
            </a>
            <br />
            <sub><b>231028989</b></sub>
        </td>
    </tr>
    <tr>
        <td align="center" style="width: 25%;">
            <a href="https://github.com/jpaulohe4rt">
                <img style="border-radius: 50%;" src="https://github.com/jpaulohe4rt.png" width="100px;" alt="João Paulo Lima da Silva"/>
                <br />
                <sub><b>João Paulo Lima da Silva</b></sub>
            </a>
            <br />
            <sub><b>190030755</b></sub>
        </td>
        <td align="center" style="width: 25%;">
            <a href="https://github.com/paolaalim">
                <img style="border-radius: 50%;" src="https://github.com/paolaalim.png" width="100px;" alt="Paola Rebeca Nascimento"/>
                <br />
                <sub><b>Paola Rebeca Nascimento</b></sub>
            </a>
            <br />
            <sub><b>Membro da Squad</b></sub>
        </td>
        <td align="center" style="width: 25%;">
            <a href="https://github.com/PedroSiq">
                <img style="border-radius: 50%;" src="https://github.com/PedroSiq.png" width="100px;" alt="Pedro Augusto Sousa Siqueira"/>
                <br />
                <sub><b>Pedro Augusto Sousa Siqueira</b></sub>
            </a>
            <br />
            <sub><b>Membro da Squad</b></sub>
        </td>
        <td align="center" style="width: 25%;"></td>
    </tr>
</table>
</center>
---

## 🧭 Navegação da Documentação

### Releases
* [Release Notes E4 — Camada semântica, painel e disponibilização (Tag e4)](entregas/E4.md)
* [Release Notes E3 — Modelo dimensional, orquestração e painel analítico (Tag e3)](entregas/E3.md)
* [Release Notes E2 — Ingestão em Lote e Captura de Mudanças (Tag e2)](entregas/E2.md)
* [Release Notes E1 — Sistema de Origem OLTP (Tag e1)](entregas/E1.md)

### Decisões Arquiteturais (ADRs)
* [ADR-001: Modelagem do Sistema de Origem FarmaData](adr/ADR-001.md)
* [ADR-002: Mecanismo de Ingestão e Formato Aberto](adr/ADR-002.md)
* [ADR-003: Realocar eventos atrasados para o período da dispensação](adr/ADR-003.md)
* [ADR-004: Modelo dimensional e dimensão de variação lenta (SCD)](adr/ADR-004.md)
* [ADR-005: Disponibilização — camada semântica, painel e ETL reverso (revisado na E4)](adr/ADR-005.md)

### Execução e Arquitetura
* [Diário de Bordo (Semanas 7 a 16)](diario/DIARIO_DE_BORDO.md)
* [Arquitetura da Plataforma](ARQUITETURA.md)
* [Captura de Mudanças no OLTP — CDC](CDC.md)
* [Camada Analítica Lakehouse e Benchmark](CAMADA_ANALITICA.md)
* [Camada semântica — métricas](METRICAS.md)
* [ETL reverso — fila mensal da vigilância sanitária](ETL_REVERSO.md)
* [Painel público (GitHub Pages)](painel/)
* [Modelo Dimensional e SCD2](MODELO_DIMENSIONAL.md)
* [Suíte de Qualidade dos Dados](QUALIDADE_DADOS.md)
* [Otimização de Performance e Planos de Execução (EXPLAIN)](performance/RELATORIO_PERFORMANCE.md)
* [Orquestração (Airflow): retry, backfill e evidências](orchestration/README.md)
* [Bases Públicas Complementares](BASES_PUBLICAS.md)
* [Correlação Socioeconômica (PIB, renda e escolaridade)](CORRELACOES.md)
* [Dicionário de Dados Geral (todas as bases, OLTP, agregados e marts)](dicionario/README.md)
* [Dicionário de dados: indicadores socioeconômicos do IBGE](dicionario/IBGE_SOCIOECONOMICO.md)
* [Linhagem Ponta a Ponta e Exemplo Trabalhado](LINHAGEM.md)
* [Catálogo Interativo do dbt (`dbt docs`)](https://gabrielfreitass1.github.io/FarmaData/catalogo/) ([arquivo local](catalogo/index.html))
* [Consultas Analíticas](QUERIES.md)
* [LGPD: inventário, reidentificação, retenção e controle de acesso](LGPD.md)
* [Declaração de Uso de IA](https://github.com/gabrielfreitass1/FarmaData/blob/main/AI-USAGE.md)

---

## Pré-requisitos

| Ferramenta | Versão |
|------------|--------|
| Docker + Docker Compose v2 | 24.x |
| Node.js (opcional, fora do Docker) | 20.x |

---

## Como rodar

```bash
docker compose up
```

Isso sobe o PostgreSQL, aplica todas as migrações em ordem, baixa os CSVs da Anvisa e popula o banco. Espere entre 20–60 minutos dependendo da conexão.

Para sobrescrever credenciais ou ano de recorte, crie um `.env`:

```env
POSTGRES_USER=postgres
POSTGRES_PASSWORD=postgres
POSTGRES_DB=farmadata
POSTGRES_PORT=5432
ANO_RECORTE=2020
```

### Painel analítico (Streamlit)

Com a carga terminada (`docker compose logs -f carga` até o container sair):

```bash
make modelo-dimensional   # constrói dim_municipio (SCD2), fato_venda_medicamento e os agregados do painel
make dashboard            # sobe o painel em http://localhost:8501
```

O painel tem seis abas:

| Aba | Pergunta |
|---|---|
| 1. Territorial & Per Capita | Quais municípios e estados concentram as dispensações, em volume e por habitante? |
| 2. Renda e consumo | A renda explica onde se compra mais remédio? Mapa de acima/abaixo do esperado pela renda |
| 3. O que explica cada remédio | Antibiótico segue a renda; psicotrópico (Portaria 344) segue a idade e a escolaridade. Compara municípios ou estados, com mapa |
| 4. Evolução mensal & princípios ativos | Como a dispensação varia mês a mês e quais princípios ativos lideram em cada estado? |
| 5. Idade e sexo | Quem recebe mais antimicrobiano? Curva por idade e mapa por estado ajustado pela idade |
| 6. Diagnósticos (CID-10) | Para quais diagnósticos se vende antimicrobiano? |

Filtros da barra lateral, aplicados às abas: **região**, **UF**, **comparar UFs lado a lado** (2 a 4), **classe** (todas as vendas, antimicrobianos ou psicotrópicos da Portaria 344) e **métrica** (dispensações ou embalagens).

- Sem `make modelo-dimensional`, a fato fica vazia e o painel mostra **ERRO de freshness** em vez dos gráficos (a regra trata tabela nunca construída como ERRO).
- **Primeira carga abaixo de 1 s** (p50 de 0,28 s em `make benchmark-painel`, contra 524 s lendo a fato), porque o painel lê views materializadas preenchidas por `make agregados-painel`:
  - `sql/16`: `agg_antimicrobiano_uf_faixa_sexo` (idade e sexo);
  - `sql/17`: `agg_portaria344_municipio_classe` (psicotrópicos por classe);
  - `sql/18`: `agg_venda_mensal_municipio`, `agg_principio_ativo_uf` e `agg_cid10_uf` (mensal, princípios ativos e CID-10).
- Todo o SQL do painel fica em `src/dashboard/queries.py`, que lê os agregados e os marts do dbt (`SEMANTIC_SCHEMA`, padrão `dbt_marts`). Com `DATABASE_URL_RESTRITO` definido, idade, sexo e CID-10 vêm pelo role restrito da LGPD, com grupos de menos de 5 vendas suprimidos no próprio SQL.
- Os mapas usam as malhas do IBGE versionadas em `data/geo/`. Para baixar de novo: `make malhas`.
- Sem `make` (Windows sem Git Bash/WSL): `docker compose up -d db` e depois `docker compose up dashboard`.

Decisão e benchmark em [`docs/adr/ADR-005.md`](adr/ADR-005.md).

### Camada semântica (`dbt_marts.mrt_metricas`)

Cada métrica é calculada uma vez, no modelo dbt `mrt_metricas`, e os três consumidores só leem dali: o painel Streamlit, o painel público do GitHub Pages e o ETL reverso. Assim o mesmo número aparece em todo lugar.

| Métrica | Fórmula | Unidade |
|---|---|---|
| `dispensacoes_total` | contagem de vendas | dispensações |
| `dispensacoes_antimicrobiano` | contagem de vendas de antimicrobianos | dispensações |
| `quantidade_total` | soma das quantidades vendidas | embalagens |
| `populacao` | população IBGE do grão | habitantes |
| `dispensacoes_por_100k_hab` | total × 100.000 / população | por 100 mil hab. |
| `antimicrobianos_por_100k_hab` | antimicrobianos × 100.000 / população | por 100 mil hab. |
| `pct_antimicrobianos` | antimicrobianos × 100 / total | % |

- **Grãos:** município, UF, região e Brasil, por mês e por ano.
- **Regra:** as taxas são recalculadas em cada grão como soma/soma. O consumidor filtra o grão (`nivel_territorial`, `nivel_tempo`) e nunca reagrega uma taxa, porque a média das taxas dos municípios não é a taxa da UF.
- **Testes:** `assert_metricas_total_igual_fato` confere, em todo grão, que a soma bate com a tabela de origem; `assert_metricas_faixas_validas` confere faixas e preenchimento. `make test-dbt` prova que o primeiro falha quando uma linha diverge, e `make test-consumo-duplo` confere que painel, `mrt_metricas` e `sql/18` dão o mesmo número.

Na DAG mensal, a task `atualizar_semantica` reconstrói o mart. Para construir à mão, com o Airflow no ar (`make airflow-up`):

```bash
docker exec -w /opt/farmadata/dbt farmadata_airflow dbt build --select +mrt_metricas --profiles-dir /opt/farmadata/airflow/dbt_profiles
```

Sem o mart, o painel usa os agregados do `sql/18` como contingência. Lista completa, granularidade e exemplos de consulta em [`docs/METRICAS.md`](METRICAS.md); decisão (mart dbt em vez de MetricFlow) no [`docs/adr/ADR-005.md`](adr/ADR-005.md).

### Indicadores socioeconômicos (PIB, renda e escolaridade)

O `docker compose up` já carrega o PIB dos Municípios e a renda e a escolaridade do Censo 2022. Num banco carregado antes da E4:

```bash
make carga-socioeconomico   # cria as tabelas do sql/15 e busca PIB, renda e escolaridade na API do IBGE (idempotente)
make agregados-painel       # agregados do painel (sql/16, sql/17 e sql/18)
make correlacao             # correlação com a dispensação per capita (docs/evidencias/correlacao_socioeconomica.txt)
```

Sem `make` (PowerShell ou cmd), os mesmos passos. O `-f` lê o SQL já montado dentro do container do banco; redirecionar o arquivo pelo PowerShell estraga os acentos:

```powershell
docker compose exec -T db psql -U postgres -d farmadata -v ON_ERROR_STOP=1 -q -f /docker-entrypoint-initdb.d/15_ibge_socioeconomico.sql
docker compose run --rm carga node scripts/carregar_ibge_socioeconomico.js
docker compose exec -T db psql -U postgres -d farmadata -v ON_ERROR_STOP=1 -q -f /docker-entrypoint-initdb.d/16_agregado_perfil_etario.sql -f /docker-entrypoint-initdb.d/17_agregado_portaria_344.sql -f /docker-entrypoint-initdb.d/18_agregados_painel_consumo.sql
docker compose exec -T db psql -U postgres -d farmadata -c "SET work_mem = '512MB';" -c "REFRESH MATERIALIZED VIEW agg_antimicrobiano_uf_faixa_sexo;" -c "REFRESH MATERIALIZED VIEW agg_portaria344_municipio_classe;" -c "REFRESH MATERIALIZED VIEW agg_venda_mensal_municipio;" -c "REFRESH MATERIALIZED VIEW agg_principio_ativo_uf;" -c "REFRESH MATERIALIZED VIEW agg_cid10_uf;"
docker compose run --rm dashboard sh -c "pip install -q -r src/dashboard/requirements.txt && python scripts/correlacao_socioeconomica.py"
```

Se o banco foi criado antes destes arquivos existirem, rode `docker compose up -d db` antes, para o container montar os SQL novos.

A aba 2 do painel ("Renda e consumo") compara municípios ou estados; a aba 3 ("O que explica cada remédio") separa antimicrobianos e psicotrópicos. Resultados em [`docs/CORRELACOES.md`](CORRELACOES.md); dicionário das tabelas novas em [`docs/dicionario/IBGE_SOCIOECONOMICO.md`](dicionario/IBGE_SOCIOECONOMICO.md).

### LGPD e controle de acesso

Papéis de menor privilégio (`painel_publico` por coluna, `analista_uf` por linha), supressão k < 5 e descarte. Análise completa em [`docs/LGPD.md`](LGPD.md).

```bash
make lgpd-acesso            # aplica papéis, RLS, views suprimidas e retenção num banco já criado
make test-lgpd              # acesso permitido/negado e descarte, em banco temporário
make lgpd-reidentificacao   # mede os grupos com k < 5 na base carregada
make lgpd-descarte          # simula o descarte do que passou do prazo (EXECUTAR=1 descarta)
```

Para o painel usar o papel restrito, defina a senha com `make lgpd-senha-painel` e coloque no `.env`:

```env
DATABASE_URL_RESTRITO=postgresql://painel_publico:<senha>@farmadata_db:5432/farmadata
```

### Catálogo, linhagem e dicionário de dados

Todas as bases públicas, tabelas OLTP, views materializadas, estruturas LGPD, modelos dbt e `exposures` estão documentados com origem, tipo, unidade e nulos esperados:

* **Dicionário de dados completo:** [`docs/dicionario/README.md`](dicionario/README.md)
* **Linhagem ponta a ponta + exemplo trabalhado (card da Aba 2 até URLs da Anvisa e do IBGE):** [`docs/LINHAGEM.md`](LINHAGEM.md)
* **Catálogo interativo (`dbt docs`):** [`docs/catalogo/index.html`](catalogo/index.html) (publicado no GitHub Pages em `/catalogo/`)

Para regenerar o catálogo estático e validar 100% das descrições em banco temporário isolado (zero dados pessoais):

```bash
make catalogo
```

### Painel público (estático)

Export de `dbt_marts.mrt_metricas` (só UF/ano e região/mês) e a página em [`painel/`](painel/), com mapa por UF, volume, taxa e série mensal por região:

```bash
make exportar-metricas
make painel-estatico          # http://localhost:8088/docs/painel/
make medir-painel-estatico
```

No GitHub Pages o workflow copia o JSON e a malha de UF para junto da página antes do `mkdocs build`. Renda, idade, princípio ativo e CID-10 ficam no painel Streamlit.

### ETL reverso (fila da vigilância sanitária)

Todo mês, a task `publicar_fiscalizacao` da DAG lê `dbt_marts.mrt_metricas` e grava no schema `operacional` (`sql/21_etl_reverso.sql`) os municípios com mais de 30 mil habitantes acima do P95 de antimicrobianos por 100 mil habitantes. A publicação é transacional e idempotente e preserva o status de revisão. Detalhes em [`docs/ETL_REVERSO.md`](ETL_REVERSO.md).

```bash
make test-etl-reverso PERIODO_ETL_REVERSO=202006   # mesma lista do mart, sem duplicar, status preservado
make test-etl-reverso-airflow                      # destino falha duas vezes e a task publica no retry
make benchmark-etl-reverso PERIODO_ETL_REVERSO=202006   # push × CSV agendado
docker exec farmadata_airflow python /opt/farmadata/scripts/consumir_fiscalizacao.py 202006 --saida /tmp/fiscalizacao_202006.csv
```

### Camada analítica (Delta Lake + Parquet)

Com o banco já carregado:

```bash
make lakehouse        # exporta para data/lakehouse/delta, compacta e valida com DuckDB
make lakehouse-bench  # benchmark de layout antes/depois
```

Detalhes e justificativas em [`docs/CAMADA_ANALITICA.md`](CAMADA_ANALITICA.md).

---

## Estrutura

```
FarmaData/
├── sql/
│   ├── 01_geografia_uf.sql         # UF: 27 registros fixos
│   ├── 02_geografia_municipio.sql  # Municípios (populado pela carga)
│   ├── 03_tempo_periodo.sql        # 12 meses de um ano
│   ├── 04_medicamento.sql          # Princípio ativo + apresentação
│   ├── 05_cid10.sql                # Estrutura da tabela CID-10
│   ├── 05_carga_catalogo_cid10.sql # Carga do catálogo DATASUS (gerado)
│   ├── 06_prescritor_listas.sql    # Conselhos + listas fixas Anvisa
│   ├── 07_venda_medicamento.sql    # Tabela fato + índices
│   ├── 08_ibge_populacao_municipio.sql # Estrutura: população por município/ano (IBGE)
│   ├── 09_clima_mensal_uf.sql      # Estrutura: clima mensal por UF (INMET)
│   ├── 10_ibge_populacao_faixa_etaria_municipio.sql # Estrutura: população por faixa etária/município (IBGE)
│   ├── 11_dimensional_dim_municipio_scd.sql # dim_municipio com histórico (SCD2)
│   ├── 12_dimensional_fato_venda.sql # Fato do modelo estrela
│   ├── 13_controle_build.sql       # Quando cada tabela foi construída (usado pelo freshness)
│   ├── 14_otimizacao_performance.sql # Índices e estatísticas da camada de consumo
│   ├── 15_ibge_socioeconomico.sql  # Estrutura: PIB, renda e escolaridade por município e UF (IBGE)
│   ├── 16_agregado_perfil_etario.sql # Agregado do painel: idade e sexo
│   ├── 17_agregado_portaria_344.sql # Agregado do painel: psicotrópicos por classe
│   ├── 18_agregados_painel_consumo.sql # Agregados do painel: mensal, princípios ativos e CID-10
│   ├── 19_lgpd_acesso.sql          # LGPD: papéis, GRANT por coluna, RLS e views suprimidas
│   ├── 20_lgpd_retencao.sql        # LGPD: prazos de retenção e função de descarte
│   └── 21_etl_reverso.sql          # Destino operacional do ETL reverso (schema operacional)
├── scripts/
│   ├── carregar_cid10.js           # Gera 05_carga_catalogo_cid10.sql
│   ├── carregar_sngpc.js           # Download + carga dos CSVs SNGPC
│   ├── carregar_ibge_populacao.js  # codigo_ibge + população por município (IBGE/SIDRA)
│   ├── carregar_ibge_faixa_etaria.js # População por faixa etária/município (IBGE/SIDRA, Censo 2022)
│   ├── carregar_ibge_socioeconomico.js # PIB dos Municípios, renda e escolaridade do Censo 2022 (IBGE/SIDRA)
│   ├── correlacao_socioeconomica.py # Correlação dispensação per capita × PIB, renda e escolaridade
│   ├── exportar_metricas.py        # Export de mrt_metricas para o painel público (JSON e Parquet)
│   ├── etl_reverso.py              # Publicação da fila da vigilância no schema operacional
│   ├── consumir_fiscalizacao.py    # Consumidor da fila: gera o CSV do mês
│   └── carregar_inmet.js           # Clima mensal por UF (INMET, dados históricos por estação)
├── dbt/                            # Staging, intermediate e marts, inclusive mrt_metricas
├── airflow/                        # DAG mensal: carga, modelo dimensional, dbt e ETL reverso
├── src/dashboard/                  # Painel Streamlit
├── docs/                           # ADRs, entregas, dicionário, evidências e painel público
├── docker-compose.yml
└── README.md
```

---

## Esquema

```
unidade_federativa ──► municipio ──────────────────────┐
periodo ────────────────────────────────────────────────┤
medicamento ────────────────────────────────────────────┤──► venda_medicamento
conselho_profissional ──────────────────────────────────┤
tipo_receituario ───────────────────────────────────────┤
unidade_medida / unidade_idade ─────────────────────────┤
cid10 ──────────────────────────────────────────────────┘
```

---

## Fontes de dados

| Fonte | URL | Script |
|-------|-----|--------|
| SNGPC / Anvisa | https://dados.gov.br/dados/conjuntos-dados/venda-de-medicamentos-controlados-e-antimicrobianos---medicamentos-industrializados | `scripts/carregar_sngpc.js` |
| CID-10 DATASUS | https://datasus.saude.gov.br/transferencia-de-arquivos/ | `scripts/carregar_cid10.js` |
| População por município (IBGE/SIDRA) | https://servicodados.ibge.gov.br/api/v3/agregados/6579 | `scripts/carregar_ibge_populacao.js` |
| População por faixa etária/município (IBGE/SIDRA, Censo 2022) | https://servicodados.ibge.gov.br/api/v3/agregados/9514 | `scripts/carregar_ibge_faixa_etaria.js` |
| PIB dos Municípios (IBGE/SIDRA, tabela 5938, variável 37) | https://sidra.ibge.gov.br/tabela/5938 | `scripts/carregar_ibge_socioeconomico.js` |
| Renda domiciliar per capita (IBGE/SIDRA, Censo 2022, tabela 10295, variável 13431) | https://sidra.ibge.gov.br/tabela/10295 | `scripts/carregar_ibge_socioeconomico.js` |
| Escolaridade das pessoas de 25 anos ou mais (IBGE/SIDRA, Censo 2022, tabela 10061) | https://sidra.ibge.gov.br/tabela/10061 | `scripts/carregar_ibge_socioeconomico.js` |
| Clima mensal por UF (INMET) | https://portal.inmet.gov.br/dadoshistoricos | `scripts/carregar_inmet.js` |

### Bases complementares ao SNGPC

Levantamento completo em [`BASES_PUBLICAS.md`](BASES_PUBLICAS.md). Status:

| Base | Status |
|------|--------|
| IBGE — população por município | ✅ incorporada |
| IBGE — população por faixa etária/município | ✅ incorporada |
| IBGE — PIB dos Municípios | ✅ incorporada (E4) |
| IBGE — renda domiciliar per capita (Censo 2022) | ✅ incorporada (E4) |
| IBGE — escolaridade dos adultos (Censo 2022) | ✅ incorporada (E4), aba 3 |
| IBGE — saneamento (Censo 2022) | 🧪 testado na E4, não incorporado (não acrescenta à renda) |
| INMET — clima mensal por UF | ✅ carregada; retirada do painel e dos modelos analíticos do dbt na E4 (só o staging `stg_clima_mensal_uf` continua, sem uso; não explica o consumo de 2020, ver `docs/CORRELACOES.md`) |


> Os municípios são extraídos automaticamente dos próprios CSVs do SNGPC durante a carga — não requerem fonte ou script separados.
>
> Outras bases públicas avaliadas para cruzamento com o SNGPC (e o motivo de ainda não terem entrado no banco) estão em [`BASES_PUBLICAS.md`](BASES_PUBLICAS.md).

---

## Volume 

| Métrica | Valor |
|---------|-------|
| Registros em `venda_medicamento` | 68.264.756 (12 arquivos mensais) |
| Municípios distintos | 5088 |
| Princípios ativos distintos | 1231 |
| Tamanho em disco (com índices) | 10 GB |


---

## Ingestão em lote (SNGPC) — idempotência e reexecução
 
**Chave de idempotência:** o arquivo de origem (`EDA_Industrializados_AAAAMM.csv` → `venda_medicamento.arquivo_origem`).
Cada arquivo é carregado numa única transação: `DELETE` das linhas do arquivo → `COPY` → upsert em `carga_arquivo`.
Se algo falha, o `ROLLBACK` mantém o estado anterior; reexecutar nunca duplica linhas.
 
**Carga incremental:** `carga_arquivo` registra o que já foi carregado; uma nova execução processa só os meses ainda
ausentes (`make carga-incremental`). Um mês novo publicado pela Anvisa entra sozinho, sem tocar nos demais.
 
| Quero... | Comando |
|---|---|
| Carga completa/incremental | `make carga-incremental` |
| Só alguns meses | `make carga-sngpc MESES=202001,202002` |
| Recarregar mesmo já carregado | `make carga-sngpc MESES=202001 FORCE=1` |
| Provar a idempotência | `make test-idempotencia MES=202001` (evidência em `docs/evidencias/idempotencia.txt`) |
 
**O que esperar:** arquivo já carregado → `[SKIP]`; recarga → `[↻] N linhas anteriores removidas` e contagem final idêntica;
~260 s por mês (6 milhões de linhas). Duas cargas simultâneas são bloqueadas por advisory lock.
 
**Limitações assumidas:** a granularidade de reprocessamento é o arquivo mensal (não a linha); o `DELETE` de ~6 milhões
de linhas gera bloat — a evolução natural é particionar `venda_medicamento` por `id_periodo` e usar `TRUNCATE` da partição.

## Dado atrasado

A janela da linha é o mês da venda (`nu_ano_venda`, `nu_mes_venda`), não o mês do CSV. Decisão e motivos em [`docs/adr/ADR-003.md`](adr/ADR-003.md).

| Situação | O que a carga faz |
|---|---|
| Mês da venda = mês do arquivo, dentro do recorte | Insere nesse período |
| Mês da venda diferente do arquivo, dentro do recorte | Insere no período da venda e registra em `carga_arquivo.eventos_atrasados` |
| Mês da venda fora do recorte | Descarta e registra `periodo_fora_do_recorte` em `motivos_rejeicao` |

Um atraso de dias que permanece no mesmo mês não muda a janela: a publicação não traz o dia.

`make simular-atraso` carrega `scripts/fixtures/dado_atrasado/EDA_Industrializados_202002.csv` num banco descartável. A saída fica em `docs/evidencias/dado_atrasado.txt`.

`make reprocessar-janela` carrega o CSV de janeiro, em seguida o de fevereiro, e recarrega fevereiro. A saída fica em `docs/evidencias/reprocessamento_janela.txt`.

## Sem Docker

```bash
npm install
psql -d farmadata -f sql/01_geografia_uf.sql
psql -d farmadata -f sql/02_geografia_municipio.sql
psql -d farmadata -f sql/03_tempo_periodo.sql
psql -d farmadata -f sql/04_medicamento.sql
psql -d farmadata -f sql/05_cid10.sql
node scripts/carregar_cid10.js
psql -d farmadata -f sql/05_carga_catalogo_cid10.sql
psql -d farmadata -f sql/06_prescritor_listas.sql
psql -d farmadata -f sql/07_venda_medicamento.sql
psql -d farmadata -f sql/08_ibge_populacao_municipio.sql
psql -d farmadata -f sql/09_clima_mensal_uf.sql
psql -d farmadata -f sql/10_ibge_populacao_faixa_etaria_municipio.sql
DATABASE_URL=postgres://postgres:postgres@localhost:5432/farmadata node scripts/carregar_sngpc.js
DATABASE_URL=postgres://postgres:postgres@localhost:5432/farmadata node scripts/carregar_ibge_populacao.js
DATABASE_URL=postgres://postgres:postgres@localhost:5432/farmadata node scripts/carregar_ibge_faixa_etaria.js
DATABASE_URL=postgres://postgres:postgres@localhost:5432/farmadata node scripts/carregar_inmet.js
```
