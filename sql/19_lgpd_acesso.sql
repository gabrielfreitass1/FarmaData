-- Etapa 10 (E4 — Issue #47): LGPD — papéis de menor privilégio e supressão k < 5
-- Idempotente. Em banco já criado: make lgpd-acesso.
--
-- Dois papéis:
--   painel_publico  recorte de COLUNA: GRANT por coluna, sem sexo, idade, CID, conselho,
--                   notificação nem id_venda. Agregados só pelas views suprimidas do schema painel.
--   analista_uf     recorte de LINHA: Row-Level Security; cada login só vê as UFs que constam
--                   em lgpd.analista_uf_permissao.
--
-- Nenhuma senha é versionada. painel_publico nasce sem senha (não conecta pela rede até
-- `make lgpd-senha-painel`) e analista_uf é um papel de grupo, sem login.
--
-- O dono das tabelas (POSTGRES_USER, superusuário) não passa pela RLS: carga, dbt, CDC e Airflow
-- seguem como estavam.

CREATE SCHEMA IF NOT EXISTS lgpd;
CREATE SCHEMA IF NOT EXISTS painel;
COMMENT ON SCHEMA lgpd   IS 'Controles da LGPD: retenção, descarte e permissões de analista (issue #47)';
COMMENT ON SCHEMA painel IS 'Views suprimidas (k >= 5) expostas ao papel painel_publico (issue #47)';

-- 1. Papéis -------------------------------------------------------------------
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'painel_publico') THEN
        CREATE ROLE painel_publico LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'analista_uf') THEN
        CREATE ROLE analista_uf NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
    END IF;
END $$;

-- Reaplicar o arquivo volta ao estado declarado aqui: zera antes de conceder. REVOKE no nível
-- da tabela também remove os GRANTs por coluna.
REVOKE ALL ON ALL TABLES    IN SCHEMA public, lgpd, painel FROM painel_publico, analista_uf;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA lgpd, painel         FROM painel_publico, analista_uf;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
-- Sem objetos temporários: não dá para criar função em pg_temp e espiar linhas por trás das views.
DO $$
BEGIN
    EXECUTE format('REVOKE TEMPORARY ON DATABASE %I FROM PUBLIC', current_database());
END $$;

GRANT USAGE ON SCHEMA public TO painel_publico, analista_uf;
GRANT USAGE ON SCHEMA painel TO painel_publico;
GRANT USAGE ON SCHEMA lgpd   TO analista_uf;

-- 2. Dados sem paciente nem prescritor: leitura para os dois papéis ---------------------
GRANT SELECT ON
    unidade_federativa, municipio, periodo, medicamento, cid10, unidade_medida, unidade_idade,
    dim_municipio, dim_tempo, dim_medicamento, dim_unidade_medida,
    ibge_populacao_municipio, ibge_populacao_faixa_etaria_municipio,
    ibge_pib_municipio, ibge_renda_municipio, ibge_renda_uf,
    ibge_escolaridade_municipio, ibge_escolaridade_uf,
    controle_build
TO painel_publico, analista_uf;

-- carga_arquivo nasce na carga (scripts/carregar_sngpc.js); checar_freshness() a lê.
DO $$
BEGIN
    IF to_regclass('public.carga_arquivo') IS NOT NULL THEN
        GRANT SELECT (arquivo, carregado_em) ON public.carga_arquivo TO painel_publico;
    END IF;
END $$;

-- 3. painel_publico: GRANT por coluna -----------------------------------------------------
-- Fora de propósito: id_venda e arquivo_origem (ligam a linha ao microdado), id_medicamento
-- (o remédio também revela a saúde, e município x medicamento forma grupos pequenos; medição
-- em docs/LGPD.md), sexo, idade, CID, conselho, receituário e notificação.
GRANT SELECT (id_periodo, id_municipio, quantidade_vendida, id_unidade_medida, eh_antimicrobiano)
    ON venda_medicamento TO painel_publico;
GRANT SELECT (sk_tempo, sk_municipio, id_periodo, id_municipio, quantidade_vendida,
              id_unidade_medida, eh_antimicrobiano)
    ON fato_venda_medicamento TO painel_publico;
-- Total municipal por mês: não tem sexo, idade, CID nem medicamento.
GRANT SELECT ON agg_venda_mensal_municipio TO painel_publico;

-- Camada semântica (dbt_marts, issue #41): métricas e indicadores territoriais agregados,
-- sem dado individual de paciente ou prescritor (fct_venda_medicamento fica de fora).
-- Condicional porque o schema dbt_marts é criado somente após `dbt build`.
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.schemata WHERE schema_name = 'dbt_marts') THEN
        REVOKE ALL ON ALL TABLES IN SCHEMA dbt_marts FROM painel_publico, analista_uf;
        GRANT USAGE ON SCHEMA dbt_marts TO painel_publico, analista_uf;
        IF to_regclass('dbt_marts.mrt_metricas') IS NOT NULL THEN
            GRANT SELECT ON dbt_marts.mrt_metricas TO painel_publico, analista_uf;
        END IF;
        IF to_regclass('dbt_marts.fct_venda_mensal_municipio') IS NOT NULL THEN
            GRANT SELECT ON dbt_marts.fct_venda_mensal_municipio TO painel_publico, analista_uf;
        END IF;
        IF to_regclass('dbt_marts.fct_socioeconomico_municipio') IS NOT NULL THEN
            GRANT SELECT ON dbt_marts.fct_socioeconomico_municipio TO painel_publico, analista_uf;
        END IF;
        IF to_regclass('dbt_marts.fct_socioeconomico_uf') IS NOT NULL THEN
            GRANT SELECT ON dbt_marts.fct_socioeconomico_uf TO painel_publico, analista_uf;
        END IF;
    END IF;
END $$;

-- 4. Views suprimidas -------------------------------------------------------------------
-- Têm o mesmo nome dos agregados de public e vêm antes no search_path do papel: o painel
-- consulta `agg_cid10_uf` sem mudar uma linha e recebe a versão suprimida. As materialized
-- views originais, que guardam as células pequenas, não são concedidas a nenhum dos papéis.
--
-- Regra, dentro de cada grupo com total publicado (UF, município):
--   primária:     célula com menos de 5 dispensações sai;
--   complementar: se a soma do que saiu ainda for menor que 5, sai também a menor célula
--                 restante. Sem isso, total - soma das visíveis devolve a célula escondida.
-- security_barrier impede que um filtro do consumidor rode antes da supressão.
CREATE OR REPLACE VIEW painel.agg_antimicrobiano_uf_faixa_sexo WITH (security_barrier) AS
SELECT sigla_uf, faixa, sexo, vendas
FROM (SELECT a.*, coalesce(sum(vendas) OVER (PARTITION BY sigla_uf ORDER BY vendas, faixa, sexo
                  ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0) AS soma_menores
      FROM public.agg_antimicrobiano_uf_faixa_sexo a) t
WHERE vendas >= 5 AND NOT (soma_menores BETWEEN 1 AND 4);

CREATE OR REPLACE VIEW painel.agg_cid10_uf WITH (security_barrier) AS
SELECT sigla_uf, regiao, ano, cid_codigo, cid_descricao, dispensacoes, volume_dispensado
FROM (SELECT a.*, coalesce(sum(dispensacoes) OVER (PARTITION BY sigla_uf, ano
                  ORDER BY dispensacoes, cid_codigo
                  ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0) AS soma_menores
      FROM public.agg_cid10_uf a) t
WHERE dispensacoes >= 5 AND NOT (soma_menores BETWEEN 1 AND 4);

CREATE OR REPLACE VIEW painel.agg_portaria344_municipio_classe WITH (security_barrier) AS
SELECT id_municipio, classe, vendas
FROM (SELECT a.*, coalesce(sum(vendas) OVER (PARTITION BY id_municipio ORDER BY vendas, classe
                  ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0) AS soma_menores
      FROM public.agg_portaria344_municipio_classe a) t
WHERE vendas >= 5 AND NOT (soma_menores BETWEEN 1 AND 4);

CREATE OR REPLACE VIEW painel.agg_principio_ativo_uf WITH (security_barrier) AS
SELECT sigla_uf, regiao, ano, principio_ativo, eh_antimicrobiano, dispensacoes, embalagens
FROM (SELECT a.*, coalesce(sum(dispensacoes) OVER (PARTITION BY sigla_uf, ano, eh_antimicrobiano
                  ORDER BY dispensacoes, principio_ativo
                  ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0) AS soma_menores
      FROM public.agg_principio_ativo_uf a) t
WHERE dispensacoes >= 5 AND NOT (soma_menores BETWEEN 1 AND 4);

GRANT SELECT ON painel.agg_antimicrobiano_uf_faixa_sexo, painel.agg_cid10_uf,
                painel.agg_portaria344_municipio_classe, painel.agg_principio_ativo_uf
TO painel_publico;

ALTER ROLE painel_publico SET search_path = painel, public;

-- 5. analista_uf: Row-Level Security por UF -----------------------------------------------
-- A UF vem de uma tabela que o analista não altera. Um SET app.uf = 'SP' de sessão
-- não serviria: o próprio usuário trocaria o valor.
CREATE TABLE IF NOT EXISTS lgpd.analista_uf_permissao (
    login         NAME    NOT NULL,
    sigla_uf      CHAR(2) NOT NULL REFERENCES public.unidade_federativa(sigla) ON UPDATE CASCADE,
    concedido_em  TIMESTAMPTZ NOT NULL DEFAULT now(),
    concedido_por NAME    NOT NULL DEFAULT current_user,
    PRIMARY KEY (login, sigla_uf)
);
COMMENT ON TABLE lgpd.analista_uf_permissao IS 'UFs liberadas por login de analista; lida pelas políticas de RLS';

ALTER TABLE lgpd.analista_uf_permissao ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS propria_permissao ON lgpd.analista_uf_permissao;
CREATE POLICY propria_permissao ON lgpd.analista_uf_permissao
    FOR SELECT TO analista_uf USING (login = current_user);
GRANT SELECT ON lgpd.analista_uf_permissao TO analista_uf;

-- Colunas: o analista precisa de sexo, idade e CID para a vigilância da UF dele, mas não de
-- prescritor, notificação nem do rastro até o arquivo.
GRANT SELECT (id_periodo, data_venda, id_municipio, id_medicamento, quantidade_vendida,
              id_unidade_medida, codigo_cid10, sexo_paciente, idade_paciente, id_unidade_idade,
              eh_antimicrobiano)
    ON venda_medicamento TO analista_uf;
GRANT SELECT (sk_tempo, sk_municipio, sk_medicamento, id_periodo, data_venda, id_municipio,
              id_medicamento, quantidade_vendida, id_unidade_medida, codigo_cid10,
              sexo_paciente, idade_paciente, id_unidade_idade, eh_antimicrobiano)
    ON fato_venda_medicamento TO analista_uf;

ALTER TABLE venda_medicamento      ENABLE ROW LEVEL SECURITY;
ALTER TABLE fato_venda_medicamento ENABLE ROW LEVEL SECURITY;

-- ARRAY(subconsulta) é avaliado uma vez por consulta (InitPlan) e usa idx_venda_municipio_periodo.
-- Sem permissão cadastrada o array é vazio e o login não vê linha nenhuma.
DROP POLICY IF EXISTS analista_so_sua_uf ON venda_medicamento;
CREATE POLICY analista_so_sua_uf ON venda_medicamento FOR SELECT TO analista_uf
    USING (id_municipio = ANY (ARRAY(
        SELECT m.id_municipio FROM municipio m
        JOIN lgpd.analista_uf_permissao p ON p.sigla_uf = m.sigla_uf
        WHERE p.login = current_user)));

DROP POLICY IF EXISTS analista_so_sua_uf ON fato_venda_medicamento;
CREATE POLICY analista_so_sua_uf ON fato_venda_medicamento FOR SELECT TO analista_uf
    USING (id_municipio = ANY (ARRAY(
        SELECT m.id_municipio FROM municipio m
        JOIN lgpd.analista_uf_permissao p ON p.sigla_uf = m.sigla_uf
        WHERE p.login = current_user)));

-- O painel é nacional: vê todas as linhas, mas só nas colunas do item 3.
DROP POLICY IF EXISTS painel_todas_as_linhas ON venda_medicamento;
CREATE POLICY painel_todas_as_linhas ON venda_medicamento FOR SELECT TO painel_publico USING (true);
DROP POLICY IF EXISTS painel_todas_as_linhas ON fato_venda_medicamento;
CREATE POLICY painel_todas_as_linhas ON fato_venda_medicamento FOR SELECT TO painel_publico USING (true);

-- Cria (se preciso) o login de um analista e libera uma UF. A senha é definida à parte, com
-- \password. log_statement só o superusuário muda: todo acesso do analista fica no log (art. 37).
CREATE OR REPLACE FUNCTION lgpd.conceder_analista_uf(p_login NAME, p_uf CHAR(2)) RETURNS VOID AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = p_login) THEN
        EXECUTE format('CREATE ROLE %I LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS', p_login);
    END IF;
    EXECUTE format('GRANT analista_uf TO %I', p_login);
    EXECUTE format('ALTER ROLE %I SET log_statement = ''all''', p_login);
    INSERT INTO lgpd.analista_uf_permissao (login, sigla_uf) VALUES (p_login, p_uf)
    ON CONFLICT DO NOTHING;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION lgpd.revogar_analista_uf(p_login NAME, p_uf CHAR(2)) RETURNS VOID AS $$
    DELETE FROM lgpd.analista_uf_permissao WHERE login = p_login AND sigla_uf = p_uf;
$$ LANGUAGE sql;

REVOKE ALL ON FUNCTION lgpd.conceder_analista_uf(NAME, CHAR), lgpd.revogar_analista_uf(NAME, CHAR) FROM PUBLIC;
