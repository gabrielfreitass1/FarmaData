-- fct_socioeconomico_municipio tem uma linha por município e ano.
select ano, id_municipio, count(*) as linhas
from {{ ref('fct_socioeconomico_municipio') }}
group by ano, id_municipio
having count(*) > 1
