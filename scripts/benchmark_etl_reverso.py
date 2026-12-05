"""Compara push transacional com a opção nula de CSV em arquivo local."""
from __future__ import annotations

import csv
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parent))
from etl_reverso import CONSULTA, CONSULTA_LIMITE, publicar


def resumo(nome, valores):
    ordenados = sorted(valores)
    p50 = statistics.median(ordenados)
    print(f"{nome}: p50={p50:.4f}s max={max(valores):.4f}s n={len(valores)}")


def main():
    if len(sys.argv) != 2 or not sys.argv[1].isdigit():
        raise SystemExit("uso: python scripts/benchmark_etl_reverso.py AAAAMM")
    periodo = int(sys.argv[1])
    url = os.environ["FARMADATA_DATABASE_URL"]
    with psycopg.connect(url) as conn:
        migration = Path(__file__).resolve().parents[1] / "sql" / "21_etl_reverso.sql"
        conn.execute(migration.read_text(encoding="utf-8-sig"), prepare=False)
        conn.commit()
        push, nullo, bytes_csv, total = [], [], 0, 0
        for _ in range(5):
            inicio = time.perf_counter()
            conn.execute("BEGIN")
            resultado = publicar(conn, periodo)
            conn.rollback()  # mede a escrita, mas mantém a medição sem efeitos colaterais
            push.append(time.perf_counter() - inicio)

            inicio = time.perf_counter()
            _, p95_csv = conn.execute(CONSULTA_LIMITE, (periodo,)).fetchone()
            rows = conn.execute(CONSULTA, (periodo, p95_csv)).fetchall()
            with tempfile.NamedTemporaryFile(mode="w", newline="", encoding="utf-8", delete=False) as f:
                writer = csv.writer(f)
                writer.writerow(["id_municipio", "nome", "uf", "regiao", "populacao", "dispensacoes", "taxa"])
                writer.writerows(rows)
                caminho = Path(f.name)
            conn.commit()
            duracao = time.perf_counter() - inicio
            bytes_csv = caminho.stat().st_size
            caminho.unlink()
            nullo.append(duracao)
            total = len(rows)
            conn.commit()
        print(f"Banco: {conn.info.dbname} | período: {periodo} | municípios por caminho: {total} | CSV: {bytes_csv} bytes")
        resumo("Push (seleção + upsert; rollback após medir)", push)
        resumo("CSV agendado (seleção + gravação local)", nullo)
        print("Ambos consultam o mesmo mrt_metricas e o mesmo corte P95; cinco execuções.")


if __name__ == "__main__":
    main()
