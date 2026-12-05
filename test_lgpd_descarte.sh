#!/usr/bin/env bash
# Prova do descarte LGPD (issue #47): prazo, simulação, execução, idempotência e recarga.
# Gera docs/evidencias/lgpd_descarte.txt. Não grava no banco farmadata nem em tmp/.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p docs/evidencias
exec > >(tee docs/evidencias/lgpd_descarte.txt) 2>&1
# shellcheck source=scripts/lgpd/banco_teste.sh
source scripts/lgpd/banco_teste.sh
trap limpar_banco EXIT

V=venda_medicamento
F=fato_venda_medicamento
PESSOAIS="num_nonnulls(sexo_paciente, idade_paciente, codigo_cid10, id_conselho, numero_notificacao) > 0"
pessoais() { Q "SELECT (SELECT count(*) FROM $V WHERE $PESSOAIS) || '/' || (SELECT count(*) FROM $F WHERE $PESSOAIS)"; }
totais() { Q "SELECT (SELECT count(*) || ';' || sum(quantidade_vendida)::int FROM $V) || ' ' || (SELECT count(*) || ';' || sum(quantidade_vendida)::int FROM $F)"; }

# Roda o script real numa pasta de mentira: CSVs velhos, um novo, a tabela Delta e a cópia do benchmark.
# $1 = argumentos do descartar.py
rodar() {
  docker compose --progress quiet run --rm -T --no-deps \
    -e DATABASE_URL="postgresql://${PGU}:${PGP}@farmadata_db:5432/${PGD}" \
    -e LGPD_CSV_DIR=/tmp/csv -e LAKEHOUSE_DIR=/tmp/lake dashboard sh -c "
      pip install -q --disable-pip-version-check --root-user-action=ignore psycopg2-binary==2.9.10
      mkdir -p /tmp/csv /tmp/lake/delta/venda_medicamento /tmp/lake/bench_ingenuo
      touch -d '40 days ago' /tmp/csv/EDA_Industrializados_202001.csv /tmp/csv/controlados_202001.csv
      touch /tmp/csv/EDA_Industrializados_202002.csv /tmp/lake/delta/venda_medicamento/parte.parquet /tmp/lake/bench_ingenuo/parte.parquet
      python scripts/lgpd/descartar.py $1
      echo \"   sobraram: \$(ls /tmp/csv | paste -sd' ' -) | lakehouse: \$(find /tmp/lake -type f | wc -l) arquivo(s)\""
}

echo "=== Descarte LGPD — $(date '+%Y-%m-%dT%H:%M:%S%z') ==="
criar_banco
Q "SELECT conjunto || ': ' || prazo_dias || ' dias, contados de ' || conta_de FROM lgpd.politica_retencao ORDER BY 1" | sed 's/^/   /'
Q "SELECT arquivo || ': carregado há ' || (now()::date - carregado_em::date) || ' dias' FROM carga_arquivo ORDER BY 1" | sed 's/^/   /'
ANTES="$(totais)"
ESTAT="SELECT count(*) > 0 FROM pg_stats WHERE tablename IN ('$V', '$F') AND attname IN ('sexo_paciente', 'idade_paciente', 'codigo_cid10') AND most_common_vals IS NOT NULL"
Q "ANALYZE $V; ANALYZE $F"
confere "estatísticas do planejador guardam valores antes" "t" "$(Q "$ESTAT")"
confere "linhas com dado pessoal antes (venda/fato)" "51/51" "$(pessoais)"

echo
echo "[1] Simulação: mostra o que vence e não apaga nada"
rodar ""
confere "nada mudou" "51/51" "$(pessoais)"

echo
echo "[2] Execução"
rodar "--executar"
confere "linhas com dado pessoal depois (venda/fato)" "0/0" "$(pessoais)"
confere "totais e quantidades intactos (linhas;quantidade, venda e fato)" "$ANTES" "$(totais)"
confere "agregado UF x faixa x sexo recalculado, sem cópia do dado" "0" "$(Q "SELECT count(*) FROM public.agg_antimicrobiano_uf_faixa_sexo WHERE sexo IS NOT NULL")"
confere "agregado UF x CID recalculado, só SEM_CID" "SEM_CID" "$(Q "SELECT string_agg(DISTINCT cid_codigo, ',') FROM public.agg_cid10_uf")"
confere "histórico anonimizado guardado (células; menor)" "2;10" "$(Q "SELECT count(*) || ';' || min(dispensacoes) FROM lgpd.historico_perfil")"
confere "o paciente único de Borá não foi para o histórico" "0" "$(Q "SELECT count(*) FROM lgpd.historico_perfil WHERE faixa = '80+'")"
confere "estatísticas do planejador sem os valores apagados" "f" "$(Q "$ESTAT")"
confere "log da prestação de contas" "EDA_Industrializados_202001.csv 51 51" "$(Q "SELECT arquivo || ' ' || linhas_venda || ' ' || linhas_fato FROM lgpd.descarte_log")"

echo
echo "[3] Idempotência: segunda execução não acha nada no banco"
rodar "--executar" | grep "\[banco\] nenhum"
confere "log com uma entrada só" "1" "$(Q "SELECT count(*) FROM lgpd.descarte_log")"

echo
echo "[4] Recarga forçada (SNGPC_FORCE=1) traz o dado de volta e renova carregado_em: o descarte pega de novo"
Q "UPDATE $V SET sexo_paciente = 'F', idade_paciente = 30 WHERE arquivo_origem LIKE '%202001%'; UPDATE carga_arquivo SET carregado_em = now() WHERE arquivo LIKE '%202001%'; SELECT carregar_fato_venda_medicamento();" >/dev/null
confere "dado voltou (venda/fato)" "51/51" "$(pessoais)"
rodar "--executar"
confere "descartado de novo (venda/fato)" "0/0" "$(pessoais)"

echo
echo "[5] Prazo é dado, não código: baixar para 5 dias faz o segundo arquivo vencer"
Q "UPDATE $V SET eh_antimicrobiano = TRUE, sexo_paciente = 'M' WHERE arquivo_origem LIKE '%202002%'"
confere "com 180 dias, o arquivo de 10 dias fica" "0" "$(Q "SELECT count(*) FROM lgpd.descartar_vencidos() WHERE arquivo LIKE '%202002%'")"
Q "UPDATE lgpd.politica_retencao SET prazo_dias = 5 WHERE conjunto = 'microdado'"
confere "com 5 dias, vence" "20" "$(Q "SELECT linhas_venda FROM lgpd.descartar_vencidos() WHERE arquivo LIKE '%202002%'")"

echo
echo "=== RESULTADO: descarte conferido ✓ ==="
