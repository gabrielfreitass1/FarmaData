# Camada semântica — métricas (issue #41)

Cada métrica é definida uma vez, no modelo dbt `mrt_metricas` (`dbt/models/marts/mrt_metricas.sql`,
documentado em `mrt_metricas.yml`), e gravada em `dbt_marts.mrt_metricas`. O painel Streamlit
(issue #43), o GitHub Pages (issue #44) e o ETL reverso (issue #45) leem dessa tabela e não
recalculam nada.

## Lista de métricas

| Métrica | Fórmula | Unidade |
|---|---|---|
| `dispensacoes_total` | `count(*)` das linhas da fato | dispensações |
| `dispensacoes_antimicrobiano` | `count(*) filter (where eh_antimicrobiano)` | dispensações |
| `quantidade_total` | `sum(quantidade_vendida)` | embalagens/unidades |
| `populacao` | soma da população IBGE dos municípios do grão, no ano | habitantes |
| `dispensacoes_por_100k_hab` | `dispensacoes_total × 100.000 / populacao` (2 casas) | por 100 mil hab. |
| `antimicrobianos_por_100k_hab` | `dispensacoes_antimicrobiano × 100.000 / populacao` (2 casas) | por 100 mil hab. |
| `pct_antimicrobianos` | `dispensacoes_antimicrobiano × 100 / dispensacoes_total` (2 casas) | % (0–100) |

## Granularidade

Uma linha por combinação de `nivel_territorial` × `nivel_tempo`:

| `nivel_territorial` | Colunas preenchidas | | `nivel_tempo` | Colunas preenchidas |
|---|---|---|---|---|
| `municipio` | `regiao`, `sigla_uf`, `id_municipio` | | `mes` | `ano`, `id_periodo` |
| `uf` | `regiao`, `sigla_uf` | | `ano` | `ano` |
| `regiao` | `regiao` | | | |
| `brasil` | — | | | |

Regras:

- **Filtre o grão, não reagregue.** As razões são recalculadas em cada grão como soma/soma.
  Somar ou fazer média de `dispensacoes_por_100k_hab` de municípios para chegar na UF dá um número
  errado; leia a linha `nivel_territorial = 'uf'`.
- No grão `mes`, a taxa por 100 mil é mensal; no grão `ano`, é anual.
- Todo município entra em todo mês com venda, mesmo com zero dispensação. Assim a população da UF
  fica completa e o P95 municipal do ETL reverso considera os municípios sem venda.
- `populacao` e as taxas ficam nulas quando o IBGE não tem o município no ano.

## Exemplos

```sql
-- Painel / Pages: antimicrobianos per capita por UF em 2020
select sigla_uf, antimicrobianos_por_100k_hab, pct_antimicrobianos
from dbt_marts.mrt_metricas
where nivel_territorial = 'uf' and nivel_tempo = 'ano' and ano = 2020;

-- ETL reverso: municípios com mais de 30 mil hab. acima do P95 de antimicrobianos
-- per capita no mês (mesma regra de scripts/etl_reverso.py)
with m as (
    select * from dbt_marts.mrt_metricas
    where nivel_territorial = 'municipio' and nivel_tempo = 'mes' and id_periodo = 202006
      and populacao > 30000 and antimicrobianos_por_100k_hab is not null
)
select id_municipio, sigla_uf, antimicrobianos_por_100k_hab
from m
where antimicrobianos_por_100k_hab > (
    select percentile_cont(0.95) within group (order by antimicrobianos_por_100k_hab) from m
);
```

## Testes

`dbt build` roda, além de `not_null` e `unique`:

- `tests/assert_metricas_total_igual_fato.sql`: em todo grão, a soma anual de cada contagem é igual
  à da tabela de origem (`source('farmadata', 'venda_medicamento')`), que é independente do
  caminho que monta o mart.
- `tests/assert_metricas_faixas_validas.sql`: grãos conhecidos, contagens não negativas,
  antimicrobiano ≤ total, percentual entre 0 e 100, população positiva e colunas preenchidas
  de acordo com o grão.

`make test-dbt` prova que o primeiro teste falha quando uma linha da métrica diverge da origem
(evidência em `docs/evidencias/dbt.txt`).

## Como adicionar uma métrica

1. Coluna nova em `mrt_metricas.sql`: contagem/soma em `agregado`, razão no `select` final.
2. Descrição com fórmula e unidade em `mrt_metricas.yml`.
3. Linha na tabela acima.
