select
    trim(sigla_uf)                   as sigla_uf,
    ano,
    renda_media_per_capita::numeric  as renda_media_per_capita
from {{ source('farmadata', 'ibge_renda_uf') }}
