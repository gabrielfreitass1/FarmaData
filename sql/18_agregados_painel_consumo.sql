-- Etapa 9 (ADR-005 / Issue #43): Agregados materializados de consumo para o painel
-- Idempotente. Criados vazios no initdb (a fato ainda não existe) e preenchidos por
-- `make agregados-painel`, que `make modelo-dimensional` chama ao final.
--
-- Por que existem: na E3/E4 as abas 1 (per capita municipal) e 5 (CID-10), além das novas
-- visões de evolução mensal e top princípios ativos por UF, varriam os ~68 milhões de
-- registros da `fato_venda_medicamento` (~50-60 s na primeira carga, acima do gatilho de
-- 7,0 s definido no ADR-005). Estas views reduzem a leitura a dezenas de milhares de
-- linhas pré-agregadas, mantendo o painel abaixo de 1-2 s sem cache.
--
-- LGPD (privilégio mínimo): nenhum dado individual (sem id_venda, data_venda, idade ou
-- sexo na tabela mensal/princípios; CID-10 agregado por UF/ano, suprimido no consumo
-- quando < K_MIN).

CREATE MATERIALIZED VIEW IF NOT EXISTS agg_venda_mensal_municipio AS
SELECT m.id_municipio,
       m.nome_municipio,
       m.sigla_uf,
       m.regiao,
       f.id_periodo,
       (f.id_periodo / 100)::int                                                  AS ano,
       (f.id_periodo % 100)::int                                                  AS mes,
       COUNT(*)::bigint                                                           AS dispensacoes,
       COUNT(*) FILTER (WHERE f.eh_antimicrobiano)::bigint                        AS antimicrobianos,
       (COUNT(*) - COUNT(*) FILTER (WHERE f.eh_antimicrobiano))::bigint           AS portaria_344,
       COALESCE(SUM(f.quantidade_vendida), 0)::numeric(18,2)                      AS embalagens,
       COALESCE(SUM(f.quantidade_vendida) FILTER (WHERE f.eh_antimicrobiano), 0)::numeric(18,2)
                                                                                  AS embalagens_antimicrobianos,
       COALESCE(SUM(f.quantidade_vendida) FILTER (WHERE NOT f.eh_antimicrobiano), 0)::numeric(18,2)
                                                                                  AS embalagens_portaria_344
FROM fato_venda_medicamento f
JOIN dim_municipio m ON m.sk_municipio = f.sk_municipio
GROUP BY 1, 2, 3, 4, 5
WITH NO DATA;

CREATE INDEX IF NOT EXISTS idx_agg_venda_mensal_mun_ano_uf
    ON agg_venda_mensal_municipio (ano, sigla_uf);

COMMENT ON MATERIALIZED VIEW agg_venda_mensal_municipio IS
  'Dispensações e embalagens por município, UF, região, período e classe (antimicrobiano vs Portaria 344). Agregado do painel; atualizar com make agregados-painel';


CREATE MATERIALIZED VIEW IF NOT EXISTS agg_principio_ativo_uf AS
WITH agg_med AS (
    SELECT m.sigla_uf,
           m.regiao,
           (f.id_periodo / 100)::int                              AS ano,
           f.sk_medicamento,
           f.eh_antimicrobiano,
           COUNT(*)::bigint                                       AS dispensacoes,
           COALESCE(SUM(f.quantidade_vendida), 0)::numeric(18,2)  AS embalagens
    FROM fato_venda_medicamento f
    JOIN dim_municipio m ON m.sk_municipio = f.sk_municipio
    GROUP BY 1, 2, 3, 4, 5
)
SELECT a.sigla_uf,
       a.regiao,
       a.ano,
       med.principio_ativo,
       a.eh_antimicrobiano,
       SUM(a.dispensacoes)::bigint        AS dispensacoes,
       SUM(a.embalagens)::numeric(18,2)   AS embalagens
FROM agg_med a
JOIN dim_medicamento med ON med.sk_medicamento = a.sk_medicamento
GROUP BY 1, 2, 3, 4, 5
WITH NO DATA;

CREATE INDEX IF NOT EXISTS idx_agg_principio_ativo_uf_ano
    ON agg_principio_ativo_uf (ano, sigla_uf);

COMMENT ON MATERIALIZED VIEW agg_principio_ativo_uf IS
  'Volume de dispensações e embalagens por UF, ano, princípio ativo e classe terapêutica. Agregado do painel; atualizar com make agregados-painel';


CREATE MATERIALIZED VIEW IF NOT EXISTS agg_cid10_uf AS
WITH agg_cid AS (
    SELECT m.sigla_uf,
           m.regiao,
           (f.id_periodo / 100)::int                              AS ano,
           NULLIF(UPPER(TRIM(f.codigo_cid10)), '')                AS codigo_cid10,
           COUNT(*)::bigint                                       AS dispensacoes,
           COALESCE(SUM(f.quantidade_vendida), 0)::numeric(18,2)  AS volume_dispensado
    FROM fato_venda_medicamento f
    JOIN dim_municipio m ON m.sk_municipio = f.sk_municipio
    WHERE f.eh_antimicrobiano
    GROUP BY 1, 2, 3, 4
)
SELECT a.sigla_uf,
       a.regiao,
       a.ano,
       COALESCE(c.codigo, 'SEM_CID')                                      AS cid_codigo,
       COALESCE(c.descricao, 'Não informado / Receita de controle geral') AS cid_descricao,
       SUM(a.dispensacoes)::bigint                                        AS dispensacoes,
       SUM(a.volume_dispensado)::numeric(18,2)                            AS volume_dispensado
FROM agg_cid a
LEFT JOIN cid10 c ON a.codigo_cid10 = c.codigo
GROUP BY 1, 2, 3, 4, 5
WITH NO DATA;

CREATE INDEX IF NOT EXISTS idx_agg_cid10_uf_ano
    ON agg_cid10_uf (ano, sigla_uf);

COMMENT ON MATERIALIZED VIEW agg_cid10_uf IS
  'Dispensações e volume de antimicrobianos por UF, ano e diagnóstico CID-10. Agregado do painel; atualizar com make agregados-painel';
