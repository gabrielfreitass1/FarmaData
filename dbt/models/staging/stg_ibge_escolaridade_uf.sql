select
    trim(sigla_uf)              as sigla_uf,
    ano,
    pct_sem_instrucao::numeric  as pct_sem_instrucao,
    pct_superior::numeric       as pct_superior
from {{ source('farmadata', 'ibge_escolaridade_uf') }}
