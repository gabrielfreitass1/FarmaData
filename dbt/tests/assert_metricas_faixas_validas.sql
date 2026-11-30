-- Faixas válidas: grãos conhecidos, contagens não negativas, antimicrobiano ≤ total, percentual entre 0 e 100.
select *
from {{ ref('mrt_metricas') }}
where nivel_territorial not in ('municipio', 'uf', 'regiao', 'brasil')
   or nivel_tempo not in ('mes', 'ano')
   or dispensacoes_total < 0
   or dispensacoes_antimicrobiano < 0
   or dispensacoes_antimicrobiano > dispensacoes_total
   or quantidade_total < 0
   or populacao <= 0
   or dispensacoes_por_100k_hab < 0
   or antimicrobianos_por_100k_hab < 0
   or pct_antimicrobianos not between 0 and 100
   or (nivel_tempo = 'mes') <> (id_periodo is not null)
   or (nivel_territorial = 'municipio') <> (id_municipio is not null)
   or (nivel_territorial in ('municipio', 'uf')) <> (sigla_uf is not null)
   or (nivel_territorial = 'brasil') <> (regiao is null)
