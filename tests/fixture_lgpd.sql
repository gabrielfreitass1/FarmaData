-- Massa sintética dos testes LGPD (issue #47). Nenhum dado real.
-- DF: 30 vendas em Brasília. SP: 40 em São Paulo e 1 em Borá (município pequeno, caso único).
INSERT INTO municipio (id_municipio, nome_municipio, sigla_uf, codigo_ibge) VALUES
    (1, 'BRASÍLIA', 'DF', 5300108), (2, 'SÃO PAULO', 'SP', 3550308), (3, 'BORÁ', 'SP', 3507209);
INSERT INTO medicamento (id_medicamento, principio_ativo, descricao_apresentacao) VALUES
    (1, 'AMOXICILINA', 'teste'), (2, 'CLONAZEPAM', 'teste'), (3, 'MEMANTINA', 'teste');
INSERT INTO cid10 (codigo, descricao) VALUES
    ('J01', 'Sinusite aguda'), ('J02', 'Faringite aguda'), ('A50', 'Sífilis congênita');
SELECT aplicar_scd2_municipio();

-- Antimicrobianos, com os campos do paciente e do prescritor preenchidos.
INSERT INTO venda_medicamento (id_periodo, data_venda, id_municipio, id_medicamento, id_conselho,
    quantidade_vendida, codigo_cid10, sexo_paciente, idade_paciente, eh_antimicrobiano,
    numero_notificacao, arquivo_origem)
SELECT 202001, DATE '2020-01-01', x.mun, 1, 1, 1, x.cid, x.sexo, x.idade, TRUE,
       'N' || row_number() OVER (), 'EDA_Industrializados_202001.csv'
FROM (
    SELECT 1 AS mun, 'J01' AS cid, 'F' AS sexo, 35 AS idade FROM generate_series(1, 10)
    UNION ALL SELECT 1, 'J02', 'M', 42 FROM generate_series(1, 7)
    UNION ALL SELECT 1, 'A50', 'F', 2  FROM generate_series(1, 3)   -- k = 3: supressão primária
    UNION ALL SELECT 2, 'J01', 'M', 60 FROM generate_series(1, 20)
    UNION ALL SELECT 2, 'J02', 'F', 25 FROM generate_series(1, 10)
    UNION ALL SELECT 3, 'J02', 'F', 91                              -- k = 1 em Borá
) x;

-- Controlados da Portaria 344 (sem campos de paciente), em outro arquivo.
INSERT INTO venda_medicamento (id_periodo, data_venda, id_municipio, id_medicamento,
    quantidade_vendida, eh_antimicrobiano, arquivo_origem)
SELECT 202002, DATE '2020-02-01', x.mun, x.med, 1, FALSE, 'EDA_Industrializados_202002.csv'
FROM (
    SELECT 1 AS mun, 2 AS med FROM generate_series(1, 8)
    UNION ALL SELECT 1, 3 FROM generate_series(1, 2)                -- k = 2
    UNION ALL SELECT 2, 2 FROM generate_series(1, 10)
) x;

SELECT carregar_fato_venda_medicamento();
INSERT INTO ibge_populacao_faixa_etaria_municipio
SELECT id_municipio, 2022, '35 a 39 anos', 1000 FROM municipio;
REFRESH MATERIALIZED VIEW agg_antimicrobiano_uf_faixa_sexo;
REFRESH MATERIALIZED VIEW agg_portaria344_municipio_classe;
REFRESH MATERIALIZED VIEW agg_venda_mensal_municipio;
REFRESH MATERIALIZED VIEW agg_principio_ativo_uf;
REFRESH MATERIALIZED VIEW agg_cid10_uf;

-- Mesma estrutura criada por scripts/carregar_sngpc.js.
CREATE TABLE carga_arquivo (
    arquivo TEXT PRIMARY KEY, linhas_lidas BIGINT NOT NULL, linhas_inseridas BIGINT NOT NULL,
    linhas_rejeitadas BIGINT NOT NULL, motivos_rejeicao JSONB NOT NULL DEFAULT '{}'::jsonb,
    eventos_atrasados JSONB NOT NULL DEFAULT '{}'::jsonb,
    carregado_em TIMESTAMPTZ NOT NULL DEFAULT now());
INSERT INTO carga_arquivo (arquivo, linhas_lidas, linhas_inseridas, linhas_rejeitadas, carregado_em) VALUES
    ('EDA_Industrializados_202001.csv', 51, 51, 0, now() - INTERVAL '200 days'),  -- vencido
    ('EDA_Industrializados_202002.csv', 20, 20, 0, now() - INTERVAL '10 days');   -- no prazo
