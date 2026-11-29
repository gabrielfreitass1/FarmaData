-- Cobertura do join com o IBGE: dos municípios com venda, ao menos 95% precisam ter PIB,
-- renda e escolaridade depois do join. Hoje são 5.040 de 5.088 (99%); os 48 restantes são
-- nomes do SNGPC que não casaram com o IBGE (sem codigo_ibge). Uma queda abaixo de 95% indica
-- que o casamento por nome quebrou ou que o IBGE mudou a resposta da API, e o teste falha.
--
-- Só vale com a base socioeconômica carregada: no banco de fixtures do test_dbt.sh as
-- tabelas do IBGE ficam vazias, e aí não há cobertura a medir.
with carregado as (
    select count(*) as linhas from {{ ref('stg_ibge_pib_municipio') }}
),

cobertura as (
    select
        count(*)                                as municipios_com_venda,
        count(pib_mil_reais)                    as com_pib,
        count(renda_media_per_capita)           as com_renda,
        count(pct_sem_instrucao)                as com_escolaridade
    from {{ ref('fct_socioeconomico_municipio') }}
)

select c.*, round(100.0 * c.com_pib / nullif(c.municipios_com_venda, 0), 1) as pct_pib,
       round(100.0 * c.com_renda / nullif(c.municipios_com_venda, 0), 1)     as pct_renda,
       round(100.0 * c.com_escolaridade / nullif(c.municipios_com_venda, 0), 1) as pct_escolaridade
from cobertura c
cross join carregado
where carregado.linhas > 0
  and (c.com_pib < 0.95 * c.municipios_com_venda
       or c.com_renda < 0.95 * c.municipios_com_venda
       or c.com_escolaridade < 0.95 * c.municipios_com_venda)
