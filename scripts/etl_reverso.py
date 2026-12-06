"""Publica, de forma transacional e idempotente, a lista operacional mensal."""
from __future__ import annotations

from pathlib import Path

# Mesmo corte do painel (POP_MIN_PER_CAPITA em src/dashboard/queries.py) e do
# docs/CORRELACOES.md: abaixo de 30 mil habitantes, poucas vendas viram taxas extremas
# e a fila ficaria dominada por ruído de cidades pequenas. Copiado, e não importado,
# porque queries.py depende do streamlit, que não existe no container do Airflow.
POP_MIN = 30_000


CONSULTA_LIMITE = f"""
SELECT count(*)::integer,
       percentile_cont(0.95) WITHIN GROUP (ORDER BY antimicrobianos_por_100k_hab)::numeric(12, 2)
FROM dbt_marts.mrt_metricas
WHERE nivel_territorial = 'municipio' AND nivel_tempo = 'mes'
  AND id_periodo = %s AND populacao > {POP_MIN} AND antimicrobianos_por_100k_hab IS NOT NULL
"""

CONSULTA = f"""
WITH municipios AS (
    SELECT id_municipio, sigla_uf, regiao, populacao,
           dispensacoes_antimicrobiano, antimicrobianos_por_100k_hab
    FROM dbt_marts.mrt_metricas
    WHERE nivel_territorial = 'municipio'
      AND nivel_tempo = 'mes'
      AND id_periodo = %s
      AND populacao > {POP_MIN}
      AND antimicrobianos_por_100k_hab IS NOT NULL
)
SELECT m.id_municipio, d.nome_municipio, m.sigla_uf, m.regiao, m.populacao,
       m.dispensacoes_antimicrobiano, m.antimicrobianos_por_100k_hab
FROM municipios m
JOIN public.municipio d USING (id_municipio)
WHERE m.antimicrobianos_por_100k_hab > %s
ORDER BY m.antimicrobianos_por_100k_hab DESC, m.id_municipio
"""

INSERIR_FILA = f"""
INSERT INTO operacional.municipio_fiscalizacao
    (id_periodo, id_municipio, nome_municipio, sigla_uf, regiao, populacao,
     dispensacoes_antimicrobiano, antimicrobianos_por_100k_hab, limite_p95)
SELECT %s, m.id_municipio, d.nome_municipio, m.sigla_uf, m.regiao, m.populacao,
       m.dispensacoes_antimicrobiano, m.antimicrobianos_por_100k_hab, %s
FROM dbt_marts.mrt_metricas m
JOIN public.municipio d USING (id_municipio)
WHERE m.nivel_territorial = 'municipio' AND m.nivel_tempo = 'mes'
  AND m.id_periodo = %s AND m.populacao > {POP_MIN}
  AND m.antimicrobianos_por_100k_hab > %s
ON CONFLICT (id_periodo, id_municipio) DO UPDATE SET
    nome_municipio = EXCLUDED.nome_municipio,
    sigla_uf = EXCLUDED.sigla_uf,
    regiao = EXCLUDED.regiao,
    populacao = EXCLUDED.populacao,
    dispensacoes_antimicrobiano = EXCLUDED.dispensacoes_antimicrobiano,
    antimicrobianos_por_100k_hab = EXCLUDED.antimicrobianos_por_100k_hab,
    limite_p95 = EXCLUDED.limite_p95,
    ativo = true,
    atualizado_em = now()
"""


def publicar(conn, periodo: int, sql_migracao: str | Path | None = None) -> dict:
    """Garante o schema, publica o snapshot e preserva o status já trabalhado."""
    if sql_migracao:
        conn.execute(Path(sql_migracao).read_text(encoding="utf-8-sig"), prepare=False)

    # Todo o lote usa uma transação: retry repete a chave do período e ON CONFLICT
    # atualiza os dados, sem duplicar nem apagar o estado de revisão do operador.
    with conn.transaction():
        avaliados, p95 = conn.execute(CONSULTA_LIMITE, (periodo,)).fetchone()
        if not avaliados:
            # Um conjunto elegível vazio costuma indicar período ou dbt incorreto.
            raise ValueError(f"Nenhum município com mais de {POP_MIN} habitantes no período {periodo}")
        priorizados = conn.execute(
            f"""SELECT count(*) FROM dbt_marts.mrt_metricas
               WHERE nivel_territorial='municipio' AND nivel_tempo='mes'
                 AND id_periodo=%s AND populacao>{POP_MIN} AND antimicrobianos_por_100k_hab>%s""",
            (periodo, p95),
        ).fetchone()[0]
        conn.execute(
            """INSERT INTO operacional.publicacao_fiscalizacao
                   (id_periodo, limite_p95, municipios_avaliados, municipios_priorizados, publicado_em)
               VALUES (%s, %s, %s, %s, now())
               ON CONFLICT (id_periodo) DO UPDATE SET
                   limite_p95 = EXCLUDED.limite_p95,
                   municipios_avaliados = EXCLUDED.municipios_avaliados,
                   municipios_priorizados = EXCLUDED.municipios_priorizados,
                   publicado_em = EXCLUDED.publicado_em""",
            (periodo, p95, avaliados, priorizados),
        )
        conn.execute(INSERIR_FILA, (periodo, p95, periodo, p95))
        conn.execute(
            f"""UPDATE operacional.municipio_fiscalizacao f SET ativo=false, atualizado_em=now()
               WHERE f.id_periodo=%s AND f.ativo AND NOT EXISTS (
                   SELECT 1 FROM dbt_marts.mrt_metricas m
                   WHERE m.nivel_territorial='municipio' AND m.nivel_tempo='mes'
                     AND m.id_periodo=f.id_periodo AND m.id_municipio=f.id_municipio
                     AND m.populacao>{POP_MIN} AND m.antimicrobianos_por_100k_hab>%s
               )""",
            (periodo, p95),
        )
    return {"periodo": periodo, "p95": p95, "municipios_avaliados": avaliados,
            "municipios_priorizados": priorizados}
