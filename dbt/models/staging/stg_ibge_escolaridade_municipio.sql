select
    id_municipio,
    ano,
    pct_sem_instrucao::numeric  as pct_sem_instrucao,
    pct_superior::numeric       as pct_superior
from {{ source('farmadata', 'ibge_escolaridade_municipio') }}
