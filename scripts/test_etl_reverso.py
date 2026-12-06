"""Compara publicação ao mart semântico e testa retry lógico/idempotência."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parent))
from etl_reverso import CONSULTA_LIMITE, POP_MIN, publicar


def main() -> int:
    if len(sys.argv) != 2 or not sys.argv[1].isdigit():
        raise SystemExit("uso: python scripts/test_etl_reverso.py AAAAMM")
    periodo = int(sys.argv[1])
    url = os.environ["FARMADATA_DATABASE_URL"]
    migration = Path(__file__).resolve().parents[1] / "sql" / "21_etl_reverso.sql"
    with psycopg.connect(url) as conn:
        # Deixa o DDL instalado, mas reverte todos os dados criados/modificados pelo autoteste.
        conn.execute(migration.read_text(encoding="utf-8-sig"), prepare=False)
        conn.commit()
        conn.execute("BEGIN")
        avaliados, p95 = conn.execute(CONSULTA_LIMITE, (periodo,)).fetchone()
        if not avaliados:
            raise AssertionError(f"mart sem municípios elegíveis para {periodo}")

        esperados = conn.execute(
            f"""SELECT id_municipio, populacao, dispensacoes_antimicrobiano, antimicrobianos_por_100k_hab
               FROM dbt_marts.mrt_metricas
               WHERE nivel_territorial='municipio' AND nivel_tempo='mes' AND id_periodo=%s
                 AND populacao > {POP_MIN} AND antimicrobianos_por_100k_hab > %s""",
            (periodo, p95),
        ).fetchall()
        assert esperados, "a fixture precisa produzir ao menos um município para demonstrar o consumidor"
        primeiro = publicar(conn, periodo)
        publicados = conn.execute(
            """SELECT id_municipio, populacao, dispensacoes_antimicrobiano, antimicrobianos_por_100k_hab
               FROM operacional.municipio_fiscalizacao WHERE id_periodo=%s AND ativo""",
            (periodo,),
        ).fetchall()
        assert set(esperados) == set(publicados), "linhas do destino diferem do mart semântico"
        assert primeiro["p95"] == p95 and primeiro["municipios_avaliados"] == avaliados

        antes = conn.execute(
            "SELECT count(*) FROM operacional.municipio_fiscalizacao WHERE id_periodo=%s AND ativo", (periodo,)
        ).fetchone()[0]
        if antes:
            conn.execute(
                "UPDATE operacional.municipio_fiscalizacao SET status='EM_REVISAO' WHERE id_periodo=%s AND ativo",
                (periodo,),
            )
        segundo = publicar(conn, periodo)
        depois = conn.execute(
            "SELECT count(*) FROM operacional.municipio_fiscalizacao WHERE id_periodo=%s AND ativo", (periodo,)
        ).fetchone()[0]
        assert antes == depois == segundo["municipios_priorizados"], "retry duplicou ou perdeu linhas"
        if antes:
            preservados = conn.execute(
                "SELECT count(*) FROM operacional.municipio_fiscalizacao WHERE id_periodo=%s AND ativo AND status='EM_REVISAO'",
                (periodo,),
            ).fetchone()[0]
            assert preservados == antes, "republicação sobrescreveu o status do operador"
        conn.rollback()

    print(f"Período: {periodo}")
    print(f"Municípios elegíveis no mart: {avaliados}")
    print(f"P95 (antimicrobianos/100 mil hab.): {p95}")
    print(f"Municípios acima do P95 e iguais no destino: {len(esperados)}")
    print("Retry/idempotência: sem duplicação; status do operador preservado")
    print("Resultado: PASSOU (alterações do teste revertidas)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
