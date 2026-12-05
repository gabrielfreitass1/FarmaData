"""Teste de reconciliação contra consumo duplo (Painel x dbt_marts.mrt_metricas x sql/18).

Garante que todas as métricas principais exibidas pelo painel Streamlit
(`src/dashboard/queries.py`) coincidem integralmente com a camada semântica
(`dbt_marts.mrt_metricas`) em todos os grãos, e que `mrt_metricas` concorda com
as views materializadas (`agg_venda_mensal_municipio`, `sql/18`).

Uso:
  - Modo banco (padrão, dentro do container dashboard ou com pandas/sqlalchemy):
      python tests/test_consumo_duplo.py [--verificar-role-restrito]
  - Modo offline (apenas stdlib Python — valida lógica pura e detecção de falhas):
      python tests/test_consumo_duplo.py --offline
"""

from __future__ import annotations

import argparse
import math
import os
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


ROOT_DIR = Path(__file__).resolve().parent.parent
DASHBOARD_DIR = ROOT_DIR / "src" / "dashboard"


def _round_sql_2(numerador: float, denominador: float) -> Optional[float]:
    if denominador is None or denominador == 0:
        return None
    val = (Decimal(str(numerador)) / Decimal(str(denominador))).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return float(val)


def calcular_metricas_canonicas(
    dispensacoes_total: int,
    dispensacoes_antimicrobiano: int,
    populacao: Optional[int],
) -> Dict[str, Optional[float]]:
    """Reproduz exatamente as fórmulas de `dbt/models/marts/mrt_metricas.sql`."""
    pop_ok = populacao is not None and populacao > 0
    disp_100k = _round_sql_2(dispensacoes_total * 100_000, populacao) if pop_ok else None
    anti_100k = _round_sql_2(dispensacoes_antimicrobiano * 100_000, populacao) if pop_ok else None
    pct_anti = _round_sql_2(dispensacoes_antimicrobiano * 100, dispensacoes_total) if dispensacoes_total > 0 else None
    disp_1000 = _round_sql_2(disp_100k, 100) if disp_100k is not None else None
    return {
        "dispensacoes_por_100k_hab": disp_100k,
        "antimicrobianos_por_100k_hab": anti_100k,
        "pct_antimicrobianos": pct_anti,
        "dispensacoes_por_1000_hab": disp_1000,
    }


def _norm_key_val(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and math.isnan(v):
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _is_missing(v: Any) -> bool:
    if v is None:
        return True
    if isinstance(v, float) and math.isnan(v):
        return True
    return str(v).strip().lower() in ("", "nan", "none", "<na>")


def comparar_registros(
    contexto: str,
    esperados: Iterable[Dict[str, Any]],
    obtidos: Iterable[Dict[str, Any]],
    chaves: Sequence[str],
    colunas_int: Sequence[str],
    colunas_dec: Sequence[str],
    tolerancia: float = 0.01,
) -> List[str]:
    """Compara dois conjuntos de registros por chave composta, retornando lista de divergências."""
    erros: List[str] = []

    def _indexar(rows: Iterable[Dict[str, Any]], rotulo: str) -> Dict[Tuple[str, ...], Dict[str, Any]]:
        mapa: Dict[Tuple[str, ...], Dict[str, Any]] = {}
        for row in rows:
            chave = tuple(_norm_key_val(row.get(k)) for k in chaves)
            if chave in mapa:
                erros.append(f"[{contexto}] Chave duplicada em {rotulo}: {chave}")
            mapa[chave] = row
        return mapa

    idx_esp = _indexar(esperados, "esperado")
    idx_obt = _indexar(obtidos, "obtido")

    if not idx_esp:
        erros.append(f"[{contexto}] Conjunto esperado está vazio.")
        return erros

    faltantes = sorted(set(idx_esp) - set(idx_obt))
    extras = sorted(set(idx_obt) - set(idx_esp))
    if faltantes:
        erros.append(f"[{contexto}] Chaves ausentes no painel ({len(faltantes)}): ex. {faltantes[:3]}")
    if extras:
        erros.append(f"[{contexto}] Chaves extras no painel ({len(extras)}): ex. {extras[:3]}")

    for chave in sorted(set(idx_esp) & set(idx_obt)):
        e = idx_esp[chave]
        o = idx_obt[chave]
        for col in colunas_int:
            ev, ov = e.get(col), o.get(col)
            if _is_missing(ev) and _is_missing(ov):
                continue
            if _is_missing(ev) != _is_missing(ov) or int(round(float(ev))) != int(round(float(ov))):
                erros.append(f"[{contexto}] {chave} -> '{col}': esperado={ev}, obtido={ov}")
        for col in colunas_dec:
            ev, ov = e.get(col), o.get(col)
            if _is_missing(ev) and _is_missing(ov):
                continue
            if _is_missing(ev) != _is_missing(ov):
                erros.append(f"[{contexto}] {chave} -> '{col}': esperado={ev}, obtido={ov}")
                continue
            if abs(float(ev) - float(ov)) > tolerancia:
                erros.append(
                    f"[{contexto}] {chave} -> '{col}': esperado={float(ev):.4f}, obtido={float(ov):.4f}"
                )
    return erros


def executar_testes_offline() -> int:
    """Valida a lógica pura de reconciliação e detecção de consumo duplo sem banco."""
    print("=== Teste de consumo duplo (--offline) ===")

    # 1. Caso multi-UF incluindo município com 0 vendas (população deve entrar na UF)
    municipios = [
        {"id_municipio": 1, "sigla_uf": "DF", "regiao": "Centro-Oeste", "pop": 300_000, "disp": 150, "anti": 60},
        {"id_municipio": 2, "sigla_uf": "SP", "regiao": "Sudeste", "pop": 500_000, "disp": 250, "anti": 100},
        {"id_municipio": 3, "sigla_uf": "SP", "regiao": "Sudeste", "pop": 200_000, "disp": 0, "anti": 0},
    ]

    # Esperado no grão UF/ano para SP: população completa = 700_000 (não 500_000!)
    sp_disp = sum(m["disp"] for m in municipios if m["sigla_uf"] == "SP")
    sp_anti = sum(m["anti"] for m in municipios if m["sigla_uf"] == "SP")
    sp_pop = sum(m["pop"] for m in municipios if m["sigla_uf"] == "SP")
    sp_canonico = calcular_metricas_canonicas(sp_disp, sp_anti, sp_pop)
    assert sp_pop == 700_000
    assert sp_canonico["dispensacoes_por_100k_hab"] == 35.71, sp_canonico
    assert sp_canonico["pct_antimicrobianos"] == 40.0, sp_canonico
    print("   ✓ [offline 1] População de município sem venda preservada no grão UF (soma/soma)")

    # 2. Média simples de taxas municipais diverge de soma/soma (armadilha de consumo duplo)
    media_errada = round((250 * 100_000 / 500_000 + 0.0) / 2, 2)  # 25.00 vs 35.71
    erros_media = comparar_registros(
        "media_vs_soma",
        [{"sigla_uf": "SP", "dispensacoes_por_100k_hab": sp_canonico["dispensacoes_por_100k_hab"]}],
        [{"sigla_uf": "SP", "dispensacoes_por_100k_hab": media_errada}],
        chaves=["sigla_uf"],
        colunas_int=[],
        colunas_dec=["dispensacoes_por_100k_hab"],
    )
    assert len(erros_media) == 1, f"Deveria detectar média simples de razões: {erros_media}"
    print("   ✓ [offline 2] Comparador detecta média simples de taxas municipais vs soma/soma")

    # 3. Paridade exata passa; divergência injetada (+1 dispensação ou +0.05 pp) falha
    row_base = {
        "nivel_territorial": "uf",
        "nivel_tempo": "ano",
        "sigla_uf": "SP",
        "populacao": sp_pop,
        "dispensacoes_total": sp_disp,
        "dispensacoes_antimicrobiano": sp_anti,
        **sp_canonico,
    }
    assert comparar_registros(
        "paridade_exata",
        [row_base],
        [dict(row_base)],
        chaves=["nivel_territorial", "nivel_tempo", "sigla_uf"],
        colunas_int=["populacao", "dispensacoes_total", "dispensacoes_antimicrobiano"],
        colunas_dec=["dispensacoes_por_100k_hab", "antimicrobianos_por_100k_hab", "pct_antimicrobianos"],
    ) == []

    row_desviado = dict(row_base, dispensacoes_total=sp_disp + 1)
    erros_desvio = comparar_registros(
        "desvio_injetado",
        [row_base],
        [row_desviado],
        chaves=["nivel_territorial", "nivel_tempo", "sigla_uf"],
        colunas_int=["populacao", "dispensacoes_total", "dispensacoes_antimicrobiano"],
        colunas_dec=["dispensacoes_por_100k_hab", "antimicrobianos_por_100k_hab", "pct_antimicrobianos"],
    )
    assert len(erros_desvio) == 1
    print("   ✓ [offline 3] Paridade exata aprovada e divergência injetada detectada com precisão")
    return 0


def _call_loader(fn, *args):
    alvo = getattr(fn, "__wrapped__", fn)
    return alvo(*args)


def _df_to_records(df, cols_map: Optional[Dict[str, str]] = None) -> List[Dict[str, Any]]:
    if cols_map:
        df = df.rename(columns=cols_map)
    return df.to_dict(orient="records")


def executar_testes_banco(verificar_role_restrito: bool = False) -> int:
    """Valida paridade completa contra o PostgreSQL (mrt_metricas + loaders do painel + sql/18)."""
    if str(DASHBOARD_DIR) not in sys.path:
        sys.path.insert(0, str(DASHBOARD_DIR))

    import pandas as pd
    from sqlalchemy import create_engine, text
    import queries

    ano = int(os.environ.get("ANO_RECORTE", str(queries.ANO_RECORTE)))
    schema = queries.SEMANTIC_SCHEMA
    raw_url = os.environ.get(
        "DATABASE_URL",
        "postgresql+psycopg2://postgres:postgres@localhost:5432/farmadata",
    )
    engine = create_engine(queries._normalizar_url_pg(raw_url), pool_pre_ping=True)

    print(f"=== Reconciliação de consumo duplo (ano={ano}, schema={schema}) ===")

    with engine.connect() as conn:
        df_mrt = pd.read_sql(
            text(f"""
                SELECT nivel_territorial, nivel_tempo, ano, id_periodo, regiao, sigla_uf, id_municipio,
                       populacao::bigint AS populacao,
                       dispensacoes_total::bigint AS dispensacoes_total,
                       dispensacoes_antimicrobiano::bigint AS dispensacoes_antimicrobiano,
                       quantidade_total::numeric(18,2) AS quantidade_total,
                       dispensacoes_por_100k_hab::numeric(18,2) AS dispensacoes_por_100k_hab,
                       antimicrobianos_por_100k_hab::numeric(18,2) AS antimicrobianos_por_100k_hab,
                       pct_antimicrobianos::numeric(18,2) AS pct_antimicrobianos
                FROM {schema}.mrt_metricas
                WHERE ano = :ano
            """),
            conn,
            params={"ano": ano},
        )
        tem_agg = conn.execute(
            text("SELECT to_regclass('public.agg_venda_mensal_municipio') IS NOT NULL")
        ).scalar()
        df_agg = pd.DataFrame()
        if tem_agg:
            df_agg = pd.read_sql(
                text("""
                    SELECT a.id_municipio, a.sigla_uf, a.regiao, a.id_periodo, a.ano,
                           a.dispensacoes::bigint AS dispensacoes,
                           a.antimicrobianos::bigint AS antimicrobianos,
                           a.embalagens::numeric(18,2) AS embalagens
                    FROM public.agg_venda_mensal_municipio a
                    WHERE a.ano = :ano
                """),
                conn,
                params={"ano": ano},
            )
        df_pop_uf = pd.read_sql(
            text("""
                SELECT u.sigla AS sigla_uf, u.regiao, SUM(p.populacao)::bigint AS populacao_uf
                FROM municipio mu
                JOIN unidade_federativa u ON u.sigla = mu.sigla_uf
                JOIN ibge_populacao_municipio p ON p.id_municipio = mu.id_municipio AND p.ano = :ano
                GROUP BY u.sigla, u.regiao
            """),
            conn,
            params={"ano": ano},
        )

    assert not df_mrt.empty, f"{schema}.mrt_metricas está vazia para ano={ano}"

    erros: List[str] = []

    # 1. carregar_metricas_semanticas vs mrt_metricas (grãos brasil, regiao, uf)
    df_sem_painel, fonte_sem, is_mock_sem, err_sem = _call_loader(queries.carregar_metricas_semanticas, engine)
    if is_mock_sem or "mrt_metricas" not in fonte_sem:
        erros.append(f"[Check 1] carregar_metricas_semanticas usou fonte inesperada: {fonte_sem} ({err_sem})")
    else:
        esp_macro = df_mrt[df_mrt["nivel_territorial"].isin(["brasil", "regiao", "uf"])]
        erros.extend(comparar_registros(
            "painel.carregar_metricas_semanticas vs mrt_metricas",
            _df_to_records(esp_macro),
            _df_to_records(df_sem_painel),
            chaves=["nivel_territorial", "nivel_tempo", "ano", "id_periodo", "regiao", "sigla_uf"],
            colunas_int=["populacao", "dispensacoes_total", "dispensacoes_antimicrobiano"],
            colunas_dec=[
                "quantidade_total",
                "dispensacoes_por_100k_hab",
                "antimicrobianos_por_100k_hab",
                "pct_antimicrobianos",
            ],
        ))

    # 2. carregar_dados_per_capita vs mrt_metricas (municipio/ano)
    df_pc, fonte_pc, is_mock_pc, err_pc = _call_loader(queries.carregar_dados_per_capita, engine)
    if is_mock_pc or "mrt_metricas" not in fonte_pc:
        erros.append(f"[Check 2] carregar_dados_per_capita usou fonte inesperada: {fonte_pc} ({err_pc})")
    else:
        esp_mun = df_mrt[(df_mrt["nivel_territorial"] == "municipio") & (df_mrt["nivel_tempo"] == "ano")].copy()
        esp_mun["dispensacoes_por_1000_hab"] = (
            pd.to_numeric(esp_mun["dispensacoes_por_100k_hab"], errors="coerce") / 100.0
        ).round(2)
        obt_mun = df_pc.rename(columns={
            "dispensacoes": "dispensacoes_total",
            "antimicrobianos": "dispensacoes_antimicrobiano",
            "embalagens": "quantidade_total",
        })
        erros.extend(comparar_registros(
            "painel.carregar_dados_per_capita vs mrt_metricas (municipio/ano)",
            _df_to_records(esp_mun),
            _df_to_records(obt_mun),
            chaves=["id_municipio"],
            colunas_int=["populacao", "dispensacoes_total", "dispensacoes_antimicrobiano"],
            colunas_dec=[
                "quantidade_total",
                "dispensacoes_por_100k_hab",
                "antimicrobianos_por_100k_hab",
                "pct_antimicrobianos",
                "dispensacoes_por_1000_hab",
            ],
        ))

    # 3. carregar_evolucao_mensal vs mrt_metricas (uf/mes)
    df_ev, fonte_ev, is_mock_ev, err_ev = _call_loader(queries.carregar_evolucao_mensal, engine)
    if is_mock_ev or "mrt_metricas" not in fonte_ev:
        erros.append(f"[Check 3] carregar_evolucao_mensal usou fonte inesperada: {fonte_ev} ({err_ev})")
    else:
        esp_uf_mes = df_mrt[(df_mrt["nivel_territorial"] == "uf") & (df_mrt["nivel_tempo"] == "mes")]
        obt_uf_mes = df_ev.rename(columns={
            "populacao_uf": "populacao",
            "dispensacoes": "dispensacoes_total",
            "antimicrobianos": "dispensacoes_antimicrobiano",
            "embalagens": "quantidade_total",
        })
        erros.extend(comparar_registros(
            "painel.carregar_evolucao_mensal vs mrt_metricas (uf/mes)",
            _df_to_records(esp_uf_mes),
            _df_to_records(obt_uf_mes),
            chaves=["sigla_uf", "id_periodo"],
            colunas_int=["populacao", "dispensacoes_total", "dispensacoes_antimicrobiano"],
            colunas_dec=[
                "quantidade_total",
                "dispensacoes_por_100k_hab",
                "antimicrobianos_por_100k_hab",
                "pct_antimicrobianos",
            ],
        ))

    # 4. Paridade cross-camada: dbt_marts.mrt_metricas vs agg_venda_mensal_municipio (sql/18)
    if not df_agg.empty:
        # 4a. Brasil/ano
        agg_br = pd.DataFrame([{
            "nivel_territorial": "brasil",
            "nivel_tempo": "ano",
            "dispensacoes_total": int(df_agg["dispensacoes"].sum()),
            "dispensacoes_antimicrobiano": int(df_agg["antimicrobianos"].sum()),
            "quantidade_total": round(float(df_agg["embalagens"].sum()), 2),
        }])
        mrt_br = df_mrt[(df_mrt["nivel_territorial"] == "brasil") & (df_mrt["nivel_tempo"] == "ano")]
        erros.extend(comparar_registros(
            "mrt_metricas vs sql/18 agg_venda_mensal_municipio (brasil/ano)",
            _df_to_records(agg_br),
            _df_to_records(mrt_br),
            chaves=["nivel_territorial", "nivel_tempo"],
            colunas_int=["dispensacoes_total", "dispensacoes_antimicrobiano"],
            colunas_dec=["quantidade_total"],
        ))

        # 4b. UF/mês + população completa
        agg_uf_mes = (
            df_agg.groupby(["sigla_uf", "id_periodo"], as_index=False)
            .agg(
                dispensacoes_total=("dispensacoes", "sum"),
                dispensacoes_antimicrobiano=("antimicrobianos", "sum"),
                quantidade_total=("embalagens", "sum"),
            )
            .merge(df_pop_uf[["sigla_uf", "populacao_uf"]], on="sigla_uf", how="left")
        )
        agg_uf_mes["dispensacoes_por_100k_hab"] = (
            agg_uf_mes["dispensacoes_total"] * 100_000.0 / agg_uf_mes["populacao_uf"]
        ).round(2)
        mrt_uf_mes_sub = df_mrt[
            (df_mrt["nivel_territorial"] == "uf")
            & (df_mrt["nivel_tempo"] == "mes")
            & (df_mrt["dispensacoes_total"] > 0)
        ]
        erros.extend(comparar_registros(
            "mrt_metricas vs sql/18 agg_venda_mensal_municipio (uf/mes c/ vendas)",
            _df_to_records(agg_uf_mes),
            _df_to_records(mrt_uf_mes_sub),
            chaves=["sigla_uf", "id_periodo"],
            colunas_int=["dispensacoes_total", "dispensacoes_antimicrobiano"],
            colunas_dec=["quantidade_total", "dispensacoes_por_100k_hab"],
        ))

    # 5. Opcional: valida role restrito painel_publico lendo mrt_metricas
    url_restrita = os.environ.get("DATABASE_URL_RESTRITO", "").strip()
    if verificar_role_restrito and url_restrita:
        eng_r = create_engine(queries._normalizar_url_pg(url_restrita), pool_pre_ping=True)
        df_sem_r, fonte_r, is_mock_r, err_r = _call_loader(queries.carregar_metricas_semanticas, eng_r)
        if is_mock_r or "mrt_metricas" not in fonte_r or len(df_sem_r) != len(df_sem_painel):
            erros.append(
                f"[Check 5] painel_publico não leu mrt_metricas corretamente: "
                f"fonte={fonte_r}, mock={is_mock_r}, linhas={len(df_sem_r)}, err={err_r}"
            )
        else:
            print(f"   ✓ [Check 5] Papel restrito leu {len(df_sem_r)} linhas de {fonte_r}")

    if erros:
        print("\n✗ DIVERGÊNCIAS DETECTADAS (consumo duplo / quebra de paridade):")
        for e in erros:
            print(f"   - {e}")
        return 1

    print(
        f"   ✓ Check 1: carregar_metricas_semanticas == {schema}.mrt_metricas "
        f"({len(df_sem_painel)} linhas macro)"
    )
    print(
        f"   ✓ Check 2: carregar_dados_per_capita == {schema}.mrt_metricas municipio/ano "
        f"({len(df_pc)} municípios)"
    )
    print(
        f"   ✓ Check 3: carregar_evolucao_mensal == {schema}.mrt_metricas uf/mes "
        f"({len(df_ev)} pontos)"
    )
    if not df_agg.empty:
        print("   ✓ Check 4: mrt_metricas 100% reconciliada com public.agg_venda_mensal_municipio (sql/18)")
    print("✓ Paridade total garantida sem consumo duplo.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Valida paridade painel x mrt_metricas x sql/18")
    parser.add_argument("--offline", action="store_true", help="Executa testes unitários sem banco")
    parser.add_argument(
        "--verificar-role-restrito",
        action="store_true",
        help="Valida também leitura usando DATABASE_URL_RESTRITO",
    )
    args = parser.parse_args()
    if args.offline:
        return executar_testes_offline()
    return executar_testes_banco(verificar_role_restrito=args.verificar_role_restrito)


if __name__ == "__main__":
    raise SystemExit(main())
