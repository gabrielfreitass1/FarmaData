"""DAG manual, sem agenda, para exercitar retry real da publicação sem recarregar a fato.

Usa o mesmo callable e os mesmos default_args da task de produção. Acione somente
com um período já presente em dbt_marts.mrt_metricas e em banco de homologação.
"""
from __future__ import annotations

from datetime import timedelta

import pendulum
from airflow import DAG
from airflow.models import Variable
from airflow.operators.python import PythonOperator

from etl_reverso_operator import publicar_operacional


TEST_DEFAULT_ARGS = {
    "owner": "farmadata",
    "retries": 3,
    "retry_delay": timedelta(seconds=20),
    "retry_exponential_backoff": True,
    "max_retry_delay": timedelta(minutes=10),
}


def publicar_periodo_configurado(dag_run, ti, **_) -> dict:
    periodo = str((dag_run.conf or {}).get("periodo", ""))
    if len(periodo) != 6 or not periodo.isdigit():
        raise ValueError("dag_run.conf.periodo deve estar no formato AAAAMM")
    cfg = Variable.get("farmadata_destino_falha_injetada", default_var=None, deserialize_json=True)
    return publicar_operacional(int(periodo), ti.try_number, cfg)


with DAG(
    dag_id="farmadata_etl_reverso_retry_test",
    description="Teste manual de retry da publicação operacional; sem agenda.",
    schedule=None,
    start_date=pendulum.datetime(2020, 1, 1, tz="UTC"),
    catchup=False,
    max_active_runs=1,
    default_args=TEST_DEFAULT_ARGS,
    tags=["farmadata", "etl-reverso", "teste-manual"],
) as dag:
    PythonOperator(
        task_id="publicar_fiscalizacao",
        python_callable=publicar_periodo_configurado,
    )
