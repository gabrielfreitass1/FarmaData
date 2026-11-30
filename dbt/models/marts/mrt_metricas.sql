-- Camada semântica: cada métrica calculada uma vez, em todos os grãos que o painel,
-- o Pages e o ETL reverso leem. Razões são recalculadas em cada grão (soma/soma),
-- nunca médias de razões. Definições em mrt_metricas.yml e docs/METRICAS.md.
with venda as (
    select id_periodo, id_municipio, total_dispensacoes, dispensacoes_antimicrobiano, quantidade_total
    from {{ ref('fct_venda_mensal_municipio') }}
),

periodo as (
    select p.id_periodo, p.ano
    from {{ ref('stg_periodo') }} p
    where p.id_periodo in (select id_periodo from venda)
),

-- Todo município entra em todo mês com venda, mesmo sem dispensação: a população
-- da UF fica completa e o município sem venda aparece com zero, não some.
base as (
    select
        p.ano,
        p.id_periodo,
        m.regiao,
        m.sigla_uf,
        m.id_municipio,
        pop.populacao,
        coalesce(v.total_dispensacoes, 0)          as total_dispensacoes,
        coalesce(v.dispensacoes_antimicrobiano, 0) as dispensacoes_antimicrobiano,
        coalesce(v.quantidade_total, 0)            as quantidade_total
    from periodo p
    cross join {{ ref('int_municipio_com_uf') }} m
    left join {{ ref('stg_ibge_populacao_municipio') }} pop
        on pop.id_municipio = m.id_municipio
       and pop.ano = p.ano
    left join venda v
        on v.id_periodo = p.id_periodo
       and v.id_municipio = m.id_municipio
),

agregado as (
    select
        case
            when grouping(id_municipio) = 0 then 'municipio'
            when grouping(sigla_uf) = 0 then 'uf'
            when grouping(regiao) = 0 then 'regiao'
            else 'brasil'
        end                                             as nivel_territorial,
        case when grouping(id_periodo) = 0 then 'mes' else 'ano' end as nivel_tempo,
        ano,
        id_periodo,
        regiao,
        sigla_uf,
        id_municipio,
        sum(total_dispensacoes)::bigint                 as dispensacoes_total,
        sum(dispensacoes_antimicrobiano)::bigint        as dispensacoes_antimicrobiano,
        sum(quantidade_total)::bigint                   as quantidade_total,
        -- No grão anual a população se repete em cada mês; divide pelo nº de meses.
        (sum(populacao) / count(distinct id_periodo))::bigint as populacao
    from base
    group by grouping sets (
        (ano, id_periodo, regiao, sigla_uf, id_municipio),
        (ano, id_periodo, regiao, sigla_uf),
        (ano, id_periodo, regiao),
        (ano, id_periodo),
        (ano, regiao, sigla_uf, id_municipio),
        (ano, regiao, sigla_uf),
        (ano, regiao),
        (ano)
    )
)

select
    concat_ws('|', nivel_territorial, nivel_tempo, ano, id_periodo, regiao, sigla_uf, id_municipio) as id_metrica,
    nivel_territorial,
    nivel_tempo,
    ano,
    id_periodo,
    regiao,
    sigla_uf,
    id_municipio,
    populacao,
    dispensacoes_total,
    dispensacoes_antimicrobiano,
    quantidade_total,
    round(dispensacoes_total * 100000.0 / nullif(populacao, 0), 2)          as dispensacoes_por_100k_hab,
    round(dispensacoes_antimicrobiano * 100000.0 / nullif(populacao, 0), 2) as antimicrobianos_por_100k_hab,
    round(dispensacoes_antimicrobiano * 100.0 / nullif(dispensacoes_total, 0), 2) as pct_antimicrobianos
from agregado
