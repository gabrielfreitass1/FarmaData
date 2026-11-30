"""Descarte dos dados pessoais fora do prazo de retenção (issue #47, docs/LGPD.md).

Simula por padrão; só apaga com --executar.

  1. Banco:     lgpd.descartar_vencidos() anula sexo, idade, CID, conselho, receituário e
                notificação das cargas vencidas (sql/20). Depois, VACUUM ANALYZE e REFRESH dos
                agregados que derivam deles, para não sobrar cópia no disco, nas estatísticas do
                planejador nem nas materialized views.
  2. CSV bruto: apaga tmp/EDA_Industrializados_*.csv (e controlados_*.csv, nome usado antes)
                mais velhos que o prazo.
  3. Lakehouse: apaga a tabela Delta inteira quando algum microdado venceu ou quando o arquivo
                mais antigo dela passou do prazo. Apagar só a partição não bastaria: o time
                travel do Delta guarda as versões anteriores. A cópia do benchmark (bench_ingenuo)
                sai junto.

Os prazos vêm de lgpd.politica_retencao. Usado por `make lgpd-descarte` e pela DAG
farmadata_lgpd_descarte.

Variáveis: DATABASE_URL (ou FARMADATA_DATABASE_URL), LGPD_CSV_DIR [tmp], LAKEHOUSE_DIR [data/lakehouse].
"""
from __future__ import annotations

import argparse
import os
import shutil
import time
from pathlib import Path

try:  # psycopg 3 na imagem do Airflow, psycopg2 na do painel
    import psycopg as pg
except ImportError:
    import psycopg2 as pg

RAIZ = Path(__file__).resolve().parents[2]
DIA = 86400


def conectar():
    url = os.environ.get("FARMADATA_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not url:
        raise SystemExit("Defina DATABASE_URL")
    conn = pg.connect(url.replace("+psycopg2", ""))
    conn.autocommit = True
    return conn


def descartar_banco(cur, executar: bool, referencia: str | None) -> int:
    cur.execute("SELECT to_regclass('lgpd.politica_retencao') IS NOT NULL")
    if not cur.fetchone()[0]:
        raise SystemExit("Banco sem o schema lgpd: rode make lgpd-acesso antes")
    cur.execute(
        "SELECT arquivo, carregado_em::date, vence_em::date, motivo, linhas_venda, linhas_fato, linhas_dbt "
        "FROM lgpd.descartar_vencidos(%s, coalesce(%s::timestamptz, now()))",
        (not executar, referencia),
    )
    linhas = cur.fetchall()
    if not linhas:
        print("[banco] nenhum microdado fora do prazo")
    for arq, carga, vence, motivo, v, f, d in linhas:
        print(f"[banco] {arq}: carga {carga}, vence {vence}, {motivo} | "
              f"venda={v} fato={f} dbt={d} linhas {'anuladas' if executar else 'a anular'}")

    # Roda mesmo sem nada novo a anular: se uma execução anterior morreu entre o UPDATE e o
    # VACUUM/REFRESH, a próxima termina o serviço. Só custa quando já houve algum descarte.
    cur.execute("SELECT EXISTS (SELECT 1 FROM lgpd.descarte_log)")
    if executar and cur.fetchone()[0]:
        # UPDATE deixa a versão antiga da linha no disco até o VACUUM; o ANALYZE tira os valores
        # comuns (CID, idade) que ficam em pg_statistic.
        cur.execute("VACUUM ANALYZE public.venda_medicamento")
        cur.execute("VACUUM ANALYZE public.fato_venda_medicamento")
        cur.execute("SELECT to_regclass('dbt_marts.fct_venda_medicamento') IS NOT NULL")
        if cur.fetchone()[0]:
            cur.execute("VACUUM ANALYZE dbt_marts.fct_venda_medicamento")
        cur.execute(
            "SELECT matviewname FROM pg_matviews WHERE schemaname = 'public' AND ispopulated "
            "AND matviewname IN ('agg_antimicrobiano_uf_faixa_sexo', 'agg_cid10_uf')"
        )
        for (mv,) in cur.fetchall():
            cur.execute(f"REFRESH MATERIALIZED VIEW public.{mv}")
            print(f"[banco] {mv} recalculada sem o dado descartado")
    return len(linhas)


def prazo(cur, conjunto: str) -> int:
    cur.execute("SELECT prazo_dias FROM lgpd.politica_retencao WHERE conjunto = %s", (conjunto,))
    linha = cur.fetchone()
    if not linha:
        raise SystemExit(f"Sem prazo para '{conjunto}' em lgpd.politica_retencao")
    return linha[0]


def descartar_csv(cur, executar: bool) -> None:
    pasta = Path(os.environ.get("LGPD_CSV_DIR") or RAIZ / "tmp")
    limite = time.time() - prazo(cur, "csv_bruto") * DIA
    csvs = sorted([*pasta.glob("EDA_Industrializados_*.csv*"), *pasta.glob("controlados_*.csv*")])
    vencidos = [p for p in csvs if p.stat().st_mtime < limite]
    if not vencidos:
        print("[csv] nenhum CSV fora do prazo")
    for p in vencidos:
        if executar:
            p.unlink()
        print(f"[csv] {p.name} {'apagado' if executar else 'a apagar'}")


def descartar_lakehouse(cur, executar: bool, houve_descarte: bool) -> None:
    raiz = Path(os.environ.get("LAKEHOUSE_DIR") or RAIZ / "data" / "lakehouse")
    pastas = [p for p in (raiz / "delta" / "venda_medicamento", raiz / "bench_ingenuo") if p.exists()]
    arquivos = [a for p in pastas for a in p.rglob("*") if a.is_file()]
    if not arquivos:
        print("[lakehouse] nada exportado")
        return
    limite = time.time() - prazo(cur, "lakehouse") * DIA
    vencido = min(p.stat().st_mtime for p in arquivos) < limite
    if houve_descarte or vencido:
        if executar:
            for p in pastas:
                shutil.rmtree(p)
        print(f"[lakehouse] {len(arquivos)} arquivos {'apagados; refaça com make lakehouse' if executar else 'a apagar'}")
    else:
        print("[lakehouse] dentro do prazo")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Descarte LGPD (simula por padrão)")
    ap.add_argument("--executar", action="store_true", help="descarta de verdade (irreversível)")
    ap.add_argument("--referencia", help="data de corte usada só em teste, ex.: 2027-12-31")
    args = ap.parse_args(argv)

    print(f"=== Descarte LGPD — {'EXECUÇÃO' if args.executar else 'simulação (use --executar)'} ===")
    conn = conectar()
    try:
        cur = conn.cursor()
        n = descartar_banco(cur, args.executar, args.referencia)
        descartar_csv(cur, args.executar)
        descartar_lakehouse(cur, args.executar, n > 0)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
