# Dicionário de Dados — Dimensional SQL, Agregados, LGPD, Lakehouse e CDC

Documentação das camadas derivadas fora do dbt: **Star Schema SQL com SCD Tipo 2** (`sql/11–12`), **views materializadas pré-agregadas do painel** (`sql/16–18`), **estruturas de controle de acesso e retenção LGPD** (`sql/19–20`), **tabela analítica aberta Delta Lake/Parquet** (`scripts/lakehouse/`) e **eventos de CDC Debezium/Kafka** (`scripts/cdc/`).

---

## 1. Modelo Dimensional em PostgreSQL (`sql/11` e `sql/12`)

### `public.dim_municipio` — SCD Tipo 2 (`sql/11_dimensional_dim_municipio_scd.sql`)
Grão: 1 linha por versão histórica de município. PK: `sk_municipio`; UNIQUE parcial: `(id_municipio) WHERE is_current`. Populada por `aplicar_scd2_municipio()` (`make modelo-dimensional`).

| Coluna | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|
| `sk_municipio` | `CHAR(32)` | Surrogate key MD5 determinística <code>sk_hash('municipio', id_municipio &#124;&#124; '&#124;' &#124;&#124; valid_from)</code> | `aplicar_scd2_municipio()` em `sql/11` | hash MD5 | Não (0%) |
| `id_municipio` | `INT` | Chave natural do município, FK `municipio(id_municipio)` | `public.municipio.id_municipio` | identificador | Não (0%) |
| `nome_municipio` | `VARCHAR(150)` | Nome do município vigente durante a janela `[valid_from, valid_to)` | `public.municipio.nome_municipio` | — | Não (0%) |
| `sigla_uf` | `CHAR(2)` | Sigla da UF vigente na versão | `public.municipio.sigla_uf` | código UF | Não (0%) |
| `regiao` | `VARCHAR(20)` | Macrorregião geográfica vigente na versão | `public.unidade_federativa.regiao` | — | Não (0%) |
| `codigo_ibge` | `INT` | Código IBGE de 7 dígitos vigente na versão | `public.municipio.codigo_ibge` | código IBGE | Sim (~0,9%: 48 municípios sem casamento) |
| `valid_from` | `DATE` | Início inclusivo de vigência da versão (`1900-01-01` para a versão inicial) | `aplicar_scd2_municipio()` | data ISO | Não (0%) |
| `valid_to` | `DATE` | Fim exclusivo de vigência da versão; `NULL` indica versão ativa | `aplicar_scd2_municipio()` | data ISO | Sim (100% nas versões ativas `is_current = TRUE`; não nulo apenas em versões encerradas) |
| `is_current` | `BOOLEAN` | `TRUE` para a versão corrente do município e `FALSE` para versões históricas fechadas | `aplicar_scd2_municipio()` | booleano | Não (0%) |

### Views de dimensões conformadas (`sql/11_dimensional_dim_municipio_scd.sql`)

Exibem todas as colunas das respectivas tabelas de domínio em `public` acrescidas da surrogate key determinística MD5:

| View (`public`) | Coluna adicionada / projetada | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|---|
| `dim_tempo` | `sk_tempo` (+ 8 colunas de `periodo`) | `CHAR(32)` | Surrogate key persistida em `periodo` e atributos mensais (`id_periodo`, `ano`, `mes`, `nome_mes`, `trimestre`, `semestre`, `data_inicio`, `data_fim`) | `public.periodo` | hash MD5 / calendário | Não (0%) |
| `dim_medicamento` | `sk_medicamento` (+ 3 colunas de `medicamento`) | `CHAR(32)` | Surrogate key persistida em `medicamento` + `id_medicamento`, `principio_ativo`, `descricao_apresentacao` | `public.medicamento` | hash MD5 / — | Não (0%) |
| `dim_conselho` | `sk_conselho` (+ 3 colunas de `conselho_profissional`) | `TEXT` | `sk_hash('conselho', id_conselho)` + `id_conselho`, `sigla`, `descricao` | `public.conselho_profissional` | hash MD5 / — | Não (0%) |
| `dim_tipo_receituario` | `sk_tipo_receituario` (+ 3 colunas de `tipo_receituario`) | `TEXT` | `sk_hash('tipo_receituario', id_tipo_receituario)` + `id_tipo_receituario`, `codigo`, `descricao` | `public.tipo_receituario` | hash MD5 / — | Não (0%) |
| `dim_unidade_medida` | `sk_unidade_medida` (+ 2 colunas de `unidade_medida`) | `TEXT` | `sk_hash('unidade_medida', id_unidade_medida)` + `id_unidade_medida`, `descricao` | `public.unidade_medida` | hash MD5 / — | Não (0%) |

### `public.fato_venda_medicamento` (`sql/12_dimensional_fato_venda.sql`)
Grão: 1 linha por dispensação (mesmo grão de `venda_medicamento`: 68.264.756 linhas em 2020), resolvida para a versão de `dim_municipio` vigente na `data_venda`. PK: `id_venda`. Construída por `carregar_fato_venda_medicamento()`.

| Coluna | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|
| `id_venda` | `BIGINT` | Chave primária herdada da transação OLTP | `venda_medicamento.id_venda` | identificador | Não (0%) |
| `sk_tempo` | `CHAR(32)` | Surrogate key para `dim_tempo` (`sk_hash('tempo', id_periodo)`) | `venda_medicamento.id_periodo` | hash MD5 | Não (0%) |
| `sk_municipio` | `CHAR(32)` | Surrogate key da versão SCD2 vigente na `data_venda`, FK `dim_municipio(sk_municipio)` | Join temporal `data_venda >= valid_from AND data_venda < COALESCE(valid_to, 'infinity')` | hash MD5 | Não (0%) |
| `sk_medicamento` | `CHAR(32)` | Surrogate key para `dim_medicamento` (`sk_hash('medicamento', id_medicamento)`) | `venda_medicamento.id_medicamento` | hash MD5 | Não (0%) |
| `sk_conselho` | `CHAR(32)` | Surrogate key para `dim_conselho` | `venda_medicamento.id_conselho` | hash MD5 | Sim (100% na carga padrão) |
| `sk_tipo_receituario` | `CHAR(32)` | Surrogate key para `dim_tipo_receituario` | `venda_medicamento.id_tipo_receituario` | hash MD5 | Sim (100% na carga padrão) |
| `sk_unidade_medida` | `CHAR(32)` | Surrogate key para `dim_unidade_medida` | `venda_medicamento.id_unidade_medida` | hash MD5 | Sim (100% na carga padrão) |
| `id_periodo` | `INT` | Chave natural do período mensal (`AAAAMM`) | `venda_medicamento.id_periodo` | AAAAMM | Não (0%) |
| `id_municipio` | `INT` | Chave natural do município | `venda_medicamento.id_municipio` | identificador | Não (0%) |
| `id_medicamento` | `BIGINT` | Chave natural do medicamento | `venda_medicamento.id_medicamento` | identificador | Não (0%) |
| `id_conselho` | `SMALLINT` | Chave natural do conselho profissional | `venda_medicamento.id_conselho` | identificador | Sim (100% na carga padrão) |
| `id_tipo_receituario` | `SMALLINT` | Chave natural do tipo de receituário | `venda_medicamento.id_tipo_receituario` | identificador | Sim (100% na carga padrão) |
| `id_unidade_medida` | `SMALLINT` | Chave natural da unidade de medida | `venda_medicamento.id_unidade_medida` | identificador | Sim (100% na carga padrão) |
| `data_venda` | `DATE` | Primeiro dia do mês da dispensação | `venda_medicamento.data_venda` | data ISO | Não (0%) |
| `quantidade_vendida` | `NUMERIC(10,3)` | Medida aditiva de quantidade comercial dispensada | `venda_medicamento.quantidade_vendida` | embalagens / unidades | Não (0%) |
| `codigo_cid10` | `VARCHAR(10)` | Código CID-10 em antimicrobianos (anulado após 180 dias pelo descarte LGPD) | `venda_medicamento.codigo_cid10` | código CID-10 | Sim (~99,5%) |
| `sexo_paciente` | `CHAR(1)` | Sexo do paciente em antimicrobianos (anulado após 180 dias pelo descarte LGPD) | `venda_medicamento.sexo_paciente` | código (`M`/`F`) | Sim (~25% nos antimicrobianos; 100% na Portaria 344) |
| `idade_paciente` | `SMALLINT` | Idade do paciente em anos em antimicrobianos (anulada após 180 dias pelo descarte LGPD) | `venda_medicamento.idade_paciente` | anos | Sim (~25,2% nos antimicrobianos; 100% na Portaria 344) |
| `id_unidade_idade` | `SMALLINT` | Chave natural da unidade de idade | `venda_medicamento.id_unidade_idade` | identificador | Sim (100% na carga padrão) |
| `eh_antimicrobiano` | `BOOLEAN` | Indica dispensação de antimicrobiano (`TRUE`) vs. Portaria 344 (`FALSE`) | `venda_medicamento.eh_antimicrobiano` | booleano | Não (0%) |
| `numero_notificacao` | `VARCHAR(30)` | Número de notificação (apenas demo CDC) | `venda_medicamento.numero_notificacao` | — | Sim (100% na carga em lote) |
| `arquivo_origem` | `VARCHAR(80)` | CSV mensal de origem no SNGPC | `venda_medicamento.arquivo_origem` | nome de arquivo | Não na carga em lote (0%) |

---

## 2. Views Materializadas Pré-Agregadas do Painel (`sql/16` a `sql/18`)

Criadas com `WITH NO DATA` no `initdb` e populadas por `make agregados-painel` (chamado ao fim de `make modelo-dimensional`) para reduzir a 1ª carga do painel de 524 s para **0,28 s** (ADR-005).

> As views `agg_antimicrobiano_uf_faixa_sexo` (`sql/16`) e `agg_portaria344_municipio_classe` (`sql/17`) também estão detalhadas em [IBGE_SOCIOECONOMICO.md](IBGE_SOCIOECONOMICO.md).

### `agg_antimicrobiano_uf_faixa_sexo` (`sql/16_agregado_perfil_etario.sql`)
Grão: UF × faixa etária × sexo (~540 linhas). Lida na Aba 5 do painel.

| Coluna | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|
| `sigla_uf` | `CHAR(2)` | UF do município da venda | `dim_municipio.sigla_uf` | código UF | Não (0%) |
| `faixa` | `TEXT` | Faixa etária decenal (`0-4`, `5-14`, `15-19`, `20-29`, `30-39`, `40-49`, `50-59`, `60-69`, `70-79`, `80+`; idades $> 110$ excluídas) | `fato_venda_medicamento.idade_paciente` | faixa de anos | Não (0%) |
| `sexo` | `CHAR(1)` | Sexo do paciente (`'F'` ou `'M'`) | `fato_venda_medicamento.sexo_paciente` | código (`F`/`M`) | Sim (raro; quando idade foi informada sem sexo) |
| `vendas` | `BIGINT` | Total de dispensações de antimicrobianos nos municípios cobertos pelo Censo 2022 | `COUNT(*)` em `fato_venda_medicamento` (`eh_antimicrobiano = TRUE`) | dispensações | Não (0%) |

### `agg_portaria344_municipio_classe` (`sql/17_agregado_portaria_344.sql`)
Grão: município × classe terapêutica (38.507 linhas em 2020). Lida na Aba 3 do painel.

| Coluna | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|
| `id_municipio` | `INT` | Município da dispensação | `fato_venda_medicamento.id_municipio` | identificador | Não (0%) |
| `classe` | `TEXT` | Uma das 8 classes da Portaria 344 (`Calmantes e indutores do sono`, `Antidepressivos`, `Anticonvulsivantes e estabilizadores do humor`, `Antipsicóticos`, `Opioides`, `Emagrecedores e estimulantes`, `Remédios para demência`, `Outros controlados`) | Expressão regular (`~*`) sobre `medicamento.principio_ativo` | classe terapêutica | Não (0%) |
| `vendas` | `BIGINT` | Dispensações de controlados (`NOT eh_antimicrobiano`) na classe e município | `COUNT(*)` em `fato_venda_medicamento` | dispensações | Não (0%) |

### `agg_venda_mensal_municipio` (`sql/18_agregados_painel_consumo.sql`)
Grão: município × período mensal (~59,5 mil linhas em 2020). Lida nas Abas 1, 2, 3 e 4 do painel.

| Coluna | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|
| `id_municipio` | `INT` | Identificador do município | `dim_municipio.id_municipio` | identificador | Não (0%) |
| `nome_municipio` | `VARCHAR(150)` | Nome do município vigente | `dim_municipio.nome_municipio` | — | Não (0%) |
| `sigla_uf` | `CHAR(2)` | Sigla da UF | `dim_municipio.sigla_uf` | código UF | Não (0%) |
| `regiao` | `VARCHAR(20)` | Macrorregião geográfica | `dim_municipio.regiao` | — | Não (0%) |
| `id_periodo` | `INT` | Mês de competência (`AAAAMM`) | `fato_venda_medicamento.id_periodo` | AAAAMM | Não (0%) |
| `ano` | `INT` | Ano extraído de `id_periodo / 100` | `fato_venda_medicamento.id_periodo` | ano | Não (0%) |
| `mes` | `INT` | Mês (`1` a `12`) extraído de `id_periodo % 100` | `fato_venda_medicamento.id_periodo` | mês | Não (0%) |
| `dispensacoes` | `BIGINT` | Total de dispensações no município e mês | `COUNT(*)` em `fato_venda_medicamento` | dispensações | Não (0%) |
| `antimicrobianos` | `BIGINT` | Dispensações de antimicrobianos no município e mês | `COUNT(*) FILTER (WHERE eh_antimicrobiano)` | dispensações | Não (0%) |
| `portaria_344` | `BIGINT` | Dispensações de controlados (`dispensacoes - antimicrobianos`) | Cálculo em `sql/18` | dispensações | Não (0%) |
| `embalagens` | `NUMERIC(18,2)` | Soma total de `quantidade_vendida` | `COALESCE(SUM(quantidade_vendida), 0)` | embalagens / unidades | Não (0%) |
| `embalagens_antimicrobianos` | `NUMERIC(18,2)` | Soma de `quantidade_vendida` para antimicrobianos | `SUM(quantidade_vendida) FILTER (WHERE eh_antimicrobiano)` | embalagens / unidades | Não (0%) |
| `embalagens_portaria_344` | `NUMERIC(18,2)` | Soma de `quantidade_vendida` para Portaria 344 | `SUM(quantidade_vendida) FILTER (WHERE NOT eh_antimicrobiano)` | embalagens / unidades | Não (0%) |

### `agg_principio_ativo_uf` (`sql/18_agregados_painel_consumo.sql`)
Grão: UF × ano × princípio ativo × classe (`eh_antimicrobiano`). Lida na Aba 4 do painel.

| Coluna | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|
| `sigla_uf` | `CHAR(2)` | Sigla da UF | `dim_municipio.sigla_uf` | código UF | Não (0%) |
| `regiao` | `VARCHAR(20)` | Macrorregião geográfica | `dim_municipio.regiao` | — | Não (0%) |
| `ano` | `INT` | Ano da venda (`id_periodo / 100`) | `fato_venda_medicamento.id_periodo` | ano | Não (0%) |
| `principio_ativo` | `TEXT` | Substância ativa dispensada | `dim_medicamento.principio_ativo` | — | Não (0%) |
| `eh_antimicrobiano` | `BOOLEAN` | `TRUE` para antimicrobiano e `FALSE` para Portaria 344 | `fato_venda_medicamento.eh_antimicrobiano` | booleano | Não (0%) |
| `dispensacoes` | `BIGINT` | Total de dispensações do princípio ativo na UF e ano | `COUNT(*)` agregado em `sql/18` | dispensações | Não (0%) |
| `embalagens` | `NUMERIC(18,2)` | Soma de `quantidade_vendida` do princípio ativo na UF e ano | `SUM(quantidade_vendida)` agregado em `sql/18` | embalagens / unidades | Não (0%) |

### `agg_cid10_uf` (`sql/18_agregados_painel_consumo.sql`)
Grão: UF × ano × código CID-10 (apenas antimicrobianos). Lida na Aba 6 do painel.

| Coluna | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|
| `sigla_uf` | `CHAR(2)` | Sigla da UF | `dim_municipio.sigla_uf` | código UF | Não (0%) |
| `regiao` | `VARCHAR(20)` | Macrorregião geográfica | `dim_municipio.regiao` | — | Não (0%) |
| `ano` | `INT` | Ano da dispensação | `fato_venda_medicamento.id_periodo` | ano | Não (0%) |
| `cid_codigo` | `TEXT` | Código CID-10 ou literal `'SEM_CID'` quando ausente na receita | `COALESCE(cid10.codigo, 'SEM_CID')` | código CID-10 | Não (0%) |
| `cid_descricao` | `TEXT` | Descrição clínica ou `'Não informado / Receita de controle geral'` | `COALESCE(cid10.descricao, ...)` | — | Não (0%) |
| `dispensacoes` | `BIGINT` | Dispensações de antimicrobianos para o diagnóstico na UF/ano | `COUNT(*)` em `fato_venda_medicamento` (`eh_antimicrobiano`) | dispensações | Não (0%) |
| `volume_dispensado` | `NUMERIC(18,2)` | Soma de `quantidade_vendida` para o diagnóstico na UF/ano | `SUM(quantidade_vendida)` | embalagens / unidades | Não (0%) |

---

## 3. Governança LGPD: Views Suprimidas (`painel.*`) e Retenção (`lgpd.*`) (`sql/19` e `sql/20`)

### Views com `security_barrier` e supressão $k \ge 5$ (`schema painel`, `sql/19_lgpd_acesso.sql`)
Possuem exatamente as **mesmas colunas e tipos** das respectivas views materializadas em `public`, filtrando células com contagem $< 5$ (supressão primária) e também a menor célula seguinte quando a soma das suprimidas na partição fica entre 1 e 4 (supressão complementar, impedindo reconstrução por subtração):
- `painel.agg_antimicrobiano_uf_faixa_sexo` (partição de supressão: `sigla_uf`)
- `painel.agg_cid10_uf` (partição de supressão: `sigla_uf, ano`)
- `painel.agg_portaria344_municipio_classe` (partição de supressão: `id_municipio`)
- `painel.agg_principio_ativo_uf` (partição de supressão: `sigla_uf, ano, eh_antimicrobiano`)

### Tabelas de controle de acesso e retenção (`schema lgpd`, `sql/19` e `sql/20`)

| Tabela | Coluna | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|---|
| `lgpd.analista_uf_permissao` | `login` | `NAME` | Role PostgreSQL do analista estadual (PK composta) | `lgpd.conceder_analista_uf()` | identificador | Não (0%) |
| `lgpd.analista_uf_permissao` | `sigla_uf` | `CHAR(2)` | UF autorizada na política de RLS (PK composta, FK `unidade_federativa`) | `lgpd.conceder_analista_uf()` | código UF | Não (0%) |
| `lgpd.analista_uf_permissao` | `concedido_em` | `TIMESTAMPTZ` | Data/hora da concessão | `now()` | timestamp UTC | Não (0%) |
| `lgpd.analista_uf_permissao` | `concedido_por` | `NAME` | Usuário administrador que concedeu o acesso | `current_user` | identificador | Não (0%) |
| `lgpd.politica_retencao` | `conjunto` | `TEXT` | Identificador do ativo (`microdado`, `csv_bruto`, `lakehouse`) — PK | `sql/20_lgpd_retencao.sql` | identificador | Não (0%) |
| `lgpd.politica_retencao` | `prazo_dias` | `INT` | Prazo máximo de guarda (`180`, `30` e `180` dias) | `sql/20_lgpd_retencao.sql` | dias | Não (0%) |
| `lgpd.politica_retencao` | `conta_de` | `TEXT` | Marco inicial da contagem de prazo | `sql/20_lgpd_retencao.sql` | — | Não (0%) |
| `lgpd.politica_retencao` | `descarte` | `TEXT` | Ação técnica executada ao vencer o prazo | `sql/20_lgpd_retencao.sql` | — | Não (0%) |
| `lgpd.descarte_log` | `id` | `BIGSERIAL` | Identificador sequencial do evento de descarte (PK) | `lgpd.descartar_vencidos()` | identificador | Não (0%) |
| `lgpd.descarte_log` | `executado_em` | `TIMESTAMPTZ` | Momento da execução do descarte | `now()` | timestamp UTC | Não (0%) |
| `lgpd.descarte_log` | `executado_por` | `NAME` | Papel que executou a rotina | `current_user` | identificador | Não (0%) |
| `lgpd.descarte_log` | `arquivo` | `TEXT` | Nome do CSV cujos campos sensíveis foram anulados | `carga_arquivo.arquivo` | nome de arquivo | Não (0%) |
| `lgpd.descarte_log` | `carregado_em` | `TIMESTAMPTZ` | Data original da carga do arquivo | `carga_arquivo.carregado_em` | timestamp UTC | Sim (opcional) |
| `lgpd.descarte_log` | `linhas_venda` | `BIGINT` | Linhas cujos atributos sensíveis foram anulados em `public.venda_medicamento` | `ROW_COUNT` em `lgpd.descartar_vencidos()` | linhas | Não (0%) |
| `lgpd.descarte_log` | `linhas_fato` | `BIGINT` | Linhas cujos atributos sensíveis foram anulados em `public.fato_venda_medicamento` | `ROW_COUNT` em `lgpd.descartar_vencidos()` | linhas | Não (0%) |
| `lgpd.descarte_log` | `linhas_dbt` | `BIGINT` | Linhas cujos atributos sensíveis foram anulados em `dbt_marts.fct_venda_medicamento` | `ROW_COUNT` em `lgpd.descartar_vencidos()` | linhas | Não (0%) |
| `lgpd.historico_perfil` | `arquivo` | `TEXT` | Nome do CSV mensal descartado (PK composta) | `carga_arquivo.arquivo` | nome de arquivo | Não (0%) |
| `lgpd.historico_perfil` | `sigla_uf` | `CHAR(2)` | UF agregada antes da anonimização (PK composta) | `municipio.sigla_uf` | código UF | Não (0%) |
| `lgpd.historico_perfil` | `faixa` | `TEXT` | Faixa etária decenal calculada por `lgpd.faixa_etaria()` (PK composta) | `venda_medicamento.idade_paciente` | faixa de anos | Não (0%) |
| `lgpd.historico_perfil` | `sexo` | `CHAR(1)` | Sexo do paciente (`'F'`/`'M'`, PK composta) | `venda_medicamento.sexo_paciente` | código (`F`/`M`) | Não (0%) |
| `lgpd.historico_perfil` | `dispensacoes` | `BIGINT` | Total de dispensações preservado com $k \ge 5$ e supressão complementar (`CHECK >= 5`) | `lgpd.descartar_vencidos()` | dispensações | Não (0%) |

---

## 4. Camada Analítica Aberta: Delta Lake / Parquet (`scripts/lakehouse/exportar_delta.py`)

Caminho: `data/lakehouse/delta/venda_medicamento/` (`_delta_log/` + arquivos Parquet comprimidos com ZSTD nível 3, particionados por `ano` e `mes` e ordenados internamente por `sigla_uf, id_medicamento`). Consultada via DuckDB (`delta_scan`).

| Coluna Arrow / Parquet | Tipo PyArrow | Descrição | Origem (`SQL_MES`) | Unidade | Nulos esperados |
|---|---|---|---|---|---|
| `id_venda` | `int64` | Identificador da dispensação | `venda_medicamento.id_venda` | identificador | Não (0%) |
| `data_venda` | `date32` | Primeiro dia do mês da venda | `venda_medicamento.data_venda` | data ISO | Não (0%) |
| `ano` | `int32` | Ano da venda (coluna de partição Delta) | `periodo.ano` | ano | Não (0%) |
| `mes` | `int32` | Mês da venda de 1 a 12 (coluna de partição Delta) | `periodo.mes` | mês | Não (0%) |
| `trimestre` | `int32` | Trimestre civil (1 a 4) | `periodo.trimestre` | trimestre | Não (0%) |
| `id_municipio` | `int32` | Identificador do município | `venda_medicamento.id_municipio` | identificador | Não (0%) |
| `nome_municipio` | `string` | Nome do município desnormalizado | `municipio.nome_municipio` | — | Não (0%) |
| `sigla_uf` | `string` | Sigla da UF (1ª chave de ordenação interna dos row groups) | `municipio.sigla_uf` | código UF | Não (0%) |
| `regiao` | `string` | Macrorregião geográfica | `unidade_federativa.regiao` | — | Não (0%) |
| `id_medicamento` | `int64` | Identificador do medicamento (2ª chave de ordenação interna) | `venda_medicamento.id_medicamento` | identificador | Não (0%) |
| `principio_ativo` | `string` | Princípio ativo desnormalizado | `medicamento.principio_ativo` | — | Não (0%) |
| `tipo_receituario` | `string` | Descrição do tipo de receituário | `tipo_receituario.descricao` (`LEFT JOIN`) | — | Sim (100% na carga padrão) |
| `quantidade_vendida` | `float64` | Quantidade comercial dispensada | `venda_medicamento.quantidade_vendida::float8` | embalagens / unidades | Não (0%) |
| `unidade_medida` | `string` | Descrição da unidade comercial | `unidade_medida.descricao` (`LEFT JOIN`) | — | Sim (100% na carga padrão) |
| `codigo_cid10` | `string` | Código CID-10 informado em antimicrobianos | `venda_medicamento.codigo_cid10` | código CID-10 | Sim (~99,5%) |
| `sexo_paciente` | `string` | Sexo do paciente (`M`/`F`) | `venda_medicamento.sexo_paciente` | código (`M`/`F`) | Sim (~25% nos antimicrobianos; 100% na Portaria 344) |
| `idade_paciente` | `int16` | Idade do paciente em anos | `venda_medicamento.idade_paciente` | anos | Sim (~25,2% nos antimicrobianos; 100% na Portaria 344) |
| `unidade_idade` | `string` | Descrição da unidade de idade | `unidade_idade.descricao` (`LEFT JOIN`) | — | Sim (100% na carga padrão) |
| `eh_antimicrobiano` | `bool` | Indicador de antimicrobiano | `venda_medicamento.eh_antimicrobiano` | booleano | Não (0%) |
| `arquivo_origem` | `string` | Nome do CSV mensal de origem | `venda_medicamento.arquivo_origem` | nome de arquivo | Não (0%) |

---

## 5. Evento de CDC: Debezium + Kafka (`farmadata.public.venda_medicamento`)

Produzido pelo conector `farmadata-venda-cdc` (`scripts/cdc/registrar_conector.js`) lendo o WAL lógico (`pgoutput`, slot `farmadata_slot`, `REPLICA IDENTITY FULL` e `decimal.handling.mode = string`).

| Campo JSON (`payload`) | Tipo JSON | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|
| `op` | `string` | Código da operação capturada (`"c"` = INSERT, `"u"` = UPDATE, `"d"` = DELETE, `"r"` = snapshot) | WAL PostgreSQL via Debezium | código | Não (0%) |
| `before` | <code>object &#124; null</code> | Imagem completa das 16 colunas de `venda_medicamento` antes da mudança (`REPLICA IDENTITY FULL`) | Tupla anterior no WAL | objeto registro | Sim (`null` em `op = "c"`; preenchido em `"u"` e `"d"`) |
| `after` | <code>object &#124; null</code> | Imagem completa das 16 colunas de `venda_medicamento` após a mudança (`quantidade_vendida` serializada como `string`) | Nova tupla no WAL | objeto registro | Sim (`null` em `op = "d"`; preenchido em `"c"` e `"u"`) |
| `source.lsn` | `int64` | Posição Log Sequence Number exata da transação no WAL do PostgreSQL | Metadado de transação PostgreSQL | LSN | Não (0%) |
| `source.ts_ms` | `int64` | Timestamp em milissegundos do commit da transação na origem | Relógio da transação PostgreSQL | ms epoch | Não (0%) |
| `ts_ms` | `int64` | Timestamp em milissegundos em que o Debezium processou o evento | Kafka Connect / Debezium | ms epoch | Não (0%) |
