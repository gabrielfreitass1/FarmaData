# Dicionário de Dados — Modelos dbt, Marts e Camada Semântica (`mrt_metricas`)

Documentação completa das três camadas declarativas do projeto **dbt** (`dbt/models/`): `dbt_staging` (18 views), `dbt_intermediate` (4 views), **todos os 9 marts materializados em tabela no schema `dbt_marts`** (incluindo a camada semântica `mrt_metricas`) e as **3 `exposures`** downstream.

> Os detalhes adicionais dos testes e regras estatísticas de PIB, renda e escolaridade também constam em [IBGE_SOCIOECONOMICO.md](IBGE_SOCIOECONOMICO.md) e [METRICAS.md](../METRICAS.md).

---

## 1. Resumo das camadas `dbt_staging` e `dbt_intermediate` (Views)

Apenas `dbt_staging` referencia `{{ source('farmadata', ...) }}` (regra verificada automaticamente por `make test-dbt`).

| Camada | Modelo | Fonte direta | Grão | Papel de transformação |
|---|---|---|---|---|
| `dbt_staging` | `stg_venda_medicamento` | `public.venda_medicamento` | 1 dispensação (`id_venda`) | Limpa espaços (`trim`), converte CID para maiúsculas, renomeia `idade_paciente` → `idade_paciente_anos` |
| `dbt_staging` | `stg_unidade_federativa` | `public.unidade_federativa` | 1 UF (`sigla_uf`) | Padroniza `sigla` → `sigla_uf`, `codigo_ibge` → `codigo_ibge_uf`, `nome` → `nome_uf` |
| `dbt_staging` | `stg_municipio` | `public.municipio` | 1 município (`id_municipio`) | Limpa espaços e renomeia `codigo_ibge` → `codigo_ibge_municipio` |
| `dbt_staging` | `stg_periodo` | `public.periodo` | 1 mês (`id_periodo`) | Projeta os 8 atributos mensais do calendário |
| `dbt_staging` | `stg_medicamento` | `public.medicamento` | 1 medicamento (`id_medicamento`) | Limpa espaços de princípio ativo e apresentação |
| `dbt_staging` | `stg_cid10` | `public.cid10` | 1 código CID-10 (`codigo_cid10`) | Converte `causa_obito` (`S`/`N`) para booleano `eh_causa_obito` |
| `dbt_staging` | `stg_conselho_profissional` | `public.conselho_profissional` | 1 conselho (`id_conselho`) | Padroniza `sigla_conselho` e `descricao_conselho` |
| `dbt_staging` | `stg_tipo_receituario` | `public.tipo_receituario` | 1 receituário (`id_tipo_receituario`) | Padroniza `codigo_receituario` e `descricao_receituario` |
| `dbt_staging` | `stg_unidade_medida` | `public.unidade_medida` | 1 unidade (`id_unidade_medida`) | Padroniza `descricao_unidade_medida` |
| `dbt_staging` | `stg_unidade_idade` | `public.unidade_idade` | 1 unidade (`id_unidade_idade`) | Padroniza `descricao_unidade_idade` |
| `dbt_staging` | `stg_ibge_populacao_municipio` | `public.ibge_populacao_municipio` | município × ano | Converte `populacao` para `BIGINT` |
| `dbt_staging` | `stg_ibge_populacao_faixa_etaria_municipio` | `public.ibge_populacao_faixa_etaria_municipio` | município × ano × faixa | Padroniza `faixa_etaria_ibge` e `populacao::bigint` |
| `dbt_staging` | `stg_ibge_pib_municipio` | `public.ibge_pib_municipio` | município × ano | Projeta `pib_mil_reais::numeric` |
| `dbt_staging` | `stg_ibge_renda_municipio` | `public.ibge_renda_municipio` | município × ano | Projeta `renda_media_per_capita::numeric` (Censo 2022) |
| `dbt_staging` | `stg_ibge_renda_uf` | `public.ibge_renda_uf` | UF × ano | Projeta `renda_media_per_capita::numeric` da UF (Censo 2022) |
| `dbt_staging` | `stg_ibge_escolaridade_municipio` | `public.ibge_escolaridade_municipio` | município × ano | Projeta `pct_sem_instrucao` e `pct_superior` municipais |
| `dbt_staging` | `stg_ibge_escolaridade_uf` | `public.ibge_escolaridade_uf` | UF × ano | Projeta `pct_sem_instrucao` e `pct_superior` estaduais |
| `dbt_staging` | `stg_clima_mensal_uf` *(sem uso desde a E4)* | `public.clima_mensal_uf` | UF × mês | Legado INMET mantido sem dependentes downstream |
| `dbt_intermediate` | `int_municipio_com_uf` | `stg_municipio` + `stg_unidade_federativa` | 1 município (`id_municipio`) | Enriquece cada município com `nome_uf` e `regiao` |
| `dbt_intermediate` | `int_venda_classificada` | `stg_venda_medicamento` + `stg_cid10` | 1 dispensação (`id_venda`) | Junta `categoria_cid10` e classifica `faixa_etaria_paciente` (`0-11`, `12-17`, `18-59`, `60+`) |
| `dbt_intermediate` | `int_venda_mensal_municipio` | `int_venda_classificada` + `stg_periodo` + `int_municipio_com_uf` + `stg_ibge_populacao_municipio` | município × mês | Agrega dispensações, antimicrobianos, `quantidade_total` e taxa mensal por 1.000 hab |
| `dbt_intermediate` | `int_socioeconomico_municipio` | `int_venda_mensal_municipio` + `stg_ibge_*` | município × ano | Soma vendas anuais e acopla população, PIB, renda, fração 60+ e escolaridade |

### 1.1 Colunas renomeadas ou derivadas em `dbt_staging` e `dbt_intermediate`

As colunas não listadas abaixo mantêm exatamente o mesmo nome, tipo, unidade e taxa de nulos da tabela de origem correspondente documentada em `SNGPC_E_OLTP.md`, `IBGE_POPULACAO_E_DEMOGRAFIA.md`, `DATASUS_CID10.md` e `IBGE_SOCIOECONOMICO.md`:

| Modelo (`dbt_staging` / `dbt_intermediate`) | Coluna | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|---|
| `stg_venda_medicamento` | `idade_paciente_anos` | `INT` | Idade do paciente convertida explicitamente para `integer` | `venda_medicamento.idade_paciente` | anos | Sim (~25,2% nos antimicrobianos; 100% na Portaria 344) |
| `stg_unidade_federativa` | `sigla_uf`, `codigo_ibge_uf`, `nome_uf` | `TEXT`, `INT`, `TEXT` | Sigla, código IBGE de 2 dígitos e nome oficial da UF com `trim()` | `unidade_federativa` (`sigla`, `codigo_ibge`, `nome`) | código UF / código IBGE / — | Não (0%) |
| `stg_municipio` | `codigo_ibge_municipio` | `INT` | Código oficial IBGE de 7 dígitos do município | `municipio.codigo_ibge` | código IBGE | Sim (~0,9%: 48 municípios sem casamento) |
| `stg_cid10` | `codigo_cid10`, `descricao_cid10`, `descricao_abreviada_cid10`, `categoria_cid10` | `TEXT` | Atributos textuais normalizados do catálogo CID-10 | `cid10` (`codigo`, `descricao`, `descricao_abreviada`, `categoria`) | código CID-10 / — | `codigo_cid10` e `descricao_cid10`: Não (0%); demais: Sim (raro) |
| `stg_cid10` | `eh_causa_obito` | `BOOLEAN` | Conversão de `'S'`/`'N'` para booleano | `cid10.causa_obito` | booleano | Sim (nas categorias de 3 caracteres) |
| `stg_conselho_profissional` | `sigla_conselho`, `descricao_conselho` | `TEXT` | Sigla e nome do conselho profissional com `trim()` | `conselho_profissional` (`sigla`, `descricao`) | sigla / — | Não (0%) |
| `stg_tipo_receituario` | `codigo_receituario`, `descricao_receituario` | `TEXT` | Código Anvisa (`A`, `B1`, `B2`, `C1`, `D`) e descrição com `trim()` | `tipo_receituario` (`codigo`, `descricao`) | código Anvisa / — | Não (0%) |
| `stg_unidade_medida` | `descricao_unidade_medida` | `TEXT` | Nome da embalagem comercial com `trim()` | `unidade_medida.descricao` | — | Não (0%) |
| `stg_unidade_idade` | `descricao_unidade_idade` | `TEXT` | `'Anos'` ou `'Meses'` com `trim()` | `unidade_idade.descricao` | — | Não (0%) |
| `stg_ibge_populacao_faixa_etaria_municipio` | `faixa_etaria_ibge` | `TEXT` | Rótulo quinquenal de idade do Censo 2022 com `trim()` | `ibge_populacao_faixa_etaria_municipio.faixa_etaria` | faixa de anos | Não (0%) |
| `stg_clima_mensal_uf` *(sem uso na E4)* | `temperatura_media_c` | `NUMERIC(5,2)` | Temperatura média mensal das estações da UF | `clima_mensal_uf.temp_media_c` | °C | Sim (raro) |
| `stg_clima_mensal_uf` *(sem uso na E4)* | `precipitacao_media_mm` | `NUMERIC(10,2)` | Precipitação acumulada média mensal | `clima_mensal_uf.precipitacao_media_mm` | mm | Sim (raro) |
| `stg_clima_mensal_uf` *(sem uso na E4)* | `quantidade_estacoes` | `INT` | Quantidade de estações do INMET com leitura válida no mês | `clima_mensal_uf.qtd_estacoes` | estações | Não (0%) |
| `int_venda_classificada` | `faixa_etaria_paciente` | `TEXT` | Faixa clínica (`0-11 (criança)`, `12-17 (adolescente)`, `18-59 (adulto)`, `60+ (idoso)`) | Derivada de `stg_venda_medicamento.idade_paciente_anos` | faixa etária | Sim (~25,2% nos antimicrobianos; 100% na Portaria 344) |
| `int_socioeconomico_municipio` | `fracao_populacao_60_mais` | `NUMERIC` | Proporção entre `0` e `1` de moradores com 60 anos ou mais no Censo 2022 (convertida em `%` em `fct_socioeconomico_municipio.pct_populacao_60_mais`) | Soma das faixas $\ge 60$ sobre total em `stg_ibge_populacao_faixa_etaria_municipio` | proporção (0–1) | Sim (~0,9%: 48 municípios sem código IBGE) |

---

## 2. Tabelas Analíticas em `dbt_marts` (9 Marts)

### `dbt_marts.dim_tempo`
Grão: 1 linha por mês (`id_periodo`).

| Coluna | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|
| `id_periodo` | `INT` | Chave do período mensal (`AAAAMM`) | `stg_periodo.id_periodo` | AAAAMM | Não (0%) |
| `ano` | `INT` | Ano civil | `stg_periodo.ano` | ano | Não (0%) |
| `mes` | `INT` | Mês (1 a 12) | `stg_periodo.mes` | mês | Não (0%) |
| `nome_mes` | `TEXT` | Nome do mês em português | `stg_periodo.nome_mes` | — | Não (0%) |
| `trimestre` | `INT` | Trimestre (1 a 4) | `stg_periodo.trimestre` | trimestre | Não (0%) |
| `semestre` | `INT` | Semestre (1 ou 2) | `stg_periodo.semestre` | semestre | Não (0%) |
| `data_inicio` | `DATE` | Primeiro dia do mês | `stg_periodo.data_inicio` | data ISO | Não (0%) |
| `data_fim` | `DATE` | Último dia do mês | `stg_periodo.data_fim` | data ISO | Não (0%) |

### `dbt_marts.dim_municipio`
Grão: 1 linha por município no estado atual (`id_municipio`). *(O versionamento SCD2 fica em `public.dim_municipio`.)*

| Coluna | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|
| `id_municipio` | `INT` | Chave do município | `int_municipio_com_uf.id_municipio` | identificador | Não (0%) |
| `nome_municipio` | `TEXT` | Nome do município | `int_municipio_com_uf.nome_municipio` | — | Não (0%) |
| `sigla_uf` | `TEXT` | Sigla da UF | `int_municipio_com_uf.sigla_uf` | código UF | Não (0%) |
| `nome_uf` | `TEXT` | Nome completo da UF | `int_municipio_com_uf.nome_uf` | — | Não (0%) |
| `regiao` | `TEXT` | Macrorregião geográfica | `int_municipio_com_uf.regiao` | — | Não (0%) |
| `codigo_ibge_municipio` | `INT` | Código oficial IBGE de 7 dígitos | `int_municipio_com_uf.codigo_ibge_municipio` | código IBGE | Sim (~0,9% sem casamento) |

### `dbt_marts.dim_medicamento`
Grão: 1 linha por medicamento (`id_medicamento`).

| Coluna | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|
| `id_medicamento` | `BIGINT` | Chave do medicamento | `stg_medicamento.id_medicamento` | identificador | Não (0%) |
| `principio_ativo` | `TEXT` | Substância ativa | `stg_medicamento.principio_ativo` | — | Não (0%) |
| `descricao_apresentacao` | `TEXT` | Apresentação comercial | `stg_medicamento.descricao_apresentacao` | — | Não (0%) |

### `dbt_marts.dim_cid10`
Grão: 1 linha por código CID-10 (`codigo_cid10`).

| Coluna | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|
| `codigo_cid10` | `TEXT` | Chave do diagnóstico CID-10 | `stg_cid10.codigo_cid10` | código CID-10 | Não (0%) |
| `descricao_cid10` | `TEXT` | Descrição clínica completa | `stg_cid10.descricao_cid10` | — | Não (0%) |
| `descricao_abreviada_cid10` | `TEXT` | Descrição abreviada DATASUS | `stg_cid10.descricao_abreviada_cid10` | — | Sim (raro) |
| `categoria_cid10` | `TEXT` | Prefixo de 3 caracteres da categoria | `stg_cid10.categoria_cid10` | código CID-10 | Sim (raro) |
| `restricao_sexo` | `TEXT` | `'M'` ou `'F'` quando restrito a um sexo | `stg_cid10.restricao_sexo` | código (`M`/`F`) | Sim (> 95% nulo) |
| `eh_causa_obito` | `BOOLEAN` | Indica se o código pode declarar causa de óbito | `stg_cid10.eh_causa_obito` (`S`→`TRUE`, `N`→`FALSE`) | booleano | Sim (nas categorias agregadas) |

### `dbt_marts.fct_venda_medicamento` *(Incremental `delete+insert` por `arquivo_origem`)*
Grão: 1 linha por dispensação (`id_venda`). Configurada com `on_schema_change: fail`.

| Coluna | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|
| `id_venda` | `BIGINT` | Identificador único da dispensação | `int_venda_classificada.id_venda` | identificador | Não (0%) |
| `id_periodo` | `INT` | Chave para `dim_tempo` (`AAAAMM`) | `int_venda_classificada.id_periodo` | AAAAMM | Não (0%) |
| `data_venda` | `DATE` | Primeiro dia do mês da venda | `int_venda_classificada.data_venda` | data ISO | Não (0%) |
| `id_municipio` | `INT` | Chave para `dim_municipio` | `int_venda_classificada.id_municipio` | identificador | Não (0%) |
| `id_medicamento` | `BIGINT` | Chave para `dim_medicamento` | `int_venda_classificada.id_medicamento` | identificador | Não (0%) |
| `codigo_cid10` | `TEXT` | Chave para `dim_cid10` (apenas antimicrobianos; anulada após 180 dias pela LGPD) | `int_venda_classificada.codigo_cid10` | código CID-10 | Sim (~99,5%) |
| `categoria_cid10` | `TEXT` | Categoria de 3 caracteres do CID-10 | `int_venda_classificada.categoria_cid10` | código CID-10 | Sim (~99,5%) |
| `quantidade_vendida` | `NUMERIC(10,3)` | Quantidade comercial dispensada | `int_venda_classificada.quantidade_vendida` | embalagens / unidades | Não (0%) |
| `eh_antimicrobiano` | `BOOLEAN` | `TRUE` para antimicrobianos, `FALSE` para Portaria 344 | `int_venda_classificada.eh_antimicrobiano` | booleano | Não (0%) |
| `sexo_paciente` | `TEXT` | Sexo do paciente (`M`/`F`, anulado após 180 dias pela LGPD) | `int_venda_classificada.sexo_paciente` | código (`M`/`F`) | Sim (~25% nos antimicrobianos; 100% na Portaria 344) |
| `idade_paciente_anos` | `INT` | Idade do paciente em anos (anulada após 180 dias pela LGPD) | `int_venda_classificada.idade_paciente_anos` | anos | Sim (~25,2% nos antimicrobianos; 100% na Portaria 344) |
| `faixa_etaria_paciente` | `TEXT` | Grupo etário (`0-11 (criança)`, `12-17 (adolescente)`, `18-59 (adulto)`, `60+ (idoso)`) | `int_venda_classificada.faixa_etaria_paciente` | faixa etária | Sim (~25,2% nos antimicrobianos; 100% na Portaria 344) |
| `arquivo_origem` | `VARCHAR(80)` | Nome do CSV mensal (`unique_key` da estratégia incremental `delete+insert`) | `int_venda_classificada.arquivo_origem` | nome de arquivo | Não (0%) |

### `dbt_marts.fct_venda_mensal_municipio`
Grão: município × mês (`id_municipio, id_periodo` — 59.503 linhas na base completa de 2020).

| Coluna | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|
| `id_periodo` | `INT` | Mês (`AAAAMM`) | `int_venda_mensal_municipio.id_periodo` | AAAAMM | Não (0%) |
| `ano` | `INT` | Ano civil | `int_venda_mensal_municipio.ano` | ano | Não (0%) |
| `mes` | `INT` | Mês (1 a 12) | `int_venda_mensal_municipio.mes` | mês | Não (0%) |
| `id_municipio` | `INT` | Município | `int_venda_mensal_municipio.id_municipio` | identificador | Não (0%) |
| `sigla_uf` | `TEXT` | Sigla da UF | `int_venda_mensal_municipio.sigla_uf` | código UF | Não (0%) |
| `regiao` | `TEXT` | Macrorregião geográfica | `int_venda_mensal_municipio.regiao` | — | Não (0%) |
| `total_dispensacoes` | `BIGINT` | Total de dispensações no mês e município | `COUNT(*)` em `int_venda_mensal_municipio` | dispensações | Não (0%) |
| `dispensacoes_antimicrobiano` | `BIGINT` | Dispensações de antimicrobianos no mês e município | `COUNT(*) FILTER (WHERE eh_antimicrobiano)` | dispensações | Não (0%) |
| `quantidade_total` | `NUMERIC` | Soma de `quantidade_vendida` | `SUM(quantidade_vendida)` | embalagens / unidades | Não (0%) |
| `populacao` | `BIGINT` | População municipal estimada no ano (SIDRA 6579) | `stg_ibge_populacao_municipio.populacao` | habitantes | Sim (~0,9% sem `codigo_ibge`) |
| `dispensacoes_por_mil_habitantes` | `NUMERIC` | `ROUND(total_dispensacoes * 1000.0 / NULLIF(populacao, 0), 2)` | Calculada em `int_venda_mensal_municipio` | por 1.000 hab | Sim (~0,9% sem `populacao`) |

### `dbt_marts.fct_socioeconomico_municipio` e `dbt_marts.fct_socioeconomico_uf`
Grão: `id_municipio × ano` (5.088 linhas) e `sigla_uf × ano` (27 linhas). Lidos por `src/dashboard/queries.py` (`carregar_indicadores_socioeconomicos`) quando populados.

| Coluna | Presente em | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|---|
| `ano` | ambos | `INT` | Ano das vendas | `int_socioeconomico_municipio.ano` | ano | Não (0%) |
| `id_municipio` | `_municipio` | `INT` | Chave do município | `int_socioeconomico_municipio.id_municipio` | identificador | Não (0%) |
| `sigla_uf` | ambos | `TEXT` | Sigla da UF | `int_socioeconomico_municipio.sigla_uf` | código UF | Não (0%) |
| `regiao` | ambos | `TEXT` | Macrorregião geográfica | `int_socioeconomico_municipio.regiao` | — | Não (0%) |
| `total_dispensacoes` | ambos | `BIGINT` | Dispensações anuais totais | Soma anual de `int_venda_mensal_municipio` | dispensações | Não (0%) |
| `dispensacoes_antimicrobiano` | ambos | `BIGINT` | Dispensações anuais de antimicrobianos | Soma anual de `int_venda_mensal_municipio` | dispensações | Não (0%) |
| `populacao` | ambos | `BIGINT` | População estimada (municipal ou soma dos municípios com população da UF) | SIDRA 6579 (`stg_ibge_populacao_municipio`) | habitantes | Sim em `_municipio` (48 sem código IBGE); Não em `_uf` (0%) |
| `dispensacoes_por_mil_habitantes` | ambos | `NUMERIC` | Taxa anual total por 1.000 hab (na UF: soma/soma nos municípios com população) | Fórmula em `fct_socioeconomico_*` | por 1.000 hab | Sim em `_municipio` (~0,9%); Não em `_uf` |
| `antimicrobianos_por_mil_habitantes` | ambos | `NUMERIC` | Taxa anual de antimicrobianos por 1.000 hab | Fórmula em `fct_socioeconomico_*` | por 1.000 hab | Sim em `_municipio` (~0,9%); Não em `_uf` |
| `dispensacoes_portaria_344` | `_municipio` | `BIGINT` | `total_dispensacoes - dispensacoes_antimicrobiano` | Fórmula em `fct_socioeconomico_municipio` | dispensações | Não (0%) |
| `portaria_344_por_mil_habitantes` | ambos | `NUMERIC` | Taxa anual de controlados da Portaria 344 por 1.000 hab | Fórmula em `fct_socioeconomico_*` | por 1.000 hab | Sim em `_municipio` (~0,9%); Não em `_uf` |
| `pib_mil_reais` | ambos | `NUMERIC` | PIB anual a preços correntes | SIDRA 5938 (`stg_ibge_pib_municipio`) | mil R$ | Sim em `_municipio` (~0,9%); Não em `_uf` |
| `pib_per_capita_reais` | ambos | `NUMERIC` | `pib_mil_reais * 1000 / populacao` | Fórmula em `fct_socioeconomico_*` | R$ | Sim em `_municipio` (~0,9%); Não em `_uf` |
| `ano_renda` | ambos | `INT` | Ano do Censo da renda (`2022`) | SIDRA 10295 (`stg_ibge_renda_*`) | ano | Sim em `_municipio` (~0,9%); Não em `_uf` |
| `renda_media_per_capita` | ambos | `NUMERIC` | Rendimento nominal médio mensal domiciliar per capita (na UF vem direto de `stg_ibge_renda_uf`) | SIDRA 10295, variável 13431 | R$/mês | Sim em `_municipio` (~0,9%); Não em `_uf` |
| `pct_populacao_60_mais` | `_municipio` | `NUMERIC` | Percentual da população residente com 60 anos ou mais no Censo 2022 | SIDRA 9514 (`int_socioeconomico_municipio`) | % | Sim (~0,9% sem código IBGE) |
| `pct_sem_instrucao` | ambos | `NUMERIC` | % de adultos (25+) sem instrução ou com fundamental incompleto (na UF vem de `stg_ibge_escolaridade_uf`) | SIDRA 10061, categoria 9493 | % | Sim em `_municipio` (~0,9%); Não em `_uf` |
| `pct_superior` | ambos | `NUMERIC` | % de adultos (25+) com ensino superior completo | SIDRA 10061, categoria 99713 | % | Sim em `_municipio` (~0,9%); Não em `_uf` |

### `dbt_marts.mrt_metricas` — Camada Semântica Canônica (`dbt/models/marts/mrt_metricas.sql`)
Grão: `nivel_territorial` (`municipio`, `uf`, `regiao`, `brasil`) × `nivel_tempo` (`mes`, `ano`) — 67.119 linhas na base completa validada em `docs/evidencias/metricas_base_completa.txt`. PK lógica: `id_metrica`. Fonte canônica do **GitHub Pages** e do **ETL Reverso** (ADR-005).

| Coluna | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|
| `id_metrica` | `TEXT` | Chave determinística <code>concat_ws('&#124;', nivel_territorial, nivel_tempo, ano, id_periodo, regiao, sigla_uf, id_municipio)</code> (`unique`, `not_null`) | `GROUPING SETS` em `mrt_metricas.sql` | chave composta | Não (0%) |
| `nivel_territorial` | `TEXT` | Grão geográfico da linha: `'municipio'`, `'uf'`, `'regiao'` ou `'brasil'` | `GROUPING()` em `mrt_metricas.sql` | domínio | Não (0%) |
| `nivel_tempo` | `TEXT` | Grão temporal da linha: `'mes'` ou `'ano'` | `GROUPING(id_periodo)` em `mrt_metricas.sql` | domínio | Não (0%) |
| `ano` | `INT` | Ano civil de referência | `stg_periodo.ano` | ano | Não (0%) |
| `id_periodo` | `INT` | Mês `AAAAMM` quando `nivel_tempo = 'mes'` | `stg_periodo.id_periodo` | AAAAMM | Sim (100% nulo onde `nivel_tempo = 'ano'`; 0% onde `'mes'`) |
| `regiao` | `TEXT` | Macrorregião geográfica | `int_municipio_com_uf.regiao` | — | Sim (nulo apenas onde `nivel_territorial = 'brasil'`) |
| `sigla_uf` | `TEXT` | Sigla da UF | `int_municipio_com_uf.sigla_uf` | código UF | Sim (nulo nos grãos `'regiao'` e `'brasil'`) |
| `id_municipio` | `INT` | Identificador do município | `int_municipio_com_uf.id_municipio` | identificador | Sim (preenchido apenas onde `nivel_territorial = 'municipio'`) |
| `populacao` | `BIGINT` | População IBGE do território no ano (`SUM(populacao) / COUNT(DISTINCT id_periodo)`) | `stg_ibge_populacao_municipio.populacao` | habitantes | Sim (~0,9% dos municípios sem código IBGE; 0% em UF, região e Brasil) |
| `dispensacoes_total` | `BIGINT` | Total de dispensações no grão (`COALESCE` garante `0` em municípios sem venda no mês) | `fct_venda_mensal_municipio.total_dispensacoes` | dispensações | Não (0%) |
| `dispensacoes_antimicrobiano` | `BIGINT` | Total de dispensações de antimicrobianos no grão | `fct_venda_mensal_municipio.dispensacoes_antimicrobiano` | dispensações | Não (0%) |
| `quantidade_total` | `BIGINT` | Soma de embalagens/unidades dispensadas no grão | `fct_venda_mensal_municipio.quantidade_total` | embalagens / unidades | Não (0%) |
| `dispensacoes_por_100k_hab` | `NUMERIC` | `ROUND(dispensacoes_total * 100000.0 / NULLIF(populacao, 0), 2)` — recalculada como soma/soma em cada grão | Fórmula em `mrt_metricas.sql` | por 100.000 hab | Sim (apenas nos 48 municípios sem `populacao`) |
| `antimicrobianos_por_100k_hab` | `NUMERIC` | `ROUND(dispensacoes_antimicrobiano * 100000.0 / NULLIF(populacao, 0), 2)` — métrica base do alerta P95 do **ETL Reverso** | Fórmula em `mrt_metricas.sql` | por 100.000 hab | Sim (apenas nos 48 municípios sem `populacao`) |
| `pct_antimicrobianos` | `NUMERIC` | `ROUND(dispensacoes_antimicrobiano * 100.0 / NULLIF(dispensacoes_total, 0), 2)` (`0` a `100`) | Fórmula em `mrt_metricas.sql` | % | Sim (nulo apenas em município × período com `dispensacoes_total = 0`) |

---

## 3. Exposures declaradas no dbt (`dbt/models/exposures.yml`)

| Exposure (`name`) | Tipo | Maturidade | Dependências declaradas | Consumidor final |
|---|---|---|---|---|
| `painel_streamlit` | `dashboard` | `high` | `fct_socioeconomico_municipio`, `fct_socioeconomico_uf`, `fct_venda_mensal_municipio`, `agg_*` (`sql/16–18`), `painel.agg_*` (`sql/19`), `fato_venda_medicamento`, `dim_municipio` e tabelas `ibge_*` / `cid10` / `controle_build` | Analistas e gestores via `src/dashboard/app.py` (`http://localhost:8501`) |
| `painel_github_pages` | `dashboard` | `medium` | `mrt_metricas`, `fct_socioeconomico_municipio`, `fct_socioeconomico_uf` e views suprimidas `painel.agg_*` | Público geral via GitHub Pages (`https://gabrielfreitass1.github.io/FarmaData/`) |
| `etl_reverso_vigilancia` | `application` | `medium` | `mrt_metricas` (`antimicrobianos_por_100k_hab`, P95 municipal anual) e `dim_municipio` | Vigilância sanitária municipal (priorização de fiscalização via DAG do Airflow) |
