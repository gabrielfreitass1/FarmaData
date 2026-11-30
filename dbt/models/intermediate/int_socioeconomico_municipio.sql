-- Município no ano: vendas somadas dos meses + indicadores do IBGE.
-- PIB per capita usa a população da mesma fonte da métrica de dispensação (tabela 6579).
-- A renda só existe para o Censo 2022: entra a edição mais recente, com o ano declarado.
with vendas_ano as (
    select
        ano,
        id_municipio,
        sigla_uf,
        regiao,
        sum(total_dispensacoes)             as total_dispensacoes,
        sum(dispensacoes_antimicrobiano)    as dispensacoes_antimicrobiano,
        max(populacao)                      as populacao
    from {{ ref('int_venda_mensal_municipio') }}
    group by ano, id_municipio, sigla_uf, regiao
),

renda as (
    select id_municipio, ano as ano_renda, renda_media_per_capita
    from {{ ref('stg_ibge_renda_municipio') }}
    where ano = (select max(ano) from {{ ref('stg_ibge_renda_municipio') }})
),

escolaridade as (
    select id_municipio, pct_sem_instrucao, pct_superior
    from {{ ref('stg_ibge_escolaridade_municipio') }}
    where ano = (select max(ano) from {{ ref('stg_ibge_escolaridade_municipio') }})
),

idade as (
    select
        id_municipio,
        sum(populacao) filter (where split_part(faixa_etaria_ibge, ' ', 1)::int >= 60)::numeric
            / nullif(sum(populacao), 0)    as fracao_populacao_60_mais
    from {{ ref('stg_ibge_populacao_faixa_etaria_municipio') }}
    group by id_municipio
)

select
    v.ano,
    v.id_municipio,
    v.sigla_uf,
    v.regiao,
    v.total_dispensacoes,
    v.dispensacoes_antimicrobiano,
    v.populacao,
    pib.pib_mil_reais,
    r.ano_renda,
    r.renda_media_per_capita,
    i.fracao_populacao_60_mais,
    e.pct_sem_instrucao,
    e.pct_superior
from vendas_ano v
left join {{ ref('stg_ibge_pib_municipio') }} pib
    on pib.id_municipio = v.id_municipio
   and pib.ano = v.ano
left join renda r
    on r.id_municipio = v.id_municipio
left join idade i
    on i.id_municipio = v.id_municipio
left join escolaridade e
    on e.id_municipio = v.id_municipio
