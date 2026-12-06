-- Em todo grão, a soma da métrica no ano tem de bater com as vendas da tabela de origem.
-- Compara com a source (e não com fct_venda_mensal_municipio, de onde o mart vem) para
-- pegar perda ou duplicação em qualquer etapa do caminho, sem materializar outra fato.
-- Falha devolve o grão e o ano em que a camada semântica diverge da origem.
with fato as (
    select
        extract(year from data_venda)::int              as ano,
        count(*)                                        as dispensacoes_total,
        count(*) filter (where eh_antimicrobiano)       as dispensacoes_antimicrobiano,
        coalesce(sum(quantidade_vendida), 0)            as quantidade_total
    from {{ source('farmadata', 'venda_medicamento') }}
    group by 1
),

metrica as (
    select
        nivel_territorial,
        nivel_tempo,
        ano,
        sum(dispensacoes_total)          as dispensacoes_total,
        sum(dispensacoes_antimicrobiano) as dispensacoes_antimicrobiano,
        sum(quantidade_total)            as quantidade_total
    from {{ ref('mrt_metricas') }}
    group by 1, 2, 3
)

select m.*, f.dispensacoes_total as fato_dispensacoes_total
from metrica m
full join fato f on f.ano = m.ano
where m.ano is null
   or f.ano is null
   or m.dispensacoes_total          <> f.dispensacoes_total
   or m.dispensacoes_antimicrobiano <> f.dispensacoes_antimicrobiano
   or m.quantidade_total            <> f.quantidade_total
