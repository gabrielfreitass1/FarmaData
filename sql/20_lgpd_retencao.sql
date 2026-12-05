-- Etapa 10 (E4 — Issue #47): LGPD — retenção e descarte dos dados pessoais
-- Idempotente. Depende do sql/19 (schema lgpd). Em banco já criado: make lgpd-acesso.
-- Executado por scripts/lgpd/descartar.py (make lgpd-descarte e DAG farmadata_lgpd_descarte).

CREATE TABLE IF NOT EXISTS lgpd.politica_retencao (
    conjunto   TEXT PRIMARY KEY,
    prazo_dias INT  NOT NULL CHECK (prazo_dias >= 0),
    conta_de   TEXT NOT NULL,
    descarte   TEXT NOT NULL
);
COMMENT ON TABLE lgpd.politica_retencao IS 'Prazos de retenção lidos pela rotina de descarte; mudar o prazo aqui muda o descarte';

INSERT INTO lgpd.politica_retencao VALUES
    ('microdado', 180, 'carga_arquivo.carregado_em',
     'Anula sexo, idade, CID, conselho, receituário e notificação (lgpd.descartar_vencidos)'),
    ('csv_bruto',  30, 'data de modificação do arquivo em tmp/',
     'Apaga o CSV (scripts/lgpd/descartar.py)'),
    ('lakehouse', 180, 'data de modificação do arquivo mais antigo da tabela Delta',
     'Apaga a tabela Delta inteira, inclusive o time travel (scripts/lgpd/descartar.py)')
ON CONFLICT (conjunto) DO NOTHING;

-- Prestação de contas (art. 6º, X): o que foi descartado, quando e quantas linhas. Sem dado pessoal.
CREATE TABLE IF NOT EXISTS lgpd.descarte_log (
    id            BIGSERIAL PRIMARY KEY,
    executado_em  TIMESTAMPTZ NOT NULL DEFAULT now(),
    executado_por NAME        NOT NULL DEFAULT current_user,
    arquivo       TEXT        NOT NULL,
    carregado_em  TIMESTAMPTZ,
    linhas_venda  BIGINT      NOT NULL,
    linhas_fato   BIGINT      NOT NULL,
    linhas_dbt    BIGINT      NOT NULL
);

-- Faixas usadas na generalização (as mesmas do painel).
CREATE OR REPLACE FUNCTION lgpd.faixa_etaria(p_idade INT) RETURNS TEXT AS $$
    SELECT CASE WHEN p_idade IS NULL THEN NULL
                WHEN p_idade < 5  THEN '0-4'   WHEN p_idade < 15 THEN '5-14'
                WHEN p_idade < 20 THEN '15-19' WHEN p_idade < 30 THEN '20-29'
                WHEN p_idade < 40 THEN '30-39' WHEN p_idade < 50 THEN '40-49'
                WHEN p_idade < 60 THEN '50-59' WHEN p_idade < 70 THEN '60-69'
                WHEN p_idade < 80 THEN '70-79' ELSE '80+' END
$$ LANGUAGE sql IMMUTABLE PARALLEL SAFE;

-- O que sobra depois do descarte: generalizado e suprimido (k >= 5), sem microdado que permita
-- voltar atrás. É tratado como anonimizado (art. 12) e por isso não tem prazo.
CREATE TABLE IF NOT EXISTS lgpd.historico_perfil (
    arquivo      TEXT    NOT NULL,
    sigla_uf     CHAR(2) NOT NULL,
    faixa        TEXT    NOT NULL,
    sexo         CHAR(1) NOT NULL,
    dispensacoes BIGINT  NOT NULL CHECK (dispensacoes >= 5),
    PRIMARY KEY (arquivo, sigla_uf, faixa, sexo)
);
COMMENT ON TABLE lgpd.historico_perfil IS 'Perfil de antimicrobianos por arquivo, UF, faixa e sexo, k >= 5; gravado antes de cada descarte';

-- Descarta os dados pessoais das cargas vencidas. Simula por padrão.
-- Anula as colunas em vez de apagar a linha: o total de dispensações e as métricas per capita,
-- que não dependem de dado pessoal, continuam exatos.
--
-- Um arquivo entra quando passou do prazo OU já foi descartado antes: uma recarga forçada
-- (SNGPC_FORCE=1) renova carregado_em, mas não pode reiniciar a contagem.
CREATE OR REPLACE FUNCTION lgpd.descartar_vencidos(
    p_simular    BOOLEAN     DEFAULT TRUE,
    p_referencia TIMESTAMPTZ DEFAULT now()
) RETURNS TABLE (arquivo TEXT, carregado_em TIMESTAMPTZ, vence_em TIMESTAMPTZ, motivo TEXT,
                 linhas_venda BIGINT, linhas_fato BIGINT, linhas_dbt BIGINT) AS $$
DECLARE
    v_prazo INTERVAL;
    r       RECORD;
    v_dbt   BOOLEAN := to_regclass('dbt_marts.fct_venda_medicamento') IS NOT NULL;
BEGIN
    SELECT make_interval(days => prazo_dias) INTO STRICT v_prazo
    FROM lgpd.politica_retencao WHERE conjunto = 'microdado';

    IF to_regclass('public.carga_arquivo') IS NULL THEN
        RETURN;
    END IF;

    FOR r IN EXECUTE
        'SELECT c.arquivo, c.carregado_em, c.carregado_em + $1 AS vence_em,
                CASE WHEN c.carregado_em + $1 <= $2 THEN ''prazo vencido''
                     ELSE ''recarga de arquivo já descartado'' END AS motivo
         FROM public.carga_arquivo c
         WHERE c.carregado_em + $1 <= $2
            OR EXISTS (SELECT 1 FROM lgpd.descarte_log d WHERE d.arquivo = c.arquivo)
         ORDER BY c.arquivo' USING v_prazo, p_referencia
    LOOP
        arquivo := r.arquivo; carregado_em := r.carregado_em; vence_em := r.vence_em; motivo := r.motivo;
        linhas_venda := 0; linhas_fato := 0; linhas_dbt := 0;

        IF p_simular THEN
            SELECT count(*) INTO linhas_venda FROM public.venda_medicamento v
            WHERE v.arquivo_origem = r.arquivo
              AND num_nonnulls(v.sexo_paciente, v.idade_paciente, v.id_unidade_idade, v.codigo_cid10,
                               v.id_conselho, v.id_tipo_receituario, v.numero_notificacao) > 0;
            SELECT count(*) INTO linhas_fato FROM public.fato_venda_medicamento f
            WHERE f.arquivo_origem = r.arquivo
              AND num_nonnulls(f.sexo_paciente, f.idade_paciente, f.id_unidade_idade, f.codigo_cid10,
                               f.id_conselho, f.sk_conselho, f.id_tipo_receituario,
                               f.sk_tipo_receituario, f.numero_notificacao) > 0;
            IF v_dbt THEN
                EXECUTE 'SELECT count(*) FROM dbt_marts.fct_venda_medicamento
                         WHERE arquivo_origem = $1
                           AND num_nonnulls(sexo_paciente, idade_paciente_anos, codigo_cid10) > 0'
                INTO linhas_dbt USING r.arquivo;
            END IF;
        ELSE
            -- Supressão primária e complementar, como nas views do schema painel.
            INSERT INTO lgpd.historico_perfil AS h (arquivo, sigla_uf, faixa, sexo, dispensacoes)
            SELECT r.arquivo, s.sigla_uf, s.faixa, s.sexo, s.n
            FROM (SELECT g.*, coalesce(sum(g.n) OVER (PARTITION BY g.sigla_uf ORDER BY g.n, g.faixa, g.sexo
                              ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0) AS soma_menores
                  FROM (SELECT m.sigla_uf, lgpd.faixa_etaria(v.idade_paciente) AS faixa,
                               v.sexo_paciente AS sexo, count(*) AS n
                        FROM public.venda_medicamento v
                        JOIN public.municipio m ON m.id_municipio = v.id_municipio
                        WHERE v.arquivo_origem = r.arquivo
                          AND v.idade_paciente <= 110 AND v.sexo_paciente IS NOT NULL
                        GROUP BY 1, 2, 3) g) s
            WHERE s.n >= 5 AND NOT (s.soma_menores BETWEEN 1 AND 4)
            ON CONFLICT DO NOTHING;

            UPDATE public.venda_medicamento v
            SET sexo_paciente = NULL, idade_paciente = NULL, id_unidade_idade = NULL,
                codigo_cid10 = NULL, id_conselho = NULL, id_tipo_receituario = NULL,
                numero_notificacao = NULL
            WHERE v.arquivo_origem = r.arquivo
              AND num_nonnulls(v.sexo_paciente, v.idade_paciente, v.id_unidade_idade, v.codigo_cid10,
                               v.id_conselho, v.id_tipo_receituario, v.numero_notificacao) > 0;
            GET DIAGNOSTICS linhas_venda = ROW_COUNT;

            UPDATE public.fato_venda_medicamento f
            SET sexo_paciente = NULL, idade_paciente = NULL, id_unidade_idade = NULL,
                codigo_cid10 = NULL, id_conselho = NULL, sk_conselho = NULL,
                id_tipo_receituario = NULL, sk_tipo_receituario = NULL, numero_notificacao = NULL
            WHERE f.arquivo_origem = r.arquivo
              AND num_nonnulls(f.sexo_paciente, f.idade_paciente, f.id_unidade_idade, f.codigo_cid10,
                               f.id_conselho, f.sk_conselho, f.id_tipo_receituario,
                               f.sk_tipo_receituario, f.numero_notificacao) > 0;
            GET DIAGNOSTICS linhas_fato = ROW_COUNT;

            IF v_dbt THEN
                EXECUTE 'UPDATE dbt_marts.fct_venda_medicamento
                         SET sexo_paciente = NULL, idade_paciente_anos = NULL,
                             faixa_etaria_paciente = NULL, codigo_cid10 = NULL, categoria_cid10 = NULL
                         WHERE arquivo_origem = $1
                           AND num_nonnulls(sexo_paciente, idade_paciente_anos, codigo_cid10) > 0'
                USING r.arquivo;
                GET DIAGNOSTICS linhas_dbt = ROW_COUNT;
            END IF;

            IF linhas_venda + linhas_fato + linhas_dbt > 0 THEN
                INSERT INTO lgpd.descarte_log (arquivo, carregado_em, linhas_venda, linhas_fato, linhas_dbt)
                VALUES (r.arquivo, r.carregado_em, linhas_venda, linhas_fato, linhas_dbt);
            END IF;
        END IF;

        IF linhas_venda + linhas_fato + linhas_dbt > 0 THEN
            RETURN NEXT;
        END IF;
    END LOOP;
END;
$$ LANGUAGE plpgsql;

REVOKE ALL ON FUNCTION lgpd.descartar_vencidos(BOOLEAN, TIMESTAMPTZ) FROM PUBLIC;
COMMENT ON FUNCTION lgpd.descartar_vencidos IS 'Anula os dados pessoais das cargas fora do prazo de retenção; simula por padrão (issue #47)';
