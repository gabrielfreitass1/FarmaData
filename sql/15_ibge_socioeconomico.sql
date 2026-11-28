-- Etapa 8: Indicadores socioeconômicos do IBGE (PIB dos Municípios e renda do Censo 2022)
-- Estrutura; populada por scripts/carregar_ibge_socioeconomico.js após carregar_ibge_populacao.js
-- (depende de municipio.codigo_ibge, preenchido por aquele script).
--
-- Substituem a temperatura (INMET) como variável explicativa da dispensação per capita:
-- o SNGPC só registra venda em farmácia privada, então o volume per capita tende a
-- acompanhar o poder de compra do município.

-- PIB a preços correntes por município/ano (SIDRA, tabela 5938, variável 37, em mil R$).
-- O PIB per capita é calculado no dbt com a população de ibge_populacao_municipio,
-- para numerador e denominador virem da mesma fonte da métrica de dispensação.
CREATE TABLE IF NOT EXISTS ibge_pib_municipio (
    id_municipio  INT     NOT NULL REFERENCES municipio(id_municipio),
    ano           INT     NOT NULL CHECK (ano BETWEEN 2000 AND 2100),
    pib_mil_reais NUMERIC NOT NULL CHECK (pib_mil_reais >= 0),
    PRIMARY KEY (id_municipio, ano)
);

COMMENT ON TABLE ibge_pib_municipio IS 'PIB a preços correntes por município/ano, em mil R$ (IBGE/SIDRA, PIB dos Municípios, tabela 5938, variável 37)';

-- Rendimento nominal médio mensal domiciliar per capita (SIDRA, tabela 10295, variável 13431, em R$).
-- Só existe para o Censo 2022 (não varia por ANO_RECORTE).
CREATE TABLE IF NOT EXISTS ibge_renda_municipio (
    id_municipio            INT     NOT NULL REFERENCES municipio(id_municipio),
    ano                     INT     NOT NULL CHECK (ano BETWEEN 2000 AND 2100),
    renda_media_per_capita  NUMERIC NOT NULL CHECK (renda_media_per_capita >= 0),
    PRIMARY KEY (id_municipio, ano)
);

COMMENT ON TABLE ibge_renda_municipio IS 'Rendimento nominal médio mensal domiciliar per capita por município, em R$ (IBGE/SIDRA, Censo 2022, tabela 10295, variável 13431)';

-- Mesma variável no nível UF. Vem pronta do IBGE porque média de renda não se soma:
-- recalcular a partir dos municípios seria só uma aproximação.
CREATE TABLE IF NOT EXISTS ibge_renda_uf (
    sigla_uf                CHAR(2) NOT NULL REFERENCES unidade_federativa(sigla) ON UPDATE CASCADE,
    ano                     INT     NOT NULL CHECK (ano BETWEEN 2000 AND 2100),
    renda_media_per_capita  NUMERIC NOT NULL CHECK (renda_media_per_capita >= 0),
    PRIMARY KEY (sigla_uf, ano)
);

COMMENT ON TABLE ibge_renda_uf IS 'Rendimento nominal médio mensal domiciliar per capita por UF, em R$ (IBGE/SIDRA, Censo 2022, tabela 10295, variável 13431)';
