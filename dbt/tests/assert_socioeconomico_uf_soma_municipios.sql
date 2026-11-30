-- O total por UF é a soma exata dos municípios: a agregação não perde nem duplica venda.
with municipio as (
    select ano, sigla_uf, sum(total_dispensacoes) as total
    from {{ ref('fct_socioeconomico_municipio') }}
    group by ano, sigla_uf
)
select u.ano, u.sigla_uf, u.total_dispensacoes, m.total
from {{ ref('fct_socioeconomico_uf') }} u
full join municipio m
    on m.ano = u.ano
   and m.sigla_uf = u.sigla_uf
where u.total_dispensacoes is distinct from m.total
