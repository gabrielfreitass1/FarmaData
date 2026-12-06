-- Em todo grão territorial, os totais anuais têm de bater com o agregado mensal
-- de município (parent do mart), sem materializar uma segunda fato de 68M linhas.
with fato_mensal as (
    select
        ano,
        sum(total_dispensacoes)                         as dispensacoes_total,
        sum(dispensacoes_antimicrobiano)                as dispensacoes_antimicrobiano,
        coalesce(sum(quantidade_total), 0)              as quantidade_total
    from {{ ref('fct_venda_mensal_municipio') }}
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
full join fato_mensal f on f.ano = m.ano
where m.ano is null
   or f.ano is null
   or m.dispensacoes_total          <> f.dispensacoes_total
   or m.dispensacoes_antimicrobiano <> f.dispensacoes_antimicrobiano
   or m.quantidade_total            <> f.quantidade_total
