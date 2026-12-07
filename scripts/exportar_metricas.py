from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, text

RAIZ = Path(__file__).resolve().parents[1]
SAIDA = Path(os.environ.get("METRICAS_DIR", RAIZ / "data" / "painel"))
ANO = int(os.environ.get("ANO_RECORTE", "2020"))


def schema() -> str:
    nome = os.environ.get("SEMANTIC_SCHEMA", "dbt_marts").strip()
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", nome):
        raise SystemExit(f"SEMANTIC_SCHEMA inválido: {nome!r}")
    return nome


def url_banco() -> str:
    url = os.environ.get(
        "DATABASE_URL",
        "postgresql+psycopg2://postgres:postgres@localhost:5432/farmadata",
    )
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+psycopg2://", 1)
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg2://", 1)
    return url


# A página usa só estes dois. Município e os outros grãos ficam no warehouse.
GRAOS_PAGES = (
    "(nivel_territorial = 'uf' and nivel_tempo = 'ano') "
    "or (nivel_territorial = 'regiao' and nivel_tempo = 'mes')"
)


def sql_export(origem: str):
    return text(
        f"""
        select id_metrica, nivel_territorial, nivel_tempo, ano, id_periodo,
               regiao, sigla_uf, id_municipio, populacao,
               dispensacoes_total, dispensacoes_antimicrobiano, quantidade_total,
               dispensacoes_por_100k_hab, antimicrobianos_por_100k_hab, pct_antimicrobianos
        from {origem}
        where ano = :ano
          and ({GRAOS_PAGES})
        order by id_metrica
        """
    )


def main() -> None:
    origem = f"{schema()}.mrt_metricas"
    engine = create_engine(url_banco())
    df = pd.read_sql(sql_export(origem), engine, params={"ano": ANO})
    if df.empty:
        raise SystemExit(f"{origem} não tem linhas para o ano {ANO}. Rode o dbt antes de exportar.")

    for coluna in (
        "ano",
        "id_periodo",
        "id_municipio",
        "populacao",
        "dispensacoes_total",
        "dispensacoes_antimicrobiano",
        "quantidade_total",
    ):
        df[coluna] = df[coluna].astype("Int64")

    SAIDA.mkdir(parents=True, exist_ok=True)
    parquet = SAIDA / "mrt_metricas.parquet"
    json_path = SAIDA / "mrt_metricas.json"
    df.to_parquet(parquet, index=False)
    df.to_json(json_path, orient="records", force_ascii=False, indent=None)

    manifesto = {
        "origem": origem,
        "ano": ANO,
        "graos": ["uf/ano", "regiao/mes"],
        "linhas": int(len(df)),
        "exportado_em": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "arquivos": {
            "parquet": parquet.name,
            "json": json_path.name,
        },
    }
    (SAIDA / "manifesto.json").write_text(
        json.dumps(manifesto, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        f"{origem}: {len(df)} linhas do ano {ANO}\n"
        f"  {parquet} ({parquet.stat().st_size} bytes)\n"
        f"  {json_path} ({json_path.stat().st_size} bytes)"
    )


if __name__ == "__main__":
    main()
