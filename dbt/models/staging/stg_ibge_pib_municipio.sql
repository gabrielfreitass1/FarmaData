select
    id_municipio,
    ano,
    pib_mil_reais::numeric  as pib_mil_reais
from {{ source('farmadata', 'ibge_pib_municipio') }}
