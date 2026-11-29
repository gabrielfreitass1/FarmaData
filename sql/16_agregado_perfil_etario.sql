-- Etapa 9: Agregado do perfil etário dos antimicrobianos para o painel (aba 4)
-- Idempotente. Criada vazia no initdb (a fato ainda não existe) e preenchida por
-- `make agregados-painel`, que `make modelo-dimensional` chama ao final.
--
-- Por que existe: a mesma conta direto na fato varre 16 GB (~30 s por consulta). Esta view
-- tem ~540 linhas (27 UFs x 10 faixas x 2 sexos) e responde em milissegundos (ADR-005,
-- próxima ação do gatilho 1: tabela agregada).
--
-- LGPD (privilégio mínimo): só guarda totais por UF, faixa e sexo; nenhuma linha de venda,
-- município ou CID. O painel ainda suprime células com menos de 5 vendas.
--
-- Regras (as mesmas de carregar_perfil_etario em src/dashboard/app.py):
--  * só antimicrobianos, que são as únicas vendas com idade e sexo do paciente;
--  * idade em meses (unidade 2) vira anos; acima de 110 anos é erro de digitação e sai;
--  * só municípios com população por faixa no Censo, para o numerador cobrir o mesmo
--    território do denominador.

CREATE MATERIALIZED VIEW IF NOT EXISTS agg_antimicrobiano_uf_faixa_sexo AS
WITH vendas AS (
    SELECT f.sk_municipio,
           f.sexo_paciente,
           CASE WHEN f.id_unidade_idade = 2 THEN f.idade_paciente / 12
                ELSE f.idade_paciente END AS idade
    FROM fato_venda_medicamento f
    WHERE f.eh_antimicrobiano
      AND f.idade_paciente IS NOT NULL
      AND f.id_municipio IN (
          SELECT id_municipio FROM ibge_populacao_faixa_etaria_municipio
          WHERE ano = (SELECT max(ano) FROM ibge_populacao_faixa_etaria_municipio))
)
SELECT m.sigla_uf,
       CASE WHEN v.idade < 5  THEN '0-4'   WHEN v.idade < 15 THEN '5-14'  WHEN v.idade < 20 THEN '15-19'
            WHEN v.idade < 30 THEN '20-29' WHEN v.idade < 40 THEN '30-39' WHEN v.idade < 50 THEN '40-49'
            WHEN v.idade < 60 THEN '50-59' WHEN v.idade < 70 THEN '60-69' WHEN v.idade < 80 THEN '70-79'
            ELSE '80+' END                    AS faixa,
       v.sexo_paciente                        AS sexo,
       count(*)                               AS vendas
FROM vendas v
JOIN dim_municipio m ON m.sk_municipio = v.sk_municipio
WHERE v.idade <= 110
GROUP BY 1, 2, 3
WITH NO DATA;

COMMENT ON MATERIALIZED VIEW agg_antimicrobiano_uf_faixa_sexo IS
  'Vendas de antimicrobianos por UF, faixa etária e sexo do paciente (SNGPC). Agregado do painel, aba 4; atualizar com make agregados-painel';
