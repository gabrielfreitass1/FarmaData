"""Painel Analítico FarmaData — Inteligência de Dispensação de Medicamentos.

Unifica o estudo socioeconômico (PIB, renda e escolaridade do IBGE, mapas GeoJSON,
perfil etário/sexo e CID-10) com os filtros globais por Região e UF, comparador de
UFs lado a lado, evolução mensal, top princípios ativos por UF e leitura sobre a
camada semântica/agregada (< 7 s na 1ª carga, ADR-005 / Issue #43).
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from analytics import (
    FAIXAS,
    MESES_ABREV,
    ORDEM_REGIAO,
    calcular_matriz_spearman_uf,
    correlacao_multipla,
    leitura_correlacao,
    preparar_evolucao_mensal,
    recortar_malha,
    spearman,
    spearman_parcial,
    taxa_por_faixa,
)
from queries import (
    ANO_RECORTE,
    K_MIN,
    MIN_VENDAS_POR_MIL,
    POP_MIN_PER_CAPITA,
    UF_REGIAO_MAP,
    carregar_dados_clinicos,
    carregar_dados_per_capita,
    carregar_evolucao_mensal,
    carregar_indicadores_socioeconomicos,
    carregar_malha,
    carregar_metricas_semanticas,
    carregar_perfil_etario,
    carregar_portaria344_classes,
    carregar_top_principios_ativos,
    get_engines,
    mock_clinicos,
    mock_metricas_semanticas,
    mock_per_capita,
    mock_perfil_etario,
    mock_socioeconomico,
    verificar_freshness,
)

# -----------------------------------------------------------------------------
# Configuração da página e paleta visual consistente (daltonismo-friendly)
# -----------------------------------------------------------------------------
st.set_page_config(
    page_title="FarmaData — Painel Analítico",
    page_icon="💊",
    layout="wide",
    initial_sidebar_state="expanded",
)

COR_1, COR_2, COR_3 = "#257de0", "#f47230", "#00b894"
COR_REFERENCIA = "#8c8c8c"
COR_DESTAQUE = "#f2a600"
ESCALA_SEQUENCIAL = ["#cce3fd", "#84b9f3", "#338ced", "#2370cd", "#0f4a96", "#0e3d7e"]
ESCALA_SEQUENCIAL_2 = ["#fde6d8", "#fbc6a4", "#f79a66", "#f47230", "#c9561f", "#8f3a12"]
ESCALA_DIVERGENTE = [[0, "#1b64be"], [0.5, "#efefef"], [1, "#ec4647"]]
REGIAO_CORES = {
    "Norte": "#00b894",
    "Nordeste": "#f47230",
    "Centro-Oeste": "#f2a600",
    "Sudeste": "#257de0",
    "Sul": "#6c5ce7",
}

INDICADORES = {
    "Renda das famílias (Censo 2022)": "renda_pc",
    f"PIB ({ANO_RECORTE})": "pib_pc",
}
ARTIGOS = {
    "renda": {"a": "a renda", "A": "A renda", "pela": "pela renda", "da": "da renda"},
    "PIB": {"a": "o PIB", "A": "O PIB", "pela": "pelo PIB", "da": "do PIB"},
}
TIPOS_MOTOR = {"anti_mil": "Antimicrobianos", "p344_mil": "Psicotrópicos (Portaria 344)"}
MODELOS_MOTOR = [
    ("Só a renda", ["renda_pc"]),
    ("Renda + idade", ["renda_pc", "pct_60_mais"]),
    ("Renda + idade + escolaridade", ["renda_pc", "pct_60_mais", "pct_sem_instrucao"]),
]
MIN_MUNICIPIOS_RECORTE = 30
GRUPOS_INSTRUCAO = ["Poucos adultos sem estudo", "Muitos adultos sem estudo"]
FAIXAS_RENDA = ["1ª (mais pobres)", "2ª", "3ª", "4ª (mais ricos)"]


# -----------------------------------------------------------------------------
# Helpers de UI e formatação
# -----------------------------------------------------------------------------
def fmt_int(v: float) -> str:
    if pd.isna(v):
        return "—"
    return f"{v:,.0f}".replace(",", ".")


def num(v: float, casas: int = 2) -> str:
    return "—" if pd.isna(v) else f"{v:.{casas}f}".replace(".", ",")


def fmt_dec(v: float, casas: int = 2) -> str:
    if pd.isna(v):
        return "—"
    return f"{float(v):,.{casas}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def texto_pct(p: float, ref: str = "do Brasil") -> str:
    if pd.isna(p):
        return "sem dado"
    if abs(p) < 0.5:
        return f"igual {'ao Brasil' if ref == 'do Brasil' else 'ao esperado'}"
    return f"{abs(p):.0f}% {'acima' if p > 0 else 'abaixo'} {ref}"


def barra_em_palavras(lim: float, ref: str = "do Brasil") -> dict:
    valores = [v for v in (-lim, -lim / 2, 0, lim / 2, lim) if v >= -100]
    return dict(
        thickness=14,
        tickvals=valores,
        ticktext=[texto_pct(v, ref).replace(f" {ref}", "") for v in valores],
    )


def scatter_com_tendencia(df: pd.DataFrame, **kwargs) -> go.Figure:
    """Cria dispersão OLS com fallback seguro caso statsmodels não esteja instalado."""
    try:
        return px.scatter(df, trendline="ols", **kwargs)
    except Exception:
        limpos = {k: v for k, v in kwargs.items() if k not in ("trendline_scope", "trendline_options")}
        return px.scatter(df, **limpos)


def figura_mapa(
    malha: dict,
    mapa: pd.DataFrame,
    z: str,
    escala,
    faixa_z: dict,
    colorbar: dict,
    cinza=None,
    selecionado=None,
    altura: int = 540,
) -> go.Figure:
    fig = go.Figure()
    if cinza:
        fig.add_trace(go.Choropleth(
            geojson=recortar_malha(malha, cinza),
            locations=cinza,
            z=[0] * len(cinza),
            colorscale=[[0, "#cfcfcf"], [1, "#cfcfcf"]],
            showscale=False,
            marker_line_width=0,
            hoverinfo="skip",
        ))
    if selecionado is not None:
        linha = dict(
            width=np.where(selecionado, 3, 0.8),
            color=np.where(selecionado, COR_DESTAQUE, "white"),
        )
    else:
        linha = dict(width=0.2, color="white")
    fig.add_trace(go.Choropleth(
        geojson=recortar_malha(malha, mapa["codigo"]),
        locations=mapa["codigo"],
        z=mapa[z],
        colorscale=escala,
        **faixa_z,
        text=mapa["texto"],
        hovertemplate="%{text}<extra></extra>",
        marker=dict(line=linha),
        colorbar=colorbar,
    ))
    fig.update_geos(fitbounds="locations", visible=False, projection_type="mercator")
    fig.update_layout(
        height=altura,
        margin=dict(l=0, r=0, t=10, b=0),
        paper_bgcolor="rgba(0,0,0,0)",
        geo=dict(bgcolor="rgba(0,0,0,0)"),
    )
    return fig


def aviso_demonstracao(erro: str | None) -> None:
    st.warning("⚠️ **Modo demonstração:** não foi possível consultar o banco. Os números abaixo são simulados.")
    if erro:
        with st.expander("Ver detalhes técnicos do erro"):
            st.code(erro, language="text")


def resolver_colunas_metrica(classe_global: str, metrica_global: str) -> tuple[str, str, str]:
    eh_disp = "Dispensações" in metrica_global
    if classe_global == "Antimicrobianos":
        col = "antimicrobianos" if eh_disp else "embalagens_antimicrobianos"
        rot = "Antimicrobianos (dispensações)" if eh_disp else "Antimicrobianos (embalagens)"
        taxa = "Antimicrobianos por 1.000 hab" if eh_disp else "Embalagens de antimicrobianos / 1.000 hab"
        return col, rot, taxa
    if classe_global == "Psicotrópicos (Portaria 344)":
        col = "portaria_344" if eh_disp else "embalagens_portaria_344"
        rot = "Psicotrópicos (dispensações)" if eh_disp else "Psicotrópicos (embalagens)"
        taxa = "Psicotrópicos por 1.000 hab" if eh_disp else "Embalagens de psicotrópicos / 1.000 hab"
        return col, rot, taxa
    col = "dispensacoes" if eh_disp else "embalagens"
    rot = "Dispensações" if eh_disp else "Embalagens"
    taxa = "Dispensações por 1.000 hab" if eh_disp else "Embalagens por 1.000 hab"
    return col, rot, taxa


# -----------------------------------------------------------------------------
# Conexão, Freshness e Carga de Dados
# -----------------------------------------------------------------------------
engine, engine_restrito, usando_role_restrito, db_conn_error = get_engines()

if engine:
    status_fresh, err_fresh = verificar_freshness(engine)
    if status_fresh == "ERRO":
        st.error(
            "🚨 **SLA de Freshness violado (ERRO):** A tabela `fato_venda_medicamento` "
            "está desatualizada há mais de 48h ou nunca foi construída."
        )
        continuar_demo = st.checkbox(
            "Ignorar bloqueio de freshness e visualizar o painel em Modo Demonstração (dados simulados)",
            value=False,
        )
        if not continuar_demo:
            st.info(
                "Para popular o modelo dimensional e os agregados do painel:\n"
                "```powershell\n"
                "docker compose exec -T db psql -U postgres -d farmadata -v ON_ERROR_STOP=1 -c \"SELECT * FROM aplicar_scd2_municipio(); SELECT carregar_fato_venda_medicamento() AS linhas_carregadas;\"\n"
                "```"
            )
            st.stop()
        engine = None
        engine_restrito = None
        usando_role_restrito = False
        db_conn_error = "Freshness em estado ERRO (fato_venda_medicamento vazia ou não construída)."
    elif status_fresh == "WARN":
        st.warning("⚠️ **Aviso de Freshness (WARN):** Carga pendente há mais de 24h sem reconstrução da `fato_venda_medicamento`.")
    elif err_fresh:
        st.sidebar.caption(f"Verificação de freshness: {err_fresh}")

df_per_capita, fonte_pc, is_mock1, err1 = carregar_dados_per_capita(engine)
if is_mock1:
    df_per_capita = mock_per_capita()

df_metricas_sem, fonte_sem, is_mock_sem, err_sem = carregar_metricas_semanticas(engine)
if df_metricas_sem is None or df_metricas_sem.empty:
    df_metricas_sem = mock_metricas_semanticas()

df_mun_socio, df_uf_renda, fonte_socio, is_mock2, err2 = carregar_indicadores_socioeconomicos(engine)
if is_mock1 or is_mock2 or df_mun_socio is None:
    df_mun_socio, df_uf_renda = mock_socioeconomico(df_per_capita)

# Garante coluna regiao consistente em df_per_capita
if "regiao" not in df_per_capita.columns or df_per_capita["regiao"].isna().all():
    df_per_capita["regiao"] = df_per_capita["sigla_uf"].map(UF_REGIAO_MAP).fillna("Sudeste")

# -----------------------------------------------------------------------------
# Cabeçalho e Barra Lateral com Filtros Globais
# -----------------------------------------------------------------------------
st.title("💊 FarmaData — Inteligência Analítica de Dispensação")
st.markdown(
    "> **Pergunta Central:** *Quais princípios ativos, classes terapêuticas e municípios concentram a demanda, "
    "e de que forma indicadores demográficos per capita (IBGE), fatores socioeconômicos (PIB, renda e escolaridade), "
    "sazonalidade mensal e diagnósticos clínicos (CID-10) explicam as diferenças entre estados e municípios?*"
)

st.sidebar.header("🎯 Filtros Globais")

regioes_disponiveis = [r for r in ORDEM_REGIAO if r in df_per_capita["regiao"].dropna().unique()]
if not regioes_disponiveis:
    regioes_disponiveis = sorted(df_per_capita["regiao"].dropna().unique().tolist())

regioes_sel = st.sidebar.multiselect(
    "Filtrar por Região:",
    options=regioes_disponiveis,
    default=regioes_disponiveis,
)
if not regioes_sel:
    st.warning("Selecione pelo menos uma região na barra lateral para visualizar os dados.")
    st.stop()

todas_ufs = sorted(df_per_capita["sigla_uf"].dropna().unique().tolist())
ufs_regiao = sorted(
    df_per_capita[df_per_capita["regiao"].isin(regioes_sel)]["sigla_uf"].dropna().unique().tolist()
)

uf_filtro = st.sidebar.selectbox(
    "Filtrar por Unidade Federativa (UF):",
    options=["TODAS"] + ufs_regiao,
    index=0,
)
ufs_comparar = st.sidebar.multiselect(
    "Comparar UFs lado a lado (2 a 4):",
    options=todas_ufs,
    default=[],
    max_selections=4,
    help="Ativa comparações diretas lado a lado entre os estados escolhidos nas abas.",
)

classe_global = st.sidebar.radio(
    "Classe terapêutica:",
    options=["Todas as vendas", "Antimicrobianos", "Psicotrópicos (Portaria 344)"],
    index=0,
)
metrica_global = st.sidebar.radio(
    "Métrica:",
    options=["Dispensações (registros)", "Embalagens (caixas/frascos)"],
    index=0,
    help="Dispensações (linhas de venda) evitam distorções causadas por unidades mistas (caixas vs frascos).",
)

col_vol, rotulo_vol, rotulo_taxa = resolver_colunas_metrica(classe_global, metrica_global)
ufs_destaque = set(ufs_comparar) | ({uf_filtro} if uf_filtro != "TODAS" else set())

if len(regioes_sel) < len(regioes_disponiveis):
    desc_recorte = f"Regiões: {', '.join(regioes_sel)}"
else:
    desc_recorte = "Brasil"

NOME_RECORTE = desc_recorte if uf_filtro == "TODAS" else uf_filtro
NO_RECORTE = (
    "no Brasil" if (uf_filtro == "TODAS" and len(regioes_sel) == len(regioes_disponiveis))
    else (f"em {uf_filtro}" if uf_filtro != "TODAS" else f"nas regiões {', '.join(regioes_sel)}")
)
DO_RECORTE = (
    "do Brasil" if (uf_filtro == "TODAS" and len(regioes_sel) == len(regioes_disponiveis))
    else (f"de {uf_filtro}" if uf_filtro != "TODAS" else f"das regiões {', '.join(regioes_sel)}")
)


def aviso_filtro(nota: str = "") -> None:
    partes = []
    if uf_filtro != "TODAS":
        partes.append(f"📍 **Mostrando: {uf_filtro}**, comparado com a referência.")
    elif len(regioes_sel) < len(regioes_disponiveis):
        partes.append(f"📍 **Regiões selecionadas:** {', '.join(regioes_sel)}.")
    if len(ufs_comparar) >= 2:
        partes.append(f"⚖️ **Comparando UFs:** {', '.join(ufs_comparar)}.")
    if classe_global != "Todas as vendas" or "Embalagens" in metrica_global:
        partes.append(f"💊 **Recorte:** {rotulo_vol}.")
    if nota:
        partes.append(nota)
    if partes:
        st.markdown(" ".join(partes))


def _selecionar_linha_semantica(
    df_sem: pd.DataFrame,
    uf_sel: str,
    reg_sel: list[str],
    reg_disp: list[str],
) -> tuple[dict | None, str]:
    """Lê o grão exato de `mrt_metricas` correspondente ao filtro ativo sem re-agregar razões."""
    if df_sem is None or df_sem.empty:
        return None, ""
    anual = df_sem[df_sem["nivel_tempo"] == "ano"]
    if uf_sel != "TODAS":
        sub = anual[(anual["nivel_territorial"] == "uf") & (anual["sigla_uf"] == uf_sel)]
        return (sub.iloc[0].to_dict(), f"grão UF ({uf_sel})") if not sub.empty else (None, "")
    if len(reg_sel) == 1:
        sub = anual[(anual["nivel_territorial"] == "regiao") & (anual["regiao"] == reg_sel[0])]
        return (sub.iloc[0].to_dict(), f"grão Região ({reg_sel[0]})") if not sub.empty else (None, "")
    if set(reg_sel) == set(reg_disp):
        sub = anual[anual["nivel_territorial"] == "brasil"]
        return (sub.iloc[0].to_dict(), "grão Brasil") if not sub.empty else (None, "")

    sub = anual[(anual["nivel_territorial"] == "regiao") & (anual["regiao"].isin(reg_sel))]
    if sub.empty:
        return None, ""
    pop = float(pd.to_numeric(sub["populacao"], errors="coerce").fillna(0).sum())
    disp = float(pd.to_numeric(sub["dispensacoes_total"], errors="coerce").fillna(0).sum())
    anti = float(pd.to_numeric(sub["dispensacoes_antimicrobiano"], errors="coerce").fillna(0).sum())
    return (
        {
            "populacao": pop,
            "dispensacoes_total": disp,
            "dispensacoes_antimicrobiano": anti,
            "dispensacoes_por_100k_hab": round(disp * 100000.0 / pop, 2) if pop > 0 else np.nan,
            "antimicrobianos_por_100k_hab": round(anti * 100000.0 / pop, 2) if pop > 0 else np.nan,
            "pct_antimicrobianos": round(anti * 100.0 / disp, 2) if disp > 0 else np.nan,
        },
        f"soma exata de {len(sub)} regiões",
    )


st.sidebar.markdown("---")
st.sidebar.caption(
    f"**Ano:** {ANO_RECORTE} | **Camada semântica:** `{fonte_sem}`  \n"
    f"**Consumo:** `{fonte_pc}`  \n"
    f"**Socioeconômico:** `{fonte_socio}`  \n"
    f"**Role restrito LGPD:** {'ativo (`DATABASE_URL_RESTRITO`)' if usando_role_restrito else 'padrão (supressão K ≥ 5)'}"
)

# Prepara recorte municipal global (usado nas abas 1, 2 e 3)
df_pc_reg = df_per_capita[df_per_capita["regiao"].isin(regioes_sel)].copy()
df_pc_reg["volume_ativo"] = pd.to_numeric(df_pc_reg[col_vol], errors="coerce").fillna(0)
df_pc_reg["taxa_ativa"] = np.where(
    df_pc_reg["populacao"].fillna(0) > 0,
    df_pc_reg["volume_ativo"] * 1000.0 / df_pc_reg["populacao"],
    np.nan,
)
# Limiar proporcional de falha de envio ao SNGPC (10/1.000 hab no total anual)
fator_classe = 1.0 if classe_global == "Todas as vendas" else 0.4
MIN_TAXA_SUSPEITA = MIN_VENDAS_POR_MIL * fator_classe

# -----------------------------------------------------------------------------
# Abas Temáticas (6 painéis integrados; sem aba de clima/temperatura — E4)
# -----------------------------------------------------------------------------
tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "📍 1. Territorial & Per Capita (IBGE)",
    "💰 2. Renda e consumo",
    "🧠 3. O que explica cada remédio",
    "📈 4. Evolução mensal & Princípios ativos",
    "🧓 5. Idade e sexo",
    "🩺 6. Diagnósticos (CID-10)",
])

# =============================================================================
# ABA 1: Territorial, Mapas Coropléticos Per Capita e Comparação de UFs
# =============================================================================
with tab1:
    st.subheader("Dispensação Absoluta vs. Demanda per Capita Municipal e Estadual")
    st.write(
        "O cruzamento com a população do IBGE elimina o viés de volume das metrópoles "
        "e revela como a intensidade de consumo varia entre estados e municípios."
    )
    if is_mock1:
        aviso_demonstracao(err1)
    aviso_filtro()

    sem_row, sem_grao = _selecionar_linha_semantica(
        df_metricas_sem, uf_filtro, regioes_sel, regioes_disponiveis
    )
    if sem_row is not None:
        k_s1, k_s2, k_s3, k_s4 = st.columns(4)
        k_s1.metric(f"Dispensações ({ANO_RECORTE})", fmt_int(sem_row.get("dispensacoes_total")))
        k_s2.metric("Dispensações / 100 mil hab", fmt_dec(sem_row.get("dispensacoes_por_100k_hab"), 2))
        k_s3.metric("Antimicrobianos / 100 mil hab", fmt_dec(sem_row.get("antimicrobianos_por_100k_hab"), 2))
        pct_a = sem_row.get("pct_antimicrobianos")
        k_s4.metric("% Antimicrobianos", f"{fmt_dec(pct_a, 2)}%" if pd.notna(pct_a) else "—")
        st.caption(
            f"Indicadores canônicos lidos diretamente de `{fonte_sem}` ({sem_grao}, sem re-agregação de razões — `docs/METRICAS.md`)."
        )

    df_tab1 = df_pc_reg.copy()
    if uf_filtro != "TODAS":
        df_tab1 = df_tab1[df_tab1["sigla_uf"] == uf_filtro]

    st.caption(
        f"Métrica ativa: **{rotulo_vol}** (IBGE {ANO_RECORTE}). Rankings e mapa municipal "
        f"consideram municípios com mais de **{POP_MIN_PER_CAPITA // 1000} mil habitantes**."
    )

    sem_uf_ano = (
        df_metricas_sem[
            (df_metricas_sem["nivel_territorial"] == "uf")
            & (df_metricas_sem["nivel_tempo"] == "ano")
        ].copy()
        if df_metricas_sem is not None and not df_metricas_sem.empty
        else pd.DataFrame()
    )
    usar_sem_direto = (
        not sem_uf_ano.empty
        and "Dispensações" in metrica_global
        and classe_global in ("Todas as vendas", "Antimicrobianos")
    )

    # Comparação lado a lado de UFs (quando 2+ selecionadas na barra lateral)
    if len(ufs_comparar) >= 2:
        st.markdown("#### ⚖️ Comparação Lado a Lado entre Estados Selecionados")
        if usar_sem_direto:
            col_sem_taxa_cmp = (
                "dispensacoes_por_100k_hab"
                if classe_global == "Todas as vendas"
                else "antimicrobianos_por_100k_hab"
            )
            comp_uf = (
                sem_uf_ano[sem_uf_ano["sigla_uf"].isin(ufs_comparar)]
                .merge(df_uf_renda[["sigla_uf", "renda_uf", "sem_instrucao_uf", "superior_uf"]], on="sigla_uf", how="left")
            )
            comp_uf["taxa_ativa"] = pd.to_numeric(comp_uf[col_sem_taxa_cmp], errors="coerce") / 100.0
        else:
            comp_uf = (
                df_per_capita[df_per_capita["sigla_uf"].isin(ufs_comparar)]
                .merge(df_mun_socio[["id_municipio", "codigo_ibge"]], on="id_municipio", how="left")
                .groupby(["sigla_uf", "regiao"], as_index=False)
                .agg(
                    populacao=("populacao", "sum"),
                    volume_ativo=(col_vol, "sum"),
                    dispensacoes=("dispensacoes", "sum"),
                    antimicrobianos=("antimicrobianos", "sum"),
                    portaria_344=("portaria_344", "sum"),
                    municipios=("id_municipio", "count"),
                )
                .merge(df_uf_renda[["sigla_uf", "renda_uf", "sem_instrucao_uf", "superior_uf"]], on="sigla_uf", how="left")
            )
            comp_uf["taxa_ativa"] = np.where(
                comp_uf["populacao"] > 0, comp_uf["volume_ativo"] * 1000.0 / comp_uf["populacao"], np.nan
            )
            if not sem_uf_ano.empty:
                comp_uf = comp_uf.merge(
                    sem_uf_ano[["sigla_uf", "pct_antimicrobianos"]], on="sigla_uf", how="left"
                )
            else:
                comp_uf["pct_antimicrobianos"] = np.where(
                    comp_uf["dispensacoes"] > 0,
                    comp_uf["antimicrobianos"] * 100.0 / comp_uf["dispensacoes"],
                    np.nan,
                )
        comp_uf = comp_uf.sort_values("taxa_ativa", ascending=False)

        c_cmp1, c_cmp2 = st.columns([2, 3])
        with c_cmp1:
            fig_cmp = px.bar(
                comp_uf,
                x="sigla_uf",
                y="taxa_ativa",
                color="regiao",
                color_discrete_map=REGIAO_CORES,
                text=comp_uf["taxa_ativa"].round(0).astype(int),
                labels={"sigla_uf": "UF", "taxa_ativa": rotulo_taxa, "regiao": "Região"},
                title=f"Comparativo Direto: {rotulo_taxa}",
            )
            fig_cmp.update_traces(textposition="outside", marker=dict(cornerradius=4))
            fig_cmp.update_layout(height=320)
            st.plotly_chart(fig_cmp, use_container_width=True)
        with c_cmp2:
            st.dataframe(
                comp_uf[[
                    "sigla_uf", "regiao", "populacao", "taxa_ativa",
                    "pct_antimicrobianos", "renda_uf", "sem_instrucao_uf",
                ]],
                use_container_width=True,
                hide_index=True,
                column_config={
                    "sigla_uf": "UF",
                    "regiao": "Região",
                    "populacao": st.column_config.NumberColumn("População", format="%d"),
                    "taxa_ativa": st.column_config.NumberColumn(rotulo_taxa, format="%.1f"),
                    "pct_antimicrobianos": st.column_config.NumberColumn("% Antimicrob.", format="%.1f%%"),
                    "renda_uf": st.column_config.NumberColumn("Renda IBGE (R$)", format="%.0f"),
                    "sem_instrucao_uf": st.column_config.NumberColumn("% Adultos s/ estudo", format="%.1f%%"),
                },
            )
        st.markdown("---")

    # Mapa de calor coroplético per capita (por UF e por Município — malhas GeoJSON IBGE)
    st.markdown(f"#### 🗺️ Mapa de Calor Per Capita ({rotulo_taxa})")
    nivel_mapa_t1 = st.radio(
        "Granularidade do mapa coroplético:",
        options=["Estados (UF)", "Municípios (> 30 mil hab)"],
        horizontal=True,
        key="mapa_t1_nivel",
    )

    if nivel_mapa_t1 == "Estados (UF)":
        malha_t1 = carregar_malha("UF")
        if usar_sem_direto:
            col_sem_vol_mp = (
                "dispensacoes_total"
                if classe_global == "Todas as vendas"
                else "dispensacoes_antimicrobiano"
            )
            col_sem_taxa_mp = (
                "dispensacoes_por_100k_hab"
                if classe_global == "Todas as vendas"
                else "antimicrobianos_por_100k_hab"
            )
            base_uf_m = (
                sem_uf_ano[sem_uf_ano["regiao"].isin(regioes_sel)]
                .assign(
                    volume_ativo=lambda d: pd.to_numeric(d[col_sem_vol_mp], errors="coerce"),
                    taxa=lambda d: pd.to_numeric(d[col_sem_taxa_mp], errors="coerce") / 100.0,
                )
                .merge(df_uf_renda[["sigla_uf", "codigo_uf", "renda_uf"]], on="sigla_uf", how="left")
            )
            base_uf_m = base_uf_m[base_uf_m["populacao"].fillna(0) > 0].copy()
        else:
            base_uf_m = (
                df_pc_reg.groupby(["sigla_uf", "regiao"], as_index=False)
                .agg(volume_ativo=("volume_ativo", "sum"), populacao=("populacao", "sum"))
                .merge(df_uf_renda[["sigla_uf", "codigo_uf", "renda_uf"]], on="sigla_uf", how="left")
            )
            base_uf_m = base_uf_m[base_uf_m["populacao"] > 0].copy()
            base_uf_m["taxa"] = base_uf_m["volume_ativo"] * 1000.0 / base_uf_m["populacao"]
        if malha_t1 is None:
            st.info("Malhas do IBGE não encontradas em `data/geo`: rode `make malhas`.")
        elif base_uf_m["codigo_uf"].isna().all():
            st.info("Mapa indisponível no modo demonstração (sem código IBGE das UFs).")
        else:
            mp_t1 = base_uf_m.dropna(subset=["codigo_uf", "taxa"]).copy()
            mp_t1["codigo"] = mp_t1["codigo_uf"].astype(int).astype(str)
            mp_t1["texto"] = [
                f"<b>{r['sigla_uf']}</b> ({r['regiao']})<br>{r['taxa']:.1f} por 1.000 hab"
                f"<br>Volume ({rotulo_vol}): {fmt_int(r['volume_ativo'])}<br>População: {fmt_int(r['populacao'])}"
                for _, r in mp_t1.iterrows()
            ]
            lo, hi = np.nanpercentile(mp_t1["taxa"], [2, 98])
            sel_t1 = mp_t1["sigla_uf"].isin(ufs_destaque).values if ufs_destaque else None
            st.plotly_chart(
                figura_mapa(
                    malha_t1, mp_t1, "taxa", ESCALA_SEQUENCIAL,
                    dict(zmin=float(lo), zmax=float(hi)),
                    dict(title="Por 1k hab", thickness=14),
                    selecionado=sel_t1, altura=460,
                ),
                use_container_width=True,
                key="mapa_t1_uf",
            )
    else:
        malha_t1 = carregar_malha("municipio")
        base_mun_m = df_tab1.merge(df_mun_socio[["id_municipio", "codigo_ibge"]], on="id_municipio", how="left")
        base_mun_m = base_mun_m[
            (base_mun_m["populacao"].fillna(0) > POP_MIN_PER_CAPITA)
            & (base_mun_m["taxa_ativa"].fillna(0) >= MIN_TAXA_SUSPEITA)
        ].copy()
        if malha_t1 is None:
            st.info("Malhas do IBGE não encontradas em `data/geo`: rode `make malhas`.")
        elif base_mun_m["codigo_ibge"].isna().all():
            st.info("Mapa municipal indisponível no modo demonstração (sem código IBGE).")
        else:
            mp_t1 = base_mun_m.dropna(subset=["codigo_ibge", "taxa_ativa"]).copy()
            mp_t1["codigo"] = mp_t1["codigo_ibge"].astype(int).astype(str)
            mp_t1["texto"] = [
                f"<b>{r['nome_municipio']} ({r['sigla_uf']})</b><br>{r['taxa_ativa']:.1f} por 1.000 hab"
                f"<br>Volume ({rotulo_vol}): {fmt_int(r['volume_ativo'])}<br>População: {fmt_int(r['populacao'])}"
                for _, r in mp_t1.iterrows()
            ]
            ids_malha = [f["id"] for f in malha_t1["features"]]
            if uf_filtro != "TODAS":
                cod_uf = df_uf_renda.loc[df_uf_renda["sigla_uf"] == uf_filtro, "codigo_uf"]
                if len(cod_uf) and pd.notna(cod_uf.iloc[0]):
                    ids_malha = [i for i in ids_malha if i[:2] == str(int(cod_uf.iloc[0]))]
            elif len(regioes_sel) < len(regioes_disponiveis):
                cod_ufs_reg = (
                    df_uf_renda[df_uf_renda["regiao"].isin(regioes_sel)]["codigo_uf"]
                    .dropna().astype(int).astype(str).tolist()
                )
                ids_malha = [i for i in ids_malha if i[:2] in cod_ufs_reg]
            cinza_t1 = sorted(set(ids_malha) - set(mp_t1["codigo"]))
            lo, hi = np.nanpercentile(mp_t1["taxa_ativa"], [2, 98])
            st.plotly_chart(
                figura_mapa(
                    malha_t1, mp_t1, "taxa_ativa", ESCALA_SEQUENCIAL,
                    dict(zmin=float(lo), zmax=float(hi)),
                    dict(title="Por 1k hab", thickness=14),
                    cinza=cinza_t1, altura=480,
                ),
                use_container_width=True,
                key="mapa_t1_mun",
            )
            st.caption("Em cinza: municípios com até 30 mil habitantes, sem dado IBGE ou com envio suspeito ao SNGPC.")

    # Rankings Top 10 absoluto vs per capita
    col1, col2 = st.columns(2)
    with col1:
        st.markdown(f"**Top 10 Municípios — {rotulo_vol} (volume absoluto)**")
        top_abs = df_tab1.sort_values(by="volume_ativo", ascending=False).head(10)
        fig_abs = px.bar(
            top_abs,
            x="volume_ativo",
            y="nome_municipio",
            orientation="h",
            color="sigla_uf",
            hover_data={"populacao": ":,.0f", "taxa_ativa": ":.1f"},
            labels={"volume_ativo": rotulo_vol, "nome_municipio": "Município", "sigla_uf": "UF"},
        )
        fig_abs.update_layout(yaxis={"autorange": "reversed"}, height=350)
        st.plotly_chart(fig_abs, use_container_width=True)

    with col2:
        st.markdown(f"**Top 10 Municípios — {rotulo_taxa}**")
        base_pc = df_tab1[
            (df_tab1["populacao"].fillna(0) > POP_MIN_PER_CAPITA)
            & (df_tab1["taxa_ativa"].fillna(0) >= MIN_TAXA_SUSPEITA)
        ]
        top_pc = base_pc.sort_values(by="taxa_ativa", ascending=False).head(10)
        fig_pc = px.bar(
            top_pc,
            x="taxa_ativa",
            y="nome_municipio",
            orientation="h",
            color="taxa_ativa",
            color_continuous_scale="Viridis",
            hover_data={"sigla_uf": True, "populacao": ":,.0f"},
            labels={"taxa_ativa": rotulo_taxa, "nome_municipio": "Município"},
        )
        fig_pc.update_layout(yaxis={"autorange": "reversed"}, height=350, coloraxis_showscale=False)
        st.plotly_chart(fig_pc, use_container_width=True)

    with st.expander("Ver detalhes: tabela completa dos municípios"):
        st.dataframe(
            df_tab1.sort_values(by="volume_ativo", ascending=False)[
                ["nome_municipio", "sigla_uf", "regiao", "populacao", "volume_ativo", "taxa_ativa"]
            ],
            use_container_width=True,
            hide_index=True,
            column_config={
                "nome_municipio": "Município",
                "sigla_uf": "UF",
                "regiao": "Região",
                "populacao": st.column_config.NumberColumn("População", format="%d"),
                "volume_ativo": st.column_config.NumberColumn(rotulo_vol, format="%d"),
                "taxa_ativa": st.column_config.NumberColumn(rotulo_taxa, format="%.1f"),
            },
        )


# =============================================================================
# ABA 2: Renda e consumo (Dispersão per capita × renda/PIB + Mapa divergente)
# =============================================================================
with tab2:
    st.subheader("A renda explica onde se compra mais remédio?")
    if is_mock1 or is_mock2:
        aviso_demonstracao(err2 or err1)

    col_n, col_i = st.columns(2)
    nivel = col_n.radio("Comparar", ["Municípios", "Estados"], horizontal=True, key="t2_nivel")
    nome_ind = col_i.radio("Medir a riqueza pela", list(INDICADORES), horizontal=True, key="t2_ind")
    ind = INDICADORES[nome_ind]
    curto = "renda" if ind == "renda_pc" else "PIB"
    art = ARTIGOS[curto]
    alvo = "disp_mil"
    aviso_filtro("Nos estados, todos os da região aparecem e os selecionados ganham contorno amarelo." if nivel == "Estados" else "")

    base = df_pc_reg.merge(
        df_mun_socio.drop(columns=[c for c in ("regiao",) if c in df_pc_reg.columns], errors="ignore"),
        on="id_municipio",
        how="left",
    )
    base = base[base["populacao"].fillna(0) > 0].copy()
    base["pib_reais"] = pd.to_numeric(base["pib_mil_reais"], errors="coerce") * 1000.0
    base["disp_mil"] = base["volume_ativo"] * 1000.0 / base["populacao"]
    base["pib_pc"] = base["pib_reais"] / base["populacao"]
    base["renda_pc"] = pd.to_numeric(base["renda_media_per_capita"], errors="coerce")

    if nivel == "Municípios":
        dados = base[base["populacao"] > POP_MIN_PER_CAPITA].copy()
        if uf_filtro != "TODAS":
            dados = dados[dados["sigla_uf"] == uf_filtro]
        rotulo = "nome_municipio"
    else:
        base["pop_com_pib"] = base["populacao"].where(base["pib_reais"].notna(), 0)
        dados = base.groupby(["sigla_uf", "regiao"], as_index=False).agg(
            volume_ativo=("volume_ativo", "sum"),
            populacao=("populacao", "sum"),
            pib_reais=("pib_reais", "sum"),
            pop_com_pib=("pop_com_pib", "sum"),
        )
        dados["disp_mil"] = dados["volume_ativo"] * 1000.0 / dados["populacao"]
        dados["pib_pc"] = dados["pib_reais"] / dados["pop_com_pib"].where(dados["pop_com_pib"] > 0)
        dados = dados.merge(df_uf_renda.drop(columns=["regiao"], errors="ignore"), on="sigla_uf", how="left")
        dados["renda_pc"] = pd.to_numeric(dados["renda_uf"], errors="coerce")
        rotulo = "sigla_uf"

    def correlacao_t2(col: str) -> float:
        d = dados.dropna(subset=[col, alvo])
        d = d[d[col] > 0]
        return spearman(d[col], d[alvo]) if len(d) >= 3 else float("nan")

    r_renda, r_pib = correlacao_t2("renda_pc"), correlacao_t2("pib_pc")
    dados = dados.dropna(subset=[ind, alvo])
    dados = dados[dados[ind] > 0].copy()

    if len(dados) < 3:
        st.info(
            f"Poucos {nivel.lower()} com dado do IBGE {NO_RECORTE} para comparar. "
            "Escolha outro estado/região ou compare por estados."
        )
    else:
        inclinacao, intercepto = np.polyfit(np.log10(dados[ind]), dados[alvo], 1)
        dados["esperado"] = intercepto + inclinacao * np.log10(dados[ind])
        dados["desvio"] = (dados[alvo] / dados["esperado"].where(dados["esperado"] > 0) - 1) * 100.0
        dados["nome"] = dados[rotulo] + ("" if nivel == "Estados" else " (" + dados["sigla_uf"] + ")")
        dados["falha_envio"] = dados[alvo] < MIN_TAXA_SUSPEITA
        confiaveis = dados[~dados["falha_envio"]]
        if confiaveis.empty:
            confiaveis = dados

        r_sel = r_renda if ind == "renda_pc" else r_pib
        onde = f"Entre os municípios {DO_RECORTE}" if nivel == "Municípios" else f"Entre os estados {DO_RECORTE}"
        if pd.notna(r_sel) and r_sel >= 0.4:
            resposta = f"**Sim.** {onde}, onde {art['a']} é maior se compra mais remédio por pessoa."
        elif pd.notna(r_sel) and r_sel >= 0.2:
            resposta = f"**Em parte.** {onde}, {art['a']} acompanha o consumo, mas de forma fraca."
        else:
            resposta = f"**Não neste recorte.** {onde}, {art['a']} quase não acompanha o consumo."
        st.markdown(
            resposta + " A renda das famílias explica mais que o PIB, porque o SNGPC só registra "
            "compra em farmácia privada, que alguém paga."
        )

        mais = confiaveis.loc[confiaveis["desvio"].idxmax()]
        menos = confiaveis.loc[confiaveis["desvio"].idxmin()]
        k1, k2, k3, k4 = st.columns(4)
        k1.metric(
            "Relação com a renda",
            num(r_renda),
            leitura_correlacao(r_renda).split(":")[0],
            delta_color="off",
            help="Correlação de Spearman: 0 = nenhuma relação, 1 = relação perfeita.",
        )
        k2.metric("Relação com o PIB", num(r_pib), leitura_correlacao(r_pib).split(":")[0], delta_color="off")
        k3.metric(f"Mais acima do esperado {art['pela']}", mais["nome"], texto_pct(mais["desvio"], "do esperado"), delta_color="off")
        k4.metric(f"Mais abaixo do esperado {art['pela']}", menos["nome"], texto_pct(menos["desvio"], "do esperado"), delta_color="off")

        st.markdown(f"#### 1. Consumo ({rotulo_taxa}) × {curto}")
        destaque = nivel == "Estados" and bool(ufs_destaque)
        if destaque:
            dados["selecao"] = dados["sigla_uf"].isin(ufs_destaque).map({True: "Selecionada", False: "Demais"})
        fig_socio = scatter_com_tendencia(
            dados,
            x=ind,
            y=alvo,
            color="regiao",
            category_orders={"regiao": ORDEM_REGIAO},
            color_discrete_map=REGIAO_CORES,
            symbol="selecao" if destaque else None,
            text="sigla_uf" if nivel == "Estados" else None,
            hover_name="nome",
            hover_data={"populacao": ":,.0f", "regiao": False},
            log_x=True,
            trendline_scope="overall",
            trendline_options=dict(log_x=True),
            labels={
                ind: f"{nome_ind} por pessoa (R$)",
                alvo: rotulo_taxa,
                "regiao": "Região",
                "populacao": "População",
                "selecao": "UF",
            },
        )
        fig_socio.update_traces(textposition="top center", selector=dict(mode="markers+text"))
        fig_socio.update_layout(height=430, legend=dict(orientation="h", y=1.1, x=0))
        st.plotly_chart(fig_socio, use_container_width=True)
        st.caption(
            f"Cada ponto é {'um município com mais de ' + str(POP_MIN_PER_CAPITA // 1000) + ' mil habitantes' if nivel == 'Municípios' else 'um estado'}. "
            f"A linha mostra o consumo **esperado** para cada nível de {curto}: pontos acima consomem mais do que {art['a']} explica; abaixo, menos."
        )

        st.markdown(f"#### 2. Onde o consumo foge do esperado {art['pela']}")
        st.markdown(
            f":red[**Vermelho**] = consome **mais** do que {art['a']} explica (candidato a investigar excesso); "
            f":blue[**azul**] = consome **menos** (pode ser falta de acesso, ou o SUS atendendo onde o SNGPC não vê)."
        )
        malha = carregar_malha("UF" if nivel == "Estados" else "municipio")
        cod_col = "codigo_uf" if nivel == "Estados" else "codigo_ibge"
        if malha is None:
            st.info("Malhas do IBGE não encontradas em `data/geo`: rode `make malhas`.")
        elif cod_col not in dados or dados[cod_col].isna().all():
            st.info("Mapa indisponível no modo demonstração (sem código IBGE).")
        else:
            mapa = confiaveis.dropna(subset=[cod_col, "desvio"]).copy()
            mapa["codigo"] = mapa[cod_col].astype(int).astype(str)
            mapa["texto"] = [
                f"<b>{r['nome']}</b><br><b>{texto_pct(r['desvio'], 'do esperado')}</b>"
                f"<br>Consumo: {r[alvo]:.0f} por 1.000 hab (esperado: {r['esperado']:.0f})"
                f"<br>{nome_ind}: R$ {fmt_int(r[ind])}<br>População: {fmt_int(r['populacao'])}"
                for _, r in mapa.iterrows()
            ]
            lim = float(np.nanpercentile(mapa["desvio"].abs(), 95)) or 1.0
            cinza, sel = None, None
            if nivel == "Municípios":
                ids = [f["id"] for f in malha["features"]]
                if uf_filtro != "TODAS":
                    cod_uf = df_uf_renda.loc[df_uf_renda["sigla_uf"] == uf_filtro, "codigo_uf"]
                    if len(cod_uf) and pd.notna(cod_uf.iloc[0]):
                        ids = [i for i in ids if i[:2] == str(int(cod_uf.iloc[0]))]
                elif len(regioes_sel) < len(regioes_disponiveis):
                    cod_ufs_reg = (
                        df_uf_renda[df_uf_renda["regiao"].isin(regioes_sel)]["codigo_uf"]
                        .dropna().astype(int).astype(str).tolist()
                    )
                    ids = [i for i in ids if i[:2] in cod_ufs_reg]
                cinza = sorted(set(ids) - set(mapa["codigo"]))
            else:
                sel = mapa["sigla_uf"].isin(ufs_destaque).values if ufs_destaque else None
            st.plotly_chart(
                figura_mapa(
                    malha, mapa, "desvio", ESCALA_DIVERGENTE,
                    dict(zmin=-lim, zmax=lim, zmid=0),
                    barra_em_palavras(lim, "do esperado"),
                    cinza=cinza, selecionado=sel,
                ),
                use_container_width=True,
                key="mapa_t2_desvio",
            )

            with st.expander(f"Ver detalhes: mapas do consumo e {art['da']} lado a lado"):
                c_a, c_b = st.columns(2)
                for coluna, col_v, titulo, esc in [
                    (c_a, alvo, f"Consumo ({rotulo_taxa})", ESCALA_SEQUENCIAL),
                    (c_b, ind, f"{nome_ind} por pessoa (R$)", ESCALA_SEQUENCIAL_2),
                ]:
                    lo, hi = np.nanpercentile(mapa[col_v], [2, 98])
                    with coluna:
                        st.markdown(f"**{titulo}**")
                        st.plotly_chart(
                            figura_mapa(
                                malha, mapa, col_v, esc,
                                dict(zmin=float(lo), zmax=float(hi)),
                                dict(thickness=12), cinza=cinza, selecionado=sel, altura=420,
                            ),
                            use_container_width=True,
                            key=f"mapa_t2_lado_{col_v}",
                        )

        with st.expander(f"Ver detalhes: os {nivel.lower()} que mais fogem do esperado"):
            colunas = ["nome", "populacao", ind, alvo, "esperado", "desvio"]
            config = {
                "nome": "Município" if nivel == "Municípios" else "Estado",
                "populacao": st.column_config.NumberColumn("População", format="%d"),
                ind: st.column_config.NumberColumn(f"{nome_ind} (R$)", format="%.0f"),
                alvo: st.column_config.NumberColumn(rotulo_taxa, format="%.0f"),
                "esperado": st.column_config.NumberColumn("Esperado / 1.000 hab", format="%.0f"),
                "desvio": st.column_config.NumberColumn("% vs. esperado", format="%+.0f%%"),
            }
            c_a, c_b = st.columns(2)
            c_a.markdown("**Mais acima do esperado**")
            c_a.dataframe(confiaveis.sort_values("desvio", ascending=False).head(10)[colunas], hide_index=True, use_container_width=True, column_config=config)
            c_b.markdown("**Mais abaixo do esperado**")
            c_b.dataframe(confiaveis.sort_values("desvio").head(10)[colunas], hide_index=True, use_container_width=True, column_config=config)

        suspeitos = dados[dados["falha_envio"]]
        if len(suspeitos):
            with st.expander(f"Ver detalhes: {len(suspeitos)} municípios com dado suspeito (fora dos rankings)"):
                st.markdown(
                    f"Menos de {MIN_TAXA_SUSPEITA:.1f} por 1.000 habitantes no ano inteiro. O mais provável é falha "
                    "de envio ao SNGPC, e não consumo baixo. Continuam na correlação e ficam cinza no mapa."
                )
                st.dataframe(
                    suspeitos.sort_values(alvo)[["nome", "populacao", "volume_ativo", alvo]],
                    hide_index=True,
                    use_container_width=True,
                    column_config={
                        "nome": "Município",
                        "populacao": st.column_config.NumberColumn("População", format="%d"),
                        "volume_ativo": st.column_config.NumberColumn(rotulo_vol, format="%d"),
                        alvo: st.column_config.NumberColumn("Por 1.000 hab", format="%.1f"),
                    },
                )

        with st.expander("Ver detalhes: metodologia e variáveis testadas (renda, PIB, saneamento e clima)"):
            r_p = dados[ind].apply(math.log10).corr(dados[alvo])
            st.markdown(
                f"- Regressão sobre o log10 {art['da']}: `esperado = {intercepto:,.1f} + {inclinacao:,.1f} × log10({curto})`. "
                f"Spearman: {num(r_sel)}; Pearson com log10: {num(r_p)}.\n"
                "- **Por que saneamento e temperatura não estão aqui:** conforme medido em `docs/CORRELACOES.md`, "
                "saneamento (Censo 2022) acompanha a renda (0,61) e perde poder explicativo ao descontar a renda (0,10); "
                "já a temperatura do INMET não explicou a variação de 2020 (ano distorcido pelo isolamento da pandemia)."
            )


# Carga compartilhada de perfil etário (usada nas Abas 3 e 5)
df_idade, df_pop_faixa, df_mun_idade, fonte_etaria, is_mock_idade, err_idade = carregar_perfil_etario(
    engine,
    engine_restrito,
    usar_apenas_agregado=usando_role_restrito,
)
if is_mock1 or is_mock_idade or df_idade is None:
    df_idade, df_pop_faixa, df_mun_idade = mock_perfil_etario(df_per_capita)


# =============================================================================
# ABA 3: O que explica cada tipo de remédio? (Renda vs Idade vs Escolaridade)
# =============================================================================
with tab3:
    st.subheader("O que explica cada tipo de remédio?")
    if is_mock1 or is_mock2 or is_mock_idade:
        aviso_demonstracao(err2 or err_idade or err1)
    aviso_filtro()

    eh_disp = "Dispensações" in metrica_global
    col_anti = "antimicrobianos" if eh_disp else "embalagens_antimicrobianos"
    col_p344 = "portaria_344" if eh_disp else "embalagens_portaria_344"
    unid_lbl = "dispensações" if eh_disp else "embalagens"

    nivel3 = st.radio("Comparar", ["Municípios", "Estados"], horizontal=True, key="nivel_motor")

    base3 = df_pc_reg.merge(
        df_mun_socio.drop(columns=[c for c in ("regiao",) if c in df_pc_reg.columns], errors="ignore"),
        on="id_municipio",
        how="left",
    )
    base3 = base3[base3["populacao"].fillna(0) > 0].copy()
    for c in ["renda_media_per_capita", "pct_sem_instrucao", "pct_superior", "pib_mil_reais"]:
        base3[c] = pd.to_numeric(base3[c], errors="coerce")

    if nivel3 == "Municípios":
        motor = base3.merge(df_mun_idade, on="id_municipio", how="left")
        motor = motor[motor["populacao"] > POP_MIN_PER_CAPITA].copy()
        motor["pct_60_mais"] = pd.to_numeric(motor["pct_60_mais"], errors="coerce")
        motor["renda_pc"] = motor["renda_media_per_capita"]
        motor["disp_mil"] = motor["dispensacoes"] * 1000.0 / motor["populacao"]
        motor = motor[motor["disp_mil"] >= MIN_VENDAS_POR_MIL]
        motor["nome"] = motor["nome_municipio"] + " (" + motor["sigla_uf"] + ")"
        motor["codigo"] = motor["codigo_ibge"]
    else:
        motor = base3.groupby(["sigla_uf", "regiao"], as_index=False)[
            [col_anti, col_p344, "dispensacoes", "populacao", "pib_mil_reais"]
        ].sum()
        motor = motor.merge(df_uf_renda.drop(columns=["regiao"], errors="ignore"), on="sigla_uf", how="left")
        idosos = df_pop_faixa.assign(idoso=df_pop_faixa["faixa"].isin(["60-69", "70-79", "80+"]))
        pct60 = (
            idosos[idosos["idoso"]].groupby("sigla_uf")["populacao"].sum()
            / idosos.groupby("sigla_uf")["populacao"].sum() * 100.0
        ).rename("pct_60_mais")
        motor = motor.merge(pct60, on="sigla_uf", how="left")
        motor["renda_pc"] = pd.to_numeric(motor["renda_uf"], errors="coerce")
        motor["pib_pc"] = motor["pib_mil_reais"] * 1000.0 / motor["populacao"]
        motor["pct_sem_instrucao"] = pd.to_numeric(motor["sem_instrucao_uf"], errors="coerce")
        motor["pct_superior"] = pd.to_numeric(motor["superior_uf"], errors="coerce")
        motor["disp_mil"] = motor["dispensacoes"] * 1000.0 / motor["populacao"]
        motor["nome"] = motor["sigla_uf"]
        motor["codigo"] = motor["codigo_uf"]

    motor["anti_mil"] = motor[col_anti] * 1000.0 / motor["populacao"]
    motor["p344_mil"] = motor[col_p344] * 1000.0 / motor["populacao"]
    motor = motor.dropna(subset=["renda_pc", "pct_60_mais", "pct_sem_instrucao"])
    motor = motor[motor["renda_pc"] > 0].copy()

    recorte, em_uf = motor, False
    if nivel3 == "Estados":
        onde3 = f"Entre os estados {DO_RECORTE}"
    else:
        if uf_filtro != "TODAS":
            no_uf = motor[motor["sigla_uf"] == uf_filtro]
            if len(no_uf) >= MIN_MUNICIPIOS_RECORTE:
                recorte, em_uf = no_uf, True
            else:
                st.markdown(
                    f"📍 {uf_filtro} tem {len(no_uf)} municípios com mais de {POP_MIN_PER_CAPITA // 1000} mil "
                    "habitantes, poucos para separar renda, idade e escolaridade ao mesmo tempo: mostrando "
                    f"**{desc_recorte}**. Para isolar o estado, use **Comparar: Estados**."
                )
        onde3 = f"Entre os municípios de {uf_filtro}" if em_uf else f"Entre os municípios {DO_RECORTE}"

    if len(recorte) < 10:
        st.info("Poucos locais com renda, idade e escolaridade para comparar.")
    else:
        r_mod = {tipo: [correlacao_multipla(recorte, tipo, xs) for _, xs in MODELOS_MOTOR] for tipo in TIPOS_MOTOR}
        ra, rp = r_mod["anti_mil"], r_mod["p344_mil"]

        nivel_r = lambda v: leitura_correlacao(v).split(":")[0].replace("Correlação ", "")
        renda_segue_anti = pd.notna(ra[0]) and pd.notna(rp[0]) and ra[0] >= 0.4 and ra[0] - rp[0] >= 0.15
        populacao_segue_p344 = pd.notna(rp[2]) and pd.notna(rp[0]) and rp[2] - rp[0] >= 0.1
        if renda_segue_anti and populacao_segue_p344:
            titulo3 = "Antibiótico segue o dinheiro; psicotrópico segue quem é a população."
        elif populacao_segue_p344:
            titulo3 = "Psicotrópico segue quem é a população."
        else:
            titulo3 = "Neste recorte, os dois tipos de remédio se parecem."
        frase3 = (
            f"**{titulo3}** {onde3} ({unid_lbl}), a renda acompanha a venda de antimicrobianos em {num(ra[0])} "
            f"({nivel_r(ra[0])}) e a de psicotrópicos em {num(rp[0])} ({nivel_r(rp[0])})."
        )
        if populacao_segue_p344:
            frase3 += (
                f" Para os psicotrópicos, somar a idade e a escolaridade dos moradores leva a **{num(rp[2])}**: "
                "com a mesma renda, onde há mais adultos sem estudo se vende mais calmante e antidepressivo."
            )
        st.markdown(frase3)

        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Antimicrobianos: só a renda", num(ra[0]), nivel_r(ra[0]), delta_color="off")
        k2.metric("Psicotrópicos: só a renda", num(rp[0]), nivel_r(rp[0]), delta_color="off")
        k3.metric(
            "Psicotrópicos: renda + idade + escolaridade",
            num(rp[2]),
            f"+{num(rp[2] - rp[0])} sobre só a renda" if pd.notna(rp[2]) and pd.notna(rp[0]) else None,
            delta_color="off",
        )

        st.markdown("#### 1. Quanto cada fator explica")
        barras = pd.DataFrame(
            [(TIPOS_MOTOR[t], nome, v) for t in TIPOS_MOTOR for (nome, _), v in zip(MODELOS_MOTOR, r_mod[t])],
            columns=["tipo", "modelo", "r"],
        )
        fig_mod = px.bar(
            barras,
            x="modelo",
            y="r",
            color="tipo",
            barmode="group",
            text=barras["r"].map(num),
            color_discrete_map={TIPOS_MOTOR["anti_mil"]: COR_1, TIPOS_MOTOR["p344_mil"]: COR_2},
            labels={"modelo": "", "r": "Quanto explica (0 a 1)", "tipo": ""},
        )
        fig_mod.update_traces(textposition="outside", marker=dict(cornerradius=4), cliponaxis=False)
        fig_mod.update_layout(height=380, yaxis=dict(range=[0, 1.05]), bargap=0.3, legend=dict(orientation="h", y=1.15, x=0))
        st.plotly_chart(fig_mod, use_container_width=True, key="motor_barras")

        if nivel3 == "Municípios":
            q = recorte.copy()
            q["faixa_renda"] = pd.qcut(q["renda_pc"].rank(method="first"), 4, labels=False)
            q["pos_instr"] = q.groupby("faixa_renda")["pct_sem_instrucao"].rank(pct=True)
            q["grupo"] = np.select([q["pos_instr"] <= 1 / 3, q["pos_instr"] > 2 / 3], GRUPOS_INSTRUCAO, "meio")
            renda_faixa = q.groupby("faixa_renda")["renda_pc"].median()
            comp = (
                q[q["grupo"] != "meio"]
                .groupby(["faixa_renda", "grupo"], as_index=False)
                .agg(p344=("p344_mil", "median"), n=("p344_mil", "size"))
            )
            comp["faixa"] = comp["faixa_renda"].map(
                lambda f: f"{FAIXAS_RENDA[f]}<br>renda típica R$ {fmt_int(renda_faixa[f])}"
            )
            piv = comp.pivot(index="faixa_renda", columns="grupo", values="p344")
            razao = (piv[GRUPOS_INSTRUCAO[1]] / piv[GRUPOS_INSTRUCAO[0]]).mean() if piv.shape[1] == 2 else float("nan")
            k4.metric("Mesma renda, mais adultos sem estudo", f"{num(razao, 1)}×", "psicotrópicos / 1k hab (mediana)", delta_color="off")

            st.markdown("#### 2. Mesma renda, escolaridade diferente")
            ordem_faixas = [comp.loc[comp["faixa_renda"] == f, "faixa"].iloc[0] for f in sorted(comp["faixa_renda"].unique())]
            fig_q = px.bar(
                comp,
                x="faixa",
                y="p344",
                color="grupo",
                barmode="group",
                text=comp["p344"].round(0).astype(int),
                category_orders={"grupo": GRUPOS_INSTRUCAO, "faixa": ordem_faixas},
                color_discrete_map={GRUPOS_INSTRUCAO[0]: "#84b9f3", GRUPOS_INSTRUCAO[1]: "#0f4a96"},
                hover_data={"n": True, "faixa": False},
                labels={"faixa": "Faixa de renda dos municípios", "p344": f"Psicotrópicos ({unid_lbl}) / 1.000 hab", "grupo": "", "n": "Municípios"},
            )
            fig_q.update_traces(textposition="outside", marker=dict(cornerradius=4), cliponaxis=False)
            fig_q.update_layout(height=400, bargap=0.25, legend=dict(orientation="h", y=1.15, x=0))
            st.plotly_chart(fig_q, use_container_width=True, key="motor_faixas")
        else:
            r_par = spearman_parcial(recorte["p344_mil"], recorte["pct_sem_instrucao"], recorte["renda_pc"])
            k4.metric("Escolaridade × psicotrópicos, descontando renda", num(r_par), nivel_r(r_par), delta_color="off")

            st.markdown("#### 2. Estados: adultos sem estudo × psicotrópicos")
            est = recorte.copy()
            est["renda_grupo"] = pd.qcut(est["renda_pc"].rank(method="first"), 3, labels=["Renda baixa", "Renda média", "Renda alta"])
            fig_est = px.scatter(
                est,
                x="pct_sem_instrucao",
                y="p344_mil",
                color="renda_grupo",
                text="sigla_uf",
                category_orders={"renda_grupo": ["Renda baixa", "Renda média", "Renda alta"]},
                color_discrete_sequence=[COR_1, COR_2, COR_3],
                hover_data={"renda_pc": ":,.0f", "pct_60_mais": ":.1f", "renda_grupo": False, "sigla_uf": False},
                labels={
                    "pct_sem_instrucao": "% dos adultos (25+) sem instrução ou fundamental incompleto",
                    "p344_mil": f"Psicotrópicos ({unid_lbl}) por 1.000 hab",
                    "renda_grupo": "Renda (terços)",
                    "renda_pc": "Renda por pessoa (R$)",
                    "pct_60_mais": "% com 60+ anos",
                },
            )
            fig_est.update_traces(textposition="top center", marker=dict(size=12, line=dict(width=1, color="white")))
            if ufs_destaque:
                for tr in fig_est.data:
                    sel_m = [s in ufs_destaque for s in tr.text]
                    tr.marker.line = dict(
                        width=[3 if s else 1 for s in sel_m],
                        color=[COR_DESTAQUE if s else "white" for s in sel_m],
                    )
            fig_est.update_layout(height=450, legend=dict(orientation="h", y=1.1, x=0))
            st.plotly_chart(fig_est, use_container_width=True, key="motor_estados")

        st.markdown("#### 3. Onde se compra mais psicotrópico do que a renda explica")
        mp3 = recorte.copy()
        b_p, a_p = np.polyfit(np.log10(mp3["renda_pc"]), mp3["p344_mil"], 1)
        mp3["esperado"] = a_p + b_p * np.log10(mp3["renda_pc"])
        mp3["desvio"] = (mp3["p344_mil"] / mp3["esperado"].where(mp3["esperado"] > 0) - 1) * 100.0
        malha3 = carregar_malha("municipio" if nivel3 == "Municípios" else "UF")
        if malha3 is None:
            st.info("Malhas do IBGE não encontradas em `data/geo`: rode `make malhas`.")
        elif mp3["codigo"].isna().all():
            st.info("Mapa indisponível no modo demonstração (sem código IBGE).")
        else:
            mp3 = mp3.dropna(subset=["codigo", "desvio"]).copy()
            mp3["codigo"] = mp3["codigo"].astype(int).astype(str)
            mp3["texto"] = [
                f"<b>{x['nome']}</b><br><b>{texto_pct(x['desvio'], 'do esperado')}</b>"
                f"<br>Psicotrópicos: {x['p344_mil']:.0f} por 1.000 hab (esperado: {x['esperado']:.0f})"
                f"<br>Adultos sem estudo: {x['pct_sem_instrucao']:.0f}%<br>Renda: R$ {fmt_int(x['renda_pc'])}"
                for _, x in mp3.iterrows()
            ]
            cinza3, sel3 = None, None
            if nivel3 == "Municípios":
                ids3 = [f["id"] for f in malha3["features"]]
                if em_uf:
                    cod_uf3 = df_uf_renda.loc[df_uf_renda["sigla_uf"] == uf_filtro, "codigo_uf"]
                    if len(cod_uf3) and pd.notna(cod_uf3.iloc[0]):
                        ids3 = [i for i in ids3 if i[:2] == str(int(cod_uf3.iloc[0]))]
                cinza3 = sorted(set(ids3) - set(mp3["codigo"]))
            else:
                sel3 = mp3["sigla_uf"].isin(ufs_destaque).values if ufs_destaque else None
            lim3 = float(np.nanpercentile(mp3["desvio"].abs(), 95)) or 1.0
            st.plotly_chart(
                figura_mapa(
                    malha3, mp3, "desvio", ESCALA_DIVERGENTE,
                    dict(zmin=-lim3, zmax=lim3, zmid=0),
                    barra_em_palavras(lim3, "do esperado"),
                    cinza=cinza3, selecionado=sel3,
                ),
                use_container_width=True,
                key="mapa_p344",
            )

            b_e, a_e = np.polyfit(np.log10(mp3["renda_pc"]), mp3["pct_sem_instrucao"], 1)
            esc = mp3.assign(esperado_instr=a_e + b_e * np.log10(mp3["renda_pc"]))
            esc["desvio_instr"] = (esc["pct_sem_instrucao"] / esc["esperado_instr"].where(esc["esperado_instr"] > 0) - 1) * 100.0
            esc["texto"] = [
                f"<b>{x['nome']}</b><br><b>{texto_pct(x['desvio_instr'], 'do esperado')}</b>"
                f"<br>Adultos sem estudo: {x['pct_sem_instrucao']:.0f}% (esperado: {x['esperado_instr']:.0f}%)"
                for _, x in esc.iterrows()
            ]
            lim_e = float(np.nanpercentile(esc["desvio_instr"].abs(), 95)) or 1.0
            r_mapas = spearman(esc["desvio"], esc["desvio_instr"])
            with st.expander("Ver detalhes: o mapa ao lado do mapa da escolaridade"):
                c_a, c_b = st.columns(2)
                with c_a:
                    st.markdown("**Psicotrópicos além do esperado para a renda**")
                    st.plotly_chart(
                        figura_mapa(malha3, mp3, "desvio", ESCALA_DIVERGENTE, dict(zmin=-lim3, zmax=lim3, zmid=0),
                                    barra_em_palavras(lim3, "do esperado"), cinza=cinza3, selecionado=sel3, altura=420),
                        use_container_width=True, key="mapa_p344_lado",
                    )
                with c_b:
                    st.markdown("**Adultos sem estudo além do esperado para a renda**")
                    st.plotly_chart(
                        figura_mapa(malha3, esc, "desvio_instr", ESCALA_DIVERGENTE, dict(zmin=-lim_e, zmax=lim_e, zmid=0),
                                    barra_em_palavras(lim_e, "do esperado"), cinza=cinza3, selecionado=sel3, altura=420),
                        use_container_width=True, key="mapa_escolaridade",
                    )
                st.caption(f"Correlação entre os dois mapas: {num(r_mapas)} ({nivel_r(r_mapas)}).")

        with st.expander("Ver detalhes: cada classe de psicotrópico (Portaria 344)"):
            df_classes, _fonte_cl, err_classes = carregar_portaria344_classes(engine)
            if df_classes is None:
                st.info(f"Tabela por classe indisponível ({err_classes}).")
            else:
                chave = "id_municipio" if nivel3 == "Municípios" else "sigla_uf"
                if nivel3 == "Estados":
                    df_classes = (
                        df_classes.merge(df_per_capita[["id_municipio", "sigla_uf"]], on="id_municipio")
                        .groupby(["sigla_uf", "classe"], as_index=False)["vendas"].sum()
                    )
                cl = df_classes.pivot_table(index=chave, columns="classe", values="vendas", aggfunc="sum", fill_value=0)
                base_cl = recorte[[chave, "populacao", "renda_pc", "pct_60_mais", "pct_sem_instrucao"]].merge(
                    cl, left_on=chave, right_index=True, how="inner"
                )
                total_cl = base_cl[cl.columns].sum().sum()
                linhas = []
                for classe in cl.columns:
                    base_cl["_y"] = base_cl[classe] * 1000.0 / base_cl["populacao"]
                    linhas.append((
                        classe, base_cl[classe].sum(), 100 * base_cl[classe].sum() / total_cl,
                        base_cl[classe].sum() * 1000 / base_cl["populacao"].sum(),
                        correlacao_multipla(base_cl, "_y", MODELOS_MOTOR[0][1]),
                        correlacao_multipla(base_cl, "_y", MODELOS_MOTOR[2][1]),
                    ))
                tab_cl = pd.DataFrame(linhas, columns=["classe", "vendas", "pct", "por_mil", "r_renda", "r_todos"])
                st.dataframe(
                    tab_cl.sort_values("vendas", ascending=False),
                    hide_index=True,
                    use_container_width=True,
                    column_config={
                        "classe": "Classe",
                        "vendas": st.column_config.NumberColumn("Vendas", format="%d"),
                        "pct": st.column_config.NumberColumn("% dos psicotrópicos", format="%.0f%%"),
                        "por_mil": st.column_config.NumberColumn("Por 1.000 hab", format="%.0f"),
                        "r_renda": st.column_config.NumberColumn("Só a renda", format="%.2f"),
                        "r_todos": st.column_config.NumberColumn("Renda + idade + escolaridade", format="%.2f"),
                    },
                )

        # Matriz de correlação estadual (Spearman, sem clima)
        df_ev_mat, _f_ev_m, is_mock_ev_m, _err_ev_m = carregar_evolucao_mensal(engine)
        df_cid_mat, _f_cid_m, is_mock_cid_m, _err_cid_m = carregar_dados_clinicos(
            engine_restrito, usar_apenas_agregado=usando_role_restrito
        )
        with st.expander("Ver detalhes: matriz de correlação estadual multi-base (Spearman, sem clima)"):
            st.caption(
                "Cruza indicadores estaduais das bases auxiliares (IBGE Renda, PIB, Escolaridade, Idade 60+ e CID-10) "
                "com as métricas de dispensação e volatilidade mensal (CV%). O clima do INMET fica fora conforme `docs/CORRELACOES.md`."
            )
            uf_consol = (
                df_per_capita.merge(df_mun_socio[["id_municipio", "pib_mil_reais"]], on="id_municipio", how="left")
                .groupby(["sigla_uf", "regiao"], as_index=False)
                .agg(
                    dispensacoes=("dispensacoes", "sum"),
                    antimicrobianos=("antimicrobianos", "sum"),
                    portaria_344=("portaria_344", "sum"),
                    populacao=("populacao", "sum"),
                    pib_mil_reais=("pib_mil_reais", "sum"),
                )
                .merge(df_uf_renda[["sigla_uf", "renda_uf", "sem_instrucao_uf", "superior_uf"]], on="sigla_uf", how="left")
            )
            uf_consol["disp_mil"] = uf_consol["dispensacoes"] * 1000.0 / uf_consol["populacao"]
            uf_consol["anti_mil"] = uf_consol["antimicrobianos"] * 1000.0 / uf_consol["populacao"]
            uf_consol["p344_mil"] = uf_consol["portaria_344"] * 1000.0 / uf_consol["populacao"]
            uf_consol["renda_pc"] = pd.to_numeric(uf_consol["renda_uf"], errors="coerce")
            uf_consol["pib_pc"] = pd.to_numeric(uf_consol["pib_mil_reais"], errors="coerce") * 1000.0 / uf_consol["populacao"]
            uf_consol["pct_sem_instrucao"] = pd.to_numeric(uf_consol["sem_instrucao_uf"], errors="coerce")
            uf_consol["pct_superior"] = pd.to_numeric(uf_consol["superior_uf"], errors="coerce")

            idosos_m = df_pop_faixa.assign(idoso=df_pop_faixa["faixa"].isin(["60-69", "70-79", "80+"]))
            pct60_m = (
                idosos_m[idosos_m["idoso"]].groupby("sigla_uf")["populacao"].sum()
                / idosos_m.groupby("sigla_uf")["populacao"].sum() * 100.0
            ).rename("pct_60_mais")
            uf_consol = uf_consol.merge(pct60_m, on="sigla_uf", how="left")

            if not df_ev_mat.empty:
                _, res_ev = preparar_evolucao_mensal(df_ev_mat, ["sigla_uf"], "dispensacoes")
                uf_consol = uf_consol.merge(res_ev[["sigla_uf", "cv_pct"]], on="sigla_uf", how="left")
            if not df_cid_mat.empty:
                cid_valid = df_cid_mat[df_cid_mat["cid_codigo"] != "SEM_CID"]
                cid_tot = cid_valid.groupby("sigla_uf")["dispensacoes"].sum()
                cid_j = cid_valid[cid_valid["cid_codigo"].str.startswith("J")].groupby("sigla_uf")["dispensacoes"].sum()
                pct_j = (cid_j.reindex(cid_tot.index, fill_value=0) * 100.0 / cid_tot.replace(0, np.nan)).rename("pct_cid_respiratorio")
                uf_consol = uf_consol.merge(pct_j, on="sigla_uf", how="left")

            mat_sp = calcular_matriz_spearman_uf(uf_consol)
            fig_hm_sp = px.imshow(
                mat_sp,
                text_auto=".2f",
                color_continuous_scale="RdBu_r",
                zmin=-1,
                zmax=1,
                aspect="auto",
                labels={"color": "Spearman"},
            )
            fig_hm_sp.update_layout(height=360, margin=dict(l=10, r=10, t=20, b=10))
            st.plotly_chart(fig_hm_sp, use_container_width=True)


# =============================================================================
# ABA 4: Evolução Mensal & Top Princípios Ativos por UF
# =============================================================================
with tab4:
    st.subheader("Evolução Mensal da Dispensação e Principais Princípios Ativos por Estado")
    df_ev, fonte_ev, is_mock_ev, err_ev = carregar_evolucao_mensal(engine)
    df_princ, fonte_pr, is_mock_pr, err_pr = carregar_top_principios_ativos(engine)
    if is_mock_ev or is_mock_pr:
        aviso_demonstracao(err_ev or err_pr)
    aviso_filtro()

    # Seção 1: Evolução Mensal
    st.markdown(f"#### 1. Evolução Mensal em {ANO_RECORTE} ({rotulo_vol})")
    c_ev1, c_ev2 = st.columns(2)
    modo_ev = c_ev1.radio(
        "Agrupar série por:",
        options=["Regiões", "Comparar UFs", "Antimicrobianos vs Psicotrópicos"],
        index=1 if len(ufs_comparar) >= 2 else 0,
        horizontal=True,
        key="t4_modo_ev",
    )
    escala_ev = c_ev2.radio(
        "Escala da curva:",
        options=[rotulo_taxa, "Índice Base 100 (média anual = 100)"],
        horizontal=True,
        key="t4_escala_ev",
    )
    y_ev = "taxa_1000_hab" if "Base 100" not in escala_ev else "indice_base100"

    df_ev_rec = df_ev[df_ev["regiao"].isin(regioes_sel)].copy()
    fonte_ev_ativa = fonte_ev
    sem_reg_mes = (
        df_metricas_sem[
            (df_metricas_sem["nivel_territorial"] == "regiao")
            & (df_metricas_sem["nivel_tempo"] == "mes")
            & (df_metricas_sem["regiao"].isin(regioes_sel))
        ].copy()
        if df_metricas_sem is not None and not df_metricas_sem.empty
        else pd.DataFrame()
    )
    if modo_ev == "Regiões":
        if (
            uf_filtro == "TODAS"
            and "Dispensações" in metrica_global
            and classe_global in ("Todas as vendas", "Antimicrobianos")
            and not sem_reg_mes.empty
        ):
            col_sem_taxa_ev = (
                "dispensacoes_por_100k_hab"
                if classe_global == "Todas as vendas"
                else "antimicrobianos_por_100k_hab"
            )
            sem_reg_mes["id_periodo"] = pd.to_numeric(sem_reg_mes["id_periodo"], errors="coerce").astype(int)
            sem_reg_mes["mes"] = (sem_reg_mes["id_periodo"] % 100).astype(int)
            sem_reg_mes["mes_abrev"] = sem_reg_mes["mes"].map(MESES_ABREV)
            sem_reg_mes["taxa_1000_hab"] = pd.to_numeric(sem_reg_mes[col_sem_taxa_ev], errors="coerce") / 100.0
            sem_reg_mes = sem_reg_mes.sort_values(["regiao", "mes"]).reset_index(drop=True)
            media_reg = sem_reg_mes.groupby("regiao")["taxa_1000_hab"].transform("mean")
            sem_reg_mes["indice_base100"] = np.where(
                media_reg > 0, (sem_reg_mes["taxa_1000_hab"] / media_reg) * 100.0, np.nan
            )
            serie_ev = sem_reg_mes
            fonte_ev_ativa = fonte_sem
        else:
            if uf_filtro != "TODAS":
                df_ev_rec = df_ev_rec[df_ev_rec["sigla_uf"] == uf_filtro]
            serie_ev, resumo_ev = preparar_evolucao_mensal(df_ev_rec, ["regiao"], col_vol)
        fig_ev = px.line(
            serie_ev,
            x="mes_abrev",
            y=y_ev,
            color="regiao",
            markers=True,
            color_discrete_map=REGIAO_CORES,
            category_orders={"regiao": ORDEM_REGIAO},
            labels={"mes_abrev": f"Mês ({ANO_RECORTE})", y_ev: escala_ev, "regiao": "Região"},
            title=f"Trajetória Mensal por Região — {rotulo_vol}",
        )
    elif modo_ev == "Comparar UFs":
        default_ufs = list(ufs_comparar) if len(ufs_comparar) >= 2 else (
            [uf_filtro] if uf_filtro != "TODAS" else ufs_regiao[:4]
        )
        ufs_ev_sel = st.multiselect(
            "UFs exibidas na série mensal:",
            options=todas_ufs,
            default=default_ufs,
            key="t4_ufs_ev",
        )
        df_ev_ufs = df_ev[df_ev["sigla_uf"].isin(ufs_ev_sel)] if ufs_ev_sel else df_ev_rec
        serie_ev, resumo_ev = preparar_evolucao_mensal(df_ev_ufs, ["sigla_uf"], col_vol)
        fig_ev = px.line(
            serie_ev,
            x="mes_abrev",
            y=y_ev,
            color="sigla_uf",
            markers=True,
            labels={"mes_abrev": f"Mês ({ANO_RECORTE})", y_ev: escala_ev, "sigla_uf": "UF"},
            title=f"Comparação Mensal entre Estados — {rotulo_vol}",
        )
    else:
        if uf_filtro != "TODAS":
            df_ev_rec = df_ev_rec[df_ev_rec["sigla_uf"] == uf_filtro]
        col_a_ev = "antimicrobianos" if "Dispensações" in metrica_global else "embalagens_antimicrobianos"
        col_p_ev = "portaria_344" if "Dispensações" in metrica_global else "embalagens_portaria_344"
        s_anti, _ = preparar_evolucao_mensal(df_ev_rec.assign(grupo="Antimicrobianos"), ["grupo"], col_a_ev)
        s_p344, _ = preparar_evolucao_mensal(df_ev_rec.assign(grupo="Psicotrópicos (Portaria 344)"), ["grupo"], col_p_ev)
        serie_ev = pd.concat([s_anti, s_p344], ignore_index=True)
        fig_ev = px.line(
            serie_ev,
            x="mes_abrev",
            y=y_ev,
            color="grupo",
            markers=True,
            color_discrete_map={"Antimicrobianos": COR_1, "Psicotrópicos (Portaria 344)": COR_2},
            labels={"mes_abrev": f"Mês ({ANO_RECORTE})", y_ev: escala_ev, "grupo": "Classe"},
            title=f"Antimicrobianos vs. Psicotrópicos ao longo de {ANO_RECORTE} ({NOME_RECORTE})",
        )

    if "Base 100" in escala_ev:
        fig_ev.add_hline(y=100, line_dash="dot", line_color="gray", annotation_text="Média anual (100)")
    fig_ev.update_layout(height=380, xaxis_type="category", hovermode="x unified")
    st.plotly_chart(fig_ev, use_container_width=True)
    st.caption(
        f"Fonte: `{fonte_ev_ativa}`. Em 2020, abril reflete a queda abrupta de circulação no início da pandemia, "
        "seguida de recuperação gradual nos meses seguintes (especialmente nos psicotrópicos)."
    )

    st.markdown("---")

    # Seção 2: Top Princípios Ativos por UF / Região
    st.markdown(f"#### 2. Top Princípios Ativos ({NO_RECORTE} — {rotulo_vol})")
    df_pr_rec = df_princ[df_princ["regiao"].isin(regioes_sel)].copy()
    if uf_filtro != "TODAS":
        df_pr_rec = df_pr_rec[df_pr_rec["sigla_uf"] == uf_filtro]
    if classe_global == "Antimicrobianos":
        df_pr_rec = df_pr_rec[df_pr_rec["eh_antimicrobiano"]]
    elif classe_global == "Psicotrópicos (Portaria 344)":
        df_pr_rec = df_pr_rec[~df_pr_rec["eh_antimicrobiano"]]

    col_val_pr = "dispensacoes" if "Dispensações" in metrica_global else "embalagens"

    if df_pr_rec.empty:
        st.info("Sem registros de princípios ativos para o filtro selecionado.")
    else:
        top15_pr = (
            df_pr_rec.groupby(["principio_ativo", "classe"], as_index=False)[col_val_pr]
            .sum()
            .sort_values(col_val_pr, ascending=False)
            .head(15)
        )
        col_p1, col_p2 = st.columns([3, 2])
        with col_p1:
            fig_pr = px.bar(
                top15_pr,
                x=col_val_pr,
                y="principio_ativo",
                orientation="h",
                color="classe",
                color_discrete_map={"Antimicrobianos": COR_1, "Psicotrópicos (Portaria 344)": COR_2},
                labels={col_val_pr: rotulo_vol, "principio_ativo": "Princípio ativo", "classe": "Classe"},
                title=f"Top 15 Princípios Ativos — {NOME_RECORTE}",
            )
            fig_pr.update_layout(yaxis={"autorange": "reversed"}, height=460, legend=dict(orientation="h", y=1.08, x=0))
            st.plotly_chart(fig_pr, use_container_width=True)

        with col_p2:
            if len(ufs_comparar) >= 2:
                st.markdown(f"**Comparativo entre UFs: {', '.join(ufs_comparar)}**")
                df_pr_cmp = df_princ[df_princ["sigla_uf"].isin(ufs_comparar)].copy()
                if classe_global == "Antimicrobianos":
                    df_pr_cmp = df_pr_cmp[df_pr_cmp["eh_antimicrobiano"]]
                elif classe_global == "Psicotrópicos (Portaria 344)":
                    df_pr_cmp = df_pr_cmp[~df_pr_cmp["eh_antimicrobiano"]]
                top8_nomes = (
                    df_pr_cmp.groupby("principio_ativo")[col_val_pr].sum()
                    .sort_values(ascending=False).head(8).index.tolist()
                )
                pop_ufs = df_per_capita.groupby("sigla_uf")["populacao"].sum()
                sub_cmp = (
                    df_pr_cmp[df_pr_cmp["principio_ativo"].isin(top8_nomes)]
                    .groupby(["sigla_uf", "principio_ativo"], as_index=False)[col_val_pr].sum()
                )
                sub_cmp["por_1k"] = sub_cmp.apply(
                    lambda row: row[col_val_pr] * 1000.0 / pop_ufs.get(row["sigla_uf"], np.nan),
                    axis=1,
                )
                fig_pr_cmp = px.bar(
                    sub_cmp,
                    x="por_1k",
                    y="principio_ativo",
                    color="sigla_uf",
                    barmode="group",
                    orientation="h",
                    labels={"por_1k": f"{rotulo_vol} / 1.000 hab", "principio_ativo": "", "sigla_uf": "UF"},
                    title="Top 8 Princípios Ativos lado a lado",
                )
                fig_pr_cmp.update_layout(yaxis={"autorange": "reversed"}, height=460, legend=dict(orientation="h", y=1.08, x=0))
                st.plotly_chart(fig_pr_cmp, use_container_width=True)
            else:
                st.markdown("**Detalhamento dos Principais Princípios Ativos**")
                total_rec_pr = df_pr_rec[col_val_pr].sum()
                top15_pr["pct_recorte"] = top15_pr[col_val_pr] * 100.0 / total_rec_pr
                st.dataframe(
                    top15_pr,
                    use_container_width=True,
                    hide_index=True,
                    height=420,
                    column_config={
                        "principio_ativo": "Princípio ativo",
                        "classe": "Classe",
                        col_val_pr: st.column_config.NumberColumn(rotulo_vol, format="%d"),
                        "pct_recorte": st.column_config.NumberColumn("% no recorte", format="%.1f%%"),
                    },
                )
        st.caption(f"Fonte princípios ativos: `{fonte_pr}`.")


# =============================================================================
# ABA 5: Quem recebe mais antimicrobiano? (Idade e Sexo — Role Restrito LGPD)
# =============================================================================
with tab5:
    st.subheader("Quem recebe mais antimicrobiano?")
    if is_mock1 or is_mock_idade:
        aviso_demonstracao(err_idade)
    aviso_filtro()

    df_idade_reg = df_idade[df_idade["sigla_uf"].isin(ufs_regiao)].copy()
    df_pop_reg = df_pop_faixa[df_pop_faixa["sigla_uf"].isin(ufs_regiao)].copy()
    taxa_br = taxa_por_faixa(df_idade, df_pop_faixa)

    if uf_filtro == "TODAS":
        vendas_rec, pop_rec = df_idade_reg, df_pop_reg
    else:
        vendas_rec = df_idade_reg[df_idade_reg["sigla_uf"] == uf_filtro]
        pop_rec = df_pop_reg[df_pop_reg["sigla_uf"] == uf_filtro]

    if vendas_rec.empty or pop_rec.empty:
        st.info(f"Sem dados de idade para {NOME_RECORTE}.")
    else:
        taxa_rec = taxa_por_faixa(vendas_rec, pop_rec)
        total_rec = vendas_rec["vendas"].sum()
        pct_mulheres = vendas_rec.loc[vendas_rec["sexo"] == "F", "vendas"].sum() / total_rec
        pct_60 = vendas_rec.loc[vendas_rec["faixa"].isin(["60-69", "70-79", "80+"]), "vendas"].sum() / total_rec
        razao_idosos = num(taxa_rec["80+"] / taxa_rec["5-14"], 1) if pd.notna(taxa_rec["5-14"]) and taxa_rec["5-14"] > 0 else "—"

        st.markdown(
            f"**Os idosos e as crianças pequenas.** {NO_RECORTE[0].upper() + NO_RECORTE[1:]}, quem tem 80 anos ou mais recebe "
            f"**{razao_idosos} vezes** mais antimicrobiano por pessoa que uma criança de 5 a 14 anos, "
            "e as mulheres recebem mais da metade das vendas."
        )
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("80+ anos vs. 5 a 14 anos", f"{razao_idosos}×", "por pessoa", delta_color="off")
        k2.metric("Idosos 80+", f"{taxa_rec['80+']:.0f}" if pd.notna(taxa_rec["80+"]) else "—", "antimicrobianos por 1.000", delta_color="off")
        k3.metric("Vendas para mulheres", f"{pct_mulheres:.0%}", "do total", delta_color="off")
        k4.metric("Vendas para 60+ anos", f"{pct_60:.0%}", "do total", delta_color="off")

        st.markdown("#### 1. Consumo por idade")
        fig_curva = go.Figure()
        if uf_filtro != "TODAS" or len(regioes_sel) < len(regioes_disponiveis) or len(ufs_comparar) >= 2:
            fig_curva.add_trace(go.Scatter(
                x=FAIXAS, y=taxa_br.values, name="Brasil", mode="lines",
                line=dict(color=COR_REFERENCIA, width=2, dash="dash"),
                hovertemplate="Brasil, %{x} anos: %{y:.0f} por 1.000 pessoas<extra></extra>",
            ))
        if len(ufs_comparar) >= 2:
            for uf_c in ufs_comparar:
                t_c = taxa_por_faixa(
                    df_idade[df_idade["sigla_uf"] == uf_c],
                    df_pop_faixa[df_pop_faixa["sigla_uf"] == uf_c],
                )
                fig_curva.add_trace(go.Scatter(
                    x=FAIXAS, y=t_c.values, name=uf_c, mode="lines+markers",
                    marker=dict(size=7),
                    hovertemplate=f"{uf_c}, %{{x}} anos: %{{y:.0f}} por 1.000 pessoas<extra></extra>",
                ))
        else:
            fig_curva.add_trace(go.Scatter(
                x=FAIXAS, y=taxa_rec.values, name=NOME_RECORTE, mode="lines+markers",
                line=dict(color=COR_1, width=2), marker=dict(size=8),
                hovertemplate=f"{NOME_RECORTE}, %{{x}} anos: %{{y:.0f}} por 1.000 pessoas<extra></extra>",
            ))
        fig_curva.update_layout(
            height=380,
            hovermode="x unified",
            xaxis=dict(title="Idade do paciente (anos)", type="category"),
            yaxis=dict(title="Antimicrobianos por 1.000 pessoas", rangemode="tozero"),
            legend=dict(orientation="h", y=1.1, x=0),
            margin=dict(t=30),
        )
        st.plotly_chart(fig_curva, use_container_width=True)
        st.caption(
            f"Fonte agregada LGPD: `{fonte_etaria}` (células < {K_MIN} vendas suprimidas). "
            "Curva em U: alto nas crianças pequenas, menor na idade escolar e crescente até os idosos."
        )

    st.markdown("#### 2. Em quais estados se consome mais?")
    st.markdown(
        "Cada estado comparado com a **média do Brasil**: :red[**vermelho**] = consome **mais**; "
        ":blue[**azul**] = consome **menos**; branco = igual."
    )
    TODAS_IDADES = "Todas as idades (ajustado pela idade)"
    faixa_mapa = st.selectbox(
        "Idade",
        [TODAS_IDADES] + [f"{f} anos" for f in FAIXAS],
        key="faixa_mapa",
        help="'Todas as idades' padroniza os estados pela pirâmide etária nacional.",
    )
    v_uf = df_idade_reg.groupby(["sigla_uf", "faixa"])["vendas"].sum()
    p_uf = df_pop_reg.groupby(["sigla_uf", "faixa"])["populacao"].sum()
    taxa_uf = (v_uf * 1000.0 / p_uf).unstack("faixa").reindex(columns=FAIXAS)
    regiao_uf = (
        df_per_capita[["sigla_uf", "regiao"]].drop_duplicates("sigla_uf").set_index("sigla_uf")["regiao"]
        .reindex(taxa_uf.index).fillna(pd.Series(UF_REGIAO_MAP)).fillna("Sudeste")
    )

    pop_br = df_pop_faixa.groupby("faixa")["populacao"].sum().reindex(FAIXAS)
    pesos = pop_br / pop_br.sum()
    taxa_bruta_uf = (v_uf.groupby("sigla_uf").sum() * 1000.0 / p_uf.groupby("sigla_uf").sum()).reindex(taxa_uf.index)
    if faixa_mapa == TODAS_IDADES:
        taxa_mapa = (taxa_uf * pesos).sum(axis=1, min_count=len(FAIXAS))
        taxa_ref = float((taxa_br * pesos).sum())
        quem = "habitantes (ajustado pela idade)"
    else:
        faixa_sel = faixa_mapa.replace(" anos", "")
        taxa_mapa = taxa_uf[faixa_sel]
        taxa_ref = float(taxa_br[faixa_sel])
        quem = f"pessoas de {faixa_mapa}"
    pct_mapa = (taxa_mapa / taxa_ref - 1) * 100.0

    malha_uf = carregar_malha("UF")
    codigos_uf = df_uf_renda.set_index("sigla_uf")["codigo_uf"] if "codigo_uf" in df_uf_renda else pd.Series(dtype=float)
    mapa_uf = pd.DataFrame({"pct": pct_mapa, "taxa": taxa_mapa, "bruta": taxa_bruta_uf, "regiao": regiao_uf})
    mapa_uf["codigo"] = codigos_uf.reindex(mapa_uf.index)
    mapa_uf = mapa_uf.dropna(subset=["pct", "codigo"]).copy()
    if malha_uf is None:
        st.info("Malhas do IBGE não encontradas em `data/geo`: rode `make malhas`.")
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
            sel_uf5 = mapa_uf.index.isin(ufs_destaque) if ufs_destaque else None
            st.plotly_chart(
                figura_mapa(
                    malha_uf, mapa_uf, "pct", ESCALA_DIVERGENTE,
                    dict(zmin=-lim, zmax=lim, zmid=0),
                    barra_em_palavras(lim),
                    selecionado=sel_uf5, altura=500,
                ),
                use_container_width=True,
                key="mapa_t5_etario",
            )
        with col_rank:
            ordenado = mapa_uf["pct"].sort_values(ascending=False)
            fmt_r = lambda p: f"{abs(p):.0f}% {'acima' if p >= 0 else 'abaixo'}"
            st.markdown("**Consomem mais que o Brasil**")
            st.markdown("  \n".join(f"{u}: {fmt_r(p)}" for u, p in ordenado.head(5).items()))
            st.markdown("**Consomem menos que o Brasil**")
            st.markdown("  \n".join(f"{u}: {fmt_r(p)}" for u, p in ordenado.tail(5)[::-1].items()))

    if not (vendas_rec.empty or pop_rec.empty):
        with st.expander(f"Ver detalhes: volume de vendas por idade e sexo ({NOME_RECORTE})"):
            por_sexo = vendas_rec.pivot_table(index="faixa", columns="sexo", values="vendas", aggfunc="sum")
            por_sexo = por_sexo.reindex(index=FAIXAS, columns=["F", "M"]).fillna(0)
            total_faixa = por_sexo.sum(axis=1).where(lambda s: s > 0)
            pop_faixa = pop_rec.groupby("faixa")["populacao"].sum().reindex(FAIXAS)
            fig_sexo = go.Figure()
            for sexo, nome_sx, cor_sx in [("F", "Mulheres", COR_1), ("M", "Homens", COR_2)]:
                fig_sexo.add_trace(go.Bar(
                    x=FAIXAS,
                    y=por_sexo[sexo].values / 1e6,
                    name=nome_sx,
                    marker=dict(color=cor_sx),
                    customdata=np.column_stack([
                        (100 * por_sexo[sexo] / total_faixa).values,
                        (total_faixa / 1e6).values,
                        (pop_faixa / 1e6).values,
                        (total_faixa * 1000 / pop_faixa).values,
                    ]),
                    hovertemplate=(
                        f"<b>%{{x}} anos</b><br>{nome_sx}: %{{y:.2f}} mi de vendas (%{{customdata[0]:.0f}}% da faixa)"
                        "<br>Total da faixa: %{customdata[1]:.2f} mi de vendas"
                        "<br>Pessoas na faixa: %{customdata[2]:.1f} mi"
                        "<br>Por 1.000 pessoas: %{customdata[3]:.0f}<extra></extra>"
                    ),
                ))
            topo = (total_faixa / 1e6).fillna(0)
            for faixa, y_val, pop_v in zip(FAIXAS, topo, pop_faixa):
                if pd.notna(pop_v):
                    fig_sexo.add_annotation(
                        x=faixa, y=y_val, text=f"{pop_v / 1e6:.1f} mi hab".replace(".", ","),
                        showarrow=False, yshift=10, font=dict(size=11, color=COR_REFERENCIA),
                    )
            fig_sexo.update_layout(
                barmode="stack", height=380, bargap=0.25, margin=dict(t=30),
                xaxis=dict(title="Idade do paciente (anos)", type="category"),
                yaxis=dict(title="Vendas de antimicrobianos (milhões)", range=[0, float(topo.max()) * 1.15 or 1]),
                legend=dict(orientation="h", y=1.1, x=0, traceorder="normal"),
            )
            st.plotly_chart(fig_sexo, use_container_width=True)

    with st.expander("Ver detalhes: todos os estados × todas as idades"):
        ordem_ufs = sorted(
            taxa_uf.index,
            key=lambda u: (ORDEM_REGIAO.index(regiao_uf[u]) if regiao_uf[u] in ORDEM_REGIAO else 9, u),
        )
        pct_calor = ((taxa_uf.div(taxa_br, axis=1) - 1) * 100.0).reindex(ordem_ufs)
        taxas_c = taxa_uf.reindex(ordem_ufs).values
        rotulos_y = [f"{u} · {regiao_uf[u]}" for u in pct_calor.index]
        lim_c = float(np.nanmax(np.abs(pct_calor.values))) or 1.0
        textos_c = [
            [
                f"<b>{u}, {f} anos</b><br>{texto_pct(p)}<br>{t:.0f} por 1.000 (Brasil: {taxa_br[f]:.0f})"
                if pd.notna(p) else f"{u}, {f} anos: suprimido"
                for f, p, t in zip(FAIXAS, linha_p, linha_t)
            ]
            for u, linha_p, linha_t in zip(pct_calor.index, pct_calor.values, taxas_c)
        ]
        fig_calor = go.Figure(go.Heatmap(
            z=pct_calor.values, x=FAIXAS, y=rotulos_y, colorscale=ESCALA_DIVERGENTE,
            zmin=-lim_c, zmax=lim_c, zmid=0, xgap=2, ygap=2, colorbar=barra_em_palavras(lim_c),
            text=textos_c, hovertemplate="%{text}<extra></extra>",
        ))
        for uf_d in ufs_destaque:
            if uf_d in pct_calor.index:
                idx_u = list(pct_calor.index).index(uf_d)
                fig_calor.add_shape(
                    type="rect", xref="paper", yref="y", x0=0, x1=1,
                    y0=idx_u - 0.5, y1=idx_u + 0.5, line=dict(color=COR_DESTAQUE, width=2),
                )
        fig_calor.update_layout(
            height=max(260, 26 * len(rotulos_y) + 120),
            margin=dict(t=20),
            xaxis=dict(title="Idade do paciente (anos)", side="top", type="category"),
            yaxis=dict(autorange="reversed"),
        )
        st.plotly_chart(fig_calor, use_container_width=True)

    with st.expander("Ver detalhes: a idade da população explica o consumo além da renda?"):
        mun_idade = (
            df_pc_reg.merge(df_mun_idade, on="id_municipio", how="inner")
            .merge(df_mun_socio[["id_municipio", "renda_media_per_capita"]], on="id_municipio", how="left")
        )
        mun_idade = mun_idade[mun_idade["populacao"].fillna(0) > POP_MIN_PER_CAPITA].copy()
        if uf_filtro != "TODAS":
            mun_idade = mun_idade[mun_idade["sigla_uf"] == uf_filtro]
        mun_idade["disp_mil"] = mun_idade["dispensacoes"] * 1000.0 / mun_idade["populacao"]
        mun_idade["anti_mil"] = mun_idade["antimicrobianos"] * 1000.0 / mun_idade["populacao"]
        mun_idade["renda_pc"] = pd.to_numeric(mun_idade["renda_media_per_capita"], errors="coerce")
        mun_idade["pct_60_mais"] = pd.to_numeric(mun_idade["pct_60_mais"], errors="coerce")
        mun_idade = mun_idade.dropna(subset=["pct_60_mais", "anti_mil", "disp_mil", "renda_pc"])
        if len(mun_idade) < 10:
            st.info(f"Menos de 10 municípios com mais de {POP_MIN_PER_CAPITA // 1000} mil habitantes {NO_RECORTE}.")
        else:
            mun_idade["renda_grupo"] = pd.qcut(mun_idade["renda_pc"].rank(method="first"), 3, labels=["Renda baixa", "Renda média", "Renda alta"])
            fig_idade = px.scatter(
                mun_idade,
                x="pct_60_mais",
                y="anti_mil",
                color="renda_grupo",
                category_orders={"renda_grupo": ["Renda baixa", "Renda média", "Renda alta"]},
                color_discrete_sequence=[COR_1, COR_2, COR_3],
                hover_name="nome_municipio",
                hover_data={"sigla_uf": True, "populacao": ":,.0f", "renda_pc": ":,.0f", "renda_grupo": False},
                labels={
                    "pct_60_mais": "% da população com 60 anos ou mais",
                    "anti_mil": "Antimicrobianos por 1.000 hab",
                    "renda_grupo": "Renda (terços dos municípios)",
                },
            )
            fig_idade.update_traces(marker=dict(size=8, opacity=0.75, line=dict(width=1, color="white")))
            fig_idade.update_layout(height=400, legend=dict(orientation="h", y=1.1, x=0))
            st.plotly_chart(fig_idade, use_container_width=True)
            m1, m2, m3, m4 = st.columns(4)
            for coluna, alvo_i, nome_i in [((m1, m2), "anti_mil", "antimicrobianos"), ((m3, m4), "disp_mil", "todas as vendas")]:
                r_b = spearman(mun_idade["pct_60_mais"], mun_idade[alvo_i])
                r_par = spearman_parcial(mun_idade[alvo_i], mun_idade["pct_60_mais"], mun_idade["renda_pc"])
                coluna[0].metric(f"Idosos × {nome_i}", num(r_b), "sem descontar a renda", delta_color="off")
                coluna[1].metric("Descontando a renda", num(r_par), leitura_correlacao(r_par).split(":")[0], delta_color="off")


# =============================================================================
# ABA 6: Diagnósticos Clínicos (CID-10 — Role Restrito LGPD + sql/18)
# =============================================================================
with tab6:
    st.subheader("Para quais diagnósticos se vende antimicrobiano?")
    df_cid_all, fonte_cid, is_mock3, err3 = carregar_dados_clinicos(
        engine_restrito,
        usar_apenas_agregado=usando_role_restrito,
    )
    if is_mock3:
        df_cid_all = mock_clinicos()
        aviso_demonstracao(err3)
    aviso_filtro()

    df_cid_rec = df_cid_all[df_cid_all["regiao"].isin(regioes_sel)].copy()
    if uf_filtro != "TODAS":
        df_cid_uf = df_cid_rec[df_cid_rec["sigla_uf"] == uf_filtro]
        if not df_cid_uf[df_cid_uf["cid_codigo"] != "SEM_CID"].empty:
            df_cid_rec = df_cid_uf
        else:
            st.info(f"{uf_filtro} possui poucos registros com CID-10 informado (supressão K ≥ {K_MIN}); exibindo as regiões selecionadas.")

    col_cid_m = "dispensacoes" if "Dispensações" in metrica_global else "volume_dispensado"
    rot_cid_m = "Dispensações" if "Dispensações" in metrica_global else "Embalagens vendidas"

    df_cid_agg = (
        df_cid_rec.groupby(["cid_codigo", "cid_descricao"], as_index=False)[[col_cid_m]]
        .sum()
        .sort_values(col_cid_m, ascending=False)
    )
    df_cid_valid = df_cid_agg[df_cid_agg["cid_codigo"] != "SEM_CID"].head(10)

    principal = df_cid_valid.head(1)
    if len(principal):
        st.markdown(
            f"**O diagnóstico mais informado {NO_RECORTE} é {principal['cid_descricao'].iloc[0]}.** "
            "Atenção: o CID-10 só vem preenchido em cerca de **0,6%** das vendas de antimicrobianos "
            f"(suprimidos grupos < {K_MIN} registros via `{fonte_cid}`)."
        )

    fig_cid = px.bar(
        df_cid_valid,
        x=col_cid_m,
        y="cid_descricao",
        orientation="h",
        labels={col_cid_m: rot_cid_m, "cid_descricao": "Diagnóstico (CID-10)"},
        color_discrete_sequence=[COR_1],
    )
    fig_cid.update_traces(marker=dict(cornerradius=4))
    fig_cid.update_layout(yaxis={"autorange": "reversed"}, height=410)
    st.plotly_chart(fig_cid, use_container_width=True)

    if len(ufs_comparar) >= 2:
        top5_cids = df_cid_valid["cid_codigo"].head(5).tolist()
        sub_cid = df_cid_all[
            df_cid_all["sigla_uf"].isin(ufs_comparar) & df_cid_all["cid_codigo"].isin(top5_cids)
        ].copy()
        if not sub_cid.empty:
            tot_uf_cid = df_cid_all[
                df_cid_all["sigla_uf"].isin(ufs_comparar) & (df_cid_all["cid_codigo"] != "SEM_CID")
            ].groupby("sigla_uf")[col_cid_m].sum()
            sub_cid["pct_uf"] = sub_cid.apply(
                lambda r: r[col_cid_m] * 100.0 / tot_uf_cid.get(r["sigla_uf"], np.nan),
                axis=1,
            )
            fig_cid_cmp = px.bar(
                sub_cid,
                x="pct_uf",
                y="cid_descricao",
                color="sigla_uf",
                barmode="group",
                orientation="h",
                title=f"Participação (%) dos Top 5 CID-10 entre UFs comparadas",
                labels={"pct_uf": "% entre vendas com CID-10 na UF", "cid_descricao": "", "sigla_uf": "UF"},
            )
            fig_cid_cmp.update_layout(yaxis={"autorange": "reversed"}, height=340)
            st.plotly_chart(fig_cid_cmp, use_container_width=True)

    with st.expander("Ver detalhes: tabela com os códigos CID-10"):
        st.dataframe(
            df_cid_agg.head(15)[["cid_codigo", "cid_descricao", col_cid_m]],
            use_container_width=True,
            hide_index=True,
            column_config={
                "cid_codigo": "CID-10",
                "cid_descricao": "Descrição",
                col_cid_m: st.column_config.NumberColumn(rot_cid_m, format="%d"),
            },
        )

# -----------------------------------------------------------------------------
# Rodapé: método, LGPD e fontes
# -----------------------------------------------------------------------------
st.markdown("---")
st.caption(
    f"**Como ler:** por padrão o consumo é medido em **dispensações** por 1.000 habitantes (com opção de **embalagens** na barra lateral). "
    f"Vermelho nos mapas divergentes é acima (do Brasil ou do esperado) e azul, abaixo. Municípios com até {POP_MIN_PER_CAPITA // 1000} mil "
    "habitantes ficam fora das comparações municipais. "
    f"**LGPD:** idade, sexo e diagnóstico chegam ao painel apenas agregados por UF e grupos com menos de {K_MIN} vendas são suprimidos. "
    f"**Fontes:** SNGPC/Anvisa {ANO_RECORTE}; IBGE (população {ANO_RECORTE}, PIB {ANO_RECORTE}, Censo 2022: renda, idade e escolaridade); "
    "DATASUS (CID-10). FarmaData — SBD2 / UnB."
)
