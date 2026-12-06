"""Callable compartilhável entre a DAG de produção e a DAG manual de retry."""
from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path


def publicar_operacional(periodo: int, tentativa: int, falha_cfg: dict | None) -> dict:
    """Injeta indisponibilidade quando configurado e executa o upsert real."""
    if falha_cfg and (not falha_cfg.get("mes") or int(falha_cfg["mes"]) == periodo):
        falhas = int(falha_cfg.get("falhas", 0))
        if tentativa <= falhas:
            raise RuntimeError(
                f"[FALHA INJETADA DESTINO] destino operacional indisponível; "
                f"tentativa {tentativa}/{falhas} programada para falhar"
            )

    import psycopg

    farmadata_dir = Path(os.environ.get("FARMADATA_DIR", "/opt/farmadata"))
    sys.path.insert(0, str(farmadata_dir / "scripts"))
    from etl_reverso import publicar

    migration = farmadata_dir / "sql" / "21_etl_reverso.sql"
    database_url = os.environ.get("FARMADATA_DATABASE_URL")
    if not database_url:
        raise RuntimeError("FARMADATA_DATABASE_URL não definida")
    with psycopg.connect(database_url) as conn:
        resultado = publicar(conn, periodo, migration)
    logging.getLogger(__name__).info(
        "Publicação operacional concluída: %s", json.dumps(resultado, default=str)
    )
    return resultado
