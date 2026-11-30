-- Grão: UF × ano. Per capita da UF = soma do numerador / soma da população, nunca
-- média dos per capita municipais (senão um município de 2 mil habitantes pesaria
-- igual a uma capital). Só entram no numerador os municípios com população, para
-- numerador e denominador cobrirem o mesmo conjunto.
-- A renda e a escolaridade vêm prontas do IBGE por UF (média de % não se soma).
with uf as (
    select
        ano,
        sigla_uf,
        regiao,
        sum(total_dispensacoes)                                             as total_dispensacoes,
        sum(dispensacoes_antimicrobiano)                                    as dispensacoes_antimicrobiano,
        sum(total_dispensacoes) filter (where populacao is not null)        as dispensacoes_com_populacao,
        sum(dispensacoes_antimicrobiano) filter (where populacao is not null) as antimicrobianos_com_populacao,
        sum(populacao)                                                      as populacao,
        sum(pib_mil_reais) filter (where populacao is not null)             as pib_mil_reais,
        sum(populacao) filter (where pib_mil_reais is not null)             as populacao_com_pib
    from {{ ref('int_socioeconomico_municipio') }}
    group by ano, sigla_uf, regiao
),

renda as (
    select sigla_uf, ano as ano_renda, renda_media_per_capita
    from {{ ref('stg_ibge_renda_uf') }}
    where ano = (select max(ano) from {{ ref('stg_ibge_renda_uf') }})
),

escolaridade as (
    select sigla_uf, pct_sem_instrucao, pct_superior
    from {{ ref('stg_ibge_escolaridade_uf') }}
    where ano = (select max(ano) from {{ ref('stg_ibge_escolaridade_uf') }})
)

select
    u.ano,
    u.sigla_uf,
    u.regiao,
    u.total_dispensacoes,
    u.dispensacoes_antimicrobiano,
    u.populacao,
    round(u.dispensacoes_com_populacao * 1000.0 / nullif(u.populacao, 0), 2)    as dispensacoes_por_mil_habitantes,
    round(u.antimicrobianos_com_populacao * 1000.0 / nullif(u.populacao, 0), 2) as antimicrobianos_por_mil_habitantes,
    round((u.dispensacoes_com_populacao - u.antimicrobianos_com_populacao) * 1000.0 / nullif(u.populacao, 0), 2)
                                                                                as portaria_344_por_mil_habitantes,
    u.pib_mil_reais,
    round(u.pib_mil_reais * 1000.0 / nullif(u.populacao_com_pib, 0), 2)         as pib_per_capita_reais,
    r.ano_renda,
    r.renda_media_per_capita,
    e.pct_sem_instrucao,
    e.pct_superior
from uf u
left join renda r
    on r.sigla_uf = u.sigla_uf
left join escolaridade e
    on e.sigla_uf = u.sigla_uf
