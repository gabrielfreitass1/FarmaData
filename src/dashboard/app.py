"""Painel Analítico FarmaData — Inteligência de Dispensação de Medicamentos.

Responde à pergunta central de gestão formulada na E1 e revista na E4:
Análise territorial, per capita (IBGE), fatores socioeconômicos (PIB, renda e escolaridade, IBGE), o que explica
cada tipo de remédio (antimicrobianos x psicotrópicos, com idade e escolaridade do Censo 2022)
e perfil etário e por sexo do paciente, com mapa de calor por estado (SNGPC + Censo 2022)
e clínica (CID-10). A sazonalidade climática (INMET)
saiu na E4: a correlação com temperatura não se sustentou em 2020 (docs/CORRELACOES.md).
"""

import json
import math

import os
import streamlit as st
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from sqlalchemy import create_engine, text

# Configuração da página
st.set_page_config(
    page_title="FarmaData — Painel Analítico",
    page_icon="💊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Garantir driver psycopg2 explícito na URL
raw_db_url = os.environ.get(
    "DATABASE_URL", "postgresql+psycopg2://postgres:postgres@localhost:5432/farmadata"
)
if raw_db_url.startswith("postgresql://"):
    DATABASE_URL = raw_db_url.replace("postgresql://", "postgresql+psycopg2://", 1)
elif raw_db_url.startswith("postgres://"):
    DATABASE_URL = raw_db_url.replace("postgres://", "postgresql+psycopg2://", 1)
else:
    DATABASE_URL = raw_db_url


@st.cache_resource
def get_engine():
    try:
        engine = create_engine(DATABASE_URL, pool_pre_ping=True, connect_args={"connect_timeout": 3})
        # Test connection
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return engine, None
    except Exception as e:
        return None, str(e)


engine, db_conn_error = get_engine()

# -----------------------------------------------------------------------------
# Verificação de Freshness do Modelo Dimensional (ADR-005 / Issue #29)
# -----------------------------------------------------------------------------
freshness_status = None
freshness_msg = None
if engine:
    try:
        with engine.connect() as conn:
            # Chama a função canônica do sql/13_controle_build.sql
            status = conn.execute(text(
                "SELECT status FROM checar_freshness('fato_venda_medicamento', 24, 48)"
            )).scalar()
            freshness_status = status
            if status == "ERRO":
                st.error("🚨 **SLA de Freshness violado (ERRO):** A tabela `fato_venda_medicamento` está desatualizada há mais de 48h ou nunca foi construída.")
                st.stop()
            elif status == "WARN":
                st.warning("⚠️ **Aviso de Freshness (WARN):** Carga pendente há mais de 24h sem reconstrução da `fato_venda_medicamento`.")
    except Exception as e:
        # Se checar_freshness falhar (ex.: função não migrada), apenas exibe aviso técnico discreto
        st.sidebar.caption(f"Verificação de freshness: {e}")


# -----------------------------------------------------------------------------
# Consultas em Cache (com fallback e rastreabilidade explícita de erro)
# -----------------------------------------------------------------------------
ANO_RECORTE = int(os.environ.get("ANO_RECORTE", "2020"))
# Abaixo disso o per capita oscila muito (poucas dispensações viram taxas extremas).
POP_MIN_PER_CAPITA = 30000


@st.cache_data(ttl=3600)
def carregar_dados_per_capita():
    # Todos os municípios: cada ranking (absoluto e per capita) é ordenado à parte na aba 1.
    # Métrica = dispensações (linhas de venda). quantidade_vendida mistura caixas e frascos
    # e é dominada por poucos registros grandes, o que distorce o per capita.
    if engine:
        try:
            sql = """
            SELECT m.id_municipio, m.nome_municipio, m.sigla_uf,
                   p.populacao,
                   COUNT(*) AS dispensacoes,
                   COUNT(*) FILTER (WHERE f.eh_antimicrobiano) AS antimicrobianos,
                   ROUND(COUNT(*)::numeric / p.populacao * 1000, 2) AS dispensacoes_por_1000_hab
            FROM fato_venda_medicamento f
            JOIN dim_municipio m ON f.sk_municipio = m.sk_municipio
            LEFT JOIN ibge_populacao_municipio p
                   ON p.id_municipio = m.id_municipio AND p.ano = :ano
            GROUP BY m.id_municipio, m.nome_municipio, m.sigla_uf, p.populacao;
            """
            return pd.read_sql(text(sql), engine, params={"ano": ANO_RECORTE}), False, None
        except Exception as e:
            return None, True, str(e)

    return None, True, db_conn_error or "Banco de dados inacessível"


def mock_per_capita():
    # Mock de alta fidelidade representativo do domínio (caso DB esteja offline)
    df = pd.DataFrame({
        "id_municipio": list(range(1, 16)),
        "nome_municipio": ["Brasília", "São Paulo", "Rio de Janeiro", "Belo Horizonte", "Curitiba",
                           "Porto Alegre", "Goiânia", "Campinas", "Ribeirão Preto", "Florianópolis",
                           "Maringá", "Londrina", "Caxias do Sul", "Uberlândia", "Sorocaba"],
        "sigla_uf": ["DF", "SP", "RJ", "MG", "PR", "RS", "GO", "SP", "SP", "SC", "PR", "PR", "RS", "MG", "SP"],
        "populacao": [3055149, 12396372, 6775561, 2530701, 1963726, 1492530, 1555626, 1223237, 720116, 516524,
                      436472, 580870, 523716, 706597, 695328],
        "dispensacoes": [4850000, 16500000, 8900000, 3900000, 3300000, 2700000, 2400000, 2100000, 1500000, 1200000,
                         1050000, 1350000, 1150000, 1450000, 1300000],
        "dispensacoes_por_1000_hab": [1587.48, 1331.03, 1313.54, 1541.07, 1680.48, 1808.99, 1542.79, 1716.76, 2082.99,
                                      2323.22, 2405.65, 2324.10, 2195.85, 2052.09, 1869.62],
    })
    df["antimicrobianos"] = (df["dispensacoes"] * 0.12).round().astype(int)
    return df


@st.cache_data(ttl=3600)
def carregar_indicadores_socioeconomicos():
    # Tabelas pequenas (5.570 municípios e 27 UFs): não varrem a fato. As vendas vêm do
    # df_per_capita da aba 1, já carregado; aqui só entram PIB, renda e região.
    if engine:
        try:
            sql_municipio = """
            SELECT mu.id_municipio, mu.codigo_ibge, uf.regiao, pib.pib_mil_reais, r.renda_media_per_capita,
                   e.pct_sem_instrucao, e.pct_superior
            FROM municipio mu
            JOIN unidade_federativa uf ON uf.sigla = mu.sigla_uf
            LEFT JOIN ibge_pib_municipio pib ON pib.id_municipio = mu.id_municipio AND pib.ano = :ano
            LEFT JOIN ibge_renda_municipio r ON r.id_municipio = mu.id_municipio
                   AND r.ano = (SELECT max(ano) FROM ibge_renda_municipio)
            LEFT JOIN ibge_escolaridade_municipio e ON e.id_municipio = mu.id_municipio
                   AND e.ano = (SELECT max(ano) FROM ibge_escolaridade_municipio);
            """
            sql_uf = """
            SELECT u.sigla AS sigla_uf, u.codigo_ibge AS codigo_uf, r.renda_media_per_capita AS renda_uf,
                   e.pct_sem_instrucao AS sem_instrucao_uf, e.pct_superior AS superior_uf
            FROM unidade_federativa u
            LEFT JOIN ibge_renda_uf r ON r.sigla_uf = u.sigla
                   AND r.ano = (SELECT max(ano) FROM ibge_renda_uf)
            LEFT JOIN ibge_escolaridade_uf e ON e.sigla_uf = u.sigla
                   AND e.ano = (SELECT max(ano) FROM ibge_escolaridade_uf);
            """
            mun = pd.read_sql(text(sql_municipio), engine, params={"ano": ANO_RECORTE})
            uf = pd.read_sql(text(sql_uf), engine)
            if mun["pib_mil_reais"].notna().sum() == 0:
                return None, None, True, "ibge_pib_municipio vazia: rode make carga-socioeconomico"
            return mun, uf, False, None
        except Exception as e:
            return None, None, True, str(e)

    return None, None, True, db_conn_error or "Banco de dados inacessível"


REGIAO_UF = {
    "DF": "Centro-Oeste", "GO": "Centro-Oeste", "SP": "Sudeste", "RJ": "Sudeste", "MG": "Sudeste",
    "PR": "Sul", "RS": "Sul", "SC": "Sul",
}


def mock_socioeconomico(df_vendas):
    # Valores simulados na ordem de grandeza real (R$), só para o painel não ficar vazio sem banco.
    mun = df_vendas[["id_municipio", "sigla_uf", "populacao"]].copy()
    mun["regiao"] = mun["sigla_uf"].map(REGIAO_UF).fillna("Sudeste")
    mun["renda_media_per_capita"] = [2900, 2600, 2300, 2400, 2500, 2700, 2100, 2350, 2200,
                                     3100, 2450, 2150, 2250, 2050, 1950][: len(mun)]
    mun["pib_mil_reais"] = mun["populacao"] * mun["renda_media_per_capita"] * 0.02
    # Escolaridade simulada: mais superior onde a renda é maior, na ordem de grandeza do Censo 2022.
    mun["pct_superior"] = (mun["renda_media_per_capita"] / 100).round(1)
    mun["pct_sem_instrucao"] = (60 - mun["pct_superior"]).round(1)
    uf = (mun.groupby("sigla_uf")[["renda_media_per_capita", "pct_sem_instrucao", "pct_superior"]].mean()
          .rename(columns={"renda_media_per_capita": "renda_uf", "pct_sem_instrucao": "sem_instrucao_uf",
                           "pct_superior": "superior_uf"}).reset_index())
    # Sem banco não há código IBGE: o mapa da aba 2 mostra um aviso em vez de desenhar.
    mun["codigo_ibge"] = np.nan
    uf["codigo_uf"] = np.nan
    return mun[["id_municipio", "codigo_ibge", "regiao", "pib_mil_reais", "renda_media_per_capita",
                "pct_sem_instrucao", "pct_superior"]], uf


DIR_MALHAS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "geo")


@st.cache_data
def carregar_malha(nivel):
    # Malhas do IBGE versionadas em data/geo (scripts/baixar_malhas_ibge.py, make malhas).
    # Cada feição tem id = código IBGE (2 dígitos para UF, 7 para município).
    caminho = os.path.join(DIR_MALHAS, "br_uf.geojson" if nivel == "UF" else "br_municipios.geojson")
    if not os.path.exists(caminho):
        return None
    with open(caminho, encoding="utf-8") as arq:
        malha = json.load(arq)
    # O GeoJSON do IBGE segue a RFC 7946 (anel externo anti-horário), mas o mapa do Plotly
    # (d3-geo) lê esse sentido como "o globo inteiro menos o polígono" e pinta um bloco que
    # cobre tudo. Aqui o anel externo vira horário e os buracos anti-horários; o arquivo em
    # disco continua no padrão.
    for f in malha["features"]:
        geom = f["geometry"]
        poligonos = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
        for poligono in poligonos:
            for i, anel in enumerate(poligono):
                horario = area_assinada(anel) < 0
                if horario != (i == 0):
                    anel.reverse()
    return malha


def area_assinada(anel):
    # Fórmula do laço (shoelace) em lon/lat: positiva = anti-horário, negativa = horário.
    return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(anel, anel[1:] + anel[:1])) / 2


def recortar_malha(malha, codigos):
    codigos = set(codigos)
    return {"type": "FeatureCollection", "features": [f for f in malha["features"] if f["id"] in codigos]}


def spearman(x, y):
    # Spearman = Pearson dos postos; evita depender do scipy.
    return x.rank().corr(y.rank())


def leitura_correlacao(r):
    if r is None or pd.isna(r):
        return "Sem dados suficientes"
    # Classifica o valor como ele aparece na tela (2 casas), para 0,399 não sair "0,40 (fraca)".
    a = round(abs(r), 2)
    # Régua de Evans (1996): >= 0,8 muito forte; >= 0,6 forte; >= 0,4 moderada; >= 0,2 fraca.
    nivel = ("muito forte" if a >= 0.8 else "forte" if a >= 0.6 else "moderada" if a >= 0.4
             else "fraca" if a >= 0.2 else "muito fraca")
    sentido = "quanto maior o indicador, maior a dispensação" if r > 0 else "quanto maior o indicador, menor a dispensação"
    return f"Correlação {nivel}: {sentido}"


@st.cache_data(ttl=3600)
def carregar_dados_clinicos():
    if engine:
        try:
            sql = """
            SELECT COALESCE(c.codigo, 'SEM_CID') as cid_codigo,
                   COALESCE(c.descricao, 'Não informado / Receita de controle geral') as cid_descricao,
                   SUM(f.quantidade_vendida) as volume_dispensado
            FROM fato_venda_medicamento f
            LEFT JOIN cid10 c ON f.codigo_cid10 = c.codigo
            WHERE f.eh_antimicrobiano
            GROUP BY c.codigo, c.descricao
            ORDER BY volume_dispensado DESC
            LIMIT 10;
            """
            return pd.read_sql(sql, engine), False, None
        except Exception as e:
            return None, True, str(e)

    return None, True, db_conn_error or "Banco de dados inacessível"


def mock_clinicos():
    return pd.DataFrame({
        "cid_codigo": ["J01", "J02", "J03", "J06", "N39", "J20", "L03", "K04", "J18", "H66"],
        "cid_descricao": [
            "Sinusite aguda",
            "Faringite aguda",
            "Amigdalite aguda",
            "Infecções agudas das vias aéreas superiores",
            "Infecção do trato urinário de localização não especificada",
            "Bronquite aguda",
            "Celulite (infecção bacteriana de pele)",
            "Doenças da polpa e dos tecidos periapicais",
            "Pneumonia por micro-organismo não especificado",
            "Otite média supurativa e não especificada",
        ],
        "volume_dispensado": [850000, 720000, 680000, 640000, 580000, 490000, 390000, 320000, 290000, 240000],
    })


# Faixas etárias do perfil do paciente. Os mesmos cortes valem para as vendas (idade do
# paciente no SNGPC) e para o denominador (população por faixa do Censo 2022), que vem
# em faixas de 5 anos e é reagrupada aqui.
FAIXAS = ["0-4", "5-14", "15-19", "20-29", "30-39", "40-49", "50-59", "60-69", "70-79", "80+"]
FAIXA_SQL = """CASE WHEN {c} < 5 THEN '0-4' WHEN {c} < 15 THEN '5-14' WHEN {c} < 20 THEN '15-19'
    WHEN {c} < 30 THEN '20-29' WHEN {c} < 40 THEN '30-39' WHEN {c} < 50 THEN '40-49'
    WHEN {c} < 60 THEN '50-59' WHEN {c} < 70 THEN '60-69' WHEN {c} < 80 THEN '70-79' ELSE '80+' END"""
# Privilégio mínimo (LGPD, issue 7): o painel só recebe agregados UF x faixa x sexo, e
# células com menos de K_MIN vendas são suprimidas antes de chegar ao gráfico.
K_MIN = 5


@st.cache_data(ttl=3600)
def carregar_perfil_etario():
    # Idade e sexo só existem nas vendas de antimicrobianos. Idade em meses (unidade 2)
    # vira anos; idade acima de 110 anos é tratada como erro de digitação e fica de fora.
    # Só entram municípios com população por faixa, para numerador e denominador
    # cobrirem o mesmo território.
    if engine:
        try:
            ano_faixa = "(SELECT max(ano) FROM ibge_populacao_faixa_etaria_municipio)"
            sql_vendas = f"""
            SELECT m.sigla_uf, {FAIXA_SQL.format(c="v.idade")} AS faixa, v.sexo_paciente AS sexo,
                   count(*) AS vendas
            FROM (
                SELECT f.sk_municipio, f.sexo_paciente,
                       CASE WHEN f.id_unidade_idade = 2 THEN f.idade_paciente / 12
                            ELSE f.idade_paciente END AS idade
                FROM fato_venda_medicamento f
                WHERE f.eh_antimicrobiano AND f.idade_paciente IS NOT NULL
                  AND f.id_municipio IN (SELECT id_municipio FROM ibge_populacao_faixa_etaria_municipio
                                         WHERE ano = {ano_faixa})
            ) v
            JOIN dim_municipio m ON m.sk_municipio = v.sk_municipio
            WHERE v.idade <= 110
            GROUP BY 1, 2, 3;
            """
            sql_pop = f"""
            SELECT mu.sigla_uf, {FAIXA_SQL.format(c="split_part(p.faixa_etaria, ' ', 1)::int")} AS faixa,
                   sum(p.populacao) AS populacao
            FROM ibge_populacao_faixa_etaria_municipio p
            JOIN municipio mu ON mu.id_municipio = p.id_municipio
            WHERE p.ano = {ano_faixa}
            GROUP BY 1, 2;
            """
            sql_mun = f"""
            SELECT id_municipio,
                   100.0 * sum(populacao) FILTER (WHERE split_part(faixa_etaria, ' ', 1)::int >= 60)
                         / nullif(sum(populacao), 0) AS pct_60_mais
            FROM ibge_populacao_faixa_etaria_municipio
            WHERE ano = {ano_faixa}
            GROUP BY id_municipio;
            """
            # Caminho rápido: agregado pronto (sql/16, make agregados-painel). Se a view não
            # existe ou ainda não foi preenchida, cai para a mesma conta direto na fato (~30 s).
            try:
                vendas = pd.read_sql(text("SELECT sigla_uf, faixa, sexo, vendas FROM agg_antimicrobiano_uf_faixa_sexo"),
                                     engine)
            except Exception:
                vendas = pd.DataFrame()
            if vendas.empty:
                vendas = pd.read_sql(text(sql_vendas), engine)
            pop = pd.read_sql(text(sql_pop), engine)
            mun = pd.read_sql(text(sql_mun), engine)
            if vendas.empty or pop.empty:
                return None, None, None, True, "Sem idade do paciente ou população por faixa no banco"
            vendas = vendas[vendas["vendas"] >= K_MIN]
            return vendas, pop, mun, False, None
        except Exception as e:
            return None, None, None, True, str(e)

    return None, None, None, True, db_conn_error or "Banco de dados inacessível"


def mock_perfil_etario(df_vendas):
    # Forma nacional medida em 2020 (antimicrobianos por 1.000 hab), só para o painel não ficar vazio.
    taxa = [257, 98, 129, 254, 304, 265, 281, 288, 310, 418]
    peso = [6, 13, 7, 15, 15, 14, 12, 9, 5, 2]
    pct_f = [0.48, 0.49, 0.58, 0.62, 0.60, 0.59, 0.58, 0.56, 0.55, 0.57]
    linhas_v, linhas_p = [], []
    for i, uf in enumerate(sorted(df_vendas["sigla_uf"].unique())):
        fator = 0.8 + 0.05 * i
        for f, t, w, pf in zip(FAIXAS, taxa, peso, pct_f):
            pop = w * 100_000
            total = t * fator * pop / 1000
            linhas_p.append((uf, f, pop))
            linhas_v += [(uf, f, "F", round(total * pf)), (uf, f, "M", round(total * (1 - pf)))]
    mun = df_vendas[["id_municipio"]].assign(pct_60_mais=np.linspace(9, 19, len(df_vendas)))
    return (pd.DataFrame(linhas_v, columns=["sigla_uf", "faixa", "sexo", "vendas"]),
            pd.DataFrame(linhas_p, columns=["sigla_uf", "faixa", "populacao"]), mun)


def taxa_por_faixa(vendas, pop):
    # Antimicrobianos por 1.000 hab em cada faixa: soma/soma, nunca média de taxas.
    v = vendas.groupby("faixa")["vendas"].sum()
    p = pop.groupby("faixa")["populacao"].sum()
    return (v * 1000 / p).reindex(FAIXAS)


@st.cache_data(ttl=3600)
def carregar_portaria344_classes():
    # Vendas dos controlados da Portaria 344 por município e classe (sql/17, make agregados-painel).
    # Sem a view (ou vazia), a aba 3 mostra o resto e avisa que a tabela por classe falta.
    if engine:
        try:
            df = pd.read_sql(text("SELECT id_municipio, classe, vendas FROM agg_portaria344_municipio_classe"), engine)
            return (df, None) if len(df) else (None, "agg_portaria344_municipio_classe vazia: rode make agregados-painel")
        except Exception as e:
            return None, str(e)
    return None, db_conn_error or "Banco de dados inacessível"


def correlacao_multipla(df, y, xs):
    # Quanto os fatores xs, juntos, acompanham y: correlação entre os postos de y e o que uma
    # regressão linear dos postos de xs prevê. Com um fator só, é o próprio Spearman (em módulo).
    r = df[[y] + xs].dropna().rank()
    if len(r) < 10:
        return float("nan")
    X = np.column_stack([np.ones(len(r))] + [r[x].values for x in xs])
    previsto = X @ np.linalg.lstsq(X, r[y].values, rcond=None)[0]
    return float(np.corrcoef(previsto, r[y].values)[0, 1])


def spearman_parcial(y, x, z):
    # Spearman de y com x depois de tirar de ambos o que z explica (resíduos dos postos).
    # Responde: em municípios de mesma renda (z), a idade (x) ainda acompanha o consumo (y)?
    r = pd.DataFrame({"y": y, "x": x, "z": z}).dropna().rank()
    if len(r) < 10:
        return float("nan")
    residuo = lambda c: r[c] - np.polyval(np.polyfit(r["z"], r[c], 1), r["z"])
    return float(np.corrcoef(residuo("y"), residuo("x"))[0, 1])


# Paleta categórica de referência (slots 1-3, validados para daltonismo em todos os pares).
COR_1, COR_2, COR_3 = "#257de0", "#f47230", "#00b894"
COR_REFERENCIA = "#8c8c8c"
# Contorno do estado do filtro: amarelo aparece no tema claro e no escuro, e sobre vermelho e azul.
COR_DESTAQUE = "#f2a600"
ESCALA_SEQUENCIAL = ["#cce3fd", "#84b9f3", "#338ced", "#2370cd", "#0f4a96", "#0e3d7e"]
ESCALA_DIVERGENTE = [[0, "#1b64be"], [0.5, "#efefef"], [1, "#ec4647"]]
ORDEM_REGIAO = ["Norte", "Nordeste", "Centro-Oeste", "Sudeste", "Sul"]


# -----------------------------------------------------------------------------
# Interface e Layout
# -----------------------------------------------------------------------------
st.title("💊 FarmaData — Inteligência Analítica de Dispensação")
st.markdown(
    "> **Pergunta Central:** *Quais classes terapêuticas e municípios concentram a demanda, e de que forma "
    "indicadores demográficos per capita (IBGE), fatores socioeconômicos (PIB, renda e escolaridade, IBGE) e diagnósticos clínicos (CID-10) "
    "explicam as diferenças de consumo entre municípios e estados?*"
)

# Carregamento da Aba 1 para filtros globais
df_per_capita, is_mock1, err1 = carregar_dados_per_capita()
if is_mock1:
    df_per_capita = mock_per_capita()

# Barra lateral com filtros
st.sidebar.header("🎯 Filtros Globais")
ufs_disponiveis = ["TODAS"] + sorted(list(df_per_capita["sigla_uf"].unique()))
uf_filtro = st.sidebar.selectbox("Filtrar por Unidade Federativa (UF):", ufs_disponiveis)

# Abas temáticas
tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "📍 1. Territorial & Per Capita (IBGE)",
    "💰 2. Renda e consumo",
    "🧠 3. O que explica cada remédio",
    "🧓 4. Idade e sexo",
    "🩺 5. Diagnósticos (CID-10)",
])

# -----------------------------------------------------------------------------
# ABA 1: Territorial e Per Capita
# -----------------------------------------------------------------------------
with tab1:
    st.subheader("Dispensação Absoluta vs. Demanda per Capita Municipal")
    st.write(
        "O cruzamento com os dados censitários do IBGE permite eliminar a ilusão de volume provocada "
        "por metrópoles e identificar municípios com consumo atipicamente elevado por habitante."
    )

    if is_mock1:
        st.warning(
            "⚠️ **Modo Demonstração ativo:** Não foi possível consultar o banco de dados. "
            "Exibindo dados simulados de contingência."
        )
        if err1:
            with st.expander("Ver detalhes técnicos do erro"):
                st.code(err1, language="text")

    df_filtered_tab1 = df_per_capita.copy()
    if uf_filtro != "TODAS":
        df_filtered_tab1 = df_filtered_tab1[df_filtered_tab1["sigla_uf"] == uf_filtro]

    st.caption(
        "Métrica: dispensações (registros de venda). O per capita usa a população IBGE de "
        f"{ANO_RECORTE} e considera só municípios com mais de {POP_MIN_PER_CAPITA // 1000} mil habitantes."
    )

    col1, col2 = st.columns(2)

    with col1:
        st.markdown("**Top 10 Municípios em Dispensações (volume absoluto)**")
        top_abs = df_filtered_tab1.sort_values(by="dispensacoes", ascending=False).head(10)
        fig_abs = px.bar(
            top_abs,
            x="dispensacoes",
            y="nome_municipio",
            orientation="h",
            color="sigla_uf",
            labels={"dispensacoes": "Dispensações", "nome_municipio": "Município", "sigla_uf": "UF"},
        )
        fig_abs.update_layout(yaxis={"autorange": "reversed"}, height=350)
        st.plotly_chart(fig_abs, use_container_width=True)

    with col2:
        st.markdown("**Top 10 Municípios por Dispensações / 1.000 hab**")
        base_pc = df_filtered_tab1[df_filtered_tab1["populacao"] > POP_MIN_PER_CAPITA]
        top_pc = base_pc.sort_values(by="dispensacoes_por_1000_hab", ascending=False).head(10)
        fig_pc = px.bar(
            top_pc,
            x="dispensacoes_por_1000_hab",
            y="nome_municipio",
            orientation="h",
            color="dispensacoes_por_1000_hab",
            color_continuous_scale="Viridis",
            labels={"dispensacoes_por_1000_hab": "Dispensações por 1.000 hab.", "nome_municipio": "Município"},
        )
        fig_pc.update_layout(yaxis={"autorange": "reversed"}, height=350, coloraxis_showscale=False)
        st.plotly_chart(fig_pc, use_container_width=True)

    st.markdown("#### Detalhamento Municipal")
    st.dataframe(
        df_filtered_tab1.sort_values(by="dispensacoes", ascending=False)[
            ["nome_municipio", "sigla_uf", "populacao", "dispensacoes", "dispensacoes_por_1000_hab"]
        ],
        use_container_width=True,
        hide_index=True,
        column_config={
            "nome_municipio": "Município",
            "sigla_uf": "UF",
            "populacao": st.column_config.NumberColumn("População", format="%d"),
            "dispensacoes": st.column_config.NumberColumn("Dispensações", format="%d"),
            "dispensacoes_por_1000_hab": st.column_config.NumberColumn("Dispensações / 1.000 hab", format="%.1f"),
        },
    )

# -----------------------------------------------------------------------------
# Peças comuns das abas 2 a 5
# Todas seguem o mesmo roteiro: pergunta (título) -> resposta em uma frase -> números
# grandes -> gráfico principal -> mapa -> "Ver detalhes" (técnico, fechado por padrão).
# Cores com um significado só no painel inteiro: vermelho = acima, azul = abaixo.
# -----------------------------------------------------------------------------
INDICADORES = {
    "Renda das famílias (Censo 2022)": "renda_pc",
    f"PIB ({ANO_RECORTE})": "pib_pc",
}
# Segunda escala sequencial (laranja), para quando dois mapas de magnitude aparecem lado a lado.
ESCALA_SEQUENCIAL_2 = ["#fde6d8", "#fbc6a4", "#f79a66", "#f47230", "#c9561f", "#8f3a12"]
NOME_RECORTE = "Brasil" if uf_filtro == "TODAS" else uf_filtro
NO_RECORTE = "no Brasil" if uf_filtro == "TODAS" else f"em {uf_filtro}"
DO_RECORTE = "do Brasil" if uf_filtro == "TODAS" else f"de {uf_filtro}"
# Abaixo disso, no ano inteiro, o dado é suspeito: é menos de 3% da mediana dos municípios com
# mais de 30 mil habitantes (375 por 1.000), o que aponta para farmácias que quase não enviaram
# dados ao SNGPC, e não para consumo baixo (ex.: Luís Correia/PI, 30 mil habitantes e 2 vendas
# em 2020). São 16 de 1.134 municípios. Saem dos rankings, ficam cinza no mapa e são listados à
# parte; continuam na correlação, para os números baterem com docs/CORRELACOES.md.
MIN_VENDAS_POR_MIL = 10.0
# Artigos de "renda" (feminino) e "PIB" (masculino) para as frases da aba 2.
ARTIGOS = {
    "renda": {"a": "a renda", "A": "A renda", "pela": "pela renda", "da": "da renda"},
    "PIB": {"a": "o PIB", "A": "O PIB", "pela": "pelo PIB", "da": "do PIB"},
}


def aviso_filtro(nota=""):
    # Lembra no topo de cada aba que há um filtro ativo na barra lateral.
    if uf_filtro != "TODAS":
        partes = [f"📍 **Mostrando: {uf_filtro}**, comparado com o Brasil.", nota, "Para mudar, use a barra lateral."]
        st.markdown(" ".join(p for p in partes if p))


def aviso_demonstracao(erro):
    st.warning("⚠️ **Modo demonstração:** não foi possível consultar o banco. Os números abaixo são simulados.")
    if erro:
        with st.expander("Ver detalhes técnicos do erro"):
            st.code(erro, language="text")


def texto_pct(p, ref="do Brasil"):
    if pd.isna(p):
        return "sem dado"
    if abs(p) < 0.5:
        return f"igual {'ao Brasil' if ref == 'do Brasil' else 'ao esperado'}"
    return f"{abs(p):.0f}% {'acima' if p > 0 else 'abaixo'} {ref}"


def barra_em_palavras(lim, ref="do Brasil"):
    # Legenda da barra de cores escrita em palavras. A escala é simétrica, mas abaixo de
    # -100% (consumo negativo) não existe, então esses rótulos saem.
    valores = [v for v in (-lim, -lim / 2, 0, lim / 2, lim) if v >= -100]
    return dict(thickness=14, tickvals=valores, ticktext=[texto_pct(v, ref).replace(f" {ref}", "") for v in valores])


def figura_mapa(malha, mapa, z, escala, faixa_z, colorbar, cinza=None, selecionado=None, altura=540):
    # mapa: DataFrame com as colunas "codigo" (código IBGE em texto), z e "texto" (tooltip).
    # cinza: códigos desenhados em cinza (sem dado ou fora do corte), para o mapa não ter buracos.
    # selecionado: máscara do local do filtro, que ganha contorno amarelo.
    fig = go.Figure()
    if cinza:
        fig.add_trace(go.Choropleth(
            geojson=recortar_malha(malha, cinza), locations=cinza, z=[0] * len(cinza),
            colorscale=[[0, "#cfcfcf"], [1, "#cfcfcf"]], showscale=False, marker_line_width=0, hoverinfo="skip",
        ))
    if selecionado is not None:
        linha = dict(width=np.where(selecionado, 3, 0.8), color=np.where(selecionado, COR_DESTAQUE, "white"))
    else:
        linha = dict(width=0.2, color="white")
    fig.add_trace(go.Choropleth(
        geojson=recortar_malha(malha, mapa["codigo"]), locations=mapa["codigo"], z=mapa[z],
        colorscale=escala, **faixa_z, text=mapa["texto"], hovertemplate="%{text}<extra></extra>",
        marker=dict(line=linha), colorbar=colorbar,
    ))
    fig.update_geos(fitbounds="locations", visible=False, projection_type="mercator")
    fig.update_layout(height=altura, margin=dict(l=0, r=0, t=10, b=0),
                      paper_bgcolor="rgba(0,0,0,0)", geo=dict(bgcolor="rgba(0,0,0,0)"))
    return fig


def fmt_int(v):
    return f"{v:,.0f}".replace(",", ".")


# Indicadores do IBGE: carregados aqui porque as abas 2 e 3 usam (região, código IBGE, renda).
df_mun_socio, df_uf_renda, is_mock2, err2 = carregar_indicadores_socioeconomicos()
if is_mock1 or is_mock2:
    df_mun_socio, df_uf_renda = mock_socioeconomico(df_per_capita)

# -----------------------------------------------------------------------------
# ABA 2: A renda explica onde se compra mais remédio?
# -----------------------------------------------------------------------------
with tab2:
    st.subheader("A renda explica onde se compra mais remédio?")
    if is_mock1 or is_mock2:
        aviso_demonstracao(err2 or err1)

    col_n, col_i = st.columns(2)
    nivel = col_n.radio("Comparar", ["Municípios", "Estados"], horizontal=True)
    nome_ind = col_i.radio("Medir a riqueza pela", list(INDICADORES), horizontal=True)
    ind = INDICADORES[nome_ind]
    curto = "renda" if ind == "renda_pc" else "PIB"
    art = ARTIGOS[curto]
    alvo, nome_alvo = "disp_mil", "Dispensações por 1.000 hab"
    aviso_filtro("Nos estados, todos aparecem e o escolhido ganha contorno amarelo." if nivel == "Estados" else "")

    # Mesmas regras de fct_socioeconomico_municipio / fct_socioeconomico_uf (dbt).
    base = df_per_capita.merge(df_mun_socio, on="id_municipio", how="left")
    base = base[base["populacao"].fillna(0) > 0].copy()
    base["pib_reais"] = base["pib_mil_reais"].astype(float) * 1000
    base["disp_mil"] = base["dispensacoes"] * 1000 / base["populacao"]
    base["pib_pc"] = base["pib_reais"] / base["populacao"]
    base["renda_pc"] = base["renda_media_per_capita"].astype(float)

    if nivel == "Municípios":
        dados = base[base["populacao"] > POP_MIN_PER_CAPITA]
        if uf_filtro != "TODAS":
            dados = dados[dados["sigla_uf"] == uf_filtro]
        rotulo = "nome_municipio"
    else:
        # Per capita da UF = soma/soma, nunca média dos per capita municipais.
        base["pop_com_pib"] = base["populacao"].where(base["pib_reais"].notna(), 0)
        dados = base.groupby(["sigla_uf", "regiao"], as_index=False).agg(
            dispensacoes=("dispensacoes", "sum"),
            populacao=("populacao", "sum"),
            pib_reais=("pib_reais", "sum"),
            pop_com_pib=("pop_com_pib", "sum"),
        )
        dados["disp_mil"] = dados["dispensacoes"] * 1000 / dados["populacao"]
        dados["pib_pc"] = dados["pib_reais"] / dados["pop_com_pib"].where(dados["pop_com_pib"] > 0)
        # A renda da UF vem pronta do IBGE: média de renda não se soma.
        dados = dados.merge(df_uf_renda, on="sigla_uf", how="left")
        dados["renda_pc"] = dados["renda_uf"].astype(float)
        rotulo = "sigla_uf"

    def correlacao(col):
        d = dados.dropna(subset=[col, alvo])
        d = d[d[col] > 0]
        return spearman(d[col], d[alvo]) if len(d) >= 3 else float("nan")

    r_renda, r_pib = correlacao("renda_pc"), correlacao("pib_pc")
    dados = dados.dropna(subset=[ind, alvo])
    dados = dados[dados[ind] > 0]

    if len(dados) < 3:
        st.info(f"Poucos {nivel.lower()} com dado do IBGE {NO_RECORTE} para comparar. "
                "Escolha outro estado ou compare por estados.")
    else:
        # Consumo esperado pela reta de tendência (renda em escala log). Acima de 0% =
        # consome mais do que a renda (ou o PIB) do local explica.
        inclinacao, intercepto = np.polyfit(np.log10(dados[ind]), dados[alvo], 1)
        dados = dados.assign(esperado=intercepto + inclinacao * np.log10(dados[ind]))
        dados = dados.assign(desvio=(dados[alvo] / dados["esperado"].where(dados["esperado"] > 0) - 1) * 100)
        dados["nome"] = dados[rotulo] + ("" if nivel == "Estados" else " (" + dados["sigla_uf"] + ")")
        # Provável falha de envio ao SNGPC (ver MIN_VENDAS_POR_MIL): fora dos rankings, cinza no mapa.
        dados["falha_envio"] = dados[alvo] < MIN_VENDAS_POR_MIL
        confiaveis = dados[~dados["falha_envio"]]

        # Resposta em uma frase
        r_sel = r_renda if ind == "renda_pc" else r_pib
        onde = f"Entre os municípios {DO_RECORTE}" if nivel == "Municípios" else "Entre os estados brasileiros"
        if pd.notna(r_sel) and r_sel >= 0.4:
            resposta = f"**Sim.** {onde}, onde {art['a']} é maior se compra mais remédio por pessoa."
        elif pd.notna(r_sel) and r_sel >= 0.2:
            resposta = f"**Em parte.** {onde}, {art['a']} acompanha o consumo, mas de forma fraca."
        else:
            resposta = f"**Não neste recorte.** {onde}, {art['a']} quase não acompanha o consumo."
        st.markdown(resposta + " A renda das famílias explica mais que o PIB, porque o SNGPC só registra "
                    "compra em farmácia privada, que alguém paga.")

        mais = confiaveis.loc[confiaveis["desvio"].idxmax()]
        menos = confiaveis.loc[confiaveis["desvio"].idxmin()]
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Relação com a renda", "—" if pd.isna(r_renda) else f"{r_renda:.2f}".replace(".", ","),
                  leitura_correlacao(r_renda).split(":")[0], delta_color="off",
                  help="Correlação de Spearman: 0 = nenhuma relação, 1 = relação perfeita.")
        k2.metric("Relação com o PIB", "—" if pd.isna(r_pib) else f"{r_pib:.2f}".replace(".", ","),
                  leitura_correlacao(r_pib).split(":")[0], delta_color="off")
        k3.metric(f"Mais acima do esperado {art['pela']}", mais["nome"], texto_pct(mais["desvio"], "do esperado"),
                  delta_color="off")
        k4.metric(f"Mais abaixo do esperado {art['pela']}", menos["nome"], texto_pct(menos["desvio"], "do esperado"),
                  delta_color="off")

        # 1. A relação
        st.markdown(f"#### 1. Consumo × {curto}")
        destaque = nivel == "Estados" and uf_filtro != "TODAS"
        if destaque:
            dados = dados.assign(selecao=dados["sigla_uf"].eq(uf_filtro).map({True: uf_filtro, False: "Demais"}))
        fig_socio = px.scatter(
            dados, x=ind, y=alvo, color="regiao",
            category_orders={"regiao": ORDEM_REGIAO},
            symbol="selecao" if destaque else None,
            text="sigla_uf" if nivel == "Estados" else None,
            hover_name="nome", hover_data={"populacao": ":,.0f", "regiao": False},
            log_x=True, trendline="ols", trendline_scope="overall", trendline_options=dict(log_x=True),
            labels={ind: f"{nome_ind} por pessoa (R$)", alvo: nome_alvo, "regiao": "Região",
                    "populacao": "População", "selecao": "UF"},
        )
        fig_socio.update_traces(textposition="top center", selector=dict(mode="markers+text"))
        fig_socio.update_layout(height=430, legend=dict(orientation="h", y=1.1, x=0))
        st.plotly_chart(fig_socio, use_container_width=True)
        st.caption(
            f"Cada ponto é {'um município com mais de ' + str(POP_MIN_PER_CAPITA // 1000) + ' mil habitantes' if nivel == 'Municípios' else 'um estado'}. "
            f"A linha mostra o consumo **esperado** para cada nível de {curto}: pontos acima dela consomem mais do "
            f"que {art['a']} explica; abaixo, menos."
        )

        # 2. O mapa
        st.markdown(f"#### 2. Onde o consumo foge do esperado {art['pela']}")
        st.markdown(
            f":red[**Vermelho**] = consome **mais** do que {art['a']} explica (candidato a investigar excesso); "
            f":blue[**azul**] = consome **menos** (pode ser falta de acesso, ou o SUS atendendo onde o SNGPC não vê)."
        )
        malha = carregar_malha("UF" if nivel == "Estados" else "municipio")
        cod_col = "codigo_uf" if nivel == "Estados" else "codigo_ibge"
        if malha is None:
            st.info("Malhas do IBGE não encontradas em data/geo: rode `make malhas`.")
        elif cod_col not in dados or dados[cod_col].isna().all():
            st.info("Mapa indisponível no modo demonstração (sem código IBGE).")
        else:
            mapa = confiaveis.dropna(subset=[cod_col, "desvio"]).copy()
            mapa["codigo"] = mapa[cod_col].astype(int).astype(str)
            fmt_ind = lambda v: "R$ " + fmt_int(v)
            mapa["texto"] = [
                f"<b>{r['nome']}</b><br><b>{texto_pct(r['desvio'], 'do esperado')}</b>"
                f"<br>Consumo: {r[alvo]:.0f} por 1.000 hab (esperado: {r['esperado']:.0f})"
                f"<br>{nome_ind}: {fmt_ind(r[ind])}<br>População: {fmt_int(r['populacao'])}"
                for _, r in mapa.iterrows()
            ]
            # O limite da escala ignora os 5% mais extremos, para poucos locais não apagarem o resto.
            lim = float(np.nanpercentile(mapa["desvio"].abs(), 95)) or 1.0
            cinza, sel = None, None
            if nivel == "Municípios":
                ids = [f["id"] for f in malha["features"]]
                if uf_filtro != "TODAS":
                    cod_uf = df_uf_renda.loc[df_uf_renda["sigla_uf"] == uf_filtro, "codigo_uf"]
                    if len(cod_uf) and pd.notna(cod_uf.iloc[0]):
                        ids = [i for i in ids if i[:2] == str(int(cod_uf.iloc[0]))]
                cinza = sorted(set(ids) - set(mapa["codigo"]))
            else:
                sel = mapa["sigla_uf"].eq(uf_filtro).values
            st.plotly_chart(figura_mapa(malha, mapa, "desvio", ESCALA_DIVERGENTE,
                                        dict(zmin=-lim, zmax=lim, zmid=0), barra_em_palavras(lim, "do esperado"),
                                        cinza=cinza, selecionado=sel), use_container_width=True)
            st.caption(
                "Passe o mouse para ver o consumo real e o esperado."
                + (f" Em cinza: municípios com até {POP_MIN_PER_CAPITA // 1000} mil habitantes (poucas vendas viram "
                   f"taxas extremas), sem dado do IBGE, ou com dado suspeito (menos de {MIN_VENDAS_POR_MIL:.0f} vendas "
                   "por 1.000 hab no ano, provável falha de envio ao SNGPC; lista em 'Ver detalhes')."
                   if nivel == "Municípios" else "")
            )

            with st.expander(f"Ver detalhes: mapas do consumo e {art['da']} lado a lado"):
                st.markdown(f"Quanto mais escuro, maior. Onde os dois mapas escurecem juntos, {art['a']} explica o consumo.")
                c_a, c_b = st.columns(2)
                for coluna, col_valor, titulo, escala in [
                    (c_a, alvo, "Consumo (dispensações por 1.000 hab)", ESCALA_SEQUENCIAL),
                    (c_b, ind, f"{nome_ind} por pessoa (R$)", ESCALA_SEQUENCIAL_2),
                ]:
                    lo, hi = np.nanpercentile(mapa[col_valor], [2, 98])
                    with coluna:
                        st.markdown(f"**{titulo}**")
                        st.plotly_chart(figura_mapa(malha, mapa, col_valor, escala, dict(zmin=float(lo), zmax=float(hi)),
                                                    dict(thickness=12), cinza=cinza, selecionado=sel, altura=420),
                                        use_container_width=True, key=f"mapa_lado_{col_valor}")

        with st.expander(f"Ver detalhes: os {nivel.lower()} que mais fogem do esperado"):
            colunas = ["nome", "populacao", ind, alvo, "esperado", "desvio"]
            config = {
                "nome": "Município" if nivel == "Municípios" else "Estado",
                "populacao": st.column_config.NumberColumn("População", format="%d"),
                ind: st.column_config.NumberColumn(f"{nome_ind} (R$)", format="%.0f"),
                alvo: st.column_config.NumberColumn("Consumo / 1.000 hab", format="%.0f"),
                "esperado": st.column_config.NumberColumn("Esperado / 1.000 hab", format="%.0f"),
                "desvio": st.column_config.NumberColumn("% vs. esperado", format="%+.0f%%"),
            }
            c_a, c_b = st.columns(2)
            c_a.markdown("**Mais acima do esperado**")
            c_a.dataframe(confiaveis.sort_values("desvio", ascending=False).head(10)[colunas],
                          hide_index=True, use_container_width=True, column_config=config)
            c_b.markdown("**Mais abaixo do esperado**")
            c_b.dataframe(confiaveis.sort_values("desvio").head(10)[colunas],
                          hide_index=True, use_container_width=True, column_config=config)

        suspeitos = dados[dados["falha_envio"]]
        if len(suspeitos):
            with st.expander(f"Ver detalhes: {len(suspeitos)} municípios com dado suspeito (fora dos rankings)"):
                st.markdown(
                    f"Menos de {MIN_VENDAS_POR_MIL:.0f} vendas por 1.000 habitantes no ano inteiro, menos de 3% do "
                    "município típico. O mais provável é que as farmácias desses municípios não tenham enviado os "
                    "dados ao SNGPC, e não que a população quase não compre remédio. Eles continuam no cálculo da "
                    "correlação, mas ficam fora dos rankings e cinza no mapa. Vale confirmar com a Anvisa."
                )
                st.dataframe(
                    suspeitos.sort_values(alvo)[["nome", "populacao", "dispensacoes", alvo]],
                    hide_index=True, use_container_width=True,
                    column_config={
                        "nome": "Município",
                        "populacao": st.column_config.NumberColumn("População", format="%d"),
                        "dispensacoes": st.column_config.NumberColumn("Vendas no ano", format="%d"),
                        alvo: st.column_config.NumberColumn("Por 1.000 hab", format="%.1f"),
                    },
                )

        with st.expander("Ver detalhes: como o esperado é calculado"):
            r_p = dados[ind].apply(math.log10).corr(dados[alvo])
            st.markdown(
                f"- A linha do gráfico 1 é uma reta de regressão do consumo sobre o log10 {art['da']}: "
                f"`esperado = {intercepto:,.1f} + {inclinacao:,.1f} × log10({curto})`. Cada vez que {art['a']} dobra, "
                f"o consumo esperado muda {inclinacao * math.log10(2):+.0f} por 1.000 hab.\n"
                f"- % vs. esperado = (consumo real ÷ esperado − 1) × 100.\n"
                f"- Correlação de Spearman (postos): {r_sel:.2f}; de Pearson com {art['a']} em log: {r_p:.2f}. "
                f"Leitura (Evans, 1996): ≥ 0,8 muito forte, ≥ 0,6 forte, ≥ 0,4 moderada, ≥ 0,2 fraca.\n"
                f"- Municípios com até {POP_MIN_PER_CAPITA // 1000} mil habitantes ficam fora (taxas instáveis). "
                "Estados: consumo = soma das vendas ÷ soma da população; renda do estado direto do IBGE.\n"
                + ("- Com só 27 estados, a correlação oscila mais que entre municípios.\n" if nivel == "Estados" else "")
                + "- Números e interpretação completos em `docs/CORRELACOES.md`."
            )

# -----------------------------------------------------------------------------
# ABA 3: O que explica cada tipo de remédio?
# O SNGPC tem dois grupos: antimicrobianos (RDC 20/2011) e os controlados da Portaria 344
# (psicotrópicos e afins). A renda explica bem o primeiro e pouco o segundo; a idade e a
# escolaridade dos moradores (Censo 2022) explicam o segundo. docs/CORRELACOES.md, seção 6.
# -----------------------------------------------------------------------------
TIPOS = {"anti_mil": "Antimicrobianos", "p344_mil": "Psicotrópicos (Portaria 344)"}
MODELOS = [
    ("Só a renda", ["renda_pc"]),
    ("Renda + idade", ["renda_pc", "pct_60_mais"]),
    ("Renda + idade + escolaridade", ["renda_pc", "pct_60_mais", "pct_sem_instrucao"]),
]
# Abaixo disso, separar três fatores ao mesmo tempo fica instável: a aba mostra o Brasil.
MIN_MUNICIPIOS_RECORTE = 30
GRUPOS_INSTRUCAO = ["Poucos adultos sem estudo", "Muitos adultos sem estudo"]
FAIXAS_RENDA = ["1ª (mais pobres)", "2ª", "3ª", "4ª (mais ricos)"]


def num(v, casas=2):
    return "—" if pd.isna(v) else f"{v:.{casas}f}".replace(".", ",")


with tab3:
    st.subheader("O que explica cada tipo de remédio?")
    _, df_pop_faixa3, df_mun_idade3, is_mock_idade3, err_idade3 = carregar_perfil_etario()
    if is_mock1 or is_mock2 or is_mock_idade3:
        _, df_pop_faixa3, df_mun_idade3 = mock_perfil_etario(df_per_capita)
        aviso_demonstracao(err2 or err_idade3 or err1)
    nivel3 = st.radio("Comparar", ["Municípios", "Estados"], horizontal=True, key="nivel_motor")

    base3 = df_per_capita.merge(df_mun_socio, on="id_municipio", how="left")
    base3 = base3[base3["populacao"].fillna(0) > 0].copy()
    for c in ["renda_media_per_capita", "pct_sem_instrucao", "pct_superior"]:
        base3[c] = pd.to_numeric(base3[c], errors="coerce")

    if nivel3 == "Municípios":
        motor = base3.merge(df_mun_idade3, on="id_municipio", how="left")
        motor = motor[motor["populacao"] > POP_MIN_PER_CAPITA].copy()
        motor["pct_60_mais"] = pd.to_numeric(motor["pct_60_mais"], errors="coerce")
        motor["renda_pc"] = motor["renda_media_per_capita"]
        motor["disp_mil"] = motor["dispensacoes"] * 1000 / motor["populacao"]
        # Dado suspeito (provável falha de envio ao SNGPC, ver MIN_VENDAS_POR_MIL) sai da conta.
        motor = motor[motor["disp_mil"] >= MIN_VENDAS_POR_MIL]
        motor["nome"] = motor["nome_municipio"] + " (" + motor["sigla_uf"] + ")"
        motor["codigo"] = motor["codigo_ibge"]
    else:
        # Estados: per capita = soma/soma; renda e escolaridade prontas do IBGE por UF (% não se soma);
        # % de 60+ da UF a partir da população por faixa do Censo 2022.
        motor = base3.groupby(["sigla_uf", "regiao"], as_index=False)[
            ["dispensacoes", "antimicrobianos", "populacao"]].sum()
        motor = motor.merge(df_uf_renda, on="sigla_uf", how="left")
        idosos = df_pop_faixa3.assign(idoso=df_pop_faixa3["faixa"].isin(["60-69", "70-79", "80+"]))
        pct60 = (idosos[idosos["idoso"]].groupby("sigla_uf")["populacao"].sum()
                 / idosos.groupby("sigla_uf")["populacao"].sum() * 100).rename("pct_60_mais")
        motor = motor.merge(pct60, on="sigla_uf", how="left")
        motor["renda_pc"] = pd.to_numeric(motor["renda_uf"], errors="coerce")
        motor["pct_sem_instrucao"] = pd.to_numeric(motor["sem_instrucao_uf"], errors="coerce")
        motor["pct_superior"] = pd.to_numeric(motor["superior_uf"], errors="coerce")
        motor["disp_mil"] = motor["dispensacoes"] * 1000 / motor["populacao"]
        motor["nome"] = motor["sigla_uf"]
        motor["codigo"] = motor["codigo_uf"]
    motor["anti_mil"] = motor["antimicrobianos"] * 1000 / motor["populacao"]
    motor["p344_mil"] = (motor["dispensacoes"] - motor["antimicrobianos"]) * 1000 / motor["populacao"]
    motor = motor.dropna(subset=["renda_pc", "pct_60_mais", "pct_sem_instrucao"])
    motor = motor[motor["renda_pc"] > 0]

    recorte, em_uf = motor, False
    if nivel3 == "Estados":
        onde3 = "Entre os estados brasileiros"
        aviso_filtro("Os 27 estados aparecem e o escolhido ganha contorno amarelo.")
    else:
        if uf_filtro != "TODAS":
            no_uf = motor[motor["sigla_uf"] == uf_filtro]
            if len(no_uf) >= MIN_MUNICIPIOS_RECORTE:
                recorte, em_uf = no_uf, True
                aviso_filtro()
            else:
                st.markdown(f"📍 {uf_filtro} tem {len(no_uf)} municípios com mais de {POP_MIN_PER_CAPITA // 1000} mil "
                            "habitantes, poucos para separar renda, idade e escolaridade ao mesmo tempo: aqui aparece "
                            "**o Brasil inteiro**. Para ver o estado, escolha **Comparar: Estados**.")
        onde3 = f"Entre os municípios de {uf_filtro}" if em_uf else "Entre os municípios brasileiros"

    if len(recorte) < 10:
        st.info("Poucos locais com renda, idade e escolaridade para comparar.")
    else:
        r = {tipo: [correlacao_multipla(recorte, tipo, xs) for _, xs in MODELOS] for tipo in TIPOS}
        ra, rp = r["anti_mil"], r["p344_mil"]

        # A frase só afirma o que os números do recorte sustentam (num estado pode não valer).
        nivel_r = lambda v: leitura_correlacao(v).split(":")[0].replace("Correlação ", "")
        renda_segue_anti = ra[0] >= 0.4 and ra[0] - rp[0] >= 0.15
        populacao_segue_p344 = rp[2] - rp[0] >= 0.1
        if renda_segue_anti and populacao_segue_p344:
            titulo = "Antibiótico segue o dinheiro; psicotrópico segue quem é a população."
        elif populacao_segue_p344:
            titulo = "Psicotrópico segue quem é a população."
        else:
            titulo = "Neste recorte, os dois tipos de remédio se parecem."
        frase = (f"**{titulo}** {onde3}, a renda acompanha a venda de antimicrobianos em {num(ra[0])} "
                 f"({nivel_r(ra[0])}) e a de psicotrópicos em {num(rp[0])} ({nivel_r(rp[0])}).")
        if populacao_segue_p344:
            frase += (f" Para os psicotrópicos, somar a idade e a escolaridade dos moradores leva a **{num(rp[2])}**: "
                      "com a mesma renda, onde há mais adultos sem estudo se vende mais calmante, antidepressivo e "
                      "remédio para dormir.")
        st.markdown(frase)

        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Antimicrobianos: só a renda", num(ra[0]), nivel_r(ra[0]), delta_color="off",
                  help="0 = a renda não acompanha a venda; 1 = acompanha perfeitamente.")
        k2.metric("Psicotrópicos: só a renda", num(rp[0]), nivel_r(rp[0]), delta_color="off")
        k3.metric("Psicotrópicos: renda + idade + escolaridade", num(rp[2]),
                  f"+{num(rp[2] - rp[0])} sobre só a renda", delta_color="off")

        # 1. Quanto cada fator explica
        st.markdown("#### 1. Quanto cada fator explica")
        barras = pd.DataFrame([(TIPOS[t], nome, v) for t in TIPOS for (nome, _), v in zip(MODELOS, r[t])],
                              columns=["tipo", "modelo", "r"])
        fig_mod = px.bar(
            barras, x="modelo", y="r", color="tipo", barmode="group", text=barras["r"].map(num),
            color_discrete_map={TIPOS["anti_mil"]: COR_1, TIPOS["p344_mil"]: COR_2},
            labels={"modelo": "", "r": "Quanto explica (0 a 1)", "tipo": ""},
        )
        fig_mod.update_traces(textposition="outside", marker=dict(cornerradius=4), cliponaxis=False)
        fig_mod.update_layout(height=380, yaxis=dict(range=[0, 1.05]), bargap=0.3,
                              legend=dict(orientation="h", y=1.15, x=0))
        st.plotly_chart(fig_mod, use_container_width=True, key="motor_barras")
        st.caption(
            f"Cada barra mostra o quanto os fatores, juntos, acompanham o consumo dos {nivel3.lower()} "
            "(0 = nada, 1 = tudo). A barra azul quase não muda: a renda já explica os antimicrobianos. A laranja "
            "sobe: para os psicotrópicos, a idade e a escolaridade acrescentam o que a renda não explica."
            + (" Com só 27 estados, os valores oscilam mais que entre municípios." if nivel3 == "Estados" else "")
        )

        if nivel3 == "Municípios":
            # Mesma renda, escolaridade diferente: 4 faixas de renda; em cada uma, o terço com menos
            # e o terço com mais adultos sem estudo.
            q = recorte.copy()
            q["faixa_renda"] = pd.qcut(q["renda_pc"].rank(method="first"), 4, labels=False)
            q["pos_instr"] = q.groupby("faixa_renda")["pct_sem_instrucao"].rank(pct=True)
            q["grupo"] = np.select([q["pos_instr"] <= 1 / 3, q["pos_instr"] > 2 / 3], GRUPOS_INSTRUCAO, "meio")
            renda_faixa = q.groupby("faixa_renda")["renda_pc"].median()
            comp = (q[q["grupo"] != "meio"].groupby(["faixa_renda", "grupo"], as_index=False)
                    .agg(p344=("p344_mil", "median"), n=("p344_mil", "size")))
            comp["faixa"] = comp["faixa_renda"].map(
                lambda f: f"{FAIXAS_RENDA[f]}<br>renda típica R$ {fmt_int(renda_faixa[f])}")
            piv = comp.pivot(index="faixa_renda", columns="grupo", values="p344")
            razao = (piv[GRUPOS_INSTRUCAO[1]] / piv[GRUPOS_INSTRUCAO[0]]).mean() if piv.shape[1] == 2 else float("nan")
            k4.metric("Mesma renda, mais adultos sem estudo", f"{num(razao, 1)}×",
                      "psicotrópicos por pessoa (média das 4 faixas)", delta_color="off")

            st.markdown("#### 2. Mesma renda, escolaridade diferente")
            ordem_faixas = [comp.loc[comp["faixa_renda"] == f, "faixa"].iloc[0] for f in sorted(comp["faixa_renda"].unique())]
            fig_q = px.bar(
                comp, x="faixa", y="p344", color="grupo", barmode="group", text=comp["p344"].round(0).astype(int),
                category_orders={"grupo": GRUPOS_INSTRUCAO, "faixa": ordem_faixas},
                color_discrete_map={GRUPOS_INSTRUCAO[0]: "#84b9f3", GRUPOS_INSTRUCAO[1]: "#0f4a96"},
                hover_data={"n": True, "faixa": False},
                labels={"faixa": "Faixa de renda dos municípios", "p344": "Psicotrópicos por 1.000 hab (mediana)",
                        "grupo": "", "n": "Municípios"},
            )
            fig_q.update_traces(textposition="outside", marker=dict(cornerradius=4), cliponaxis=False)
            fig_q.update_layout(height=400, bargap=0.25, legend=dict(orientation="h", y=1.15, x=0))
            st.plotly_chart(fig_q, use_container_width=True, key="motor_faixas")
            st.caption(
                "Os municípios foram divididos em 4 faixas de renda. Dentro de cada faixa, as barras comparam o terço "
                "com menos adultos sem estudo (claro) com o terço com mais (escuro). A renda é parecida dentro da "
                "faixa, e mesmo assim o consumo de psicotrópicos muda com a escolaridade."
            )
        else:
            r_par = spearman_parcial(recorte["p344_mil"], recorte["pct_sem_instrucao"], recorte["renda_pc"])
            k4.metric("Escolaridade × psicotrópicos, descontando a renda", num(r_par), nivel_r(r_par),
                      delta_color="off", help="Entre estados de renda parecida, os com mais adultos sem estudo "
                                              "compram mais psicotrópicos?")

            st.markdown("#### 2. Estados: adultos sem estudo × psicotrópicos")
            est = recorte.copy()
            est["renda_grupo"] = pd.qcut(est["renda_pc"].rank(method="first"), 3,
                                         labels=["Renda baixa", "Renda média", "Renda alta"])
            fig_est = px.scatter(
                est, x="pct_sem_instrucao", y="p344_mil", color="renda_grupo", text="sigla_uf",
                category_orders={"renda_grupo": ["Renda baixa", "Renda média", "Renda alta"]},
                color_discrete_sequence=[COR_1, COR_2, COR_3],
                hover_data={"renda_pc": ":,.0f", "pct_60_mais": ":.1f", "renda_grupo": False, "sigla_uf": False},
                labels={"pct_sem_instrucao": "% dos adultos (25+) sem instrução ou com fundamental incompleto",
                        "p344_mil": "Psicotrópicos por 1.000 hab", "renda_grupo": "Renda (terços dos estados)",
                        "renda_pc": "Renda por pessoa (R$)", "pct_60_mais": "% com 60+ anos"},
            )
            fig_est.update_traces(textposition="top center",
                                  marker=dict(size=12, line=dict(width=1, color="white")))
            if uf_filtro != "TODAS":
                for tr in fig_est.data:
                    sel = [s == uf_filtro for s in tr.text]
                    tr.marker.line = dict(width=[3 if s else 1 for s in sel],
                                          color=[COR_DESTAQUE if s else "white" for s in sel])
            fig_est.update_layout(height=460, legend=dict(orientation="h", y=1.1, x=0))
            st.plotly_chart(fig_est, use_container_width=True, key="motor_estados")
            st.caption(
                "Compare estados da mesma cor (renda parecida): os que estão mais à direita, com mais adultos sem "
                "estudo, tendem a ficar mais altos. Ex.: DF, SP e RJ têm renda alta e poucos adultos sem estudo, e "
                "compram poucos psicotrópicos; SC, RS e PR têm renda alta e mais adultos sem estudo, e compram muito."
            )

        # 3. O mapa
        st.markdown("#### 3. Onde se compra mais psicotrópico do que a renda explica")
        st.markdown(
            ":red[**Vermelho**] = compra **mais** psicotrópico do que a renda explica; "
            ":blue[**azul**] = compra **menos**. Compare com o mapa da escolaridade em 'Ver detalhes'."
        )
        mp = recorte.copy()
        b_p, a_p = np.polyfit(np.log10(mp["renda_pc"]), mp["p344_mil"], 1)
        mp["esperado"] = a_p + b_p * np.log10(mp["renda_pc"])
        mp["desvio"] = (mp["p344_mil"] / mp["esperado"].where(mp["esperado"] > 0) - 1) * 100
        malha3 = carregar_malha("municipio" if nivel3 == "Municípios" else "UF")
        if malha3 is None:
            st.info("Malhas do IBGE não encontradas em data/geo: rode `make malhas`.")
        elif mp["codigo"].isna().all():
            st.info("Mapa indisponível no modo demonstração (sem código IBGE).")
        else:
            mp = mp.dropna(subset=["codigo", "desvio"])
            mp["codigo"] = mp["codigo"].astype(int).astype(str)
            mp["texto"] = [
                f"<b>{x['nome']}</b><br><b>{texto_pct(x['desvio'], 'do esperado')}</b>"
                f"<br>Psicotrópicos: {x['p344_mil']:.0f} por 1.000 hab (esperado pela renda: {x['esperado']:.0f})"
                f"<br>Adultos sem estudo: {x['pct_sem_instrucao']:.0f}%<br>Renda: R$ {fmt_int(x['renda_pc'])}"
                for _, x in mp.iterrows()
            ]
            cinza3, sel3 = None, None
            if nivel3 == "Municípios":
                ids3 = [f["id"] for f in malha3["features"]]
                if em_uf:
                    cod_uf3 = df_uf_renda.loc[df_uf_renda["sigla_uf"] == uf_filtro, "codigo_uf"]
                    if len(cod_uf3) and pd.notna(cod_uf3.iloc[0]):
                        ids3 = [i for i in ids3 if i[:2] == str(int(cod_uf3.iloc[0]))]
                cinza3 = sorted(set(ids3) - set(mp["codigo"]))
            else:
                sel3 = mp["sigla_uf"].eq(uf_filtro).values
            lim3 = float(np.nanpercentile(mp["desvio"].abs(), 95)) or 1.0
            st.plotly_chart(figura_mapa(malha3, mp, "desvio", ESCALA_DIVERGENTE, dict(zmin=-lim3, zmax=lim3, zmid=0),
                                        barra_em_palavras(lim3, "do esperado"), cinza=cinza3, selecionado=sel3),
                            use_container_width=True, key="mapa_p344")
            st.caption("Passe o mouse para ver o consumo, o esperado e a escolaridade."
                       + (f" Em cinza: municípios com até {POP_MIN_PER_CAPITA // 1000} mil habitantes, sem dado do "
                          "IBGE ou com dado suspeito." if nivel3 == "Municípios" else ""))

            # A escolaridade crua é quase um mapa da pobreza (anda com a renda). Para comparar com o
            # mapa da esquerda, que já desconta a renda, ela também é medida contra o esperado pela
            # renda: mesma reta em log10(renda), mesmo vermelho/azul.
            b_e, a_e = np.polyfit(np.log10(mp["renda_pc"]), mp["pct_sem_instrucao"], 1)
            esc = mp.assign(esperado_instr=a_e + b_e * np.log10(mp["renda_pc"]))
            esc["desvio_instr"] = (esc["pct_sem_instrucao"] / esc["esperado_instr"].where(esc["esperado_instr"] > 0) - 1) * 100
            esc["texto"] = [
                f"<b>{x['nome']}</b><br><b>{texto_pct(x['desvio_instr'], 'do esperado')}</b>"
                f"<br>Adultos sem estudo: {x['pct_sem_instrucao']:.0f}% (esperado pela renda: {x['esperado_instr']:.0f}%)"
                f"<br>Renda: R$ {fmt_int(x['renda_pc'])}"
                for _, x in esc.iterrows()
            ]
            lim_e = float(np.nanpercentile(esc["desvio_instr"].abs(), 95)) or 1.0
            r_mapas = spearman(esc["desvio"], esc["desvio_instr"])
            with st.expander("Ver detalhes: o mapa ao lado do mapa da escolaridade"):
                st.markdown(
                    "Os dois mapas descontam a renda: cada local é comparado com o esperado para a renda dele. "
                    "**Onde os dois têm a mesma cor**, a escolaridade explica o consumo que a renda não explica: "
                    "vermelho nos dois = mais adultos sem estudo e mais psicotrópico do que a renda prevê."
                )
                c_a, c_b = st.columns(2)
                with c_a:
                    st.markdown("**Psicotrópicos além do esperado para a renda**")
                    st.caption("Vermelho = compra mais psicotrópico do que é comum para a renda do lugar.")
                    st.plotly_chart(figura_mapa(malha3, mp, "desvio", ESCALA_DIVERGENTE,
                                                dict(zmin=-lim3, zmax=lim3, zmid=0), barra_em_palavras(lim3, "do esperado"),
                                                cinza=cinza3, selecionado=sel3, altura=420),
                                    use_container_width=True, key="mapa_p344_lado")
                with c_b:
                    st.markdown("**Adultos sem estudo além do esperado para a renda**")
                    st.caption("Vermelho = mais adultos sem estudo do que é comum para a renda do lugar. Não é onde a "
                               "escolaridade é mais baixa: o Nordeste tem os maiores %, mas para a renda dele são o esperado.")
                    st.plotly_chart(figura_mapa(malha3, esc, "desvio_instr", ESCALA_DIVERGENTE,
                                                dict(zmin=-lim_e, zmax=lim_e, zmid=0), barra_em_palavras(lim_e, "do esperado"),
                                                cinza=cinza3, selecionado=sel3, altura=420),
                                    use_container_width=True, key="mapa_escolaridade")
                st.caption(
                    f"Correlação entre os dois mapas: {num(r_mapas)} ({nivel_r(r_mapas)}). Sem o ajuste pela renda, o "
                    "mapa da escolaridade escurece o Nordeste inteiro, porque quase repete o mapa da pobreza, e "
                    "esconderia a relação."
                )

        with st.expander("Ver detalhes: cada classe de psicotrópico"):
            df_classes, err_classes = carregar_portaria344_classes()
            if df_classes is None:
                st.info(f"Tabela por classe indisponível ({err_classes}).")
            else:
                chave = "id_municipio" if nivel3 == "Municípios" else "sigla_uf"
                if nivel3 == "Estados":
                    df_classes = (df_classes.merge(df_per_capita[["id_municipio", "sigla_uf"]], on="id_municipio")
                                  .groupby(["sigla_uf", "classe"], as_index=False)["vendas"].sum())
                cl = df_classes.pivot_table(index=chave, columns="classe", values="vendas", aggfunc="sum", fill_value=0)
                base_cl = recorte[[chave, "populacao", "renda_pc", "pct_60_mais", "pct_sem_instrucao"]].merge(
                    cl, left_on=chave, right_index=True, how="inner")
                total_cl = base_cl[cl.columns].sum().sum()
                linhas = []
                for classe in cl.columns:
                    base_cl["_y"] = base_cl[classe] * 1000 / base_cl["populacao"]
                    linhas.append((classe, base_cl[classe].sum(), 100 * base_cl[classe].sum() / total_cl,
                                   base_cl[classe].sum() * 1000 / base_cl["populacao"].sum(),
                                   correlacao_multipla(base_cl, "_y", MODELOS[0][1]),
                                   correlacao_multipla(base_cl, "_y", MODELOS[2][1])))
                tab_cl = pd.DataFrame(linhas, columns=["classe", "vendas", "pct", "por_mil", "r_renda", "r_todos"])
                st.dataframe(
                    tab_cl.sort_values("vendas", ascending=False), hide_index=True, use_container_width=True,
                    column_config={
                        "classe": "Classe",
                        "vendas": st.column_config.NumberColumn("Vendas", format="%d"),
                        "pct": st.column_config.NumberColumn("% dos psicotrópicos", format="%.0f%%"),
                        "por_mil": st.column_config.NumberColumn("Por 1.000 hab", format="%.0f"),
                        "r_renda": st.column_config.NumberColumn("Só a renda", format="%.2f"),
                        "r_todos": st.column_config.NumberColumn("Renda + idade + escolaridade", format="%.2f"),
                    },
                )
                st.caption(f"Classes pelo princípio ativo (sql/17). Mesmos {nivel3.lower()} e mesma conta dos "
                           "gráficos acima.")

        with st.expander("Ver detalhes: como ler e cuidados"):
            st.markdown(
                "- **Os dois grupos do SNGPC:** antimicrobianos (antibióticos e afins, RDC 20/2011) e os controlados "
                "da Portaria 344 (calmantes, antidepressivos, remédios para dormir, anticonvulsivantes, opioides…). "
                "Os dois exigem receita retida; aqui o segundo grupo é chamado de psicotrópicos.\n"
                "- **Quanto explica:** correlação entre o consumo (em postos) e o que uma regressão dos fatores "
                "(também em postos) prevê. Com só a renda, é o Spearman. Leitura (Evans, 1996): ≥ 0,6 forte, "
                "≥ 0,4 moderada, ≥ 0,2 fraca.\n"
                "- **Escolaridade:** % das pessoas de 25 anos ou mais sem instrução ou com fundamental incompleto "
                "(IBGE, Censo 2022, tabela 10061). Idade: % da população com 60 anos ou mais (Censo 2022).\n"
                + (f"- **Municípios:** mais de {POP_MIN_PER_CAPITA // 1000} mil habitantes, sem os de dado suspeito "
                   f"(menos de {MIN_VENDAS_POR_MIL:.0f} vendas por 1.000 hab no ano). Foram {len(recorte)} neste recorte.\n"
                   if nivel3 == "Municípios" else
                   "- **Estados:** consumo = soma das vendas ÷ soma da população; renda e escolaridade da UF prontas "
                   "do IBGE (um % de estado não é a média dos municípios). Com 27 pontos, os valores oscilam mais.\n")
                + "- **Cuidado: correlação não é causa.** O efeito da escolaridade aparece em todas as classes, até em "
                "opioides e remédios para demência, então não dá para dizer por que acontece. A hipótese mais "
                "provável é o perfil das cidades médias do interior: menos acesso a psicoterapia e mais receita de "
                "uso contínuo. As vendas são de 2020; renda, idade e escolaridade, do Censo 2022.\n"
                "- Números completos em `docs/CORRELACOES.md`, seção 6."
            )

# -----------------------------------------------------------------------------
# ABA 4: Quem recebe mais antimicrobiano?
# -----------------------------------------------------------------------------
with tab4:
    st.subheader("Quem recebe mais antimicrobiano?")
    df_idade, df_pop_faixa, df_mun_idade, is_mock_idade, err_idade = carregar_perfil_etario()
    if is_mock1 or is_mock_idade:
        df_idade, df_pop_faixa, df_mun_idade = mock_perfil_etario(df_per_capita)
        aviso_demonstracao(err_idade)
    aviso_filtro()

    taxa_br = taxa_por_faixa(df_idade, df_pop_faixa)
    if uf_filtro == "TODAS":
        vendas_rec, pop_rec = df_idade, df_pop_faixa
    else:
        vendas_rec = df_idade[df_idade["sigla_uf"] == uf_filtro]
        pop_rec = df_pop_faixa[df_pop_faixa["sigla_uf"] == uf_filtro]

    if vendas_rec.empty or pop_rec.empty:
        st.info(f"Sem dados de idade para {NOME_RECORTE}.")
    else:
        taxa_rec = taxa_por_faixa(vendas_rec, pop_rec)
        total_rec = vendas_rec["vendas"].sum()
        pct_mulheres = vendas_rec.loc[vendas_rec["sexo"] == "F", "vendas"].sum() / total_rec
        pct_60 = vendas_rec.loc[vendas_rec["faixa"].isin(["60-69", "70-79", "80+"]), "vendas"].sum() / total_rec
        razao_idosos = f"{taxa_rec['80+'] / taxa_rec['5-14']:.1f}".replace(".", ",")

        st.markdown(
            f"**Os idosos e as crianças pequenas.** {NO_RECORTE[0].upper() + NO_RECORTE[1:]}, quem tem 80 anos ou mais recebe "
            f"**{razao_idosos} vezes** mais antimicrobiano por pessoa que uma criança de 5 a 14 anos, "
            "e as mulheres recebem mais da metade das vendas."
        )
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("80+ anos vs. 5 a 14 anos", f"{razao_idosos}×", "por pessoa", delta_color="off")
        k2.metric("Idosos 80+", f"{taxa_rec['80+']:.0f}", "antimicrobianos por 1.000", delta_color="off")
        k3.metric("Vendas para mulheres", f"{pct_mulheres:.0%}", "do total", delta_color="off")
        k4.metric("Vendas para 60+ anos", f"{pct_60:.0%}", "do total", delta_color="off")

        # 1. Curva por idade
        st.markdown("#### 1. Consumo por idade")
        fig_curva = go.Figure()
        if uf_filtro != "TODAS":
            fig_curva.add_trace(go.Scatter(
                x=FAIXAS, y=taxa_br.values, name="Brasil", mode="lines",
                line=dict(color=COR_REFERENCIA, width=2, dash="dash"),
                hovertemplate="Brasil, %{x} anos: %{y:.0f} por 1.000 pessoas<extra></extra>",
            ))
        fig_curva.add_trace(go.Scatter(
            x=FAIXAS, y=taxa_rec.values, name=NOME_RECORTE, mode="lines+markers",
            line=dict(color=COR_1, width=2), marker=dict(size=8),
            hovertemplate=f"{NOME_RECORTE}, %{{x}} anos: %{{y:.0f}} por 1.000 pessoas<extra></extra>",
        ))
        fig_curva.update_layout(
            height=380, showlegend=uf_filtro != "TODAS", hovermode="x unified",
            xaxis=dict(title="Idade do paciente (anos)", type="category"),
            yaxis=dict(title="Antimicrobianos por 1.000 pessoas", rangemode="tozero"),
            legend=dict(orientation="h", y=1.1, x=0), margin=dict(t=30),
        )
        st.plotly_chart(fig_curva, use_container_width=True)
        st.caption(
            "Para cada idade: antimicrobianos vendidos para cada 1.000 pessoas daquela idade. O consumo tem forma "
            "de U: alto nas crianças pequenas, baixo na idade escolar e subindo até os idosos."
            + (" A linha tracejada é o Brasil." if uf_filtro != "TODAS" else "")
        )

    # 2. Mapa por estado
    st.markdown("#### 2. Em quais estados se consome mais?")
    st.markdown(
        "Cada estado comparado com a **média do Brasil**: :red[**vermelho**] = consome **mais**; "
        ":blue[**azul**] = consome **menos**; branco = igual. Quanto mais forte a cor, maior a diferença."
    )
    TODAS_IDADES = "Todas as idades (ajustado pela idade)"
    faixa_mapa = st.selectbox(
        "Idade", [TODAS_IDADES] + [f"{f} anos" for f in FAIXAS], key="faixa_mapa",
        help="'Todas as idades' compara os estados como se todos tivessem a mesma proporção de crianças, "
             "adultos e idosos que o Brasil. Assim um estado não fica vermelho só por ter mais idosos.",
    )
    v_uf = df_idade.groupby(["sigla_uf", "faixa"])["vendas"].sum()
    p_uf = df_pop_faixa.groupby(["sigla_uf", "faixa"])["populacao"].sum()
    taxa_uf = (v_uf * 1000 / p_uf).unstack("faixa").reindex(columns=FAIXAS)
    regiao_uf = (df_per_capita[["id_municipio", "sigla_uf"]]
                 .merge(df_mun_socio[["id_municipio", "regiao"]], on="id_municipio", how="left")
                 .dropna().drop_duplicates("sigla_uf").set_index("sigla_uf")["regiao"])
    regiao_uf = regiao_uf.reindex(taxa_uf.index).fillna(pd.Series(REGIAO_UF)).fillna("Sudeste")

    # Padronização direta por idade: a taxa de cada estado se ele tivesse a pirâmide etária do
    # Brasil (média das taxas por faixa, ponderada pela população nacional de cada faixa).
    pop_br = df_pop_faixa.groupby("faixa")["populacao"].sum().reindex(FAIXAS)
    pesos = pop_br / pop_br.sum()
    taxa_bruta_uf = (v_uf.groupby("sigla_uf").sum() * 1000 / p_uf.groupby("sigla_uf").sum()).reindex(taxa_uf.index)
    if faixa_mapa == TODAS_IDADES:
        taxa_mapa = (taxa_uf * pesos).sum(axis=1, min_count=len(FAIXAS))
        taxa_ref = float((taxa_br * pesos).sum())
        quem = "habitantes (ajustado pela idade)"
    else:
        faixa_sel = faixa_mapa.replace(" anos", "")
        taxa_mapa = taxa_uf[faixa_sel]
        taxa_ref = float(taxa_br[faixa_sel])
        quem = f"pessoas de {faixa_mapa}"
    pct_mapa = (taxa_mapa / taxa_ref - 1) * 100

    malha_uf = carregar_malha("UF")
    codigos_uf = df_uf_renda.set_index("sigla_uf")["codigo_uf"] if "codigo_uf" in df_uf_renda else pd.Series(dtype=float)
    mapa_uf = pd.DataFrame({"pct": pct_mapa, "taxa": taxa_mapa, "bruta": taxa_bruta_uf, "regiao": regiao_uf})
    mapa_uf["codigo"] = codigos_uf.reindex(mapa_uf.index)
    mapa_uf = mapa_uf.dropna(subset=["pct", "codigo"])
    if malha_uf is None:
        st.info("Malhas do IBGE não encontradas em data/geo: rode `make malhas`.")
    elif mapa_uf.empty:
        st.info("Mapa indisponível no modo demonstração (sem código IBGE dos estados).")
    else:
        mapa_uf["codigo"] = mapa_uf["codigo"].astype(int).astype(str)
        mapa_uf["texto"] = [
            f"<b>{uf}</b> ({r['regiao']})<br><b>{texto_pct(r['pct'])}</b>"
            f"<br>{r['taxa']:.0f} antimicrobianos por 1.000 {quem}<br>Brasil: {taxa_ref:.0f}"
            + (f"<br>Sem o ajuste de idade: {r['bruta']:.0f}" if faixa_mapa == TODAS_IDADES else "")
            for uf, r in mapa_uf.iterrows()
        ]
        lim = float(mapa_uf["pct"].abs().max()) or 1.0
        col_mapa, col_rank = st.columns([3, 1])
        with col_mapa:
            st.plotly_chart(figura_mapa(malha_uf, mapa_uf, "pct", ESCALA_DIVERGENTE,
                                        dict(zmin=-lim, zmax=lim, zmid=0), barra_em_palavras(lim),
                                        selecionado=(mapa_uf.index == uf_filtro), altura=520),
                            use_container_width=True)
        with col_rank:
            ordenado = mapa_uf["pct"].sort_values(ascending=False)
            fmt = lambda p: f"{abs(p):.0f}% {'acima' if p >= 0 else 'abaixo'}"
            st.markdown("**Consomem mais que o Brasil**")
            st.markdown("  \n".join(f"{u}: {fmt(p)}" for u, p in ordenado.head(5).items()))
            st.markdown("**Consomem menos que o Brasil**")
            st.markdown("  \n".join(f"{u}: {fmt(p)}" for u, p in ordenado.tail(5)[::-1].items()))
        st.caption("Passe o mouse num estado para ver o número real. O estado do filtro aparece com contorno amarelo.")

    # Ver detalhes
    if not (vendas_rec.empty or pop_rec.empty):
        with st.expander(f"Ver detalhes: volume de vendas por idade e sexo ({NOME_RECORTE})"):
            st.markdown(
                "Aqui é o **total** de vendas, que depende de quantas pessoas há em cada idade (número cinza acima "
                "de cada barra). Por isso as idades de 20 a 59 anos, que têm mais gente, vendem mais no total, mesmo "
                "com os idosos comprando mais **por pessoa** (gráfico 1)."
            )
            por_sexo = vendas_rec.pivot_table(index="faixa", columns="sexo", values="vendas", aggfunc="sum")
            por_sexo = por_sexo.reindex(index=FAIXAS, columns=["F", "M"]).fillna(0)
            total_faixa = por_sexo.sum(axis=1).where(lambda s: s > 0)
            pop_faixa = pop_rec.groupby("faixa")["populacao"].sum().reindex(FAIXAS)
            fig_sexo = go.Figure()
            for sexo, nome, cor in [("F", "Mulheres", COR_1), ("M", "Homens", COR_2)]:
                fig_sexo.add_trace(go.Bar(
                    x=FAIXAS, y=por_sexo[sexo].values / 1e6, name=nome, marker=dict(color=cor),
                    customdata=np.column_stack([
                        (100 * por_sexo[sexo] / total_faixa).values, (total_faixa / 1e6).values,
                        (pop_faixa / 1e6).values, (total_faixa * 1000 / pop_faixa).values,
                    ]),
                    hovertemplate=(
                        f"<b>%{{x}} anos</b><br>{nome}: %{{y:.2f}} mi de vendas (%{{customdata[0]:.0f}}% da faixa)"
                        "<br>Total da faixa: %{customdata[1]:.2f} mi de vendas"
                        "<br>Pessoas na faixa: %{customdata[2]:.1f} mi"
                        "<br>Por 1.000 pessoas: %{customdata[3]:.0f}<extra></extra>"
                    ),
                ))
            topo = (total_faixa / 1e6).fillna(0)
            for faixa, y, pop in zip(FAIXAS, topo, pop_faixa):
                if pd.notna(pop):
                    fig_sexo.add_annotation(x=faixa, y=y, text=f"{pop / 1e6:.1f} mi hab".replace(".", ","),
                                            showarrow=False, yshift=10, font=dict(size=11, color=COR_REFERENCIA))
            fig_sexo.update_layout(
                barmode="stack", height=380, bargap=0.25, margin=dict(t=30),
                xaxis=dict(title="Idade do paciente (anos)", type="category"),
                yaxis=dict(title="Vendas de antimicrobianos (milhões)", range=[0, float(topo.max()) * 1.15]),
                legend=dict(orientation="h", y=1.1, x=0, traceorder="normal"),
            )
            st.plotly_chart(fig_sexo, use_container_width=True)
            st.caption("Entre os idosos, parte da maioria feminina vem de haver mais mulheres que homens nessa idade.")

    with st.expander("Ver detalhes: todos os estados × todas as idades"):
        st.markdown("Mesma leitura do mapa, uma idade por coluna: :red[**vermelho**] = o estado consome mais que o "
                    "Brasil naquela idade; :blue[**azul**] = menos.")
        ordem_ufs = sorted(taxa_uf.index, key=lambda u: (ORDEM_REGIAO.index(regiao_uf[u])
                                                         if regiao_uf[u] in ORDEM_REGIAO else 9, u))
        pct_calor = ((taxa_uf.div(taxa_br, axis=1) - 1) * 100).reindex(ordem_ufs)
        taxas_c = taxa_uf.reindex(ordem_ufs).values
        rotulos_y = [f"{u} · {regiao_uf[u]}" for u in pct_calor.index]
        lim_c = float(np.nanmax(np.abs(pct_calor.values))) or 1.0
        textos_c = [[f"<b>{u}, {f} anos</b><br>{texto_pct(p)}<br>{t:.0f} por 1.000 (Brasil: {taxa_br[f]:.0f})"
                     if pd.notna(p) else f"{u}, {f} anos: suprimido"
                     for f, p, t in zip(FAIXAS, linha_p, linha_t)]
                    for u, linha_p, linha_t in zip(pct_calor.index, pct_calor.values, taxas_c)]
        fig_calor = go.Figure(go.Heatmap(
            z=pct_calor.values, x=FAIXAS, y=rotulos_y, colorscale=ESCALA_DIVERGENTE,
            zmin=-lim_c, zmax=lim_c, zmid=0, xgap=2, ygap=2, colorbar=barra_em_palavras(lim_c),
            text=textos_c, hovertemplate="%{text}<extra></extra>",
        ))
        if uf_filtro in pct_calor.index:
            i = list(pct_calor.index).index(uf_filtro)
            fig_calor.add_shape(type="rect", xref="paper", yref="y", x0=0, x1=1, y0=i - 0.5, y1=i + 0.5,
                                line=dict(color=COR_DESTAQUE, width=2))
        fig_calor.update_layout(
            height=26 * len(rotulos_y) + 120, margin=dict(t=20),
            xaxis=dict(title="Idade do paciente (anos)", side="top", type="category"),
            yaxis=dict(autorange="reversed"),
        )
        st.plotly_chart(fig_calor, use_container_width=True)
        st.caption("Estados agrupados por região. Serve para ver se um estado se destaca só em algumas idades.")

    with st.expander("Ver detalhes: a idade da população explica o consumo além da renda?"):
        st.markdown(
            "Municípios com mais idosos tendem a ser também mais ricos, e a renda já explica boa parte do consumo "
            "(aba 2). A correlação **descontando a renda** responde se, entre municípios de renda parecida, os mais "
            "velhos ainda consomem mais. Se ela continua positiva, a idade tem efeito próprio."
        )
        mun_idade = (df_per_capita.merge(df_mun_idade, on="id_municipio", how="inner")
                     .merge(df_mun_socio[["id_municipio", "renda_media_per_capita"]], on="id_municipio", how="left"))
        mun_idade = mun_idade[mun_idade["populacao"].fillna(0) > POP_MIN_PER_CAPITA].copy()
        if uf_filtro != "TODAS":
            mun_idade = mun_idade[mun_idade["sigla_uf"] == uf_filtro]
        mun_idade["disp_mil"] = mun_idade["dispensacoes"] * 1000 / mun_idade["populacao"]
        mun_idade["anti_mil"] = mun_idade["antimicrobianos"] * 1000 / mun_idade["populacao"]
        mun_idade["renda_pc"] = mun_idade["renda_media_per_capita"].astype(float)
        mun_idade["pct_60_mais"] = mun_idade["pct_60_mais"].astype(float)
        mun_idade = mun_idade.dropna(subset=["pct_60_mais", "anti_mil", "disp_mil", "renda_pc"])
        if len(mun_idade) < 10:
            st.info(f"Menos de 10 municípios com mais de {POP_MIN_PER_CAPITA // 1000} mil habitantes "
                    f"{NO_RECORTE}: poucos pontos para calcular.")
        else:
            mun_idade["renda_grupo"] = pd.qcut(mun_idade["renda_pc"], 3, labels=["Renda baixa", "Renda média", "Renda alta"])
            fig_idade = px.scatter(
                mun_idade, x="pct_60_mais", y="anti_mil", color="renda_grupo",
                category_orders={"renda_grupo": ["Renda baixa", "Renda média", "Renda alta"]},
                color_discrete_sequence=[COR_1, COR_2, COR_3], hover_name="nome_municipio",
                hover_data={"sigla_uf": True, "populacao": ":,.0f", "renda_pc": ":,.0f", "renda_grupo": False},
                labels={"pct_60_mais": "% da população com 60 anos ou mais", "anti_mil": "Antimicrobianos por 1.000 hab",
                        "renda_grupo": "Renda (terços dos municípios)", "sigla_uf": "UF",
                        "populacao": "População", "renda_pc": "Renda por pessoa (R$)"},
            )
            fig_idade.update_traces(marker=dict(size=8, opacity=0.75, line=dict(width=1, color="white")))
            fig_idade.update_layout(height=420, legend=dict(orientation="h", y=1.1, x=0))
            st.plotly_chart(fig_idade, use_container_width=True)
            m1, m2, m3, m4 = st.columns(4)
            for coluna, alvo_i, nome_i in [((m1, m2), "anti_mil", "antimicrobianos"), ((m3, m4), "disp_mil", "todas as vendas")]:
                r_b = spearman(mun_idade["pct_60_mais"], mun_idade[alvo_i])
                r_par = spearman_parcial(mun_idade[alvo_i], mun_idade["pct_60_mais"], mun_idade["renda_pc"])
                coluna[0].metric(f"Idosos × {nome_i}", f"{r_b:.2f}".replace(".", ","), "sem descontar a renda", delta_color="off")
                coluna[1].metric(f"Descontando a renda", "—" if pd.isna(r_par) else f"{r_par:.2f}".replace(".", ","),
                                 leitura_correlacao(r_par).split(":")[0], delta_color="off")
            st.caption(f"{len(mun_idade)} municípios com mais de {POP_MIN_PER_CAPITA // 1000} mil habitantes. "
                       "Correlação de Spearman: 0 = nenhuma relação, 1 = perfeita.")

# -----------------------------------------------------------------------------
# ABA 5: Para quais diagnósticos se vende antimicrobiano?
# -----------------------------------------------------------------------------
with tab5:
    st.subheader("Para quais diagnósticos se vende antimicrobiano?")
    df_cid, is_mock3, err3 = carregar_dados_clinicos()
    if is_mock3:
        df_cid = mock_clinicos()
        aviso_demonstracao(err3)
    if uf_filtro != "TODAS":
        st.markdown("📍 Esta aba mostra **o Brasil inteiro**: o diagnóstico é raro demais para recortar por estado.")

    principal = df_cid[df_cid["cid_codigo"] != "SEM_CID"].head(1)
    if len(principal):
        st.markdown(
            f"**O diagnóstico mais informado é {principal['cid_descricao'].iloc[0]}.** Mas atenção: o CID só vem "
            "preenchido em cerca de **0,6%** das vendas de antimicrobianos, então esta lista mostra a minoria que "
            "informou o diagnóstico, e não todo o uso."
        )
    df_cid_plot = df_cid[df_cid["cid_codigo"] != "SEM_CID"]
    fig_cid = px.bar(
        df_cid_plot, x="volume_dispensado", y="cid_descricao", orientation="h",
        labels={"volume_dispensado": "Embalagens vendidas", "cid_descricao": "Diagnóstico (CID-10)"},
        color_discrete_sequence=[COR_1],
    )
    fig_cid.update_traces(marker=dict(cornerradius=4))
    fig_cid.update_layout(yaxis={"autorange": "reversed"}, height=420)
    st.plotly_chart(fig_cid, use_container_width=True)
    with st.expander("Ver detalhes: tabela com os códigos CID-10"):
        st.dataframe(
            df_cid[["cid_codigo", "cid_descricao", "volume_dispensado"]],
            use_container_width=True, hide_index=True,
            column_config={
                "cid_codigo": "CID-10",
                "cid_descricao": "Descrição",
                "volume_dispensado": st.column_config.NumberColumn("Embalagens", format="%d"),
            },
        )

# -----------------------------------------------------------------------------
# Rodapé: método, LGPD e fontes (uma vez só, para não repetir em cada aba)
# -----------------------------------------------------------------------------
st.markdown("---")
st.caption(
    f"**Como ler:** consumo = dispensações (registros de venda) por 1.000 habitantes. Vermelho é sempre acima "
    f"(do Brasil ou do esperado) e azul, abaixo. Municípios com até {POP_MIN_PER_CAPITA // 1000} mil habitantes "
    "ficam fora das comparações municipais, porque poucas vendas viram taxas extremas. "
    "**LGPD:** idade, sexo e diagnóstico chegam ao painel só como totais por estado, idade e sexo, e grupos com "
    f"menos de {K_MIN} vendas são suprimidos. "
    "**Fontes:** SNGPC/Anvisa 2020; IBGE (população 2020, PIB dos Municípios 2020, Censo 2022: renda, idade e escolaridade); "
    "DATASUS (CID-10). FarmaData, Projeto Integrado SBD2, UnB."
)
