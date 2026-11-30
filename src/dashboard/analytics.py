"""Motor estatístico, séries mensais e utilitários geoespaciais do painel FarmaData.

Funções puras (sem dependência de Streamlit) para cálculo de correlação de Spearman,
Spearman parcial, correlação múltipla em postos, régua de Evans (1996), evolução
mensal (Base 100 e MoM%), matriz multi-base sem clima e correção de anéis GeoJSON.
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Tuple

import numpy as np
import pandas as pd

FAIXAS = ["0-4", "5-14", "15-19", "20-29", "30-39", "40-49", "50-59", "60-69", "70-79", "80+"]
ORDEM_REGIAO = ["Norte", "Nordeste", "Centro-Oeste", "Sudeste", "Sul"]
MESES_ABREV = {
    1: "Jan", 2: "Fev", 3: "Mar", 4: "Abr", 5: "Mai", 6: "Jun",
    7: "Jul", 8: "Ago", 9: "Set", 10: "Out", 11: "Nov", 12: "Dez",
}


def spearman(x: pd.Series, y: pd.Series) -> float:
    """Correlação de postos de Spearman sem depender do scipy."""
    df_tmp = pd.DataFrame({
        "x": pd.to_numeric(x, errors="coerce"),
        "y": pd.to_numeric(y, errors="coerce"),
    }).dropna()
    if len(df_tmp) < 3:
        return float("nan")
    if df_tmp["x"].nunique() < 2 or df_tmp["y"].nunique() < 2:
        return float("nan")
    return float(df_tmp["x"].rank().corr(df_tmp["y"].rank()))


def spearman_parcial(y: pd.Series, x: pd.Series, z: pd.Series) -> float:
    """Spearman de y com x depois de remover o efeito linear de z nos postos."""
    r = pd.DataFrame({
        "y": pd.to_numeric(y, errors="coerce"),
        "x": pd.to_numeric(x, errors="coerce"),
        "z": pd.to_numeric(z, errors="coerce"),
    }).dropna().rank()
    if len(r) < 10 or r["z"].nunique() < 2:
        return float("nan")
    res_y = r["y"] - np.polyval(np.polyfit(r["z"], r["y"], 1), r["z"])
    res_x = r["x"] - np.polyval(np.polyfit(r["z"], r["x"], 1), r["x"])
    if np.std(res_y) == 0 or np.std(res_x) == 0:
        return float("nan")
    return float(np.corrcoef(res_y, res_x)[0, 1])


def correlacao_multipla(df: pd.DataFrame, y: str, xs: List[str]) -> float:
    """Correlação entre os postos de y e a predição OLS dos postos de xs."""
    r = df[[y] + xs].apply(pd.to_numeric, errors="coerce").dropna().rank()
    if len(r) < 10 or r[y].nunique() < 2:
        return float("nan")
    x_mat = np.column_stack([np.ones(len(r))] + [r[col].values for col in xs])
    previsto = x_mat @ np.linalg.lstsq(x_mat, r[y].values, rcond=None)[0]
    if np.std(previsto) == 0:
        return float("nan")
    return float(np.corrcoef(previsto, r[y].values)[0, 1])


def leitura_correlacao(r: Optional[float]) -> str:
    """Classifica o coeficiente segundo a régua de Evans (1996)."""
    if r is None or pd.isna(r):
        return "Sem dados suficientes"
    a = round(abs(float(r)), 2)
    if a >= 0.8:
        nivel = "muito forte"
    elif a >= 0.6:
        nivel = "forte"
    elif a >= 0.4:
        nivel = "moderada"
    elif a >= 0.2:
        nivel = "fraca"
    else:
        nivel = "muito fraca"
    sentido = (
        "quanto maior o indicador, maior a dispensação"
        if r > 0
        else "quanto maior o indicador, menor a dispensação"
    )
    return f"Correlação {nivel}: {sentido}"


def taxa_por_faixa(vendas: pd.DataFrame, pop: pd.DataFrame, faixas: Iterable[str] = FAIXAS) -> pd.Series:
    """Taxa por 1.000 habitantes em cada faixa etária (soma/soma)."""
    v = vendas.groupby("faixa")["vendas"].sum()
    p = pop.groupby("faixa")["populacao"].sum()
    return (v * 1000.0 / p).reindex(list(faixas))


def preparar_evolucao_mensal(
    df_mensal: pd.DataFrame,
    grupo_cols: List[str],
    vol_col: str,
    pop_col: str = "populacao_uf",
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Agrega evolução mensal por `grupo_cols` usando razão soma/soma.

    Retorna:
      - df_serie: série mensal com `taxa_1000_hab`, `indice_base100` e `mom_pct`
      - df_resumo: um registro por grupo com `cv_pct` (coeficiente de variação mensal)
    """
    if df_mensal.empty:
        return pd.DataFrame(), pd.DataFrame()

    agg = (
        df_mensal.groupby(grupo_cols + ["id_periodo", "mes"], as_index=False)
        .agg(
            volume=(vol_col, "sum"),
            populacao=(pop_col, "sum"),
        )
        .sort_values(grupo_cols + ["mes"])
        .reset_index(drop=True)
    )
    agg["mes_abrev"] = agg["mes"].map(MESES_ABREV)
    agg["taxa_1000_hab"] = np.where(
        agg["populacao"] > 0,
        agg["volume"] * 1000.0 / agg["populacao"],
        np.nan,
    )

    media_grupo = agg.groupby(grupo_cols)["taxa_1000_hab"].transform("mean")
    agg["indice_base100"] = np.where(
        media_grupo > 0,
        (agg["taxa_1000_hab"] / media_grupo) * 100.0,
        np.nan,
    )
    agg["mom_pct"] = agg.groupby(grupo_cols)["taxa_1000_hab"].pct_change() * 100.0

    resumo = (
        agg.groupby(grupo_cols, as_index=False)
        .agg(
            media_mensal=("taxa_1000_hab", "mean"),
            desvio_mensal=("taxa_1000_hab", "std"),
            total_anual_1000=("taxa_1000_hab", "sum"),
        )
    )
    resumo["cv_pct"] = np.where(
        resumo["media_mensal"] > 0,
        (resumo["desvio_mensal"] / resumo["media_mensal"]) * 100.0,
        np.nan,
    )
    return agg, resumo


def calcular_matriz_spearman_uf(df_uf_consolidado: pd.DataFrame) -> pd.DataFrame:
    """Calcula matriz de Spearman entre bases auxiliares (sem clima) e métricas por UF."""
    aux_cols = {
        "renda_pc": "Renda domiciliar per capita (R$) [IBGE]",
        "pib_pc": "PIB per capita (R$) [IBGE]",
        "pct_sem_instrucao": "% Adultos sem instrução 25+ [IBGE]",
        "pct_superior": "% Adultos com superior 25+ [IBGE]",
        "pct_60_mais": "% População 60+ anos [IBGE]",
        "pct_cid_respiratorio": "% CID-10 Respiratório J [DATASUS]",
    }
    disp_cols = {
        "disp_mil": "Total / 1.000 hab",
        "anti_mil": "Antimicrobianos / 1.000 hab",
        "p344_mil": "Psicotrópicos (Port. 344) / 1.000 hab",
        "cv_pct": "Volatilidade mensal (CV%)",
    }

    matriz = pd.DataFrame(
        index=list(aux_cols.values()),
        columns=list(disp_cols.values()),
        dtype=float,
    )
    for col_a, lbl_a in aux_cols.items():
        for col_d, lbl_d in disp_cols.items():
            if col_a in df_uf_consolidado.columns and col_d in df_uf_consolidado.columns:
                r = spearman(df_uf_consolidado[col_a], df_uf_consolidado[col_d])
                matriz.loc[lbl_a, lbl_d] = round(r, 2) if pd.notna(r) else np.nan
    return matriz


def area_assinada(anel: List[List[float]]) -> float:
    """Fórmula do laço (shoelace) em lon/lat: positiva = anti-horário, negativa = horário."""
    return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(anel, anel[1:] + anel[:1])) / 2.0


def corrigir_anel_geojson(malha: Dict) -> Dict:
    """Converte anéis do GeoJSON IBGE (RFC 7946) para orientação compatível com Plotly."""
    for feat in malha.get("features", []):
        geom = feat.get("geometry", {})
        poligonos = geom["coordinates"] if geom.get("type") == "MultiPolygon" else [geom["coordinates"]]
        for poligono in poligonos:
            for i, anel in enumerate(poligono):
                horario = area_assinada(anel) < 0
                if horario != (i == 0):
                    anel.reverse()
    return malha


def recortar_malha(malha: Dict, codigos: Iterable[str]) -> Dict:
    """Filtra as feições da malha GeoJSON mantendo apenas os códigos informados."""
    cod_set = set(codigos)
    return {
        "type": "FeatureCollection",
        "features": [f for f in malha.get("features", []) if f.get("id") in cod_set],
    }
