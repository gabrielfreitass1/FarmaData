"""Gera CSV para a equipe municipal revisar a fila mensal de fiscalização."""
from __future__ import annotations

import argparse
import csv
import os
import sys

import psycopg


SQL = """SELECT id_periodo, nome_municipio, sigla_uf, regiao, populacao,
                  dispensacoes_antimicrobiano, antimicrobianos_por_100k_hab,
                  limite_p95, status
           FROM operacional.municipio_fiscalizacao
          WHERE ativo AND id_periodo = %s
          ORDER BY antimicrobianos_por_100k_hab DESC, nome_municipio"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("periodo", help="Mês AAAAMM, por exemplo 202006")
    parser.add_argument("--saida", default="-", help="Arquivo CSV (padrão: stdout)")
    args = parser.parse_args()
    if len(args.periodo) != 6 or not args.periodo.isdigit():
        parser.error("período deve estar no formato AAAAMM")

    with psycopg.connect(os.environ["FARMADATA_DATABASE_URL"]) as conn:
        rows = conn.execute(SQL, (int(args.periodo),)).fetchall()
    destino = sys.stdout if args.saida == "-" else open(args.saida, "w", newline="", encoding="utf-8")
    try:
        writer = csv.writer(destino)
        writer.writerow(["periodo", "municipio", "uf", "regiao", "populacao",
                         "dispensacoes_antimicrobianas", "taxa_por_100k_hab", "limite_p95", "status"])
        writer.writerows(rows)
    finally:
        if destino is not sys.stdout:
            destino.close()
    print(f"Consumidor: {len(rows)} municípios na fila de revisão para {args.periodo}.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
