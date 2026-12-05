#!/usr/bin/env bash
# Prova do controle de acesso LGPD (issue #47): recorte de coluna (painel_publico) e de linha
# (analista_uf), com o acesso permitido e o negado. Gera docs/evidencias/lgpd_acesso.txt.
# Cada consulta abre uma conexão com o login do papel testado; nada é simulado com SET ROLE.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p docs/evidencias
exec > >(tee docs/evidencias/lgpd_acesso.txt) 2>&1
# shellcheck source=scripts/lgpd/banco_teste.sh
source scripts/lgpd/banco_teste.sh
trap limpar_banco EXIT

OK=0
como() { docker compose exec -T db psql -h 127.0.0.1 -U "$1" -d "$PGD" -v ON_ERROR_STOP=1 -qtA -c "$2" 2>&1; }

permitido() {  # $1 = descrição, $2 = login, $3 = SQL, $4 = resultado esperado
  local saida
  saida="$(como "$2" "$3")" || { echo "$saida"; falha "PERMITIDO esperado: $1"; }
  saida="$(echo "$saida" | paste -sd' ' -)"
  [ "$saida" = "$4" ] || falha "$1: esperado '$4', veio '$saida'"
  printf '   ✓ PERMITIDO  %s\n       %s> %s\n       = %s\n' "$1" "$2" "$3" "${saida:-(nenhuma linha)}"
  OK=$((OK + 1))
}

negado() {  # $1 = descrição, $2 = login, $3 = SQL, $4 = trecho do erro esperado
  local saida
  if saida="$(como "$2" "$3")"; then echo "$saida"; falha "NEGADO esperado, mas passou: $1"; fi
  echo "$saida" | grep -q "$4" || { echo "$saida"; falha "$1: erro diferente de '$4'"; }
  printf '   ✓ NEGADO     %s\n       %s> %s\n       %s\n' "$1" "$2" "$3" "$(echo "$saida" | grep -m1 ERROR)"
  OK=$((OK + 1))
}

P=painel_publico
DF=lgpd_teste_df
SP=lgpd_teste_sp
NADA=lgpd_teste_sem_uf
V=venda_medicamento
F=fato_venda_medicamento
SEM_TABELA="permission denied for table"
SEM_VIEW="permission denied for materialized view"

echo "=== Controle de acesso LGPD — $(date '+%Y-%m-%dT%H:%M:%S%z') ==="
criar_banco
Q "SELECT lgpd.conceder_analista_uf('$DF', 'DF'); SELECT lgpd.conceder_analista_uf('$SP', 'SP');" >/dev/null
Q "CREATE ROLE $NADA LOGIN; GRANT analista_uf TO $NADA;"
TOTAL="$(Q "SELECT count(*) FROM $V")"
echo "Base sintética: $TOTAL vendas ($(Q "SELECT string_agg(sigla_uf || '=' || n, ', ' ORDER BY sigla_uf) FROM (SELECT sigla_uf, count(*) n FROM $V JOIN municipio USING (id_municipio) GROUP BY 1) x"))"

echo
echo "[1] painel_publico — recorte de COLUNA"
permitido "colunas liberadas, todas as UFs" $P "SELECT count(*), count(DISTINCT id_municipio), sum(quantidade_vendida)::int FROM $V" "$TOTAL|3|$TOTAL"
permitido "mesmas colunas na fato" $P "SELECT count(*) FILTER (WHERE eh_antimicrobiano) FROM $F" "51"
permitido "indicadores públicos do IBGE" $P "SELECT count(*) FROM ibge_renda_municipio" "0"
permitido "freshness do painel" $P "SELECT status FROM checar_freshness('$F')" "OK"
ADMIN < sql/11_dimensional_dim_municipio_scd.sql >/dev/null 2>&1 || falha "sql/11 não é reaplicável"
permitido "dimensões continuam liberadas depois de make otimizar-performance (reaplica sql/11)" $P "SELECT (SELECT count(*) FROM dim_medicamento) || ' ' || (SELECT count(*) > 0 FROM dim_tempo)" "3 true"
for t in $V $F; do
  for c in sexo_paciente idade_paciente codigo_cid10 id_conselho numero_notificacao id_medicamento id_venda; do
    negado "$t.$c" $P "SELECT $c FROM $t LIMIT 1" "$SEM_TABELA $t"
  done
done
negado "SELECT *" $P "SELECT * FROM $V LIMIT 1" "$SEM_TABELA"
negado "linha inteira como valor" $P "SELECT v FROM $V v LIMIT 1" "$SEM_TABELA"
negado "inferir pelo filtro, sem exibir a coluna" $P "SELECT count(*) FROM $V WHERE sexo_paciente = 'F'" "$SEM_TABELA"
negado "inferir pela ordenação" $P "SELECT id_municipio FROM $V ORDER BY idade_paciente LIMIT 1" "$SEM_TABELA"
negado "exportar com COPY" $P "COPY $V TO STDOUT" "$SEM_TABELA"
permitido "estatísticas do planejador não vazam a coluna" $P "SELECT count(*) FROM pg_stats WHERE tablename = '$V' AND attname IN ('sexo_paciente','idade_paciente','codigo_cid10')" "0"
negado "escrever" $P "DELETE FROM $V" "$SEM_TABELA"
negado "ver quem pode ver o quê" $P "SELECT * FROM lgpd.analista_uf_permissao" "permission denied for schema lgpd"
negado "chamar o descarte" $P "SELECT * FROM lgpd.descartar_vencidos(false)" "permission denied for schema lgpd"
negado "criar tabela temporária" $P "CREATE TEMP TABLE t (a int)" "permission denied to create temporary tables"

echo
echo "[2] painel_publico — agregados com supressão k < 5"
echo "   DF cru (UF x CID, antes da supressão): $(Q "SELECT string_agg(cid_codigo || '=' || dispensacoes, ', ' ORDER BY dispensacoes) FROM public.agg_cid10_uf WHERE sigla_uf = 'DF'")"
permitido "A50 (3) sai; J02 (7) sai junto, para A50 não voltar por subtração do total" $P "SELECT cid_codigo, dispensacoes FROM agg_cid10_uf WHERE sigla_uf = 'DF'" "J01|10"
permitido "nenhuma célula abaixo de 5 em nenhuma view" $P "SELECT (SELECT count(*) FROM agg_cid10_uf WHERE dispensacoes < 5) + (SELECT count(*) FROM agg_antimicrobiano_uf_faixa_sexo WHERE vendas < 5) + (SELECT count(*) FROM agg_portaria344_municipio_classe WHERE vendas < 5) + (SELECT count(*) FROM agg_principio_ativo_uf WHERE dispensacoes < 5)" "0"
permitido "paciente único de Borá (F, 80+) não aparece" $P "SELECT count(*) FROM agg_antimicrobiano_uf_faixa_sexo WHERE sigla_uf = 'SP' AND faixa = '80+'" "0"
permitido "remédio para demência (k = 2) some, e a outra classe sai junto" $P "SELECT count(*) FROM agg_portaria344_municipio_classe WHERE id_municipio = 1" "0"
for mv in agg_cid10_uf agg_antimicrobiano_uf_faixa_sexo agg_portaria344_municipio_classe agg_principio_ativo_uf; do
  negado "agregado cru public.$mv" $P "SELECT * FROM public.$mv" "$SEM_VIEW $mv"
done

echo
echo "[3] analista_uf — recorte de LINHA (Row-Level Security)"
UFS="SELECT string_agg(DISTINCT sigla_uf, ',') || ' ' || count(*) FROM"
permitido "analista do DF só recebe DF" $DF "$UFS $V JOIN municipio USING (id_municipio)" "DF 30"
permitido "analista do DF só recebe DF, na fato" $DF "$UFS $F JOIN municipio USING (id_municipio)" "DF 30"
permitido "analista de SP só recebe SP" $SP "$UFS $V JOIN municipio USING (id_municipio)" "SP 41"
permitido "pedir SP sendo do DF devolve zero linhas" $DF "SELECT count(*) FROM $V WHERE id_municipio IN (2, 3)" "0"
permitido "dentro da UF, vê sexo, idade e CID" $DF "SELECT sexo_paciente, idade_paciente, codigo_cid10, count(*) FROM $V WHERE codigo_cid10 = 'A50' GROUP BY 1, 2, 3" "F|2|A50|3"
permitido "login sem UF cadastrada não vê nada" $NADA "SELECT count(*) FROM $V" "0"
permitido "só enxerga a própria permissão" $DF "SELECT login, sigla_uf FROM lgpd.analista_uf_permissao" "$DF|DF"
negado "desligar a RLS na sessão" $DF "SET row_security = off; SELECT count(*) FROM $V" "would be affected by row-level security policy"
negado "dar a si mesmo outra UF" $DF "INSERT INTO lgpd.analista_uf_permissao (login, sigla_uf) VALUES ('$DF', 'SP')" "permission denied for table analista_uf_permissao"
negado "usar a função de concessão" $DF "SELECT lgpd.conceder_analista_uf('$DF', 'SP')" "permission denied for function"
negado "virar outro analista" $DF "SET ROLE $SP" "permission denied to set role"
negado "recorte de coluna também vale: conselho" $DF "SELECT id_conselho FROM $V" "$SEM_TABELA"
negado "recorte de coluna também vale: notificação" $DF "SELECT numero_notificacao FROM $V" "$SEM_TABELA"
negado "agregado nacional cru" $DF "SELECT * FROM public.agg_cid10_uf" "$SEM_VIEW"
negado "apagar linha da própria UF" $DF "DELETE FROM $V WHERE id_municipio = 1" "$SEM_TABELA"
negado "silenciar o próprio log" $DF "SET log_statement = 'none'" "permission denied to set parameter"
Q "SELECT lgpd.revogar_analista_uf('$DF', 'DF')" >/dev/null
permitido "depois de revogado, o mesmo login não vê nada" $DF "SELECT count(*) FROM $V" "0"

echo
echo "[4] Quem opera o pipeline continua vendo tudo"
confere "$PGU vê todas as linhas" "$TOTAL" "$(Q "SELECT count(*) FROM $V")"

echo
echo "=== RESULTADO: $OK verificações de acesso, todas como esperado ✓ ==="
