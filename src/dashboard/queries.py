"""Camada de acesso a dados (Camada Semântica, Views Agregadas e Role Restrito LGPD).

Centraliza todas as consultas SQL do painel FarmaData:
  - Prioriza a camada semântica do dbt (`{SEMANTIC_SCHEMA}.mrt_metricas`, Issue #41)
    para as métricas canônicas (dispensações, taxas por 100 mil/1.000 hab e
    % antimicrobianos) em todos os grãos, evitando consumo duplo, e usa as
    tabelas/views agregadas (`sql/16`, `sql/17`, `sql/18`) para dimensões
    complementares (princípios ativos, CID-10, embalagens por classe) e fallback
    rápido (< 7 s na 1ª carga, ADR-005).
  - Suporta conexão dedicada `DATABASE_URL_RESTRITO` (Issue 7) para as consultas
    sensíveis (perfil sexo/idade e diagnósticos CID-10), aplicando supressão K >= 5
    no próprio SQL e bloqueando fallback à `fato_venda_medicamento` bruta quando
    o role restrito estiver ativo.
"""

from __future__ import annotations

import json
import os
import re
from typing import Dict, Optional, Tuple

import numpy as np
import pandas as pd
import streamlit as st
from sqlalchemy import create_engine, text

from analytics import FAIXAS, MESES_ABREV, corrigir_anel_geojson

ANO_RECORTE = int(os.environ.get("ANO_RECORTE", "2020"))
POP_MIN_PER_CAPITA = 30_000
MIN_VENDAS_POR_MIL = 10.0
K_MIN = 5

FAIXA_SQL = """CASE WHEN {c} < 5 THEN '0-4' WHEN {c} < 15 THEN '5-14' WHEN {c} < 20 THEN '15-19'
    WHEN {c} < 30 THEN '20-29' WHEN {c} < 40 THEN '30-39' WHEN {c} < 50 THEN '40-49'
    WHEN {c} < 60 THEN '50-59' WHEN {c} < 70 THEN '60-69' WHEN {c} < 80 THEN '70-79' ELSE '80+' END"""

DIR_MALHAS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "geo")

# Metadados representativos das 27 UFs para fallback de contingência offline
UF_CATALOGO = [
    ("AC", 12, "Norte", 894_470, 1140, 0.088),
    ("AL", 27, "Nordeste", 3_351_543, 1010, 0.132),
    ("AM", 13, "Norte", 4_207_714, 1180, 0.085),
    ("AP", 16, "Norte", 861_773, 1210, 0.082),
    ("BA", 29, "Nordeste", 14_930_634, 1120, 0.145),
    ("CE", 23, "Nordeste", 9_187_103, 1150, 0.143),
    ("DF", 53, "Centro-Oeste", 3_055_149, 2910, 0.128),
    ("ES", 32, "Sudeste", 4_064_052, 1980, 0.158),
    ("GO", 52, "Centro-Oeste", 7_113_540, 1920, 0.137),
    ("MA", 21, "Nordeste", 7_114_598, 940, 0.118),
    ("MG", 31, "Sudeste", 21_292_666, 1890, 0.174),
    ("MS", 50, "Centro-Oeste", 2_809_394, 1960, 0.144),
    ("MT", 51, "Centro-Oeste", 3_526_220, 1870, 0.116),
    ("PA", 15, "Norte", 8_690_745, 1020, 0.105),
    ("PB", 25, "Nordeste", 4_039_277, 1090, 0.152),
    ("PE", 26, "Nordeste", 9_616_621, 1160, 0.146),
    ("PI", 22, "Nordeste", 3_281_480, 1030, 0.144),
    ("PR", 41, "Sul", 11_516_840, 2240, 0.167),
    ("RJ", 33, "Sudeste", 17_366_189, 2320, 0.184),
    ("RN", 24, "Nordeste", 3_534_165, 1190, 0.146),
    ("RO", 11, "Norte", 1_796_460, 1540, 0.110),
    ("RR", 14, "Norte", 631_181, 1360, 0.076),
    ("RS", 43, "Sul", 11_422_973, 2410, 0.198),
    ("SC", 42, "Sul", 7_252_502, 2480, 0.164),
    ("SE", 28, "Nordeste", 2_318_822, 1180, 0.133),
    ("SP", 35, "Sudeste", 46_289_333, 2540, 0.171),
    ("TO", 17, "Norte", 1_590_248, 1460, 0.119),
]

UF_REGIAO_MAP: Dict[str, str] = {u[0]: u[2] for u in UF_CATALOGO}


def _normalizar_url_pg(raw: str) -> str:
    if raw.startswith("postgresql://"):
        return raw.replace("postgresql://", "postgresql+psycopg2://", 1)
    if raw.startswith("postgres://"):
        return raw.replace("postgres://", "postgresql+psycopg2://", 1)
    return raw


def get_semantic_schema() -> str:
    schema = os.environ.get("SEMANTIC_SCHEMA", "dbt_marts").strip()
    if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", schema):
        return "dbt_marts"
    return schema


SEMANTIC_SCHEMA = get_semantic_schema()


@st.cache_resource
def get_engines():
    """Inicializa engine padrão e engine restrito opcional (Issue 7 — LGPD)."""
    url_padrao = _normalizar_url_pg(
        os.environ.get(
            "DATABASE_URL",
            "postgresql+psycopg2://postgres:postgres@localhost:5432/farmadata",
        )
    )
    url_restrita_raw = os.environ.get("DATABASE_URL_RESTRITO", "").strip()

    engine = None
    erro_conn = None
    try:
        engine = create_engine(url_padrao, pool_pre_ping=True, connect_args={"connect_timeout": 3})
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception as exc:
        engine = None
        erro_conn = str(exc)

    engine_restrito = engine
    usando_role_restrito = False
    if url_restrita_raw:
        try:
            eng_r = create_engine(
                _normalizar_url_pg(url_restrita_raw),
                pool_pre_ping=True,
                connect_args={"connect_timeout": 3},
            )
            with eng_r.connect() as conn:
                conn.execute(text("SELECT 1"))
            engine_restrito = eng_r
            usando_role_restrito = True
        except Exception as exc:
            erro_conn = erro_conn or f"Role restrito indisponível: {exc}"

    return engine, engine_restrito, usando_role_restrito, erro_conn


def verificar_freshness(engine) -> Tuple[Optional[str], Optional[str]]:
    """Consulta a função canônica `checar_freshness` (sql/13_controle_build.sql)."""
    if not engine:
        return None, None
    try:
        with engine.connect() as conn:
            status = conn.execute(
                text("SELECT status FROM checar_freshness('fato_venda_medicamento', 24, 48)")
            ).scalar()
        return status, None
    except Exception as exc:
        return None, str(exc)


def _tabela_ou_view_populada(engine, relacao: str) -> bool:
    try:
        with engine.connect() as conn:
            existe = conn.execute(text("SELECT to_regclass(:r) IS NOT NULL"), {"r": relacao}).scalar()
            if not existe:
                return False
            tem_linha = conn.execute(text(f"SELECT 1 FROM {relacao} LIMIT 1")).scalar()
            return tem_linha is not None
    except Exception:
        return False


def _normalizar_cols_numericas(df: pd.DataFrame, cols) -> pd.DataFrame:
    """Converte colunas Decimal/Numéricas do PostgreSQL para float64 no pandas."""
    for col in cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


_COLS_NUM_PER_CAPITA = (
    "populacao", "dispensacoes", "antimicrobianos", "portaria_344",
    "embalagens", "embalagens_antimicrobianos", "embalagens_portaria_344",
    "dispensacoes_por_100k_hab", "antimicrobianos_por_100k_hab", "pct_antimicrobianos",
    "dispensacoes_por_1000_hab", "embalagens_por_1000_hab",
)


# -----------------------------------------------------------------------------
# 1. Territorial Municipal Per Capita (dbt_marts.mrt_metricas -> sql/18 -> fato)
# -----------------------------------------------------------------------------
@st.cache_data(ttl=3600)
def carregar_dados_per_capita(_engine) -> Tuple[pd.DataFrame, str, bool, Optional[str]]:
    if _engine:
        # Prioridade 1: camada semântica dbt_marts.mrt_metricas (Issue #41 — evita consumo duplo)
        mrt_rel = f"{SEMANTIC_SCHEMA}.mrt_metricas"
        if _tabela_ou_view_populada(_engine, mrt_rel):
            tem_agg = _tabela_ou_view_populada(_engine, "agg_venda_mensal_municipio")
            cte_emb = """
            WITH agg_emb AS (
                SELECT id_municipio,
                       SUM(embalagens_antimicrobianos)::numeric(18,2) AS embalagens_antimicrobianos,
                       SUM(embalagens_portaria_344)::numeric(18,2) AS embalagens_portaria_344
                FROM agg_venda_mensal_municipio
                WHERE ano = :ano
                GROUP BY id_municipio
            )
            """ if tem_agg else ""
            join_emb = "LEFT JOIN agg_emb e ON e.id_municipio = m.id_municipio" if tem_agg else ""
            sel_emb = """
                   COALESCE(e.embalagens_antimicrobianos, 0)::numeric(18,2) AS embalagens_antimicrobianos,
                   COALESCE(e.embalagens_portaria_344, 0)::numeric(18,2) AS embalagens_portaria_344,""" if tem_agg else """
                   COALESCE(ROUND(m.quantidade_total::numeric * m.dispensacoes_antimicrobiano
                       / NULLIF(m.dispensacoes_total, 0), 2), 0)::numeric(18,2) AS embalagens_antimicrobianos,
                   (m.quantidade_total::numeric - COALESCE(ROUND(m.quantidade_total::numeric * m.dispensacoes_antimicrobiano
                       / NULLIF(m.dispensacoes_total, 0), 2), 0))::numeric(18,2) AS embalagens_portaria_344,"""
            sql_mrt = f"""
            {cte_emb}
            SELECT m.id_municipio,
                   mu.nome_municipio,
                   m.sigla_uf,
                   m.regiao,
                   m.populacao::bigint AS populacao,
                   m.dispensacoes_total::bigint AS dispensacoes,
                   m.dispensacoes_antimicrobiano::bigint AS antimicrobianos,
                   (m.dispensacoes_total - m.dispensacoes_antimicrobiano)::bigint AS portaria_344,
                   m.quantidade_total::numeric(18,2) AS embalagens,
                   {sel_emb}
                   m.dispensacoes_por_100k_hab::numeric(18,2) AS dispensacoes_por_100k_hab,
                   m.antimicrobianos_por_100k_hab::numeric(18,2) AS antimicrobianos_por_100k_hab,
                   m.pct_antimicrobianos::numeric(18,2) AS pct_antimicrobianos,
                   ROUND(m.dispensacoes_por_100k_hab / 100.0, 2) AS dispensacoes_por_1000_hab,
                   ROUND(m.quantidade_total::numeric / NULLIF(m.populacao, 0) * 1000, 2) AS embalagens_por_1000_hab
            FROM {mrt_rel} m
            JOIN municipio mu ON mu.id_municipio = m.id_municipio
            {join_emb}
            WHERE m.ano = :ano
              AND m.nivel_territorial = 'municipio'
              AND m.nivel_tempo = 'ano'
            ORDER BY m.id_municipio;
            """
            try:
                df = pd.read_sql(text(sql_mrt), _engine, params={"ano": ANO_RECORTE})
                if not df.empty:
                    df = _normalizar_cols_numericas(df, _COLS_NUM_PER_CAPITA)
                    return df, f"{mrt_rel} (camada semântica)", False, None
            except Exception:
                pass

        # Caminho rápido alternativo: view materializada agg_venda_mensal_municipio (sql/18)
        if _tabela_ou_view_populada(_engine, "agg_venda_mensal_municipio"):
            sql_agg = """
            SELECT a.id_municipio,
                   a.nome_municipio,
                   a.sigla_uf,
                   a.regiao,
                   p.populacao,
                   SUM(a.dispensacoes)::bigint AS dispensacoes,
                   SUM(a.antimicrobianos)::bigint AS antimicrobianos,
                   SUM(a.portaria_344)::bigint AS portaria_344,
                   SUM(a.embalagens)::numeric(18,2) AS embalagens,
                   SUM(a.embalagens_antimicrobianos)::numeric(18,2) AS embalagens_antimicrobianos,
                   SUM(a.embalagens_portaria_344)::numeric(18,2) AS embalagens_portaria_344,
                   ROUND(SUM(a.dispensacoes)::numeric * 100000.0 / NULLIF(p.populacao, 0), 2)
                       AS dispensacoes_por_100k_hab,
                   ROUND(SUM(a.antimicrobianos)::numeric * 100000.0 / NULLIF(p.populacao, 0), 2)
                       AS antimicrobianos_por_100k_hab,
                   ROUND(SUM(a.antimicrobianos)::numeric * 100.0 / NULLIF(SUM(a.dispensacoes), 0), 2)
                       AS pct_antimicrobianos,
                   ROUND(SUM(a.dispensacoes)::numeric / NULLIF(p.populacao, 0) * 1000, 2)
                       AS dispensacoes_por_1000_hab,
                   ROUND(SUM(a.embalagens)::numeric / NULLIF(p.populacao, 0) * 1000, 2)
                       AS embalagens_por_1000_hab
            FROM agg_venda_mensal_municipio a
            LEFT JOIN ibge_populacao_municipio p
                   ON p.id_municipio = a.id_municipio AND p.ano = :ano
            WHERE a.ano = :ano
            GROUP BY a.id_municipio, a.nome_municipio, a.sigla_uf, a.regiao, p.populacao;
            """
            try:
                df = pd.read_sql(text(sql_agg), _engine, params={"ano": ANO_RECORTE})
                if not df.empty:
                    df = _normalizar_cols_numericas(df, _COLS_NUM_PER_CAPITA)
                    return df, "agg_venda_mensal_municipio (sql/18)", False, None
            except Exception:
                pass

        # Caminho alternativo: mart intermediário fct_venda_mensal_municipio
        mart_rel = f"{SEMANTIC_SCHEMA}.fct_venda_mensal_municipio"
        if _tabela_ou_view_populada(_engine, mart_rel):
            sql_mart = f"""
            SELECT m.id_municipio,
                   mu.nome_municipio,
                   m.sigla_uf,
                   m.regiao,
                   MAX(m.populacao)::bigint AS populacao,
                   SUM(m.total_dispensacoes)::bigint AS dispensacoes,
                   SUM(m.dispensacoes_antimicrobiano)::bigint AS antimicrobianos,
                   (SUM(m.total_dispensacoes) - SUM(m.dispensacoes_antimicrobiano))::bigint AS portaria_344,
                   SUM(m.quantidade_total)::numeric(18,2) AS embalagens,
                   ROUND(SUM(m.total_dispensacoes)::numeric * 100000.0 / NULLIF(MAX(m.populacao), 0), 2)
                       AS dispensacoes_por_100k_hab,
                   ROUND(SUM(m.dispensacoes_antimicrobiano)::numeric * 100000.0 / NULLIF(MAX(m.populacao), 0), 2)
                       AS antimicrobianos_por_100k_hab,
                   ROUND(SUM(m.dispensacoes_antimicrobiano)::numeric * 100.0 / NULLIF(SUM(m.total_dispensacoes), 0), 2)
                       AS pct_antimicrobianos,
                   ROUND(SUM(m.total_dispensacoes)::numeric / NULLIF(MAX(m.populacao), 0) * 1000, 2)
                       AS dispensacoes_por_1000_hab,
                   ROUND(SUM(m.quantidade_total)::numeric / NULLIF(MAX(m.populacao), 0) * 1000, 2)
                       AS embalagens_por_1000_hab
            FROM {mart_rel} m
            JOIN municipio mu ON mu.id_municipio = m.id_municipio
            WHERE m.ano = :ano
            GROUP BY m.id_municipio, mu.nome_municipio, m.sigla_uf, m.regiao;
            """
            try:
                df = pd.read_sql(text(sql_mart), _engine, params={"ano": ANO_RECORTE})
                if not df.empty:
                    df = _normalizar_cols_numericas(df, _COLS_NUM_PER_CAPITA)
                    df["embalagens_antimicrobianos"] = np.where(
                        df["dispensacoes"] > 0,
                        (df["embalagens"] * (df["antimicrobianos"] / df["dispensacoes"])).round(2),
                        0.0,
                    )
                    df["embalagens_portaria_344"] = (df["embalagens"] - df["embalagens_antimicrobianos"]).round(2)
                    return df, mart_rel, False, None
            except Exception:
                pass

        # Fallback: varredura na fato_venda_medicamento
        sql_fato = """
        SELECT m.id_municipio,
               m.nome_municipio,
               m.sigla_uf,
               m.regiao,
               p.populacao,
               COUNT(*)::bigint AS dispensacoes,
               COUNT(*) FILTER (WHERE f.eh_antimicrobiano)::bigint AS antimicrobianos,
               (COUNT(*) - COUNT(*) FILTER (WHERE f.eh_antimicrobiano))::bigint AS portaria_344,
               COALESCE(SUM(f.quantidade_vendida), 0)::numeric(18,2) AS embalagens,
               COALESCE(SUM(f.quantidade_vendida) FILTER (WHERE f.eh_antimicrobiano), 0)::numeric(18,2)
                   AS embalagens_antimicrobianos,
               COALESCE(SUM(f.quantidade_vendida) FILTER (WHERE NOT f.eh_antimicrobiano), 0)::numeric(18,2)
                   AS embalagens_portaria_344,
               ROUND(COUNT(*)::numeric * 100000.0 / NULLIF(p.populacao, 0), 2) AS dispensacoes_por_100k_hab,
               ROUND(COUNT(*) FILTER (WHERE f.eh_antimicrobiano)::numeric * 100000.0 / NULLIF(p.populacao, 0), 2)
                   AS antimicrobianos_por_100k_hab,
               ROUND(COUNT(*) FILTER (WHERE f.eh_antimicrobiano)::numeric * 100.0 / NULLIF(COUNT(*), 0), 2)
                   AS pct_antimicrobianos,
               ROUND(COUNT(*)::numeric / NULLIF(p.populacao, 0) * 1000, 2) AS dispensacoes_por_1000_hab,
               ROUND(COALESCE(SUM(f.quantidade_vendida), 0)::numeric / NULLIF(p.populacao, 0) * 1000, 2)
                   AS embalagens_por_1000_hab
        FROM fato_venda_medicamento f
        JOIN dim_municipio m ON f.sk_municipio = m.sk_municipio
        LEFT JOIN ibge_populacao_municipio p
               ON p.id_municipio = m.id_municipio AND p.ano = :ano
        WHERE (f.id_periodo / 100) = :ano
        GROUP BY m.id_municipio, m.nome_municipio, m.sigla_uf, m.regiao, p.populacao;
        """
        try:
            df = pd.read_sql(text(sql_fato), _engine, params={"ano": ANO_RECORTE})
            if not df.empty:
                df = _normalizar_cols_numericas(df, _COLS_NUM_PER_CAPITA)
                return df, "fato_venda_medicamento", False, None
            return mock_per_capita(), "mock", True, "Consulta municipal retornou 0 linhas."
        except Exception as exc:
            return mock_per_capita(), "mock", True, str(exc)

    return mock_per_capita(), "mock", True, "Banco de dados inacessível"


def mock_per_capita() -> pd.DataFrame:
    """Mock cobrindo todas as 27 UFs e 5 regiões para testes e modo demonstração."""
    rng = np.random.default_rng(2020)
    capitais = {
        "AC": ("Rio Branco", 413_418), "AL": ("Maceió", 1_025_360), "AM": ("Manaus", 2_219_580),
        "AP": ("Macapá", 512_902), "BA": ("Salvador", 2_886_698), "CE": ("Fortaleza", 2_686_612),
        "DF": ("Brasília", 3_055_149), "ES": ("Vitória", 365_855), "GO": ("Goiânia", 1_536_097),
        "MA": ("São Luís", 1_108_975), "MG": ("Belo Horizonte", 2_521_564), "MS": ("Campo Grande", 906_092),
        "MT": ("Cuiabá", 618_124), "PA": ("Belém", 1_499_641), "PB": ("João Pessoa", 817_511),
        "PE": ("Recife", 1_653_461), "PI": ("Teresina", 868_075), "PR": ("Curitiba", 1_948_626),
        "RJ": ("Rio de Janeiro", 6_747_815), "RN": ("Natal", 890_480), "RO": ("Porto Velho", 539_354),
        "RR": ("Boa Vista", 419_652), "RS": ("Porto Alegre", 1_488_252), "SC": ("Florianópolis", 508_826),
        "SE": ("Aracaju", 664_908), "SP": ("São Paulo", 12_325_232), "TO": ("Palmas", 306_296),
    }
    extras = [
        ("Campinas", "SP", 1_213_792), ("Ribeirão Preto", "SP", 711_825), ("Sorocaba", "SP", 687_357),
        ("Uberlândia", "MG", 699_097), ("Pouso Alegre", "MG", 152_549), ("Niterói", "RJ", 515_317),
        ("Londrina", "PR", 575_377), ("Maringá", "PR", 430_157), ("Pato Branco", "PR", 83_843),
        ("Caxias do Sul", "RS", 517_451), ("Passo Fundo", "RS", 204_722), ("Joinville", "SC", 597_658),
        ("Blumenau", "SC", 361_855), ("Feira de Santana", "BA", 619_609), ("Juazeiro do Norte", "CE", 276_264),
        ("Dourados", "MS", 225_495), ("Sinop", "MT", 146_005), ("Santarém", "PA", 306_480),
        ("Imperatriz", "MA", 259_337), ("Vila Velha", "ES", 501_325), ("Anápolis", "GO", 391_772),
    ]
    renda_uf = {u[0]: u[4] for u in UF_CATALOGO}

    rows = []
    idx = 1
    for uf, _cod, reg, _pop_uf, _r, _p60 in UF_CATALOGO:
        cap_nome, cap_pop = capitais[uf]
        municipios_uf = [(cap_nome, cap_pop)] + [(n, p) for n, u, p in extras if u == uf]
        for nome, pop in municipios_uf:
            # Simula relação positiva com renda e o outlier do DF (alta rede pública)
            fator_renda = renda_uf[uf] / 1800.0
            taxa_base = 135.0 if uf == "DF" else (320.0 * fator_renda + rng.normal(0, 35.0))
            taxa_base = max(110.0, taxa_base)
            disp = int(round(taxa_base * pop / 1000.0))
            frac_anti = 0.68 if reg in ("Norte", "Nordeste") else 0.56
            anti = int(round(disp * frac_anti))
            p344 = disp - anti
            emb = round(disp * float(rng.uniform(1.52, 1.68)), 2)
            emb_anti = round(emb * (anti / disp), 2)
            rows.append({
                "id_municipio": idx,
                "nome_municipio": nome,
                "sigla_uf": uf,
                "regiao": reg,
                "populacao": pop,
                "dispensacoes": disp,
                "antimicrobianos": anti,
                "portaria_344": p344,
                "embalagens": emb,
                "embalagens_antimicrobianos": emb_anti,
                "embalagens_portaria_344": round(emb - emb_anti, 2),
                "dispensacoes_por_100k_hab": round(disp * 100000.0 / pop, 2),
                "antimicrobianos_por_100k_hab": round(anti * 100000.0 / pop, 2),
                "pct_antimicrobianos": round(anti * 100.0 / disp, 2),
                "dispensacoes_por_1000_hab": round(disp / pop * 1000.0, 2),
                "embalagens_por_1000_hab": round(emb / pop * 1000.0, 2),
            })
            idx += 1
    return pd.DataFrame(rows)


_COLS_NUM_SEMANTICA = (
    "populacao", "dispensacoes_total", "dispensacoes_antimicrobiano",
    "dispensacoes_portaria_344", "quantidade_total",
    "dispensacoes_por_100k_hab", "antimicrobianos_por_100k_hab", "pct_antimicrobianos",
)


# -----------------------------------------------------------------------------
# 1B. Métricas Canônicas da Camada Semântica (dbt_marts.mrt_metricas — Issue #41)
# -----------------------------------------------------------------------------
@st.cache_data(ttl=3600)
def carregar_metricas_semanticas(_engine) -> Tuple[pd.DataFrame, str, bool, Optional[str]]:
    """Lê os grãos macro ('brasil', 'regiao', 'uf') de `dbt_marts.mrt_metricas` sem re-agregar."""
    if _engine:
        mrt_rel = f"{SEMANTIC_SCHEMA}.mrt_metricas"
        if _tabela_ou_view_populada(_engine, mrt_rel):
            sql_mrt = f"""
            SELECT id_metrica,
                   nivel_territorial,
                   nivel_tempo,
                   ano,
                   id_periodo,
                   regiao,
                   sigla_uf,
                   populacao::bigint AS populacao,
                   dispensacoes_total::bigint AS dispensacoes_total,
                   dispensacoes_antimicrobiano::bigint AS dispensacoes_antimicrobiano,
                   (dispensacoes_total - dispensacoes_antimicrobiano)::bigint AS dispensacoes_portaria_344,
                   quantidade_total::numeric(18,2) AS quantidade_total,
                   dispensacoes_por_100k_hab::numeric(18,2) AS dispensacoes_por_100k_hab,
                   antimicrobianos_por_100k_hab::numeric(18,2) AS antimicrobianos_por_100k_hab,
                   pct_antimicrobianos::numeric(18,2) AS pct_antimicrobianos
            FROM {mrt_rel}
            WHERE ano = :ano
              AND nivel_territorial IN ('brasil', 'regiao', 'uf')
            ORDER BY nivel_territorial, nivel_tempo, id_periodo NULLS FIRST,
                     regiao NULLS FIRST, sigla_uf NULLS FIRST;
            """
            try:
                df = pd.read_sql(text(sql_mrt), _engine, params={"ano": ANO_RECORTE})
                if not df.empty:
                    df = _normalizar_cols_numericas(df, _COLS_NUM_SEMANTICA)
                    return df, f"{mrt_rel} (camada semântica)", False, None
            except Exception:
                pass

        # Fallback idêntico às regras de mrt_metricas.sql sobre sql/18 quando dbt ainda não rodou
        if _tabela_ou_view_populada(_engine, "agg_venda_mensal_municipio"):
            sql_fallback = """
            WITH periodos AS (
                SELECT DISTINCT ano, id_periodo
                FROM agg_venda_mensal_municipio
                WHERE ano = :ano
            ),
            base AS (
                SELECT p.ano,
                       p.id_periodo,
                       uf.regiao,
                       uf.sigla AS sigla_uf,
                       mu.id_municipio,
                       pop.populacao,
                       COALESCE(a.dispensacoes, 0) AS total_dispensacoes,
                       COALESCE(a.antimicrobianos, 0) AS dispensacoes_antimicrobiano,
                       COALESCE(a.embalagens, 0) AS quantidade_total
                FROM periodos p
                CROSS JOIN municipio mu
                JOIN unidade_federativa uf ON uf.sigla = mu.sigla_uf
                LEFT JOIN ibge_populacao_municipio pop
                       ON pop.id_municipio = mu.id_municipio AND pop.ano = p.ano
                LEFT JOIN agg_venda_mensal_municipio a
                       ON a.id_periodo = p.id_periodo AND a.id_municipio = mu.id_municipio
            ),
            agregado AS (
                SELECT CASE
                           WHEN GROUPING(sigla_uf) = 0 THEN 'uf'
                           WHEN GROUPING(regiao) = 0 THEN 'regiao'
                           ELSE 'brasil'
                       END AS nivel_territorial,
                       CASE WHEN GROUPING(id_periodo) = 0 THEN 'mes' ELSE 'ano' END AS nivel_tempo,
                       ano,
                       id_periodo,
                       regiao,
                       sigla_uf,
                       SUM(total_dispensacoes)::bigint AS dispensacoes_total,
                       SUM(dispensacoes_antimicrobiano)::bigint AS dispensacoes_antimicrobiano,
                       SUM(quantidade_total)::numeric(18,2) AS quantidade_total,
                       (SUM(populacao) / COUNT(DISTINCT id_periodo))::bigint AS populacao
                FROM base
                GROUP BY GROUPING SETS (
                    (ano, id_periodo, regiao, sigla_uf),
                    (ano, id_periodo, regiao),
                    (ano, id_periodo),
                    (ano, regiao, sigla_uf),
                    (ano, regiao),
                    (ano)
                )
            )
            SELECT concat_ws('|', nivel_territorial, nivel_tempo, ano, id_periodo, regiao, sigla_uf, NULL) AS id_metrica,
                   nivel_territorial,
                   nivel_tempo,
                   ano,
                   id_periodo,
                   regiao,
                   sigla_uf,
                   populacao,
                   dispensacoes_total,
                   dispensacoes_antimicrobiano,
                   (dispensacoes_total - dispensacoes_antimicrobiano)::bigint AS dispensacoes_portaria_344,
                   quantidade_total,
                   ROUND(dispensacoes_total * 100000.0 / NULLIF(populacao, 0), 2) AS dispensacoes_por_100k_hab,
                   ROUND(dispensacoes_antimicrobiano * 100000.0 / NULLIF(populacao, 0), 2) AS antimicrobianos_por_100k_hab,
                   ROUND(dispensacoes_antimicrobiano * 100.0 / NULLIF(dispensacoes_total, 0), 2) AS pct_antimicrobianos
            FROM agregado
            ORDER BY nivel_territorial, nivel_tempo, id_periodo NULLS FIRST,
                     regiao NULLS FIRST, sigla_uf NULLS FIRST;
            """
            try:
                df = pd.read_sql(text(sql_fallback), _engine, params={"ano": ANO_RECORTE})
                if not df.empty:
                    df = _normalizar_cols_numericas(df, _COLS_NUM_SEMANTICA)
                    return df, "agg_venda_mensal_municipio (fallback semântico sql/18)", False, None
            except Exception:
                pass

    return mock_metricas_semanticas(), "mock", True, "Camada semântica indisponível (usando simulação)"


def mock_metricas_semanticas() -> pd.DataFrame:
    """Agrega `mock_evolucao_mensal` nos 6 grãos de `mrt_metricas` mantendo razões soma/soma."""
    df_mes = mock_evolucao_mensal()
    df_mes["id_periodo_int"] = df_mes["id_periodo"].astype(int)
    rows = []

    def _emit(sub: pd.DataFrame, nivel_ter: str, nivel_tmp: str, id_per, reg, uf, pop_val: int) -> None:
        disp = int(sub["dispensacoes"].sum())
        anti = int(sub["antimicrobianos"].sum())
        emb = round(float(sub["embalagens"].sum()), 2)
        rows.append({
            "id_metrica": "|".join(
                str(x) for x in (nivel_ter, nivel_tmp, ANO_RECORTE, id_per, reg, uf) if x is not None
            ),
            "nivel_territorial": nivel_ter,
            "nivel_tempo": nivel_tmp,
            "ano": ANO_RECORTE,
            "id_periodo": id_per,
            "regiao": reg,
            "sigla_uf": uf,
            "populacao": int(pop_val),
            "dispensacoes_total": disp,
            "dispensacoes_antimicrobiano": anti,
            "dispensacoes_portaria_344": disp - anti,
            "quantidade_total": emb,
            "dispensacoes_por_100k_hab": round(disp * 100000.0 / pop_val, 2) if pop_val else None,
            "antimicrobianos_por_100k_hab": round(anti * 100000.0 / pop_val, 2) if pop_val else None,
            "pct_antimicrobianos": round(anti * 100.0 / disp, 2) if disp else None,
        })

    pop_ufs = df_mes.groupby("sigla_uf")["populacao_uf"].first()
    pop_reg = df_mes.groupby(["regiao", "sigla_uf"])["populacao_uf"].first().groupby("regiao").sum()
    pop_br = int(pop_ufs.sum())

    for (idp, reg, uf), sub in df_mes.groupby(["id_periodo_int", "regiao", "sigla_uf"]):
        _emit(sub, "uf", "mes", int(idp), reg, uf, int(pop_ufs[uf]))
    for (idp, reg), sub in df_mes.groupby(["id_periodo_int", "regiao"]):
        _emit(sub, "regiao", "mes", int(idp), reg, None, int(pop_reg[reg]))
    for idp, sub in df_mes.groupby("id_periodo_int"):
        _emit(sub, "brasil", "mes", int(idp), None, None, pop_br)
    for (reg, uf), sub in df_mes.groupby(["regiao", "sigla_uf"]):
        _emit(sub, "uf", "ano", None, reg, uf, int(pop_ufs[uf]))
    for reg, sub in df_mes.groupby("regiao"):
        _emit(sub, "regiao", "ano", None, reg, None, int(pop_reg[reg]))
    _emit(df_mes, "brasil", "ano", None, None, None, pop_br)

    return pd.DataFrame(rows)


# -----------------------------------------------------------------------------
# 2. Indicadores Socioeconômicos (IBGE PIB, Renda e Escolaridade)
# -----------------------------------------------------------------------------
@st.cache_data(ttl=3600)
def carregar_indicadores_socioeconomicos(_engine) -> Tuple[pd.DataFrame, pd.DataFrame, str, bool, Optional[str]]:
    if _engine:
        # Prioriza camada semântica (dbt_marts) quando disponível
        mart_mun = f"{SEMANTIC_SCHEMA}.fct_socioeconomico_municipio"
        mart_uf = f"{SEMANTIC_SCHEMA}.fct_socioeconomico_uf"
        if _tabela_ou_view_populada(_engine, mart_mun) and _tabela_ou_view_populada(_engine, mart_uf):
            sql_mun_mart = f"""
            SELECT f.id_municipio,
                   mu.codigo_ibge,
                   f.regiao,
                   f.pib_mil_reais,
                   f.renda_media_per_capita,
                   f.pct_sem_instrucao,
                   f.pct_superior
            FROM {mart_mun} f
            JOIN municipio mu ON mu.id_municipio = f.id_municipio
            WHERE f.ano = :ano;
            """
            sql_uf_mart = f"""
            SELECT f.sigla_uf,
                   u.codigo_ibge AS codigo_uf,
                   f.regiao,
                   f.renda_media_per_capita AS renda_uf,
                   f.pct_sem_instrucao AS sem_instrucao_uf,
                   f.pct_superior AS superior_uf
            FROM {mart_uf} f
            JOIN unidade_federativa u ON u.sigla = f.sigla_uf
            WHERE f.ano = :ano;
            """
            try:
                mun = pd.read_sql(text(sql_mun_mart), _engine, params={"ano": ANO_RECORTE})
                uf = pd.read_sql(text(sql_uf_mart), _engine, params={"ano": ANO_RECORTE})
                if not mun.empty and mun["pib_mil_reais"].notna().sum() > 0:
                    return mun, uf, f"{mart_mun} / {mart_uf}", False, None
            except Exception:
                pass

        # Caminho direto nas tabelas pequenas do IBGE (5.570 e 27 linhas)
        sql_mun = """
        SELECT mu.id_municipio,
               mu.codigo_ibge,
               uf.regiao,
               pib.pib_mil_reais,
               r.renda_media_per_capita,
               e.pct_sem_instrucao,
               e.pct_superior
        FROM municipio mu
        JOIN unidade_federativa uf ON uf.sigla = mu.sigla_uf
        LEFT JOIN ibge_pib_municipio pib
               ON pib.id_municipio = mu.id_municipio AND pib.ano = :ano
        LEFT JOIN ibge_renda_municipio r
               ON r.id_municipio = mu.id_municipio
              AND r.ano = (SELECT max(ano) FROM ibge_renda_municipio)
        LEFT JOIN ibge_escolaridade_municipio e
               ON e.id_municipio = mu.id_municipio
              AND e.ano = (SELECT max(ano) FROM ibge_escolaridade_municipio);
        """
        sql_uf = """
        SELECT u.sigla AS sigla_uf,
               u.codigo_ibge AS codigo_uf,
               u.regiao,
               r.renda_media_per_capita AS renda_uf,
               e.pct_sem_instrucao AS sem_instrucao_uf,
               e.pct_superior AS superior_uf
        FROM unidade_federativa u
        LEFT JOIN ibge_renda_uf r
               ON r.sigla_uf = u.sigla
              AND r.ano = (SELECT max(ano) FROM ibge_renda_uf)
        LEFT JOIN ibge_escolaridade_uf e
               ON e.sigla_uf = u.sigla
              AND e.ano = (SELECT max(ano) FROM ibge_escolaridade_uf);
        """
        try:
            mun = pd.read_sql(text(sql_mun), _engine, params={"ano": ANO_RECORTE})
            uf = pd.read_sql(text(sql_uf), _engine)
            if mun["pib_mil_reais"].notna().sum() == 0:
                return None, None, "mock", True, "ibge_pib_municipio vazia: rode make carga-socioeconomico"
            return mun, uf, "ibge_socioeconomico (tabelas IBGE)", False, None
        except Exception as exc:
            return None, None, "mock", True, str(exc)

    return None, None, "mock", True, "Banco de dados inacessível"


def mock_socioeconomico(df_vendas: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(17)
    renda_base = {u[0]: u[4] for u in UF_CATALOGO}

    mun = df_vendas[["id_municipio", "sigla_uf", "populacao"]].copy()
    mun["regiao"] = mun["sigla_uf"].map(UF_REGIAO_MAP).fillna("Sudeste")
    mun["renda_media_per_capita"] = [
        round(renda_base.get(uf, 1800) * float(rng.uniform(0.88, 1.18)), 1)
        for uf in mun["sigla_uf"]
    ]
    mun["pib_mil_reais"] = (mun["populacao"] * mun["renda_media_per_capita"] * 0.022).round(1)
    mun["pct_superior"] = (mun["renda_media_per_capita"] / 95.0).clip(4.0, 38.0).round(1)
    mun["pct_sem_instrucao"] = (58.0 - mun["pct_superior"] * 1.1).clip(10.0, 56.0).round(1)
    mun["codigo_ibge"] = np.nan

    uf_rows = []
    for sigla, cod_uf, reg, _pop, renda_u, _p60 in UF_CATALOGO:
        sup = round(min(38.0, max(6.0, renda_u / 95.0)), 1)
        sem_inst = round(min(56.0, max(12.0, 56.0 - sup * 1.05)), 1)
        uf_rows.append({
            "sigla_uf": sigla,
            "codigo_uf": np.nan,
            "regiao": reg,
            "renda_uf": float(renda_u),
            "sem_instrucao_uf": sem_inst,
            "superior_uf": sup,
        })
    uf_df = pd.DataFrame(uf_rows)
    return (
        mun[["id_municipio", "codigo_ibge", "regiao", "pib_mil_reais",
             "renda_media_per_capita", "pct_sem_instrucao", "pct_superior"]],
        uf_df,
    )


_COLS_NUM_EVOLUCAO = (
    "dispensacoes", "antimicrobianos", "portaria_344",
    "embalagens", "embalagens_antimicrobianos", "embalagens_portaria_344",
    "populacao_uf", "dispensacoes_por_100k_hab", "antimicrobianos_por_100k_hab",
    "pct_antimicrobianos",
)


# -----------------------------------------------------------------------------
# 3. Evolução Mensal por UF e Classe (dbt_marts.mrt_metricas -> sql/18 -> fato)
# -----------------------------------------------------------------------------
@st.cache_data(ttl=3600)
def carregar_evolucao_mensal(_engine) -> Tuple[pd.DataFrame, str, bool, Optional[str]]:
    if _engine:
        mrt_rel = f"{SEMANTIC_SCHEMA}.mrt_metricas"
        if _tabela_ou_view_populada(_engine, mrt_rel):
            tem_agg = _tabela_ou_view_populada(_engine, "agg_venda_mensal_municipio")
            cte_emb = """
            WITH agg_emb AS (
                SELECT sigla_uf,
                       id_periodo::integer AS id_periodo,
                       SUM(embalagens_antimicrobianos)::numeric(18,2) AS embalagens_antimicrobianos,
                       SUM(embalagens_portaria_344)::numeric(18,2) AS embalagens_portaria_344
                FROM agg_venda_mensal_municipio
                WHERE ano = :ano
                GROUP BY sigla_uf, id_periodo
            )
            """ if tem_agg else ""
            join_emb = (
                "LEFT JOIN agg_emb e ON e.sigla_uf = m.sigla_uf AND e.id_periodo = m.id_periodo"
                if tem_agg else ""
            )
            sel_emb = """
                   COALESCE(e.embalagens_antimicrobianos, 0)::numeric(18,2) AS embalagens_antimicrobianos,
                   COALESCE(e.embalagens_portaria_344, 0)::numeric(18,2) AS embalagens_portaria_344,""" if tem_agg else """
                   COALESCE(ROUND(m.quantidade_total::numeric * m.dispensacoes_antimicrobiano
                       / NULLIF(m.dispensacoes_total, 0), 2), 0)::numeric(18,2) AS embalagens_antimicrobianos,
                   (m.quantidade_total::numeric - COALESCE(ROUND(m.quantidade_total::numeric * m.dispensacoes_antimicrobiano
                       / NULLIF(m.dispensacoes_total, 0), 2), 0))::numeric(18,2) AS embalagens_portaria_344,"""
            sql_mrt = f"""
            {cte_emb}
            SELECT m.sigla_uf,
                   m.regiao,
                   m.id_periodo::text AS id_periodo,
                   m.ano,
                   (m.id_periodo % 100)::int AS mes,
                   m.dispensacoes_total::bigint AS dispensacoes,
                   m.dispensacoes_antimicrobiano::bigint AS antimicrobianos,
                   (m.dispensacoes_total - m.dispensacoes_antimicrobiano)::bigint AS portaria_344,
                   m.quantidade_total::numeric(18,2) AS embalagens,
                   {sel_emb}
                   m.populacao::bigint AS populacao_uf,
                   m.dispensacoes_por_100k_hab::numeric(18,2) AS dispensacoes_por_100k_hab,
                   m.antimicrobianos_por_100k_hab::numeric(18,2) AS antimicrobianos_por_100k_hab,
                   m.pct_antimicrobianos::numeric(18,2) AS pct_antimicrobianos
            FROM {mrt_rel} m
            {join_emb}
            WHERE m.ano = :ano
              AND m.nivel_territorial = 'uf'
              AND m.nivel_tempo = 'mes'
            ORDER BY m.id_periodo, m.sigla_uf;
            """
            try:
                df = pd.read_sql(text(sql_mrt), _engine, params={"ano": ANO_RECORTE})
                if not df.empty:
                    df = _normalizar_cols_numericas(df, _COLS_NUM_EVOLUCAO)
                    df["mes_abrev"] = df["mes"].map(MESES_ABREV)
                    return df, f"{mrt_rel} (camada semântica)", False, None
            except Exception:
                pass

        if _tabela_ou_view_populada(_engine, "agg_venda_mensal_municipio"):
            sql_agg = """
            WITH pop_uf AS (
                SELECT mu.sigla_uf, SUM(p.populacao)::bigint AS populacao_uf
                FROM municipio mu
                JOIN ibge_populacao_municipio p
                  ON p.id_municipio = mu.id_municipio AND p.ano = :ano
                GROUP BY mu.sigla_uf
            )
            SELECT a.sigla_uf,
                   a.regiao,
                   a.id_periodo::text AS id_periodo,
                   a.ano,
                   a.mes,
                   SUM(a.dispensacoes)::bigint AS dispensacoes,
                   SUM(a.antimicrobianos)::bigint AS antimicrobianos,
                   SUM(a.portaria_344)::bigint AS portaria_344,
                   SUM(a.embalagens)::numeric(18,2) AS embalagens,
                   SUM(a.embalagens_antimicrobianos)::numeric(18,2) AS embalagens_antimicrobianos,
                   SUM(a.embalagens_portaria_344)::numeric(18,2) AS embalagens_portaria_344,
                   p.populacao_uf,
                   ROUND(SUM(a.dispensacoes)::numeric * 100000.0 / NULLIF(p.populacao_uf, 0), 2)
                       AS dispensacoes_por_100k_hab,
                   ROUND(SUM(a.antimicrobianos)::numeric * 100000.0 / NULLIF(p.populacao_uf, 0), 2)
                       AS antimicrobianos_por_100k_hab,
                   ROUND(SUM(a.antimicrobianos)::numeric * 100.0 / NULLIF(SUM(a.dispensacoes), 0), 2)
                       AS pct_antimicrobianos
            FROM agg_venda_mensal_municipio a
            LEFT JOIN pop_uf p ON p.sigla_uf = a.sigla_uf
            WHERE a.ano = :ano
            GROUP BY a.sigla_uf, a.regiao, a.id_periodo, a.ano, a.mes, p.populacao_uf
            ORDER BY a.id_periodo, a.sigla_uf;
            """
            try:
                df = pd.read_sql(text(sql_agg), _engine, params={"ano": ANO_RECORTE})
                if not df.empty:
                    df = _normalizar_cols_numericas(df, _COLS_NUM_EVOLUCAO)
                    df["mes_abrev"] = df["mes"].map(MESES_ABREV)
                    return df, "agg_venda_mensal_municipio (sql/18)", False, None
            except Exception:
                pass

        mart_rel = f"{SEMANTIC_SCHEMA}.fct_venda_mensal_municipio"
        if _tabela_ou_view_populada(_engine, mart_rel):
            sql_mart = f"""
            WITH pop_uf AS (
                SELECT mu.sigla_uf, SUM(p.populacao)::bigint AS populacao_uf
                FROM municipio mu
                JOIN ibge_populacao_municipio p
                  ON p.id_municipio = mu.id_municipio AND p.ano = :ano
                GROUP BY mu.sigla_uf
            )
            SELECT m.sigla_uf,
                   m.regiao,
                   m.id_periodo::text AS id_periodo,
                   m.ano,
                   m.mes,
                   SUM(m.total_dispensacoes)::bigint AS dispensacoes,
                   SUM(m.dispensacoes_antimicrobiano)::bigint AS antimicrobianos,
                   (SUM(m.total_dispensacoes) - SUM(m.dispensacoes_antimicrobiano))::bigint AS portaria_344,
                   SUM(m.quantidade_total)::numeric(18,2) AS embalagens,
                   p.populacao_uf,
                   ROUND(SUM(m.total_dispensacoes)::numeric * 100000.0 / NULLIF(p.populacao_uf, 0), 2)
                       AS dispensacoes_por_100k_hab,
                   ROUND(SUM(m.dispensacoes_antimicrobiano)::numeric * 100000.0 / NULLIF(p.populacao_uf, 0), 2)
                       AS antimicrobianos_por_100k_hab,
                   ROUND(SUM(m.dispensacoes_antimicrobiano)::numeric * 100.0 / NULLIF(SUM(m.total_dispensacoes), 0), 2)
                       AS pct_antimicrobianos
            FROM {mart_rel} m
            LEFT JOIN pop_uf p ON p.sigla_uf = m.sigla_uf
            WHERE m.ano = :ano
            GROUP BY m.sigla_uf, m.regiao, m.id_periodo, m.ano, m.mes, p.populacao_uf
            ORDER BY m.id_periodo, m.sigla_uf;
            """
            try:
                df = pd.read_sql(text(sql_mart), _engine, params={"ano": ANO_RECORTE})
                if not df.empty:
                    df = _normalizar_cols_numericas(df, _COLS_NUM_EVOLUCAO)
                    df["embalagens_antimicrobianos"] = np.where(
                        df["dispensacoes"] > 0,
                        (df["embalagens"] * (df["antimicrobianos"] / df["dispensacoes"])).round(2),
                        0.0,
                    )
                    df["embalagens_portaria_344"] = (df["embalagens"] - df["embalagens_antimicrobianos"]).round(2)
                    df["mes_abrev"] = df["mes"].map(MESES_ABREV)
                    return df, mart_rel, False, None
            except Exception:
                pass

        sql_fato = """
        WITH pop_uf AS (
            SELECT mu.sigla_uf, SUM(p.populacao)::bigint AS populacao_uf
            FROM municipio mu
            JOIN ibge_populacao_municipio p
              ON p.id_municipio = mu.id_municipio AND p.ano = :ano
            GROUP BY mu.sigla_uf
        )
        SELECT m.sigla_uf,
               m.regiao,
               t.id_periodo::text AS id_periodo,
               t.ano,
               t.mes,
               COUNT(*)::bigint AS dispensacoes,
               COUNT(*) FILTER (WHERE f.eh_antimicrobiano)::bigint AS antimicrobianos,
               (COUNT(*) - COUNT(*) FILTER (WHERE f.eh_antimicrobiano))::bigint AS portaria_344,
               COALESCE(SUM(f.quantidade_vendida), 0)::numeric(18,2) AS embalagens,
               COALESCE(SUM(f.quantidade_vendida) FILTER (WHERE f.eh_antimicrobiano), 0)::numeric(18,2)
                   AS embalagens_antimicrobianos,
               COALESCE(SUM(f.quantidade_vendida) FILTER (WHERE NOT f.eh_antimicrobiano), 0)::numeric(18,2)
                   AS embalagens_portaria_344,
               p.populacao_uf,
               ROUND(COUNT(*)::numeric * 100000.0 / NULLIF(p.populacao_uf, 0), 2) AS dispensacoes_por_100k_hab,
               ROUND(COUNT(*) FILTER (WHERE f.eh_antimicrobiano)::numeric * 100000.0 / NULLIF(p.populacao_uf, 0), 2)
                   AS antimicrobianos_por_100k_hab,
               ROUND(COUNT(*) FILTER (WHERE f.eh_antimicrobiano)::numeric * 100.0 / NULLIF(COUNT(*), 0), 2)
                   AS pct_antimicrobianos
        FROM fato_venda_medicamento f
        JOIN dim_municipio m ON m.sk_municipio = f.sk_municipio
        JOIN dim_tempo t     ON t.sk_tempo = f.sk_tempo
        LEFT JOIN pop_uf p   ON p.sigla_uf = m.sigla_uf
        WHERE t.ano = :ano
        GROUP BY m.sigla_uf, m.regiao, t.id_periodo, t.ano, t.mes, p.populacao_uf
        ORDER BY t.id_periodo, m.sigla_uf;
        """
        try:
            df = pd.read_sql(text(sql_fato), _engine, params={"ano": ANO_RECORTE})
            if not df.empty:
                df = _normalizar_cols_numericas(df, _COLS_NUM_EVOLUCAO)
                df["mes_abrev"] = df["mes"].map(MESES_ABREV)
                return df, "fato_venda_medicamento", False, None
        except Exception as exc:
            return mock_evolucao_mensal(), "mock", True, str(exc)

    return mock_evolucao_mensal(), "mock", True, "Banco de dados inacessível"


def mock_evolucao_mensal() -> pd.DataFrame:
    rng = np.random.default_rng(99)
    covid_anti = {1: 1.01, 2: 0.99, 3: 1.07, 4: 0.77, 5: 0.89, 6: 0.96,
                  7: 1.02, 8: 1.03, 9: 1.00, 10: 1.02, 11: 1.04, 12: 1.06}
    covid_p344 = {1: 0.96, 2: 0.95, 3: 1.11, 4: 0.90, 5: 0.97, 6: 1.02,
                  7: 1.04, 8: 1.05, 9: 1.04, 10: 1.06, 11: 1.07, 12: 1.09}
    rows = []
    for uf, _cod, reg, pop, renda, _p60 in UF_CATALOGO:
        taxa_mes_base = (12.0 if uf == "DF" else 28.0 * (renda / 1800.0))
        frac_anti = 0.68 if reg in ("Norte", "Nordeste") else 0.56
        for mes in range(1, 13):
            anti = int(round(taxa_mes_base * frac_anti * covid_anti[mes] * (1 + rng.normal(0, 0.02)) * pop / 1000.0))
            p344 = int(round(taxa_mes_base * (1 - frac_anti) * covid_p344[mes] * (1 + rng.normal(0, 0.02)) * pop / 1000.0))
            disp = anti + p344
            emb_a = round(anti * 1.62, 2)
            emb_p = round(p344 * 1.50, 2)
            rows.append({
                "sigla_uf": uf,
                "regiao": reg,
                "id_periodo": f"{ANO_RECORTE}{mes:02d}",
                "ano": ANO_RECORTE,
                "mes": mes,
                "mes_abrev": MESES_ABREV[mes],
                "dispensacoes": disp,
                "antimicrobianos": anti,
                "portaria_344": p344,
                "embalagens": round(emb_a + emb_p, 2),
                "embalagens_antimicrobianos": emb_a,
                "embalagens_portaria_344": emb_p,
                "populacao_uf": pop,
                "dispensacoes_por_100k_hab": round(disp * 100000.0 / pop, 2),
                "antimicrobianos_por_100k_hab": round(anti * 100000.0 / pop, 2),
                "pct_antimicrobianos": round(anti * 100.0 / disp, 2),
            })
    return pd.DataFrame(rows)


# -----------------------------------------------------------------------------
# 4. Top Princípios Ativos por UF (Agregado sql/18 -> fato)
# -----------------------------------------------------------------------------
@st.cache_data(ttl=3600)
def carregar_top_principios_ativos(_engine) -> Tuple[pd.DataFrame, str, bool, Optional[str]]:
    if _engine:
        if _tabela_ou_view_populada(_engine, "agg_principio_ativo_uf"):
            sql_agg = """
            SELECT sigla_uf,
                   regiao,
                   principio_ativo,
                   eh_antimicrobiano,
                   CASE WHEN eh_antimicrobiano THEN 'Antimicrobianos' ELSE 'Psicotrópicos (Portaria 344)' END AS classe,
                   dispensacoes,
                   embalagens
            FROM agg_principio_ativo_uf
            WHERE ano = :ano;
            """
            try:
                df = pd.read_sql(text(sql_agg), _engine, params={"ano": ANO_RECORTE})
                if not df.empty:
                    return df, "agg_principio_ativo_uf (sql/18)", False, None
            except Exception:
                pass

        sql_fato = """
        SELECT m.sigla_uf,
               m.regiao,
               med.principio_ativo,
               f.eh_antimicrobiano,
               CASE WHEN f.eh_antimicrobiano THEN 'Antimicrobianos' ELSE 'Psicotrópicos (Portaria 344)' END AS classe,
               COUNT(*)::bigint AS dispensacoes,
               COALESCE(SUM(f.quantidade_vendida), 0)::numeric(18,2) AS embalagens
        FROM fato_venda_medicamento f
        JOIN dim_municipio m     ON m.sk_municipio = f.sk_municipio
        JOIN dim_medicamento med ON med.sk_medicamento = f.sk_medicamento
        WHERE (f.id_periodo / 100) = :ano
        GROUP BY m.sigla_uf, m.regiao, med.principio_ativo, f.eh_antimicrobiano;
        """
        try:
            df = pd.read_sql(text(sql_fato), _engine, params={"ano": ANO_RECORTE})
            if not df.empty:
                return df, "fato_venda_medicamento", False, None
        except Exception as exc:
            return mock_top_principios_ativos(), "mock", True, str(exc)

    return mock_top_principios_ativos(), "mock", True, "Banco de dados inacessível"


def mock_top_principios_ativos() -> pd.DataFrame:
    rng = np.random.default_rng(314)
    principios = [
        ("AMOXICILINA", True, 0.22),
        ("AZITROMICINA DI-HIDRATADA", True, 0.19),
        ("CEFALEXINA", True, 0.11),
        ("CIPROFLOXACINO", True, 0.08),
        ("LEVOFLOXACINO", True, 0.06),
        ("CLONAZEPAM", False, 0.11),
        ("ALPRAZOLAM", False, 0.07),
        ("HEMITARTARATO DE ZOLPIDEM", False, 0.06),
        ("OXALATO DE ESCITALOPRAM", False, 0.05),
        ("CLORIDRATO DE SERTRALINA", False, 0.05),
    ]
    rows = []
    for uf, _cod, reg, pop, renda, _p60 in UF_CATALOGO:
        escala = pop * (0.28 if uf != "DF" else 0.13) * (renda / 1900.0)
        for nome, eh_anti, peso in principios:
            fator_reg = 1.15 if (eh_anti and reg in ("Norte", "Nordeste")) else (
                1.20 if (not eh_anti and reg in ("Sul", "Sudeste")) else 1.0
            )
            disp = max(100, int(round(escala * peso * fator_reg * float(rng.uniform(0.85, 1.15)))))
            rows.append({
                "sigla_uf": uf,
                "regiao": reg,
                "principio_ativo": nome,
                "eh_antimicrobiano": eh_anti,
                "classe": "Antimicrobianos" if eh_anti else "Psicotrópicos (Portaria 344)",
                "dispensacoes": disp,
                "embalagens": round(disp * 1.56, 2),
            })
    return pd.DataFrame(rows)


# -----------------------------------------------------------------------------
# 5. Perfil Etário e Sexo (Role Restrito LGPD + sql/16)
# -----------------------------------------------------------------------------
@st.cache_data(ttl=3600)
def carregar_perfil_etario(
    _engine,
    _engine_restrito=None,
    usar_apenas_agregado: bool = False,
) -> Tuple[Optional[pd.DataFrame], Optional[pd.DataFrame], Optional[pd.DataFrame], str, bool, Optional[str]]:
    eng_vendas = _engine_restrito or _engine
    eng_ibge = _engine or _engine_restrito
    if eng_vendas and eng_ibge:
        try:
            ano_faixa = "(SELECT max(ano) FROM ibge_populacao_faixa_etaria_municipio)"
            sql_pop = f"""
            SELECT mu.sigla_uf,
                   {FAIXA_SQL.format(c="split_part(p.faixa_etaria, ' ', 1)::int")} AS faixa,
                   sum(p.populacao)::bigint AS populacao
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

            vendas = pd.DataFrame()
            fonte = "agg_antimicrobiano_uf_faixa_sexo (sql/16)"
            if _tabela_ou_view_populada(eng_vendas, "agg_antimicrobiano_uf_faixa_sexo"):
                vendas = pd.read_sql(
                    text("SELECT sigla_uf, faixa, sexo, vendas FROM agg_antimicrobiano_uf_faixa_sexo WHERE vendas >= :k_min"),
                    eng_vendas,
                    params={"k_min": K_MIN},
                )
            elif not usar_apenas_agregado:
                fonte = "fato_venda_medicamento"
                sql_vendas = f"""
                SELECT m.sigla_uf,
                       {FAIXA_SQL.format(c="v.idade")} AS faixa,
                       v.sexo_paciente AS sexo,
                       count(*)::bigint AS vendas
                FROM (
                    SELECT f.sk_municipio, f.sexo_paciente,
                           CASE WHEN f.id_unidade_idade = 2 THEN f.idade_paciente / 12
                                ELSE f.idade_paciente END AS idade
                    FROM fato_venda_medicamento f
                    WHERE f.eh_antimicrobiano AND f.idade_paciente IS NOT NULL
                      AND f.id_municipio IN (
                          SELECT id_municipio FROM ibge_populacao_faixa_etaria_municipio
                          WHERE ano = {ano_faixa}
                      )
                ) v
                JOIN dim_municipio m ON m.sk_municipio = v.sk_municipio
                WHERE v.idade <= 110
                GROUP BY 1, 2, 3
                HAVING count(*) >= :k_min;
                """
                vendas = pd.read_sql(text(sql_vendas), eng_vendas, params={"k_min": K_MIN})

            pop = pd.read_sql(text(sql_pop), eng_ibge)
            mun = pd.read_sql(text(sql_mun), eng_ibge)
            if vendas.empty or pop.empty:
                msg = (
                    "agg_antimicrobiano_uf_faixa_sexo vazia sob role restrito: rode make agregados-painel"
                    if usar_apenas_agregado
                    else "Sem idade do paciente ou população por faixa no banco"
                )
                return None, None, None, "mock", True, msg
            return vendas, pop, mun, fonte, False, None
        except Exception as exc:
            return None, None, None, "mock", True, str(exc)

    return None, None, None, "mock", True, "Banco de dados inacessível"


def mock_perfil_etario(df_vendas: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    taxa = [257, 98, 129, 254, 304, 265, 281, 288, 310, 418]
    peso = [6, 13, 7, 15, 15, 14, 12, 9, 5, 2]
    pct_f = [0.48, 0.49, 0.58, 0.62, 0.60, 0.59, 0.58, 0.56, 0.55, 0.57]
    linhas_v, linhas_p = [], []
    pop_uf_map = {u[0]: u[3] for u in UF_CATALOGO}
    p60_uf_map = {u[0]: u[5] * 100.0 for u in UF_CATALOGO}
    for i, uf in enumerate(sorted(df_vendas["sigla_uf"].unique())):
        fator = 0.78 + 0.025 * i
        pop_total_uf = pop_uf_map.get(uf, 3_000_000)
        soma_w = sum(peso)
        for f, t, w, pf in zip(FAIXAS, taxa, peso, pct_f):
            pop = int(round(pop_total_uf * (w / soma_w)))
            total = t * fator * pop / 1000.0
            linhas_p.append((uf, f, pop))
            linhas_v += [(uf, f, "F", round(total * pf)), (uf, f, "M", round(total * (1 - pf)))]
    mun = pd.DataFrame({
        "id_municipio": df_vendas["id_municipio"],
        "pct_60_mais": [p60_uf_map.get(uf, 14.0) + (i % 5 - 2) * 0.8 for i, uf in enumerate(df_vendas["sigla_uf"])],
    })
    return (
        pd.DataFrame(linhas_v, columns=["sigla_uf", "faixa", "sexo", "vendas"]),
        pd.DataFrame(linhas_p, columns=["sigla_uf", "faixa", "populacao"]),
        mun,
    )


# -----------------------------------------------------------------------------
# 6. Classes da Portaria 344 (Agregado sql/17)
# -----------------------------------------------------------------------------
@st.cache_data(ttl=3600)
def carregar_portaria344_classes(_engine) -> Tuple[Optional[pd.DataFrame], str, Optional[str]]:
    if _engine:
        try:
            if _tabela_ou_view_populada(_engine, "agg_portaria344_municipio_classe"):
                df = pd.read_sql(
                    text("SELECT id_municipio, classe, vendas FROM agg_portaria344_municipio_classe"),
                    _engine,
                )
                if not df.empty:
                    return df, "agg_portaria344_municipio_classe (sql/17)", None
            return None, "indisponivel", "agg_portaria344_municipio_classe vazia: rode make agregados-painel"
        except Exception as exc:
            return None, "indisponivel", str(exc)
    return None, "indisponivel", "Banco de dados inacessível"


# -----------------------------------------------------------------------------
# 7. Diagnósticos Clínicos CID-10 por UF (Role Restrito LGPD + sql/18)
# -----------------------------------------------------------------------------
@st.cache_data(ttl=3600)
def carregar_dados_clinicos(
    _engine_restrito,
    usar_apenas_agregado: bool = False,
) -> Tuple[pd.DataFrame, str, bool, Optional[str]]:
    if _engine_restrito:
        if _tabela_ou_view_populada(_engine_restrito, "agg_cid10_uf"):
            sql_agg = """
            SELECT sigla_uf,
                   regiao,
                   cid_codigo,
                   cid_descricao,
                   dispensacoes,
                   volume_dispensado
            FROM agg_cid10_uf
            WHERE ano = :ano AND dispensacoes >= :k_min;
            """
            try:
                df = pd.read_sql(
                    text(sql_agg),
                    _engine_restrito,
                    params={"ano": ANO_RECORTE, "k_min": K_MIN},
                )
                if not df.empty:
                    return df, "agg_cid10_uf (sql/18)", False, None
            except Exception:
                pass

        if not usar_apenas_agregado:
            sql_fato = """
            SELECT m.sigla_uf,
                   m.regiao,
                   COALESCE(c.codigo, 'SEM_CID') AS cid_codigo,
                   COALESCE(c.descricao, 'Não informado / Receita de controle geral') AS cid_descricao,
                   COUNT(*)::bigint AS dispensacoes,
                   COALESCE(SUM(f.quantidade_vendida), 0)::numeric(18,2) AS volume_dispensado
            FROM fato_venda_medicamento f
            JOIN dim_municipio m ON m.sk_municipio = f.sk_municipio
            LEFT JOIN cid10 c    ON f.codigo_cid10 = c.codigo
            WHERE f.eh_antimicrobiano AND (f.id_periodo / 100) = :ano
            GROUP BY m.sigla_uf, m.regiao, c.codigo, c.descricao
            HAVING COUNT(*) >= :k_min;
            """
            try:
                df = pd.read_sql(
                    text(sql_fato),
                    _engine_restrito,
                    params={"ano": ANO_RECORTE, "k_min": K_MIN},
                )
                if not df.empty:
                    return df, "fato_venda_medicamento", False, None
            except Exception as exc:
                return mock_clinicos(), "mock", True, str(exc)

        return (
            mock_clinicos(),
            "mock",
            True,
            "agg_cid10_uf vazia sob role restrito: rode make agregados-painel",
        )

    return mock_clinicos(), "mock", True, "Banco de dados inacessível"


def mock_clinicos() -> pd.DataFrame:
    rng = np.random.default_rng(512)
    cids = [
        ("J01", "Sinusite aguda", 850_000),
        ("J02", "Faringite aguda", 720_000),
        ("J03", "Amigdalite aguda", 680_000),
        ("J06", "Infecções agudas das vias aéreas superiores", 640_000),
        ("N39", "Infecção do trato urinário de localização não especificada", 580_000),
        ("J20", "Bronquite aguda", 490_000),
        ("L03", "Celulite (infecção bacteriana de pele)", 390_000),
        ("K04", "Doenças da polpa e dos tecidos periapicais", 320_000),
        ("J18", "Pneumonia por micro-organismo não especificado", 290_000),
        ("H66", "Otite média supurativa e não especificada", 240_000),
    ]
    soma_pop = sum(u[3] for u in UF_CATALOGO)
    rows = []
    for uf, _cod, reg, pop, _renda, _p60 in UF_CATALOGO:
        peso_uf = pop / soma_pop
        for code, desc, vol_br in cids:
            boost = 1.25 if (code.startswith("J") and reg in ("Sul", "Sudeste")) else 1.0
            vol = max(20, int(round(vol_br * peso_uf * boost * float(rng.uniform(0.85, 1.15)))))
            rows.append({
                "sigla_uf": uf,
                "regiao": reg,
                "cid_codigo": code,
                "cid_descricao": desc,
                "dispensacoes": max(15, int(round(vol * 0.65))),
                "volume_dispensado": float(vol),
            })
    return pd.DataFrame(rows)


# -----------------------------------------------------------------------------
# 8. Malhas GeoJSON IBGE
# -----------------------------------------------------------------------------
@st.cache_data
def carregar_malha(nivel: str) -> Optional[Dict]:
    """Lê malha do IBGE em `data/geo/` e corrige o sentido dos anéis para o Plotly."""
    caminho = os.path.join(DIR_MALHAS, "br_uf.geojson" if nivel == "UF" else "br_municipios.geojson")
    if not os.path.exists(caminho):
        return None
    with open(caminho, encoding="utf-8") as arq:
        malha = json.load(arq)
    return corrigir_anel_geojson(malha)
