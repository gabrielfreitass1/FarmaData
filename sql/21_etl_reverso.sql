-- Destino operacional para a lista mensal de priorização da vigilância.
CREATE SCHEMA IF NOT EXISTS operacional;

CREATE TABLE IF NOT EXISTS operacional.publicacao_fiscalizacao (
    id_periodo integer PRIMARY KEY,
    limite_p95 numeric(12, 2) NOT NULL,
    municipios_avaliados integer NOT NULL CHECK (municipios_avaliados > 0),
    municipios_priorizados integer NOT NULL CHECK (municipios_priorizados >= 0),
    publicado_em timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS operacional.municipio_fiscalizacao (
    id_periodo integer NOT NULL REFERENCES operacional.publicacao_fiscalizacao(id_periodo),
    id_municipio integer NOT NULL,
    nome_municipio text NOT NULL,
    sigla_uf char(2) NOT NULL,
    regiao text,
    populacao bigint NOT NULL CHECK (populacao > 0),
    dispensacoes_antimicrobiano bigint NOT NULL CHECK (dispensacoes_antimicrobiano >= 0),
    antimicrobianos_por_100k_hab numeric(12, 2) NOT NULL CHECK (antimicrobianos_por_100k_hab >= 0),
    limite_p95 numeric(12, 2) NOT NULL,
    status text NOT NULL DEFAULT 'PENDENTE' CHECK (status IN ('PENDENTE', 'EM_REVISAO', 'CONCLUIDO')),
    ativo boolean NOT NULL DEFAULT true,
    atualizado_em timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (id_periodo, id_municipio)
);

CREATE INDEX IF NOT EXISTS idx_fiscalizacao_pendentes
    ON operacional.municipio_fiscalizacao (id_periodo, antimicrobianos_por_100k_hab DESC)
    WHERE ativo AND status = 'PENDENTE';

COMMENT ON SCHEMA operacional IS 'Saídas consumidas por processos de vigilância sanitária';
COMMENT ON TABLE operacional.municipio_fiscalizacao IS
    'Municípios acima do P95 mensal da taxa de dispensação de antimicrobianos por 100 mil habitantes; sinal de triagem, não diagnóstico de irregularidade.';
