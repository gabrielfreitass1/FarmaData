-- Análise de reidentificação (issue #47). Somente leitura: só cria tabelas temporárias.
-- Saída em docs/evidencias/lgpd_reidentificacao.txt; leitura dos números em docs/LGPD.md.
-- Nenhuma linha individual é impressa, só contagens de grupos.
--
-- k = dispensações no grupo. A mesma pessoa pode ter várias dispensações, então o k em pessoas
-- é menor ou igual: todo percentual de k < 5 abaixo é um piso do risco.
\set ON_ERROR_STOP on
\pset footer off
\pset null '-'
SET work_mem = '512MB';
SET max_parallel_workers_per_gather = 0;
SET client_min_messages = warning;

\echo
\echo [0] Base medida (antimicrobianos com sexo e idade informados)
CREATE TEMP TABLE g0 AS
SELECT id_municipio, id_periodo, idade_paciente AS idade, sexo_paciente AS sexo,
       codigo_cid10 AS cid, count(*) AS n
FROM venda_medicamento
WHERE eh_antimicrobiano AND sexo_paciente IS NOT NULL AND idade_paciente IS NOT NULL
GROUP BY 1, 2, 3, 4, 5;
ANALYZE g0;

CREATE TEMP TABLE mun AS
WITH pop AS (
    SELECT DISTINCT ON (id_municipio) id_municipio, populacao
    FROM ibge_populacao_municipio ORDER BY id_municipio, ano DESC
), renda AS (
    SELECT id_municipio, renda_media_per_capita AS renda FROM ibge_renda_municipio
    WHERE ano = (SELECT max(ano) FROM ibge_renda_municipio)
), pib AS (
    SELECT DISTINCT ON (id_municipio) id_municipio, pib_mil_reais
    FROM ibge_pib_municipio ORDER BY id_municipio, ano DESC
), esc AS (
    SELECT id_municipio, pct_sem_instrucao, pct_superior FROM ibge_escolaridade_municipio
    WHERE ano = (SELECT max(ano) FROM ibge_escolaridade_municipio)
)
SELECT m.id_municipio, m.sigla_uf, u.regiao, pop.populacao, renda.renda, pib.pib_mil_reais,
       esc.pct_sem_instrucao, esc.pct_superior,
       CASE WHEN pop.populacao IS NULL     THEN '6. sem população'
            WHEN pop.populacao <   5000    THEN '1. < 5 mil'
            WHEN pop.populacao <  10000    THEN '2. 5-10 mil'
            WHEN pop.populacao <  30000    THEN '3. 10-30 mil'
            WHEN pop.populacao < 100000    THEN '4. 30-100 mil'
            ELSE '5. 100 mil+' END AS porte,
       CASE WHEN renda.renda IS NOT NULL THEN
           ntile(5) OVER (PARTITION BY renda.renda IS NULL ORDER BY renda.renda) END AS q_renda,
       CASE WHEN pib.pib_mil_reais IS NOT NULL AND pop.populacao > 0 THEN
           ntile(5) OVER (PARTITION BY pib.pib_mil_reais IS NULL OR coalesce(pop.populacao, 0) = 0
                          ORDER BY pib.pib_mil_reais / nullif(pop.populacao, 0)) END AS q_pib
FROM municipio m
JOIN unidade_federativa u ON u.sigla = m.sigla_uf
LEFT JOIN pop   USING (id_municipio)
LEFT JOIN renda USING (id_municipio)
LEFT JOIN pib   USING (id_municipio)
LEFT JOIN esc   USING (id_municipio);

SELECT (SELECT count(*) FROM venda_medicamento)                        AS dispensacoes,
       (SELECT count(*) FROM venda_medicamento WHERE eh_antimicrobiano) AS antimicrobianos,
       (SELECT sum(n) FROM g0)                                         AS com_sexo_e_idade,
       (SELECT sum(n) FROM g0 WHERE cid IS NOT NULL)                   AS com_sexo_idade_e_cid,
       (SELECT count(DISTINCT id_periodo) FROM g0)                     AS meses,
       (SELECT count(DISTINCT id_municipio) FROM g0)                   AS municipios;

SELECT count(*) FILTER (WHERE id_conselho IS NOT NULL)         AS com_conselho,
       count(*) FILTER (WHERE id_tipo_receituario IS NOT NULL) AS com_receituario,
       count(*) FILTER (WHERE numero_notificacao IS NOT NULL)  AS com_notificacao
FROM venda_medicamento;

\echo [1] Combinações do microdado e o efeito de cada generalização
\echo     Só linhas com CID a partir do nível C, porque é a combinação que revela o diagnóstico
CREATE TEMP TABLE niveis AS
WITH c AS (
    SELECT g0.*, mun.sigla_uf, mun.regiao, lgpd.faixa_etaria(idade) AS faixa, left(cid, 1) AS cap, id_periodo / 100 AS ano
    FROM g0 JOIN mun USING (id_municipio)
), grupos AS (
    SELECT 'A  município, mês, idade, sexo' AS nivel, sum(n) AS k FROM c GROUP BY id_municipio, id_periodo, idade, sexo
    UNION ALL
    SELECT 'B  A + CID (vazio conta como valor)', sum(n) FROM c GROUP BY id_municipio, id_periodo, idade, sexo, cid
    UNION ALL
    SELECT 'C  município, mês, idade, sexo, CID', sum(n) FROM c WHERE cid IS NOT NULL GROUP BY id_municipio, id_periodo, idade, sexo, cid
    UNION ALL
    SELECT 'D  mês -> ano', sum(n) FROM c WHERE cid IS NOT NULL GROUP BY id_municipio, ano, idade, sexo, cid
    UNION ALL
    SELECT 'E  D + idade -> faixa', sum(n) FROM c WHERE cid IS NOT NULL GROUP BY id_municipio, ano, faixa, sexo, cid
    UNION ALL
    SELECT 'F  E + CID -> letra do capítulo', sum(n) FROM c WHERE cid IS NOT NULL GROUP BY id_municipio, ano, faixa, sexo, cap
    UNION ALL
    SELECT 'G  E + município -> UF', sum(n) FROM c WHERE cid IS NOT NULL GROUP BY sigla_uf, ano, faixa, sexo, cid
    UNION ALL
    SELECT 'H  F + município -> UF', sum(n) FROM c WHERE cid IS NOT NULL GROUP BY sigla_uf, ano, faixa, sexo, cap
    UNION ALL
    SELECT 'I  F + município -> região', sum(n) FROM c WHERE cid IS NOT NULL GROUP BY regiao, ano, faixa, sexo, cap
    UNION ALL
    SELECT 'J  UF, ano, faixa, sexo (sem CID)', sum(n) FROM c GROUP BY sigla_uf, ano, faixa, sexo
    UNION ALL
    SELECT 'K  UF, ano, CID (sem idade e sexo)', sum(n) FROM c WHERE cid IS NOT NULL GROUP BY sigla_uf, ano, cid
)
SELECT * FROM grupos;

SELECT nivel, count(*) AS grupos,
       count(*) FILTER (WHERE k = 1) AS grupos_k1,
       count(*) FILTER (WHERE k < 5) AS grupos_k_menor_5,
       round(100.0 * count(*) FILTER (WHERE k < 5) / count(*), 1) AS pct_grupos_k_menor_5,
       sum(k) FILTER (WHERE k < 5) AS linhas_k_menor_5,
       round(100.0 * coalesce(sum(k) FILTER (WHERE k < 5), 0) / sum(k), 2) AS pct_linhas_k_menor_5
FROM niveis GROUP BY nivel ORDER BY nivel;

\echo [2] Por porte do município: % das dispensações em grupos com k < 5
WITH a AS (
    SELECT porte, sum(n) AS k FROM g0 JOIN mun USING (id_municipio)
    GROUP BY porte, id_municipio, id_periodo, idade, sexo
), c AS (
    SELECT porte, sum(n) AS k FROM g0 JOIN mun USING (id_municipio) WHERE cid IS NOT NULL
    GROUP BY porte, id_municipio, id_periodo, idade, sexo, cid
), ra AS (
    SELECT porte, sum(k) AS linhas, 100.0 * coalesce(sum(k) FILTER (WHERE k < 5), 0) / sum(k) AS pct FROM a GROUP BY 1
), rc AS (
    SELECT porte, sum(k) AS linhas, 100.0 * coalesce(sum(k) FILTER (WHERE k < 5), 0) / sum(k) AS pct,
           100.0 * coalesce(sum(k) FILTER (WHERE k = 1), 0) / sum(k) AS pct1 FROM c GROUP BY 1
)
SELECT porte, (SELECT count(*) FROM mun x WHERE x.porte = ra.porte) AS municipios,
       ra.linhas AS dispensacoes, round(ra.pct, 1) AS pct_k5_sem_cid,
       rc.linhas AS com_cid, round(rc.pct, 1) AS pct_k5_com_cid, round(rc.pct1, 1) AS pct_unicas_com_cid
FROM ra LEFT JOIN rc USING (porte) ORDER BY porte;

\echo [3] k >= 5 não basta: grupos (município, ano, faixa, sexo) com 5 ou mais dispensações com CID
\echo     em que todas têm o mesmo CID (quem sabe que a pessoa está no grupo sabe o diagnóstico)
WITH g AS (
    SELECT id_municipio, id_periodo / 100 AS ano, lgpd.faixa_etaria(idade) AS faixa, sexo,
           sum(n) AS k, count(DISTINCT cid) AS l
    FROM g0 WHERE cid IS NOT NULL GROUP BY 1, 2, 3, 4
)
SELECT count(*) AS grupos_k5, count(*) FILTER (WHERE l = 1) AS homogeneos,
       round(100.0 * count(*) FILTER (WHERE l = 1) / nullif(count(*), 0), 1) AS pct_homogeneos
FROM g WHERE k >= 5;

\echo [4] Cruzamento com a base da issue 2: trocar o nome do município pelos indicadores esconde o município?
\echo     (únicos = municípios identificados sozinhos pela combinação)
WITH base AS (SELECT * FROM mun WHERE renda IS NOT NULL AND pib_mil_reais IS NOT NULL AND pct_superior IS NOT NULL AND populacao IS NOT NULL),
t AS (
    SELECT '1. renda exata (R$)' AS chave, count(*) AS n FROM base GROUP BY renda
    UNION ALL SELECT '2. UF + renda exata', count(*) FROM base GROUP BY sigla_uf, renda
    UNION ALL SELECT '3. PIB exato', count(*) FROM base GROUP BY pib_mil_reais
    UNION ALL SELECT '4. renda + escolaridade exatas', count(*) FROM base GROUP BY renda, pct_sem_instrucao, pct_superior
    UNION ALL SELECT '5. UF + porte + quintil de renda + quintil de PIB', count(*) FROM base GROUP BY sigla_uf, porte, q_renda, q_pib
    UNION ALL SELECT '6. UF + quintil de renda', count(*) FROM base GROUP BY sigla_uf, q_renda
    UNION ALL SELECT '7. região + quintil de renda', count(*) FROM base GROUP BY regiao, q_renda
)
SELECT chave, sum(n) AS municipios, count(*) AS combinacoes,
       coalesce(sum(n) FILTER (WHERE n = 1), 0) AS unicos,
       round(100.0 * coalesce(sum(n) FILTER (WHERE n = 1), 0) / sum(n), 1) AS pct_unicos,
       min(n) AS menor_grupo
FROM t GROUP BY chave ORDER BY chave;

\echo [5] Cruzamento com a população do IBGE: quantas pessoas existem com aquela idade e sexo no município?
\echo     candidatos = população da faixa de 5 anos / 5 idades / 2 sexos (o Censo carregado não separa sexo)
WITH pop AS (
    SELECT id_municipio,
           least(split_part(faixa_etaria, ' ', 1)::int, 80) AS inicio, sum(populacao) AS p
    FROM ibge_populacao_faixa_etaria_municipio
    WHERE ano = (SELECT max(ano) FROM ibge_populacao_faixa_etaria_municipio)
    GROUP BY 1, 2
), idades AS (
    SELECT pop.id_municipio, i AS idade, pop.p / 10.0 AS candidatos
    FROM pop CROSS JOIN LATERAL generate_series(pop.inicio, pop.inicio + 4) i
    WHERE pop.inicio < 80
), r AS (
    SELECT mun.porte, g0.n, idades.candidatos, g0.cid
    FROM g0 JOIN mun USING (id_municipio) JOIN idades USING (id_municipio, idade)
)
SELECT porte, sum(n) AS dispensacoes_ate_79_anos,
       round(100.0 * coalesce(sum(n) FILTER (WHERE candidatos < 5), 0)  / sum(n), 2) AS pct_menos_de_5_pessoas,
       round(100.0 * coalesce(sum(n) FILTER (WHERE candidatos < 20), 0) / sum(n), 2) AS pct_menos_de_20_pessoas,
       coalesce(sum(n) FILTER (WHERE candidatos < 20 AND cid IS NOT NULL), 0) AS com_cid_e_menos_de_20
FROM r GROUP BY ROLLUP (porte) ORDER BY porte NULLS LAST;

\echo [6] Quem perde mais com a supressão: % das dispensações em k < 5 (município, mês, idade, sexo) por quintil de renda
WITH a AS (
    SELECT q_renda, sum(n) AS k FROM g0 JOIN mun USING (id_municipio) WHERE q_renda IS NOT NULL
    GROUP BY q_renda, id_municipio, id_periodo, idade, sexo
)
SELECT q_renda AS quintil_renda_1_mais_pobre, sum(k) AS dispensacoes,
       round(100.0 * sum(k) FILTER (WHERE k < 5) / sum(k), 1) AS pct_k_menor_5
FROM a GROUP BY 1 ORDER BY 1;

\echo [7] O medicamento também identifica: município x mês x princípio ativo (sem sexo, idade ou CID)
WITH g AS (
    SELECT v.eh_antimicrobiano, v.id_municipio, v.id_periodo, m.principio_ativo, count(*) AS k
    FROM venda_medicamento v JOIN medicamento m USING (id_medicamento)
    GROUP BY 1, 2, 3, 4
)
SELECT CASE WHEN eh_antimicrobiano THEN 'antimicrobianos' ELSE 'Portaria 344' END AS grupo,
       count(*) AS grupos, count(*) FILTER (WHERE k < 5) AS grupos_k_menor_5,
       round(100.0 * count(*) FILTER (WHERE k < 5) / count(*), 1) AS pct_grupos,
       round(100.0 * sum(k) FILTER (WHERE k < 5) / sum(k), 2) AS pct_dispensacoes
FROM g GROUP BY 1 ORDER BY 1;

\echo [8] Depois da supressão: o que o painel_publico recebe (agregado cru -> view do schema painel)
WITH cru AS (
    SELECT '1. UF x faixa x sexo' AS agregado, count(*) AS celulas, count(*) FILTER (WHERE vendas < 5) AS k5, min(vendas) AS menor, sum(vendas) AS total FROM public.agg_antimicrobiano_uf_faixa_sexo
    UNION ALL SELECT '2. UF x CID', count(*), count(*) FILTER (WHERE dispensacoes < 5), min(dispensacoes), sum(dispensacoes) FROM public.agg_cid10_uf
    UNION ALL SELECT '3. município x classe da Portaria 344', count(*), count(*) FILTER (WHERE vendas < 5), min(vendas), sum(vendas) FROM public.agg_portaria344_municipio_classe
    UNION ALL SELECT '4. UF x princípio ativo', count(*), count(*) FILTER (WHERE dispensacoes < 5), min(dispensacoes), sum(dispensacoes) FROM public.agg_principio_ativo_uf
), pub AS (
    SELECT '1. UF x faixa x sexo' AS agregado, count(*) AS celulas, min(vendas) AS menor, sum(vendas) AS total FROM painel.agg_antimicrobiano_uf_faixa_sexo
    UNION ALL SELECT '2. UF x CID', count(*), min(dispensacoes), sum(dispensacoes) FROM painel.agg_cid10_uf
    UNION ALL SELECT '3. município x classe da Portaria 344', count(*), min(vendas), sum(vendas) FROM painel.agg_portaria344_municipio_classe
    UNION ALL SELECT '4. UF x princípio ativo', count(*), min(dispensacoes), sum(dispensacoes) FROM painel.agg_principio_ativo_uf
)
SELECT agregado, cru.celulas AS celulas_cru, cru.k5 AS k_menor_5_cru, cru.menor AS menor_cru,
       pub.celulas AS celulas_painel, pub.menor AS menor_painel,
       cru.celulas - cru.k5 - pub.celulas AS supressao_complementar,
       round(100.0 * (cru.total - coalesce(pub.total, 0)) / nullif(cru.total, 0), 4) AS pct_volume_perdido
FROM cru JOIN pub USING (agregado) ORDER BY 1;
