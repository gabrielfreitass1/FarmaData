-- Grão: município × ano. Base da correlação entre dispensação per capita e PIB/renda.
select
    ano,
    id_municipio,
    sigla_uf,
    regiao,
    total_dispensacoes,
    dispensacoes_antimicrobiano,
    populacao,
    round(total_dispensacoes * 1000.0 / nullif(populacao, 0), 2)           as dispensacoes_por_mil_habitantes,
    round(dispensacoes_antimicrobiano * 1000.0 / nullif(populacao, 0), 2)  as antimicrobianos_por_mil_habitantes,
    -- O SNGPC tem dois grupos: antimicrobianos (RDC 20/2011) e os controlados da Portaria 344
    -- (psicotrópicos e afins). Estes são o restante das dispensações.
    total_dispensacoes - dispensacoes_antimicrobiano                       as dispensacoes_portaria_344,
    round((total_dispensacoes - dispensacoes_antimicrobiano) * 1000.0 / nullif(populacao, 0), 2)
                                                                           as portaria_344_por_mil_habitantes,
    pib_mil_reais,
    round(pib_mil_reais * 1000.0 / nullif(populacao, 0), 2)                as pib_per_capita_reais,
    ano_renda,
    renda_media_per_capita,
    round(fracao_populacao_60_mais * 100, 2)                               as pct_populacao_60_mais,
    pct_sem_instrucao,
    pct_superior
from {{ ref('int_socioeconomico_municipio') }}
