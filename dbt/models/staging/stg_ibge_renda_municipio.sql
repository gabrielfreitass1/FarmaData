select
    id_municipio,
    ano,
    renda_media_per_capita::numeric  as renda_media_per_capita
from {{ source('farmadata', 'ibge_renda_municipio') }}
