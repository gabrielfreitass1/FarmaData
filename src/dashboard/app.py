"""Painel Analítico FarmaData — Inteligência de Dispensação de Medicamentos.

Responde à pergunta central de gestão formulada na E1 e revista na E4:
Análise territorial, per capita (IBGE), fatores socioeconômicos (PIB e renda, IBGE)
e distribuição etária e clínica (CID-10/IBGE). A sazonalidade climática (INMET)
saiu na E4: a correlação com temperatura não se sustentou (docs/CORRELACOES.md).
"""

import math

import os
import streamlit as st
import numpy as np
import pandas as pd
import plotly.express as px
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
            SELECT mu.id_municipio, uf.regiao, pib.pib_mil_reais, r.renda_media_per_capita
            FROM municipio mu
            JOIN unidade_federativa uf ON uf.sigla = mu.sigla_uf
            LEFT JOIN ibge_pib_municipio pib ON pib.id_municipio = mu.id_municipio AND pib.ano = :ano
            LEFT JOIN ibge_renda_municipio r ON r.id_municipio = mu.id_municipio
                   AND r.ano = (SELECT max(ano) FROM ibge_renda_municipio);
            """
            sql_uf = """
            SELECT sigla_uf, renda_media_per_capita AS renda_uf
            FROM ibge_renda_uf WHERE ano = (SELECT max(ano) FROM ibge_renda_uf);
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
    uf = (mun.groupby("sigla_uf")["renda_media_per_capita"].mean()
          .rename("renda_uf").reset_index())
    return mun[["id_municipio", "regiao", "pib_mil_reais", "renda_media_per_capita"]], uf


def spearman(x, y):
    # Spearman = Pearson dos postos; evita depender do scipy.
    return x.rank().corr(y.rank())


def leitura_correlacao(r):
    if r is None or pd.isna(r):
        return "Sem dados suficientes"
    a = abs(r)
    nivel = "forte" if a >= 0.7 else "moderada" if a >= 0.4 else "fraca" if a >= 0.2 else "desprezível"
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


# -----------------------------------------------------------------------------
# Interface e Layout
# -----------------------------------------------------------------------------
st.title("💊 FarmaData — Inteligência Analítica de Dispensação")
st.markdown(
    "> **Pergunta Central:** *Quais classes terapêuticas e municípios concentram a demanda, e de que forma "
    "indicadores demográficos per capita (IBGE), fatores socioeconômicos (PIB e renda, IBGE) e diagnósticos clínicos (CID-10) "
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
tab1, tab2, tab3 = st.tabs([
    "📍 1. Territorial & Per Capita (IBGE)",
    "💰 2. Fatores Socioeconômicos (IBGE)",
    "🩺 3. Demografia & Clínica (CID-10)",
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
# ABA 2: Fatores Socioeconômicos (IBGE: PIB dos Municípios e renda do Censo 2022)
# -----------------------------------------------------------------------------
INDICADORES = {
    "Renda domiciliar per capita (Censo 2022)": "renda_pc",
    f"PIB per capita ({ANO_RECORTE})": "pib_pc",
}
ALVOS_SOCIO = {
    "Todas as dispensações / 1.000 hab": "disp_mil",
    "Antimicrobianos / 1.000 hab": "anti_mil",
}

with tab2:
    st.subheader("Renda, PIB e Dispensação per Capita")
    st.write(
        "Na E3 a hipótese era climática (meses frios com mais antimicrobiano) e a correlação não se sustentou. "
        "Aqui a pergunta é outra: o SNGPC só registra venda em farmácia privada, então municípios e estados com "
        "mais poder de compra dispensariam mais por habitante? Pontos acima da linha de tendência dispensam mais "
        "do que a renda explica, e são os candidatos a uma investigação."
    )

    df_mun_socio, df_uf_renda, is_mock2, err2 = carregar_indicadores_socioeconomicos()
    if is_mock1 or is_mock2:
        df_mun_socio, df_uf_renda = mock_socioeconomico(df_per_capita)
        st.warning(
            "⚠️ **Modo Demonstração ativo:** Não foi possível consultar os indicadores do IBGE. "
            "Exibindo dados simulados de contingência."
        )
        if err2 or err1:
            with st.expander("Ver detalhes técnicos do erro"):
                st.code(err2 or err1, language="text")

    col_n, col_i, col_a = st.columns(3)
    nivel = col_n.radio("Comparar", ["Municípios", "Estados"], horizontal=True)
    nome_ind = col_i.selectbox("Indicador socioeconômico", list(INDICADORES))
    nome_alvo = col_a.selectbox("Dispensação", list(ALVOS_SOCIO))
    ind, alvo = INDICADORES[nome_ind], ALVOS_SOCIO[nome_alvo]

    # Mesmas regras de fct_socioeconomico_municipio / fct_socioeconomico_uf (dbt).
    base = df_per_capita.merge(df_mun_socio, on="id_municipio", how="left")
    base = base[base["populacao"].fillna(0) > 0].copy()
    base["pib_reais"] = base["pib_mil_reais"].astype(float) * 1000
    base["disp_mil"] = base["dispensacoes"] * 1000 / base["populacao"]
    base["anti_mil"] = base["antimicrobianos"] * 1000 / base["populacao"]
    base["pib_pc"] = base["pib_reais"] / base["populacao"]
    base["renda_pc"] = base["renda_media_per_capita"].astype(float)

    if nivel == "Municípios":
        dados = base[base["populacao"] > POP_MIN_PER_CAPITA]
        if uf_filtro != "TODAS":
            dados = dados[dados["sigla_uf"] == uf_filtro]
        rotulo = "nome_municipio"
        st.caption(
            f"Municípios com mais de {POP_MIN_PER_CAPITA // 1000} mil habitantes (o mesmo corte da aba 1), "
            "respeitando o filtro de UF da barra lateral."
        )
    else:
        # Per capita da UF = soma/soma, nunca média dos per capita municipais.
        base["pop_com_pib"] = base["populacao"].where(base["pib_reais"].notna(), 0)
        dados = base.groupby(["sigla_uf", "regiao"], as_index=False).agg(
            dispensacoes=("dispensacoes", "sum"),
            antimicrobianos=("antimicrobianos", "sum"),
            populacao=("populacao", "sum"),
            pib_reais=("pib_reais", "sum"),
            pop_com_pib=("pop_com_pib", "sum"),
        )
        dados["disp_mil"] = dados["dispensacoes"] * 1000 / dados["populacao"]
        dados["anti_mil"] = dados["antimicrobianos"] * 1000 / dados["populacao"]
        dados["pib_pc"] = dados["pib_reais"] / dados["pop_com_pib"].where(dados["pop_com_pib"] > 0)
        # A renda da UF vem pronta do IBGE: média de renda não se soma.
        dados = dados.merge(df_uf_renda, on="sigla_uf", how="left")
        dados["renda_pc"] = dados["renda_uf"].astype(float)
        rotulo = "sigla_uf"
        st.caption(
            "Todos os estados. Per capita por soma das dispensações sobre soma da população; "
            "renda do estado direto do IBGE. O filtro de UF destaca o estado escolhido."
        )

    dados = dados.dropna(subset=[ind, alvo])
    dados = dados[dados[ind] > 0]

    if len(dados) < 3:
        st.info("Poucos pontos com indicador do IBGE para calcular a correlação neste recorte.")
    else:
        destaque = nivel == "Estados" and uf_filtro != "TODAS"
        if destaque:
            dados = dados.assign(selecao=dados["sigla_uf"].eq(uf_filtro).map({True: uf_filtro, False: "Demais"}))

        col_g, col_m = st.columns([3, 1])
        with col_g:
            fig_socio = px.scatter(
                dados,
                x=ind,
                y=alvo,
                color="regiao",
                symbol="selecao" if destaque else None,
                text="sigla_uf" if nivel == "Estados" else None,
                hover_name=rotulo,
                hover_data={"populacao": ":,.0f"},
                log_x=True,
                trendline="ols",
                trendline_scope="overall",
                trendline_options=dict(log_x=True),
                labels={ind: f"{nome_ind} (R$, escala log)", alvo: nome_alvo, "regiao": "Região",
                        "populacao": "População", "selecao": "UF"},
            )
            fig_socio.update_traces(textposition="top center", selector=dict(mode="markers+text"))
            fig_socio.update_layout(height=450)
            st.plotly_chart(fig_socio, use_container_width=True)

        r_s = spearman(dados[ind], dados[alvo])
        r_p = dados[ind].apply(math.log10).corr(dados[alvo])
        with col_m:
            st.metric(f"Spearman ({len(dados)} {nivel.lower()})", f"{r_s:.2f}",
                      delta=leitura_correlacao(r_s), delta_color="off")
            st.metric("Pearson (indicador em log)", f"{r_p:.2f}")
            if nivel == "Estados":
                st.caption("Só 27 pontos: o coeficiente entre estados oscila mais que o entre municípios.")

        # Distância da tendência: razão entre a dispensação observada e a esperada pela
        # reta log-linear. Acima de 1 = dispensa mais do que o indicador explica.
        inclinacao, intercepto = np.polyfit(np.log10(dados[ind]), dados[alvo], 1)
        dados = dados.assign(esperado=intercepto + inclinacao * np.log10(dados[ind]))
        dados = dados.assign(razao=dados[alvo] / dados["esperado"].where(dados["esperado"] > 0))

        st.markdown(f"#### {nivel} mais acima da tendência")
        colunas = [rotulo] + (["sigla_uf"] if nivel == "Municípios" else []) + ["populacao", ind, alvo, "razao"]
        st.dataframe(
            dados.sort_values("razao", ascending=False).head(10)[colunas],
            use_container_width=True,
            hide_index=True,
            column_config={
                "nome_municipio": "Município",
                "sigla_uf": "UF",
                "populacao": st.column_config.NumberColumn("População", format="%d"),
                ind: st.column_config.NumberColumn(nome_ind, format="R$ %.0f"),
                alvo: st.column_config.NumberColumn(nome_alvo, format="%.1f"),
                "razao": st.column_config.NumberColumn("Observado / esperado", format="%.2f×"),
            },
        )

# -----------------------------------------------------------------------------
# ABA 3: Demografia e Clínica (CID-10)
# -----------------------------------------------------------------------------
with tab3:
    st.subheader("Indicação Diagnóstica (CID-10) e Perfil de Prescrição")
    st.write(
        "Na base pública do SNGPC, idade e sexo do paciente só vêm preenchidos nas vendas de "
        "antimicrobianos. O CID-10 é raro: aparece em cerca de 0,6% dessas vendas (2020). "
        "Os diagnósticos abaixo vêm dessa pequena parcela e não representam todo o uso de antimicrobianos."
    )

    df_cid, is_mock3, err3 = carregar_dados_clinicos()
    if is_mock3:
        df_cid = mock_clinicos()
        st.warning(
            "⚠️ **Modo Demonstração ativo:** Não foi possível consultar o banco de dados. "
            "Exibindo dados simulados de contingência."
        )
        if err3:
            with st.expander("Ver detalhes técnicos do erro"):
                st.code(err3, language="text")

    col_cid1, col_cid2 = st.columns([3, 2])

    with col_cid1:
        fig_cid = px.bar(
            df_cid,
            x="volume_dispensado",
            y="cid_descricao",
            orientation="h",
            labels={"volume_dispensado": "Embalagens dispensadas", "cid_descricao": "Condição Diagnóstica (CID-10)"},
            color="volume_dispensado",
            color_continuous_scale="Teal",
        )
        fig_cid.update_layout(yaxis={"autorange": "reversed"}, height=420)
        st.plotly_chart(fig_cid, use_container_width=True)

    with col_cid2:
        st.markdown("**Classificação por Código CID-10**")
        st.dataframe(
            df_cid[["cid_codigo", "cid_descricao", "volume_dispensado"]],
            use_container_width=True,
            hide_index=True,
            column_config={
                "cid_codigo": "CID-10",
                "cid_descricao": "Descrição",
                "volume_dispensado": st.column_config.NumberColumn("Embalagens", format="%d"),
            },
            height=380,
        )

st.markdown("---")
st.caption(
    "FarmaData — Projeto Integrado SBD2 / Universidade de Brasília (UnB). "
    "Dados: SNGPC/Anvisa, IBGE (Censo, População, PIB dos Municípios e renda do Censo 2022) e DATASUS (CID-10)."
)
