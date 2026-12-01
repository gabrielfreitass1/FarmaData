"""DAG FarmaData: descarte mensal dos dados pessoais fora do prazo (issue #47).

Roda o mesmo scripts/lgpd/descartar.py do `make lgpd-descarte`, em dois passos:

    simular  -> grava no log o que está vencido, sem apagar nada
    descartar -> anula no banco e apaga CSV e lakehouse vencidos

A DAG nasce pausada porque o descarte é irreversível: quem responde pela base confere a
simulação e ativa. Depois de ativada, roda sozinha todo mês. Prazos em lgpd.politica_retencao.
"""
from __future__ import annotations

import os
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

import pendulum
from airflow import DAG
from airflow.operators.python import PythonOperator

SCRIPT = Path(os.environ.get("FARMADATA_DIR", "/opt/farmadata")) / "scripts" / "lgpd" / "descartar.py"


def rodar(executar: bool) -> None:
    subprocess.run([sys.executable, str(SCRIPT)] + (["--executar"] if executar else []), check=True)


with DAG(
    dag_id="farmadata_lgpd_descarte",
    description="Descarte mensal dos dados pessoais fora do prazo de retenção (LGPD, #47)",
    schedule="@monthly",
    start_date=pendulum.datetime(2026, 11, 1, tz="UTC"),
    catchup=False,
    max_active_runs=1,
    is_paused_upon_creation=True,
    default_args={
        "owner": "farmadata",
        "retries": 2,  # idempotente: repetir não descarta de novo
        "retry_delay": timedelta(minutes=10),
    },
    tags=["farmadata", "lgpd", "e4"],
    doc_md=__doc__,
) as dag:
    simular = PythonOperator(task_id="simular", python_callable=rodar, op_kwargs={"executar": False})
    descartar = PythonOperator(task_id="descartar", python_callable=rodar, op_kwargs={"executar": True})

    simular >> descartar
