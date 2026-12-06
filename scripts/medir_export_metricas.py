"""Mede a leitura do warehouse contra o arquivo exportado (ADR-005).

Cinco repetições de cada caminho, sem cache de aplicação. Não estima: se a tabela
ou o arquivo não tiver linha, a medida correspondente sai como "não medido".

Uso:
  make medir-painel-estatico
"""

from __future__ import annotations

import os
import statistics
import sys
import time
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parent))
from exportar_metricas import ANO, SAIDA, schema, url_banco

REPETICOES = int(os.environ.get("BENCHMARK_REPETICOES", "5"))


def p50(amostras: list[float]) -> float:
    return statistics.median(amostras)


def medir(funcao):
    amostras = []
    linhas = 0
    for _ in range(REPETICOES):
        inicio = time.perf_counter()
        linhas = funcao()
        amostras.append((time.perf_counter() - inicio) * 1000)
    return amostras, linhas


def main() -> None:
    origem = f"{schema()}.mrt_metricas"
    json_path = SAIDA / "mrt_metricas.json"
    parquet_path = SAIDA / "mrt_metricas.parquet"
    consulta = text(
        """
        select * from """
        + origem
        + """
        where ano = :ano
        """
    )

    print(f"Medição do painel estático — {REPETICOES} repetições — ano {ANO}")
    print(f"Warehouse: {origem}")

    try:
        engine = create_engine(url_banco())
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))

        def ler_banco() -> int:
            quadro = pd.read_sql(consulta, engine, params={"ano": ANO})
            return len(quadro)

        tempos_banco, linhas_banco = medir(ler_banco)
        print(
            f"  warehouse: {linhas_banco} linhas | p50 {p50(tempos_banco):.1f} ms | "
            f"máx {max(tempos_banco):.1f} ms"
        )
    except Exception as exc:
        linhas_banco = None
        print(f"  warehouse: não medido ({exc.__class__.__name__}: {exc})")

    for caminho, leitor in (
        (json_path, lambda: len(pd.read_json(json_path))),
        (parquet_path, lambda: len(pd.read_parquet(parquet_path))),
    ):
        if not caminho.is_file() or caminho.stat().st_size == 0:
            print(f"  {caminho.name}: não medido (arquivo ausente)")
            continue
        tempos, linhas = medir(leitor)
        print(
            f"  {caminho.name}: {linhas} linhas | {caminho.stat().st_size} bytes | "
            f"p50 {p50(tempos):.1f} ms | máx {max(tempos):.1f} ms"
        )
        if linhas_banco is not None and linhas != linhas_banco:
            print(f"  aviso: {caminho.name} tem {linhas} linhas e o warehouse tem {linhas_banco}.")


if __name__ == "__main__":
    main()
