"""Benchmark do Painel Analítico (ADR-005 / Issue #43).

Mede ao vivo, 5 vezes cada (sem cache do Streamlit), a primeira carga do painel:

  ANTES   Consultas diretas na `fato_venda_medicamento` bruta (16 GB):
          per capita municipal + perfil etário + CID-10 (~50-60 s).
  DEPOIS  Carga completa das 6 abas usando a camada agregada (`sql/16`, `sql/17`, `sql/18`)
          e tabelas pequenas do IBGE (`< 7,0 s` — critério do ADR-005 e Issue #43).
  C       (Opcional) DuckDB lendo a tabela Delta (`data/lakehouse/delta/venda_medicamento`)
          para consulta mensal por UF, se `make lakehouse` já tiver sido executado.

Nenhum número é estimado: o que não rodar aparece como "não medido" com o motivo.
Ao final, compara o total de dispensações entre ANTES e DEPOIS e valida a meta < 7,0 s.

Uso:
  make benchmark-painel
  python scripts/benchmark_painel.py
"""

from __future__ import annotations

import os
import time

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql+psycopg2://postgres:postgres@localhost:5432/farmadata"
)
for prefixo in ("postgresql://", "postgres://"):
    if DATABASE_URL.startswith(prefixo):
        DATABASE_URL = DATABASE_URL.replace(prefixo, "postgresql+psycopg2://", 1)

LAKEHOUSE_DIR = os.environ.get("LAKEHOUSE_DIR", "data/lakehouse")
TABELA_DELTA = os.path.join(LAKEHOUSE_DIR, "delta", "venda_medicamento")
ANO_RECORTE = int(os.environ.get("ANO_RECORTE", "2020"))
REPETICOES = int(os.environ.get("BENCHMARK_REPETICOES", "5"))
META_MS = 7000.0

# -----------------------------------------------------------------------------
# ANTES: consultas pesadas direto na fato_venda_medicamento (pré-sql/16-18)
# -----------------------------------------------------------------------------
SQL_ANTES_PER_CAPITA = """
SELECT m.id_municipio, m.nome_municipio, m.sigla_uf,
       p.populacao,
       COUNT(*) AS dispensacoes,
       COUNT(*) FILTER (WHERE f.eh_antimicrobiano) AS antimicrobianos,
       ROUND(COUNT(*)::numeric / NULLIF(p.populacao, 0) * 1000, 2) AS dispensacoes_por_1000_hab
FROM fato_venda_medicamento f
JOIN dim_municipio m ON f.sk_municipio = m.sk_municipio
LEFT JOIN ibge_populacao_municipio p
       ON p.id_municipio = m.id_municipio AND p.ano = :ano
WHERE (f.id_periodo / 100) = :ano
GROUP BY m.id_municipio, m.nome_municipio, m.sigla_uf, p.populacao;
"""

SQL_ANTES_ETARIO = """
WITH vendas AS (
    SELECT f.sk_municipio, f.sexo_paciente,
           CASE WHEN f.id_unidade_idade = 2 THEN f.idade_paciente / 12
                ELSE f.idade_paciente END AS idade
    FROM fato_venda_medicamento f
    WHERE f.eh_antimicrobiano AND f.idade_paciente IS NOT NULL
      AND f.id_municipio IN (
          SELECT id_municipio FROM ibge_populacao_faixa_etaria_municipio
          WHERE ano = (SELECT max(ano) FROM ibge_populacao_faixa_etaria_municipio)
      )
)
SELECT m.sigla_uf,
       CASE WHEN v.idade < 5 THEN '0-4' WHEN v.idade < 15 THEN '5-14' WHEN v.idade < 20 THEN '15-19'
            WHEN v.idade < 30 THEN '20-29' WHEN v.idade < 40 THEN '30-39' WHEN v.idade < 50 THEN '40-49'
            WHEN v.idade < 60 THEN '50-59' WHEN v.idade < 70 THEN '60-69' WHEN v.idade < 80 THEN '70-79'
            ELSE '80+' END AS faixa,
       v.sexo_paciente AS sexo,
       COUNT(*) AS vendas
FROM vendas v
JOIN dim_municipio m ON m.sk_municipio = v.sk_municipio
WHERE v.idade <= 110
GROUP BY 1, 2, 3;
"""

SQL_ANTES_CID = """
SELECT COALESCE(c.codigo, 'SEM_CID') AS cid_codigo,
       COALESCE(c.descricao, 'Não informado / Receita de controle geral') AS cid_descricao,
       SUM(f.quantidade_vendida) AS volume_dispensado
FROM fato_venda_medicamento f
LEFT JOIN cid10 c ON f.codigo_cid10 = c.codigo
WHERE f.eh_antimicrobiano AND (f.id_periodo / 100) = :ano
GROUP BY c.codigo, c.descricao
ORDER BY volume_dispensado DESC
LIMIT 10;
"""

# -----------------------------------------------------------------------------
# DEPOIS: carga completa das 6 abas via camada agregada (sql/16, sql/17, sql/18)
# -----------------------------------------------------------------------------
SQL_DEPOIS_PER_CAPITA = """
SELECT a.id_municipio, a.nome_municipio, a.sigla_uf, a.regiao, p.populacao,
       SUM(a.dispensacoes)::bigint AS dispensacoes,
       SUM(a.antimicrobianos)::bigint AS antimicrobianos,
       SUM(a.portaria_344)::bigint AS portaria_344,
       SUM(a.embalagens)::numeric(18,2) AS embalagens
FROM agg_venda_mensal_municipio a
LEFT JOIN ibge_populacao_municipio p
       ON p.id_municipio = a.id_municipio AND p.ano = :ano
WHERE a.ano = :ano
GROUP BY a.id_municipio, a.nome_municipio, a.sigla_uf, a.regiao, p.populacao;
"""

SQL_DEPOIS_SOCIO_MUN = """
SELECT mu.id_municipio, mu.codigo_ibge, uf.regiao, pib.pib_mil_reais,
       r.renda_media_per_capita, e.pct_sem_instrucao, e.pct_superior
FROM municipio mu
JOIN unidade_federativa uf ON uf.sigla = mu.sigla_uf
LEFT JOIN ibge_pib_municipio pib ON pib.id_municipio = mu.id_municipio AND pib.ano = :ano
LEFT JOIN ibge_renda_municipio r ON r.id_municipio = mu.id_municipio
       AND r.ano = (SELECT max(ano) FROM ibge_renda_municipio)
LEFT JOIN ibge_escolaridade_municipio e ON e.id_municipio = mu.id_municipio
       AND e.ano = (SELECT max(ano) FROM ibge_escolaridade_municipio);
"""

SQL_DEPOIS_MENSAL = """
WITH pop_uf AS (
    SELECT mu.sigla_uf, SUM(p.populacao)::bigint AS populacao_uf
    FROM municipio mu
    JOIN ibge_populacao_municipio p ON p.id_municipio = mu.id_municipio AND p.ano = :ano
    GROUP BY mu.sigla_uf
)
SELECT a.sigla_uf, a.regiao, a.id_periodo, a.mes,
       SUM(a.dispensacoes)::bigint AS dispensacoes,
       SUM(a.antimicrobianos)::bigint AS antimicrobianos,
       SUM(a.portaria_344)::bigint AS portaria_344,
       SUM(a.embalagens)::numeric(18,2) AS embalagens,
       p.populacao_uf
FROM agg_venda_mensal_municipio a
LEFT JOIN pop_uf p ON p.sigla_uf = a.sigla_uf
WHERE a.ano = :ano
GROUP BY a.sigla_uf, a.regiao, a.id_periodo, a.mes, p.populacao_uf;
"""

SQL_DEPOIS_PRINCIPIOS = """
SELECT sigla_uf, regiao, principio_ativo, eh_antimicrobiano, dispensacoes, embalagens
FROM agg_principio_ativo_uf
WHERE ano = :ano;
"""

SQL_DEPOIS_ETARIO = """
SELECT sigla_uf, faixa, sexo, vendas
FROM agg_antimicrobiano_uf_faixa_sexo
WHERE vendas >= 5;
"""

SQL_DEPOIS_PORTARIA344 = """
SELECT id_municipio, classe, vendas
FROM agg_portaria344_municipio_classe;
"""

SQL_DEPOIS_CID = """
SELECT sigla_uf, regiao, cid_codigo, cid_descricao, dispensacoes, volume_dispensado
FROM agg_cid10_uf
WHERE ano = :ano AND dispensacoes >= 5;
"""

SQL_C_DELTA = """
SELECT v.sigla_uf, v.ano * 100 + v.mes AS id_periodo,
       COUNT(*) AS dispensacoes,
       SUM(v.quantidade_vendida) AS embalagens
FROM delta_scan('{tabela}') v
WHERE v.ano = {ano}
GROUP BY 1, 2;
"""


def cronometrar(executar):
    tempos, resultado = [], None
    for _ in range(REPETICOES):
        t0 = time.perf_counter()
        resultado = executar()
        tempos.append((time.perf_counter() - t0) * 1000.0)
    return sorted(tempos), resultado


def _view_populada(conn, nome: str) -> bool:
    from sqlalchemy import text

    existe = conn.execute(text("SELECT to_regclass(:n) IS NOT NULL"), {"n": nome}).scalar()
    if not existe:
        return False
    return conn.execute(text(f"SELECT 1 FROM {nome} LIMIT 1")).scalar() is not None


def medir_antes_fato(engine):
    from sqlalchemy import text

    with engine.connect() as conn:
        linhas = conn.execute(text("SELECT count(*) FROM fato_venda_medicamento")).scalar()
        if not linhas:
            return {"motivo": "fato_venda_medicamento vazia (rode make modelo-dimensional)"}

        tem_agg16 = _view_populada(conn, "agg_antimicrobiano_uf_faixa_sexo")
        tem_agg17 = _view_populada(conn, "agg_portaria344_municipio_classe")

        def rodar():
            r_pc = conn.execute(text(SQL_ANTES_PER_CAPITA), {"ano": ANO_RECORTE}).fetchall()
            conn.execute(text(SQL_DEPOIS_SOCIO_MUN), {"ano": ANO_RECORTE}).fetchall()
            if tem_agg16:
                conn.execute(text(SQL_DEPOIS_ETARIO)).fetchall()
            else:
                conn.execute(text(SQL_ANTES_ETARIO)).fetchall()
            if tem_agg17:
                conn.execute(text(SQL_DEPOIS_PORTARIA344)).fetchall()
            conn.execute(text(SQL_ANTES_CID), {"ano": ANO_RECORTE}).fetchall()
            return sum(int(r[4]) for r in r_pc)

        tempos, total_disp = cronometrar(rodar)
    return {"linhas": linhas, "tempos": tempos, "total_disp": total_disp}


def medir_depois_agregado(engine):
    from sqlalchemy import text

    views = [
        "agg_antimicrobiano_uf_faixa_sexo",
        "agg_portaria344_municipio_classe",
        "agg_venda_mensal_municipio",
        "agg_principio_ativo_uf",
        "agg_cid10_uf",
    ]
    with engine.connect() as conn:
        faltando = [v for v in views if not _view_populada(conn, v)]
        if faltando:
            return {"motivo": f"views agregadas vazias/ausentes ({', '.join(faltando)}): rode make agregados-painel"}

        linhas_agg = sum(
            conn.execute(text(f"SELECT count(*) FROM {v}")).scalar() for v in views
        )

        def rodar():
            r_pc = conn.execute(text(SQL_DEPOIS_PER_CAPITA), {"ano": ANO_RECORTE}).fetchall()
            conn.execute(text(SQL_DEPOIS_SOCIO_MUN), {"ano": ANO_RECORTE}).fetchall()
            conn.execute(text(SQL_DEPOIS_MENSAL), {"ano": ANO_RECORTE}).fetchall()
            conn.execute(text(SQL_DEPOIS_PRINCIPIOS), {"ano": ANO_RECORTE}).fetchall()
            conn.execute(text(SQL_DEPOIS_ETARIO)).fetchall()
            conn.execute(text(SQL_DEPOIS_PORTARIA344)).fetchall()
            conn.execute(text(SQL_DEPOIS_CID), {"ano": ANO_RECORTE}).fetchall()
            return sum(int(r[5]) for r in r_pc)

        tempos, total_disp = cronometrar(rodar)
    return {"linhas": linhas_agg, "tempos": tempos, "total_disp": total_disp}


def medir_c_delta():
    if not os.path.isdir(os.path.join(TABELA_DELTA, "_delta_log")):
        return {"motivo": f"tabela Delta não encontrada em {TABELA_DELTA} (rode make lakehouse)"}
    try:
        import duckdb
    except ImportError:
        return {"motivo": "pacote duckdb não instalado"}

    con = duckdb.connect()
    con.execute("INSTALL delta; LOAD delta;")
    linhas = con.execute(
        f"SELECT count(*) FROM delta_scan('{TABELA_DELTA}') WHERE ano = {ANO_RECORTE}"
    ).fetchone()[0]
    sql = SQL_C_DELTA.format(tabela=TABELA_DELTA, ano=ANO_RECORTE)
    tempos, res = cronometrar(lambda: con.execute(sql).fetchall())
    con.close()
    return {"linhas": linhas, "tempos": tempos, "total_disp": sum(int(r[2]) for r in res)}


def fmt_int(n):
    return f"{n:,.0f}".replace(",", ".")


def linha_tabela(nome, r):
    if "tempos" in r:
        t = r["tempos"]
        return f"{nome:<46} | {t[len(t) // 2]:>10.0f} | {t[-1]:>10.0f}"
    return f"{nome:<46} | {'não medido':>10} | {'não medido':>10}"


def main():
    from sqlalchemy import create_engine

    engine = create_engine(DATABASE_URL, connect_args={"connect_timeout": 5})
    print("Benchmark do painel (ADR-005 / Issue #43) — 1ª carga sem cache (st.cache_data)")
    print(f"Ano: {ANO_RECORTE} | Execuções por cenário: {REPETICOES} | Meta SLA: < {META_MS:.0f} ms (7,0 s)")
    print()

    res_antes = medir_antes_fato(engine)
    res_depois = medir_depois_agregado(engine)
    res_delta = medir_c_delta()

    for label, r in [("ANTES (fato bruta)", res_antes), ("DEPOIS (agregados)", res_depois), ("C (DuckDB/Delta)", res_delta)]:
        if "tempos" in r:
            print(
                f"{label}: {fmt_int(r['linhas'])} linhas | tempos (ms): "
                + ", ".join(f"{t:.0f}" for t in r["tempos"])
            )
        else:
            print(f"{label}: não medido — {r['motivo']}")
    print()

    print(f"{'Cenário':<46} | {'p50 (ms)':>10} | {'máx (ms)':>10}")
    print("-" * 74)
    print(linha_tabela("ANTES: Fato bruta (star schema sem agg)", res_antes))
    print(linha_tabela("DEPOIS: Camada agregada (sql/16+17+18)", res_depois))
    print(linha_tabela("C (Opcional): DuckDB / Delta Lake", res_delta))
    print()

    if "total_disp" in res_antes and "total_disp" in res_depois:
        igual = res_antes["total_disp"] == res_depois["total_disp"]
        print(
            f"Conferência de dispensações: ANTES = {fmt_int(res_antes['total_disp'])}, "
            f"DEPOIS = {fmt_int(res_depois['total_disp'])} -> {'iguais ✓' if igual else 'DIFERENTES ✗'}"
        )
    if "tempos" in res_depois:
        p50_d = res_depois["tempos"][len(res_depois["tempos"]) // 2]
        max_d = res_depois["tempos"][-1]
        atende = max_d < META_MS
        print(
            f"Gatilho ADR-005 (< {META_MS:.0f} ms): p50 = {p50_d:.0f} ms, máx = {max_d:.0f} ms -> "
            + ("ATENDE ✓" if atende else "ACIMA DA META ✗")
        )
        if "tempos" in res_antes:
            p50_a = res_antes["tempos"][len(res_antes["tempos"]) // 2]
            if p50_d > 0:
                print(f"Ganho de velocidade (p50): {p50_a / p50_d:.1f}x mais rápido")


if __name__ == "__main__":
    main()
