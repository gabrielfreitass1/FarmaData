# FarmaData

> Projeto da disciplina Sistemas de Bancos de Dados 2 — UnB.  
> Análise de venda de medicamentos controlados e antimicrobianos no Brasil (SNGPC/Anvisa, ano configurável).

**Pergunta de gestão:** Quais princípios ativos, classes terapêuticas e municípios concentram o maior volume de dispensações no Brasil, e de que forma indicadores demográficos per capita (IBGE População e Faixa Etária), condições clínicas diagnósticas (DATASUS CID-10) e fatores socioeconômicos (IBGE PIB dos Municípios e renda e escolaridade do Censo 2022) explicam as diferenças de consumo entre municípios e entre estados?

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
            <sub><b>Membro da Squad</b></sub>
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

### Releases do Projeto
* [Release E2 — Ingestão em Lote e Captura de Mudanças (Tag e2)](entregas/E2.md)
* [Release E1 — Modelagem e Fonte Transacional (Tag e1)](entregas/E1.md)

### Arquitetura, Decisões e Execução
* [Diário de Bordo (Semanas 7 a 13)](diario/DIARIO_DE_BORDO.md)
* [ADR-001: Modelagem do Sistema de Origem FarmaData](adr/ADR-001.md)
* [ADR-002: Mecanismo de Ingestão e Formato Aberto](adr/ADR-002.md)
* [ADR-003: Realocar eventos atrasados para o período da dispensação](adr/ADR-003.md)
* [ADR-004: Modelo dimensional e dimensão de variação lenta (SCD)](adr/ADR-004.md)
* [ADR-005: Streamlit conectado ao PostgreSQL Star Schema para o painel analítico](adr/ADR-005.md)
* [Modelo Dimensional e SCD2](MODELO_DIMENSIONAL.md)
* [Orquestração (Airflow)](orchestration/README.md)
* [Camada Analítica e Benchmark](CAMADA_ANALITICA.md)
* [Otimização de Performance e Planos de Execução](performance/RELATORIO_PERFORMANCE.md)
* [Bases Públicas Complementares](BASES_PUBLICAS.md)
* [Correlação Socioeconômica](CORRELACOES.md)
* [Dicionário de Dados Geral](dicionario/README.md)
* [Linhagem Ponta a Ponta e Exemplo Trabalhado](LINHAGEM.md)
* [Catálogo Interativo do dbt (`dbt docs`)](catalogo/index.html)
* [LGPD e Controle de Acesso](LGPD.md)
* [Arquitetura](ARQUITETURA.md)
* [Captura de Mudanças (CDC)](CDC.md)
* [Consultas](QUERIES.md)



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
make modelo-dimensional   # constrói dim_municipio (SCD2) e fato_venda_medicamento
make dashboard            # sobe o painel em http://localhost:8501
```

- Sem `make modelo-dimensional`, a fato fica vazia e o painel mostra **ERRO de freshness** em vez dos gráficos (a regra trata tabela nunca construída como ERRO).
- Na primeira abertura, a aba de clima leva cerca de 50 s (consulta sobre 68 milhões de linhas); depois o cache responde da memória por 1 hora.
- Sem `make` (Windows sem Git Bash/WSL): `docker compose up -d db` e depois `docker compose up dashboard`.

Decisão e benchmark em [`docs/adr/ADR-005.md`](docs/adr/ADR-005.md).

### Camada analítica (Delta Lake + Parquet)

Com o banco já carregado:

```bash
make lakehouse        # exporta para data/lakehouse/delta, compacta e valida com DuckDB
make lakehouse-bench  # benchmark de layout antes/depois
```

Detalhes e justificativas em [Camada Analítica](CAMADA_ANALITICA.md).

---

## Estrutura

```
FarmaData/
├── sql/
│   ├── 01_geografia_uf.sql         # UF: 27 registros fixos
│   ├── 02_geografia_municipio.sql  # Municípios (populado pela carga)
│   ├── 03_tempo_periodo.sql        # 12 meses 
│   ├── 04_medicamento.sql          # Princípio ativo + apresentação
│   ├── 05_cid10.sql                # Estrutura da tabela CID-10
│   ├── 05_carga_catalogo_cid10.sql # Carga do catálogo DATASUS (gerado)
│   ├── 06_prescritor_listas.sql    # Conselhos + listas fixas Anvisa
│   ├── 07_venda_medicamento.sql    # Tabela fato + índices
│   ├── 08_ibge_populacao_municipio.sql # Estrutura: população por município/ano (IBGE)
│   ├── 09_clima_mensal_uf.sql      # Estrutura: clima mensal por UF (INMET)
│   └── 10_ibge_populacao_faixa_etaria_municipio.sql # Estrutura: população por faixa etária/município (IBGE)
├── scripts/
│   ├── carregar_cid10.js           # Gera 05_carga_catalogo_cid10.sql
│   ├── carregar_sngpc.js           # Download + carga dos CSVs SNGPC
│   ├── carregar_ibge_populacao.js  # codigo_ibge + população por município (IBGE/SIDRA)
│   ├── carregar_ibge_faixa_etaria.js # População por faixa etária/município (IBGE/SIDRA, Censo 2022)
│   └── carregar_inmet.js           # Clima mensal por UF (INMET, dados históricos por estação)
├── docker-compose.yml
├── ADR.md                          # Decisão de modelagem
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
| Clima mensal por UF (INMET) | https://portal.inmet.gov.br/dadoshistoricos | `scripts/carregar_inmet.js` |

### Bases complementares ao SNGPC

Levantamento completo em [`BASES_PUBLICAS.md`](BASES_PUBLICAS.md). Status:

| Base | Status |
|------|--------|
| IBGE — população por município | ✅ incorporada |
| IBGE — população por faixa etária/município | ✅ incorporada |
| IBGE — PIB dos Municípios | ✅ incorporada (E4) |
| IBGE — renda domiciliar per capita (Censo 2022) | ✅ incorporada (E4) |
| IBGE — escolaridade dos adultos (Censo 2022) | ✅ incorporada (E4), aba 3 do painel |
| IBGE — saneamento (Censo 2022) | 🧪 testado na E4, não incorporado (não acrescenta à renda) |
| INMET — clima mensal por UF | ✅ carregada; retirada do painel e dos modelos analíticos do dbt na E4 (não explica o consumo de 2020, ver [`CORRELACOES.md`](CORRELACOES.md)) |
| DATASUS/CNES — estabelecimentos de saúde | ⚠️ avaliada, não incorporada (fica para a E3) |
| DATASUS/SIA-SUS — atendimentos ambulatoriais | ⚠️ avaliada, não incorporada (fica para a E3) |
| FIRJAN (IFDM) / Atlas Brasil (IDHM) | ⚠️ avaliada, não incorporada (fica para a E3) |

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

A janela da linha é o mês da venda (`nu_ano_venda`, `nu_mes_venda`), não o mês do CSV. Decisão e motivos em [ADR-003](adr/ADR-003.md).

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
