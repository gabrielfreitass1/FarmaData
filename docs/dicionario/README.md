# Dicionário de Dados Geral — Plataforma FarmaData

Este diretório documenta **todas as bases públicas, tabelas OLTP, tabelas de controle, modelo dimensional (Star Schema + SCD2), views pré-agregadas, estruturas de LGPD, marts do dbt (incluindo a camada semântica `mrt_metricas`), tabela Delta Lake e eventos de CDC** do projeto FarmaData.

Para cada tabela ou modelo, todas as colunas são descritas com os seis atributos padronizados:
**Coluna · Tipo · Descrição · Origem · Unidade · Nulos esperados**.

---

## 1. Mapa dos documentos do dicionário

| Documento | Escopo coberto | Arquivos no repositório |
|---|---|---|
| [SNGPC e Tabelas OLTP](SNGPC_E_OLTP.md) | CSVs brutos da Anvisa, dimensões normalizadas (`unidade_federativa`, `municipio`, `periodo`, `medicamento`), domínios fixos (`conselho_profissional`, `tipo_receituario`, `unidade_medida`, `unidade_idade`), fato `venda_medicamento` e tabelas de controle (`carga_arquivo`, `controle_build`) | `sql/01` a `sql/04`, `sql/06`, `sql/07`, `sql/13`, `scripts/carregar_sngpc.js` |
| [IBGE População, Faixa Etária, Malhas e INMET](IBGE_POPULACAO_E_DEMOGRAFIA.md) | Estimativa populacional (SIDRA 6579), pirâmide etária do Censo 2022 (SIDRA 9514), malhas GeoJSON (`br_uf.geojson`, `br_municipios.geojson`) e base legada de clima do INMET (`clima_mensal_uf`) | `sql/08`, `sql/09`, `sql/10`, `scripts/carregar_ibge_populacao.js`, `scripts/carregar_ibge_faixa_etaria.js`, `scripts/baixar_malhas_ibge.py`, `scripts/carregar_inmet.js` |
| [DATASUS / OMS — Catálogo CID-10](DATASUS_CID10.md) | Categorias e subcategorias oficiais da CID-10 (fonte oficial DATASUS e espelho CSV automatizado) | `sql/05_cid10.sql`, `sql/05_carga_catalogo_cid10.sql`, `scripts/carregar_cid10.js` |
| [IBGE Socioeconômico — PIB, Renda e Escolaridade](IBGE_SOCIOECONOMICO.md) | PIB dos Municípios (SIDRA 5938), rendimento domiciliar per capita (SIDRA 10295) e nível de instrução 25+ anos (SIDRA 10061) no Censo 2022, views `sql/16–17` e modelos socioeconômicos | `sql/15`, `sql/16`, `sql/17`, `scripts/carregar_ibge_socioeconomico.js` |
| [Dimensional SQL, Agregados, LGPD, Lakehouse e CDC](DIMENSIONAL_AGREGADOS_E_LGPD.md) | `dim_municipio` (SCD2), views `dim_*`, `fato_venda_medicamento`, views materializadas do painel (`sql/16–18`), views suprimidas `painel.*` e tabelas `lgpd.*` (`sql/19–20`), Delta Lake/Parquet e envelope Debezium/Kafka | `sql/11`, `sql/12`, `sql/16` a `sql/20`, `scripts/lakehouse/*`, `scripts/cdc/*` |
| [Modelos dbt, Marts e Camada Semântica](DBT_E_MARTS.md) | Camadas `dbt_staging` (18 views), `dbt_intermediate` (4 views), todos os 9 marts em `dbt_marts` (incluindo `mrt_metricas`) e as 3 `exposures` | `dbt/models/**` |

> Para seguir visualmente o caminho completo de cada dado desde a URL pública até o painel e o ETL reverso, consulte [Linhagem de Dados Ponta a Ponta e Exemplo Trabalhado](../LINHAGEM.md) e o [Catálogo Interativo do dbt](../catalogo/index.html).

---

## 2. Inventário consolidado das fontes públicas externas

| Base pública | Órgão / Sistema | Identificador / Tabela | URL pública consumida pelo pipeline | Script de carga | Tabelas de destino (`public`) | Granularidade e recorte | Licença |
|---|---|---|---|---|---|---|---|
| Venda de Medicamentos Industrializados | Anvisa / SNGPC | `EDA_Industrializados_AAAAMM.csv` | `https://dados.anvisa.gov.br/dados/SNGPC/Industrializados/EDA_Industrializados_{AAAAMM}.csv` ([página no dados.gov.br](https://dados.gov.br/dados/conjuntos-dados/venda-de-medicamentos-controlados-e-antimicrobianos---medicamentos-industrializados)) | `scripts/carregar_sngpc.js` | `venda_medicamento`, `municipio`, `medicamento`, `carga_arquivo` | Dispensação mensal (`ANO_RECORTE`, padrão 2020: 68.264.756 linhas em 12 meses) | Dados abertos governamentais (PDA Anvisa) |
| Catálogo CID-10 (Categorias e Subcategorias) | Ministério da Saúde / DATASUS / OMS | `CID-10-CATEGORIAS.CSV` e `CID-10-SUBCATEGORIAS.CSV` | Espelho CSV: `https://raw.githubusercontent.com/SidneyBissoli/cid10-br-mcp/master/data/` · Portal oficial: `https://datasus.saude.gov.br/transferencia-de-arquivos/` | `scripts/carregar_cid10.js` | `cid10` (14.233 códigos) | Catálogo estático por código CID-10 | Domínio público / uso livre com citação |
| Localidades (Municípios do Brasil) | IBGE | API Localidades v1 | `https://servicodados.ibge.gov.br/api/v1/localidades/municipios` | `scripts/carregar_ibge_populacao.js` | `municipio.codigo_ibge` (5.040 de 5.088 municípios casados = 99,1%) | Município vigente (7 dígitos) | Dados abertos IBGE |
| Estimativas de População | IBGE / SIDRA | Agregado **6579**, variável **9324** | `https://servicodados.ibge.gov.br/api/v3/agregados/6579/periodos/{ANO}/variaveis/9324?localidades=N6[all]` | `scripts/carregar_ibge_populacao.js` | `ibge_populacao_municipio` | Município × ano (`ANO_RECORTE`) | Dados abertos IBGE |
| População por Faixa Etária | IBGE / SIDRA (Censo 2022) | Agregado **9514**, variável **93**, classif. **287** | `https://servicodados.ibge.gov.br/api/v3/agregados/9514/periodos/2022/variaveis/93?localidades=N6[all]&classificacao=287[{id}]` | `scripts/carregar_ibge_faixa_etaria.js` | `ibge_populacao_faixa_etaria_municipio` | Município × 21 faixas quinquenais (fixo 2022) | Dados abertos IBGE |
| PIB dos Municípios | IBGE / SIDRA | Agregado **5938**, variável **37** | `https://servicodados.ibge.gov.br/api/v3/agregados/5938/periodos/{ANO}/variaveis/37?localidades=N6[all]` | `scripts/carregar_ibge_socioeconomico.js` | `ibge_pib_municipio` | Município × ano (`ANO_RECORTE`) | Dados abertos IBGE |
| Rendimento Domiciliar per Capita | IBGE / SIDRA (Censo 2022) | Agregado **10295**, variável **13431** | `https://servicodados.ibge.gov.br/api/v3/agregados/10295/periodos/2022/variaveis/13431?localidades=N6[all]` e `N3[all]` | `scripts/carregar_ibge_socioeconomico.js` | `ibge_renda_municipio`, `ibge_renda_uf` | Município (N6) e UF (N3), fixo 2022 | Dados abertos IBGE |
| Nível de Instrução (25 anos ou mais) | IBGE / SIDRA (Censo 2022) | Agregado **10061**, variável **1002667**, classif. **1568** e **58[108866]** | <code>https://servicodados.ibge.gov.br/api/v3/agregados/10061/periodos/2022/variaveis/1002667?localidades=N6[all]&amp;classificacao=1568[9493]&#124;58[108866]</code> (e `99713`; `N3[all]`) | `scripts/carregar_ibge_socioeconomico.js` | `ibge_escolaridade_municipio`, `ibge_escolaridade_uf` | Município (N6) e UF (N3), fixo 2022 | Dados abertos IBGE |
| Malhas Territoriais GeoJSON | IBGE | API Malhas v3 | `https://servicodados.ibge.gov.br/api/v3/malhas/paises/BR?formato=application/vnd.geo+json&qualidade=minima&intrarregiao=UF` (e `=municipio`) | `scripts/baixar_malhas_ibge.py` | `data/geo/br_uf.geojson`, `data/geo/br_municipios.geojson` | 27 UFs e 5.570 municípios | Dados abertos IBGE |
| Dados Meteorológicos Históricos *(legado)* | INMET | ZIP anual por estação automática | `https://portal.inmet.gov.br/uploads/dadoshistoricos/{ANO}.zip` | `scripts/carregar_inmet.js` | `clima_mensal_uf` *(sem uso analítico desde a E4)* | UF × mês (`ANO_RECORTE`) | Dados abertos INMET |

### 2.1 Bases complementares avaliadas ou testadas e não incorporadas ao banco

Para que todas as bases citadas no repositório ([README.md](../../README.md), [BASES_PUBLICAS.md](../BASES_PUBLICAS.md) e [CORRELACOES.md](../CORRELACOES.md)) constem também no dicionário com rastreio explícito:

| Base pública citada | Órgão / Fonte | Identificador / URL | Status no projeto | Motivo técnico / estatístico documentado |
|---|---|---|---|---|
| Censo 2022 — Esgotamento Sanitário e Abastecimento de Água | IBGE / SIDRA | Agregados **6805** (esgoto) e **6803** (água) — `https://servicodados.ibge.gov.br/api/v3/agregados/6805` e `/6803` | Testada em `scripts/correlacao_socioeconomica.py` (E4), sem tabela no banco | Colinear à renda ($r = 0,61$); descontada a renda, a correlação parcial com dispensação cai de $0,48$ para $0,10$ (esgoto) e $0,00$ (água) |
| CNES — Cadastro Nacional de Estabelecimentos de Saúde | Ministério da Saúde / DATASUS | `https://cnes.datasus.gov.br/` (`ftp://ftp.datasus.gov.br/cnes/`) | Avaliada em `BASES_PUBLICAS.md`, não incorporada | Pacote mensal `BASE_DE_DADOS_CNES_{AAAAMM}.ZIP` (~330 MB/mês com todas as tabelas) desproporcional para o escopo |
| SIA-SUS — Produção Ambulatorial por CID-10 | Ministério da Saúde / DATASUS | `https://datasus.saude.gov.br/transferencia-de-arquivos/` | Avaliada em `BASES_PUBLICAS.md`, não incorporada | Distribuída em formato comprimido proprietário `.dbc`, exigindo etapa extra de descompressão C/Python |
| IFDM / IDHM — Índices de Desenvolvimento Municipal | FIRJAN / Atlas Brasil (PNUD, IPEA, FJP) | `https://www.firjan.com.br/ifdm/` e `http://www.atlasbrasil.org.br/` | Avaliada em `BASES_PUBLICAS.md`, substituída na E4 | Portais client-side sem URL REST estável; substituídos com vantagem por renda (10295), PIB (5938) e escolaridade (10061) via API SIDRA |
| Programa Farmácia Popular do Brasil | Ministério da Saúde | Dados abertos MS | Avaliada em `BASES_PUBLICAS.md`, não incorporada | Elenco voltado a hipertensão, diabetes e asma — conjunto quase disjunto dos controlados e antimicrobianos do SNGPC |

---

## 3. Visão geral dos schemas e camadas de armazenamento

| Camada / Schema | Motor / Formato | Quantidade de objetos | Papel na arquitetura |
|---|---|---|---|
| `public` (OLTP, externas e controle) | PostgreSQL 16 | 19 tabelas (`sql/01–10`, `sql/13`, `sql/15` + `carga_arquivo`) | Ingestão transacional idempotente, domínios oficiais, bases IBGE/DATASUS/INMET e controle de freshness |
| `public` (Star Schema SQL e agregados) | PostgreSQL 16 | 2 tabelas + 5 views `dim_*` + 5 materialized views `agg_*` (`sql/11–12`, `sql/16–18`) | Histórico SCD2 de município, fato dimensional e camada de leitura rápida (< 1 s) do painel |
| `painel` e `lgpd` | PostgreSQL 16 | 4 views `security_barrier` + 4 tabelas (`sql/19–20`) | Menor privilégio (`painel_publico`, `analista_uf` com RLS), supressão $k < 5$ complementar e retenção/descarte |
| `dbt_staging` | PostgreSQL 16 (views dbt) | 18 views | Padronização de nomes, tipos e limpeza textual sobre `public` (única camada dbt que lê `sources`) |
| `dbt_intermediate` | PostgreSQL 16 (views dbt) | 4 views | Enriquecimento geográfico, classificação etária/CID e agregações intermediárias |
| `dbt_marts` | PostgreSQL 16 (tabelas dbt) | 9 tabelas (1 incremental + 8 full) | Dimensões analíticas, fatos socioeconômicas/mensais e camada semântica `mrt_metricas` |
| Lakehouse (`data/lakehouse/delta/venda_medicamento`) | Delta Lake / Parquet (ZSTD) | 1 tabela particionada (`ano`, `mes`) | Camada analítica em formato aberto validada via DuckDB (`delta_scan`) |
| CDC (`farmadata.public.venda_medicamento`) | Debezium 2.7 + Apache Kafka 3.8 | 1 slot WAL (`pgoutput`) + 1 tópico Kafka | Captura de mudanças em tempo real (`op: c/u/d`) sobre `public.venda_medicamento` |
