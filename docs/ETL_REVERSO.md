# ETL reverso — fila de priorização da vigilância

## Quem consome e qual ação toma

A vigilância sanitária municipal consome um CSV mensal com municípios cuja taxa de dispensação de antimicrobianos supera o percentil 95 (P95) daquele mês. A equipe usa a fila para priorizar revisão documental e, quando cabível, planejar fiscalização de farmácias. A taxa é `dispensacoes_antimicrobiano × 100.000 / populacao`, já calculada pela camada semântica `dbt_marts.mrt_metricas`.

O P95 é um **sinal de triagem**, não prova de uso inadequado nem conclusão sobre um município. O corte considera os municípios daquele mês com **mais de 30 mil habitantes**, inclusive os que tiveram zero dispensações; empates no limite ficam fora (`taxa > P95`).

O piso de 30 mil é o mesmo do painel (`POP_MIN_PER_CAPITA`) e das correlações ([CORRELACOES.md](CORRELACOES.md)): abaixo dele, poucas vendas viram taxas extremas e oscilam muito de um mês para o outro. Sem o piso, a fila ficava dominada por cidades pequenas que passavam do P95 por acaso. O custo é que municípios menores nunca entram na fila; se a vigilância precisar deles, o caminho é exigir que fiquem acima do P95 em vários meses seguidos, em vez de um mês isolado.

## Destino, fluxo e frequência

O destino é o schema PostgreSQL `operacional`, no mesmo banco analítico, com `publicacao_fiscalizacao` (limiar e contagens por mês) e `municipio_fiscalizacao` (fila ativa, métricas, status de revisão). A DAG `farmadata_pipeline` faz **push** depois de validar a carga e atualizar o mart dbt. O consumidor `scripts/consumir_fiscalizacao.py` lê a fila e grava CSV para entrega ao processo municipal.

A DAG é mensal (`@monthly`), alinhada ao período de referência dos arquivos SNGPC; backfills históricos são explícitos. Push foi escolhido porque registra confirmação e horário de publicação, e permite repetir automaticamente quando o destino falha. Pull deixaria a descoberta e a oportunidade de consumo a cargo do cliente. A opção nula (CSV agendado) é mais simples, mas não registra uma entrega transacional no destino.

## Falha, retry e idempotência

A task `publicar_fiscalizacao` usa a política da DAG: três retries, backoff exponencial a partir de 20 s (com jitter, teto de 10 min). O lote grava um período numa transação. A chave `(id_periodo, id_municipio)` e `ON CONFLICT` tornam a reexecução idempotente; status já atribuído pela equipe (`EM_REVISAO`/`CONCLUIDO`) é preservado. Um rollback não deixa uma publicação parcial.

Para simular indisponibilidade sem reconstruir a fato de 68 milhões de linhas, `airflow/dags/farmadata_etl_reverso_retry_test.py` oferece uma DAG manual sem agenda. Ela chama o mesmo callable de produção e usa a mesma política de três retries. A variável Airflow `farmadata_destino_falha_injetada` é configurada pelo script para falhar nas duas primeiras tentativas e publicar na seguinte, contra o período já materializado no banco real. A saída versionada está em [`evidencias/etl_reverso_airflow.txt`](evidencias/etl_reverso_airflow.txt). O mecanismo simula a indisponibilidade na task, sem desligar o PostgreSQL.

## Como executar

Pré-requisitos: Docker em execução, base preenchida e serviços da demonstração levantados. A demo usa `farmadata_orquestracao` e fixtures; não grava no banco de produção. Como essas fixtures não incluem população oficial, `FARMADATA_DEMO_MODE=1` preenche uma população sintética de 100 mil para cada município apenas nessa base de demonstração; não habilite esse modo no banco real.

```bash
make airflow-demo
make airflow-backfill INICIO=2020-02-01 FIM=2020-07-01
make test-etl-reverso PERIODO_ETL_REVERSO=202006
make test-etl-reverso-airflow
make benchmark-etl-reverso PERIODO_ETL_REVERSO=202006
```

O teste compara chaves, população, dispensações e taxa publicadas com as linhas selecionadas diretamente de `mrt_metricas`, verifica retry lógico sem duplicar e preserva o status do operador; os dados do teste são revertidos. O consumidor pode ser executado diretamente no container Airflow:

```bash
docker exec farmadata_airflow python /opt/farmadata/scripts/consumir_fiscalizacao.py 202006 --saida /tmp/fiscalizacao_202006.csv
```

Os logs homologados com a base real estão em [`evidencias/etl_reverso_dbt.txt`](evidencias/etl_reverso_dbt.txt) (21/21 dbt), [`evidencias/etl_reverso_publicacao_202006.txt`](evidencias/etl_reverso_publicacao_202006.txt) (task da DAG), [`evidencias/etl_reverso.txt`](evidencias/etl_reverso.txt) (equivalência e consumidor), [`evidencias/etl_reverso_airflow.txt`](evidencias/etl_reverso_airflow.txt) (duas falhas simuladas e sucesso após retry) e [`evidencias/benchmark_etl_reverso.txt`](evidencias/benchmark_etl_reverso.txt). A primeira seleção dbt falhou porque o teste `assert_metricas_total_igual_fato` apontava para `fct_venda_medicamento`, que não faz parte de `+mrt_metricas`; o log está preservado em `evidencias/etl_reverso_dbt_tentativa_falha.txt`. O teste passou a comparar o mart com a tabela de origem (`source('farmadata', 'venda_medicamento')`), que já é ancestral do mart e entra na seleção sem materializar outra fato, e continua independente do caminho que monta o mart.

Na homologação real, `dbt build` e a task de publicação foram executados separadamente. A task foi chamada com `airflow tasks test farmadata_pipeline publicar_fiscalizacao 2020-07-01`, que corresponde a junho/2020 no calendário mensal. Não executei a DAG inteira sobre a base real: a etapa anterior reconstrói a fato via `TRUNCATE + INSERT` sobre 68 milhões de linhas, o que não era necessário para validar o mart e o contrato do destino. O workflow de CI executa o encadeamento completo com a base isolada de fixtures.

## Comparação com CSV agendado

`make benchmark-etl-reverso` mede cinco execuções de push (consulta semântica + upsert, com rollback após cada medição) e da opção nula (mesma consulta + gravação local de CSV), reportando p50, máximo e tamanho. Na base real FarmaData (68.264.756 vendas na origem), período 202006: 1.134 municípios elegíveis (mais de 30 mil habitantes), P95 de 4.187,05, 57 priorizados e CSV de 2.675 bytes. O push teve p50 0,0448 s/máx 0,0570 s; o CSV teve p50 0,0233 s/máx 0,0252 s. Antes do piso de 30 mil, a mesma base dava 5.040 elegíveis e 252 priorizados. O ADR-005 registra a decisão e o trade-off: o push é mais lento neste benchmark, mas confirma publicação persistente e mantém o status operacional do consumidor.
