# Diário de bordo — Semanas 7 a 16

> Registro das decisões, bloqueios e responsáveis da Squad para as Entregas 2 e 3.
> Ritual nas semanas 7 a 10: reunião da Squad após as aulas de segunda e quarta de cada semana.
> Nas semanas 11 a 13 a coordenação foi feita pelo grupo do WhatsApp da Squad. Em todas as
> semanas, as decisões foram aplicadas direto no código/commit correspondente.

## Semana 7 — 22/09 a 28/09

Nos encontramos na segunda (22/09) e na quarta (24/09), logo depois da aula. Ruan modelou o
schema completo em sete etapas incrementais: geografia (UF/município), tempo, medicamento e
CID-10, conselho profissional e listas fixas da Anvisa, a tabela fato `venda_medicamento` com
seus índices, e por fim o Docker Compose com o README de reprodutibilidade completa. Junto
disso ele registrou a decisão de modelagem no ADR-001: insert-only normalizado, seguindo o
método de 6 passos da disciplina, e tornou o recorte de ano configurável via `ANO_RECORTE`
para não precisar recriar o schema a cada ajuste de escopo.

Eu (João Paulo) rodei o pipeline pela primeira vez e esbarrei em vários bloqueios de carga:
estouro de string no parser de CSV grande, cache de download falho e colunas reais do CSV do
SNGPC divergentes do que estava mapeado (`nu_ano_venda`, `sg_uf_venda` etc.), além de um
problema de idempotência no cache de período — corrigi tudo isso ainda na mesma semana e abri
o PR #1 com o Makefile e o `QUERIES.md` para padronizar os comandos de operação do projeto.
Eduardo documentou o uso de IA no projeto (`AI-USAGE.md`), por exigência da disciplina.

Os bloqueios de CSVs maiores do que o parser inicial suportava e de colunas divergentes da
documentação da fonte foram resolvidos ainda dentro da semana.

## Semana 8 — 29/09 a 05/10

Reunião na segunda (29/09) e na quarta (01/10). Eduardo otimizou o tempo de download e
inserção das tabelas do SNGPC (PR #2), resolvendo a lentidão e os erros que vínhamos
observando na primeira carga completa em Docker. Entre as reuniões, pelo WhatsApp da Squad,
alinhamos priorizar a estabilização da carga antes de avançar para as bases complementares da
E2, já que a ingestão do SNGPC ainda não rodava de ponta a ponta de forma confiável.

O bloqueio da semana — carga completa dos 12 meses ainda lenta e instável em Docker — foi
resolvido pelo próprio Eduardo nesse mesmo período.

## Semana 9 — 06/10 a 12/10

Na reunião de segunda (06/10) trouxemos a pauta da professora: confrontar o SNGPC com outras
bases públicas (issue #10). Fiquei (João Paulo) responsável por levantar e avaliar as fontes,
e entreguei o levantamento completo em `BASES_PUBLICAS.md`, avaliando seis bases candidatas —
IBGE população, IBGE faixa etária, DATASUS/CNES, DATASUS/SIA-SUS, FIRJAN/Atlas Brasil e INMET
— documentando para cada uma a granularidade, a licença e a pergunta nova que ela permite
responder.

Confirmamos por WhatsApp, fora da reunião de quarta, incorporar nesta entrega as três bases de
menor custo de integração: IBGE população por município, IBGE população por faixa etária e
INMET clima mensal por UF. CNES, SIA-SUS e FIRJAN/Atlas Brasil ficaram como candidatas para a
E3, por terem custo de ETL maior — o CNES só disponibiliza um dump de ~330 MB sem recorte, o
SIA-SUS exige conversão do formato DBC, e os portais do FIRJAN/Atlas Brasil são client-side e
não têm URL fixa de download. Implementei o preenchimento de `municipio.codigo_ibge` (que
resolveu de quebra uma dívida técnica do ADR), criei as tabelas
`ibge_populacao_municipio`, `ibge_populacao_faixa_etaria_municipio` e `clima_mensal_uf`, e
pluguei os respectivos scripts de carga no `docker-compose.yml`. Abri e mergeei o PR #11,
fechando a parte de bases públicas da issue #10.

Tive dois bloqueios nessa entrega: a API do INMET (`apitempo.inmet.gov.br`) respondia de
forma instável (404/204/500 inconsistentes), contornado usando o ZIP histórico estático do
portal; e a API do IBGE (tabela 9514, faixa etária) rejeitava pedir as 21 faixas etárias numa
única chamada, contornado fazendo uma chamada por faixa. Municípios com grafia muito
divergente entre Anvisa e IBGE ficaram sem `codigo_ibge` — registrei isso como limitação
conhecida, sem bloquear a entrega.

## Semana 10 — 13/10 (entrega)

Reunião de fechamento na segunda (13/10), antes da entrega marcada pela tag `e2`. Acertamos na
reunião e depois ajustamos detalhes pelo WhatsApp a divisão final de trabalho da E2: Eduardo
tornou a ingestão do SNGPC idempotente e reexecutável (PR #12, issue #3); Ruan construiu a
camada analítica/lakehouse, exportando `venda_medicamento` para Delta Lake sobre Parquet,
particionado por ano e mês, ordenado por UF/medicamento, com compressão ZSTD, compaction e
validação via DuckDB (PR #13, issues #5/#6); João Pedro detalhou a semântica at-least-once e
as chaves de idempotência de reprocessamento (PR #14, issue #7); Paola escreveu o ADR-E2 sobre
o mecanismo de ingestão, comparando CDC com recarga e Iceberg com Delta (PR #15, issue #9); e
eu fechei a issue #10 resumindo a tabela de status das bases complementares no `README.md` e
escrevendo este diário de bordo. Gabriel Freitas fez a integracao com o CDC que captura as mudancas
em tempo quase real e documenta um um arquivo texto e implementou a documentacao para um github pages.

Ficou em aberto, sem commit nesta janela, a issue #8 (tratamento de dado atrasado, atribuída ao Pedro Augusto), candidata a entrar na E3. Não houve bloqueio novo nesta semana: foi uma semana de consolidação e
fechamento, encerrada com a tag `e2` sobre a main consolidada com todas as entregas acima.

## 18/10 — dado atrasado (issue #8)

Eu (Pedro Augusto), fechei o tratamento de dado atrasado. A decisão está no ADR-003: a janela da dispensação é o mês da venda (`nu_ano_venda`, `nu_mes_venda`), não o mês do CSV. Se esse mês está no recorte e difere do arquivo, a linha entra nesse período e a contagem fica em `carga_arquivo.eventos_atrasados`. Se está fora do recorte, a linha é descartada e o motivo `periodo_fora_do_recorte` fica em `motivos_rejeicao`.

A demonstração usa os CSVs em `scripts/fixtures/dado_atrasado/`. `make simular-atraso` carrega o arquivo de fevereiro de 2020: a venda de janeiro entra em `202001`, a de fevereiro entra em `202002` e a de dezembro de 2019 é rejeitada. A saída está em `docs/evidencias/dado_atrasado.txt`.

`make reprocessar-janela` carrega antes o CSV de janeiro (quantidade 10 em `202001`) e depois o de fevereiro, que traz uma venda de janeiro (quantidade 1). Recarregar fevereiro executa `DELETE` e `COPY` só das linhas daquele `arquivo_origem`. A quantidade 10 permanece e a venda atrasada não duplica. A saída está em `docs/evidencias/reprocessamento_janela.txt`.

Não houve bloqueio novo.

## Semana 11 — 20/10 a 26/10

Semana de fechamento da documentação da E2, coordenada pelo WhatsApp da Squad. Eu (Eduardo)
publiquei a documentação do projeto no GitHub Pages com MkDocs (PR #17, configurado em 17/10),
escrevi `docs/ARQUITETURA.md` com o diagrama da plataforma e padronizei os nomes dos ADRs
(`ADR-001` a `ADR-003`), ajustando a navegação do site (PRs #22 e #23). Ruan escreveu as Release
Notes da E2 (`docs/entregas/E2.md`) e atualizou a lista de membros e a navegação. Os PRs da E2
que ainda estavam abertos — ingestão idempotente (#18 e #21), CDC com Debezium (#19) e dado
atrasado (#20) — já tinham sido mergeados em 18/10, então a `main` fechou a semana com a E2
inteira integrada.

Não houve bloqueio: o único ajuste foi refazer o deploy do Pages algumas vezes até a navegação
e os links relativos dos ADRs renomeados ficarem corretos.

## Semana 12 — 27/10 a 02/11

Semana de planejamento da E3, com pouca atividade no repositório: a Squad deu uma pausa no
código e não houve commits nesse período. Pelo WhatsApp, lemos o enunciado da E3 e dividimos o
checklist de aceite em issues, uma por pessoa:

| Issue | Tema | Responsável |
|---|---|---|
| #24 | Modelagem dimensional e dimensão de variação lenta (SCD) | João Paulo |
| #25 | Transformação declarativa em camadas (dbt / SQLMesh) | Pedro Augusto |
| #26 | Suíte de testes de qualidade de dados (integridade, volume e distribuição) | Gabriel |
| #27 | Orquestração com DAG, políticas de retry e demonstração de backfill | João Pedro |
| #28 | Otimização de performance com análise de plano de execução | Paola |
| #29 | SLA e métrica de freshness dos dados | Eduardo |
| #30 | ADR de decisão técnica e painel analítico da pergunta da E1 | Ruan |

A
professora adiou a entrega da E3 de 03/11 para 09/11, o que deu à Squad a semana 13 inteira
para implementar.

## Semana 13 — 03/11 a 09/11 (entrega)

Semana de implementação da E3, coordenada pelo WhatsApp, com os PRs entrando entre 07 e 09/11.

**Modelo dimensional (#24, PR #31, João Paulo).** Esquema estrela em PostgreSQL com grão de uma
linha por dispensação, `dim_municipio` como SCD Tipo 2 e as demais dimensões como views finas
com surrogate key determinística (`sk_hash()`, md5 da chave natural). A decisão está no ADR-004,
que avaliou e descartou o star schema no Delta Lake e o dbt snapshot por custo maior sem ganho
para a entrega. A revisão de código pegou três problemas antes do merge: colisão de surrogate key
quando um município muda duas vezes no mesmo dia, `sk_hash()` retornando um tipo que quebrava o
upgrade das views em banco já migrado, e vendas sumindo em silêncio no join temporal — agora a
carga da fato falha se a contagem não bater com `venda_medicamento`. Evidência em
`docs/evidencias/scd2.txt`.

**Testes de dados (#26, Gabriel).** Suíte em `tests/qualidade_dados.sql` (`make test-qualidade`)
cobrindo unicidade e nulos em PKs, integridade de todas as FKs, domínios (quantidade, idade,
sexo, campos de antimicrobiano), volume mínimo e igualdade de contagem entre origem e fato. O
teste de distribuição calcula o z-score mensal da série nacional e alerta com |z| > 3; um
autoteste injeta um salto sintético e confirma que ele é detectado (z = 3,32). Roda no CI com
doze linhas sintéticas. Evidência em `docs/evidencias/qualidade_dados.txt`.

**Orquestração (#27, PR #34, João Pedro).** DAG `farmadata_pipeline` no Airflow 2.10, agendada
`@monthly`: verificar fonte → extrair SNGPC → transformar modelo dimensional → validar qualidade,
com 3 retries e backoff exponencial. Com falha injetada, a fonte falhou duas vezes e passou na
terceira, com esperas de 39 s e 79 s (o backoff dobrando). O backfill de jan–jun/2020 rodou mês a
mês. O mês 202007, cujo CSV não existe, esgotou as 4 tentativas, disparou o alerta de falha e
deixou as tasks seguintes como `upstream_failed`, sem carga parcial. Evidências em
`docs/orchestration/`.

**Otimização de consulta (#28, Paola).** A query crítica do esquema estrela (fato + três
dimensões, recorte jan/2020, 6,1 milhões de linhas) levava 40,0 s. O `EXPLAIN (ANALYZE, BUFFERS)`
mostrou a surpresa da semana: as dimensões em view calculavam `sk_hash()` em tempo de execução e
retornavam `TEXT`, enquanto a fato guarda `CHAR(32)`, então o PostgreSQL fazia cast em todas as
linhas, errava a estimativa de cardinalidade e despejava 1,83 GB em disco temporário. Persistir as
surrogate keys com o mesmo tipo da fato, um índice parcial de cobertura e ajuste de `work_mem`
levaram a mesma query a 4,9 s (−87,7%), com leitura de blocos caindo 73,6% e spill zerado.
Planos antes/depois e estudo de ablação em `docs/performance/`.

**SLA e freshness (#29, PR #32, eu).** SLA declarado para a `fato_venda_medicamento`: ela é
reconstruída em até 24 h depois de cada carga, recarga ou backfill (como o recorte é fixo em
2020, não chega um mês novo por mês). A regra fica na função `checar_freshness()` (OK / WARN após
24 h / ERRO após 48 h ou tabela nunca construída), usada por `make checar-freshness` e por uma
DAG diária, `farmadata_freshness`, que grava alerta no WARN e falha sem retry no ERRO, bloqueando
o que vem a jusante. Na revisão percebi que a primeira versão não funcionava no banco real: ela
apontava para uma tabela que não existia e ninguém registrava quando a fato era reconstruída, então
o alarme daria sempre ERRO. Corrigi fazendo a própria carga da fato registrar o build na mesma
transação. Outra surpresa: o Docker monta cada `.sql` de `docker-entrypoint-initdb.d` como arquivo
único, e o container continua vendo a versão antiga de um arquivo regravado até ser reiniciado —
os testes passaram a ler o SQL direto do repositório. O atraso induzido disparando WARN e ERRO
está em `docs/evidencias/freshness.txt` e roda no CI a cada push.

**Transformação declarativa (#25, Pedro Augusto).** Até a #25 entrar, as transformações do modelo dimensional são funções PL/pgSQL versionadas em `sql/11` e `sql/12`; o ADR-004 descartou o dbt apenas para o versionamento SCD2 (snapshot), não para a camada de transformação como um todo.
Pós-implementação: o projeto dbt (dbt Core 1.12 com dbt-postgres) fica em `dbt/` e lê as tabelas de `public` como sources, organizado em três camadas: staging, com 13 views que limpam texto, renomeiam colunas legadas e fixam tipos; intermediate, com 3 views que fazem os joins com UF, CID-10, população do
IBGE e clima do INMET e aplicam a faixa etária e o cálculo per capita; e marts, com quatro dimensões
e dois fatos em tabela, gravados nos schemas `dbt_staging`, `dbt_intermediate` e `dbt_marts`. O
`fct_venda_medicamento` é incremental para não recopiar os cerca de 68 milhões de linhas a cada
execução. A surpresa foi a chave do incremental: a carga do SNGPC apaga e regrava um CSV inteiro
na recarga, e as linhas voltam com `id_venda` novo, então o incremental usa `delete+insert` por
`arquivo_origem` e o arquivo é substituído por inteiro, sem duplicar. Uma mudança de colunas no
modelo faz o `dbt run` falhar (`on_schema_change: fail`) em vez de ser ignorada em silêncio, e
obriga um `--full-refresh`. A `dim_municipio` do dbt guarda só o estado atual; o histórico SCD2
continua no PL/pgSQL, como decidido no ADR-004. Cada camada tem seu `schema.yml` descrevendo modelos
e colunas. Em banco temporário com as fixtures de dado atrasado, o `dbt build` passou os 22 modelos
sem erro, a venda atrasada de janeiro entrou no fato e a recarga forçada de fevereiro trocou as
linhas sem duplicar. No grafo de linhagem, só o staging lê as tabelas de origem.

**ADR e painel analítico (#30, Ruan).** Implementação do painel analítico em Streamlit (`src/dashboard/app.py`), acionável via `make dashboard`, respondendo de ponta a ponta à pergunta central de gestão da E1 através de três visões interativas: territorial e demanda per capita (cruzamento com IBGE População), sazonalidade climática (temperatura e chuva do INMET) e indicação diagnóstica (CID-10 para antimicrobianos). A decisão técnica de adotar o Streamlit conectado diretamente ao PostgreSQL Star Schema com cache em memória (`@st.cache_data`) foi registrada no ADR-005, acompanhada de benchmark comparativo reproduzível (`scripts/benchmark_painel.py`, `make benchmark-painel`). Também foi formalizado o vocabulário canônico em `GLOSSARY.md` e reestruturado o ADR-003 nos 6 passos com medição reproduzível em banco de simulação.

**Decisões da semana.** Star schema em PostgreSQL com `dim_municipio` em SCD2 e grão de uma linha por dispensação (ADR-004); Streamlit conectado ao PostgreSQL Star Schema para visualização analítica (ADR-005); checar o freshness numa DAG diária separada da mensal, porque logo depois da transformação a checagem sempre daria OK; manter o recorte em 2020 na E3 e deixar a carga de anos mais recentes como candidata para a E4.

## Semana 14 à 16 — 09/11 a 02/12 (entrega)

### E4 — renda, PIB e escolaridade no lugar da temperatura (issue 2, Eduardo)

**Hipótese climática: não serve para 2020.** Na avaliação da E3, a professora apontou que a correlação com temperatura não existia. Medimos de novo antes de tirar: na visão nacional, a correlação temperatura × antimicrobianos saiu **positiva** (Spearman 0,51), ou seja, os meses quentes venderam mais, o contrário do que a hipótese previa. Dentro de cada UF ela é fraca (mediana 0,31), e a série de 2020 é distorcida pela queda de abril na pandemia. A temperatura saiu do painel e dos modelos analíticos do dbt (o staging `stg_clima_mensal_uf` ficou, sem uso). A tabela `clima_mensal_uf` e o loader do INMET ficaram, para a carga continuar reproduzível e o histórico da decisão não se perder.

**O que entrou no lugar.** PIB dos Municípios 2020 (SIDRA, tabela 5938) e rendimento domiciliar per capita do Censo 2022 (tabela 10295), por município e por UF, pela mesma API do IBGE que a squad já usava para a população. O loader `scripts/carregar_ibge_socioeconomico.js` é idempotente e entrou no `docker compose up`. A cobertura é de 5.040 de 5.088 municípios com venda (99,1%); os 48 restantes são nomes do SNGPC que já não casavam com o IBGE na carga de população. Um teste dbt novo falha se a cobertura cair abaixo de 95%.

**O que foi medido.** Nos municípios com mais de 30 mil habitantes, a renda tem Spearman de **0,69** com a dispensação por 1.000 habitantes (0,73 nos antimicrobianos), contra 0,52 do PIB. A correlação com a renda é positiva dentro das 25 UFs com municípios suficientes, então não é só "Sul rico contra Nordeste pobre". A idade da população é o segundo fator e tem efeito próprio: 0,56 bruto e 0,37 descontando a renda. Por paciente, quem tem 80 anos ou mais recebe 4,3 vezes mais antimicrobiano por pessoa que uma criança de 5 a 14 anos. Tudo em `docs/CORRELACOES.md`, com a evidência em `docs/evidencias/correlacao_socioeconomica.txt`.

**O que surpreendeu.**
- O PIB explica menos que a renda. O SNGPC só registra compra em farmácia privada, então o que pesa é o dinheiro que chega às famílias, e não a riqueza produzida no município. O DF tem a maior renda do país e consome 72% abaixo do esperado por ela, provavelmente porque a rede pública atende onde o SNGPC não enxerga.
- O RS continua o estado que mais consome (73% acima do Brasil) mesmo depois de ajustar pela idade. Ser um estado mais velho não explica o consumo: ele consome mais em todas as idades.
- Luís Correia (PI) tem 30 mil habitantes e só 2 vendas registradas em 2020. Há 16 municípios com mais de 30 mil habitantes e menos de 10 vendas por 1.000 hab no ano, menos de 3% do município típico. Tratamos isso como provável falha de envio ao SNGPC, e não como consumo baixo.
- As consultas do perfil etário direto na fato (16 GB) levavam cerca de 30 s cada. Uma view materializada de 540 linhas (`sql/16`) respondeu em milissegundos. É a mesma saída que o gatilho do ADR-005 pedia para o painel inteiro.
- O GeoJSON do IBGE segue o padrão oficial (anel externo anti-horário), e o mapa do Plotly lê esse sentido ao contrário: pintava um bloco cobrindo tudo e travava o navegador. O painel inverte o sentido na leitura e o arquivo fica no padrão.
- Na revisão do painel, o gráfico de volume por idade parecia contradizer a curva por pessoa, porque a faixa de 30 a 39 anos tem quase 7 vezes mais gente que a de 80+. Se quem montou o gráfico se confundiu, a banca também se confundiria.
- A escolaridade só mostrou valor quando separamos os dois grupos do SNGPC. No total, ela repetia a renda. Separando, a renda explica bem os antimicrobianos (0,72) e pouco os controlados da Portaria 344 (0,40); somando idade e escolaridade, os controlados chegam a 0,67. Sem descontar nada, a correlação entre psicotrópicos e adultos sem estudo é zero; com a mesma renda, ela vira +0,56, positiva em 20 de 20 UFs.

**Decisões.** Renda como variável principal e PIB como comparação. O saneamento foi testado com o Censo 2022 (tabelas 6805 e 6803 do IBGE) e não entrou: acompanha a renda (0,61) e, descontada a renda, a correlação do esgoto com a dispensação cai de 0,48 para 0,10, e a da água vai a zero. Ficou registrado em `CORRELACOES.md` e na evidência, sem tabela nova no banco. No lugar dele entrou a escolaridade dos adultos (Censo 2022, tabela 10061), no mesmo loader e no mesmo SQL da renda, com staging e colunas novas no dbt e uma aba própria no painel ("O que explica cada remédio"), em vez de mais uma opção na aba 2, para a aba 2 continuar simples. Também testamos e descartamos rebanho (o efeito era "ser cidade do agro"), médicos (óbvio) e dados de uso do SUS (cadastro não é uso, e o uso de 2020 não está aberto). Os municípios com menos de 10 vendas por 1.000 hab saem dos rankings e ficam cinza no mapa, mas continuam na correlação. As abas 2 e 3 do painel foram reorganizadas num roteiro único (pergunta, resposta, números, gráfico, mapa e detalhes), com vermelho sempre acima e azul sempre abaixo, e o CID-10 virou uma aba própria.

**Retrospectiva da frente.** A troca da temperatura pela renda mostrou o valor de medir antes de decidir: a hipótese climática parecia óbvia na E1 e não resistiu aos dados de 2020. Depois disso, a maior parte do trabalho foi tornar o resultado legível. Mapas e gráficos que pareciam claros precisaram de duas ou três rodadas até que alguém de fora conseguisse ler sem explicação. O que eu faria diferente: testar a leitura do painel com alguém de fora da squad mais cedo, e olhar os casos extremos (como Luís Correia) antes de colocá-los em destaque.

### Retrospectiva E4 — releitura dos gatilhos dos ADRs (#41)

Releitura dos gatilhos de revisão de cada ADR no fim da E4: o que disparou e o que foi feito. Os
ADRs 001, 002 e 004 não tinham seção de gatilho na primeira releitura; a dívida foi paga em 01/12
(PR #52), com valores de referência medidos na carga de 2020.

| ADR | Gatilho | Disparou? | Situação medida / o que foi feito |
|---|---|---|---|
| 001 — sistema de origem | 1. Anvisa republicar meses com linhas corrigidas | Não | Nenhuma republicação de mês observada no semestre |
| 001 — sistema de origem | 2. Mais de 2 anos na base, ou agregação por UF no OLTP > 2 s | Não | 1 ano (68,3 M linhas, 11 GB) |
| 001 — sistema de origem | 3. Rejeição da carga > 1% em um arquivo | Não | Máximo de 0,07% (`carga_arquivo`) |
| 001 — sistema de origem | 4. Municípios sem `codigo_ibge` > 5% | Não | 48 de 5.088 (0,9%) |
| 002 — ingestão e formato aberto | 1. Fonte publicar com frequência menor que mensal | Não | A Anvisa segue mensal |
| 002 — ingestão e formato aberto | 2. CDC continuar sem consumidor | **Perto** | Os eventos ainda terminam no Kafka; registrado como dívida técnica no ADR |
| 002 — ingestão e formato aberto | 3. Recarga não caber na DAG, ou > 20% de linhas mortas | Não | `n_dead_tup` em 0 após as recargas (medição do ADR-002) |
| 002 — ingestão e formato aberto | 4. Segundo motor escrevendo na camada analítica | Não | O Delta Lake segue com um só escritor |
| 003 — dado atrasado | 1. Atrasados > 10% de um CSV mensal | Não | 0 eventos atrasados nos 12 arquivos de 2020 (68,3 M linhas; `carga_arquivo.eventos_atrasados`, medido em 05/12) |
| 003 — dado atrasado | 2. Anvisa publicar data de venda diária | Não | Os CSVs de 2020 seguem só com mês e ano |
| 004 — modelo dimensional e SCD | 1. Mudança territorial que não seja renome (1 para N) | Não | Nenhum município com mais de uma versão em `dim_municipio` |
| 004 — modelo dimensional e SCD | 2. Outra dimensão passar a mudar | Não | Grafias diferentes do mesmo princípio ativo seguem sem normalização |
| 004 — modelo dimensional e SCD | 3. Reconstrução da fato não caber na janela da DAG | Não | 1 ano (68,3 M linhas, 16 GB) |
| 004 — modelo dimensional e SCD | 4. Consumidor precisar de índice nas `sk_*` das dimensões em view | Não | A dívida de `sk_*` persistida foi paga para tempo e medicamento (#28) |
| 005 — disponibilização | 1. 1ª carga sem cache do painel > 7,0 s | **Sim** (máx 58,0 s na E3) | Camada agregada `sql/16`–`sql/18` (PR #48, máx 0,95 s) e camada semântica `mrt_metricas`; ADR-005 revisado |
| 005 — disponibilização | 2. Mesma métrica com valores diferentes entre consumidores | Não | `make test-consumo-duplo` trava painel e camada semântica na mesma verdade |
| 005 — disponibilização | 3. Mais de 3 dimensões novas, `mrt_metricas` > 1 M linhas ou export > 10 MB | Não | `mrt_metricas` com cerca de 66,6 mil linhas |
| 005 — disponibilização | 4. Vigilância deixar de precisar de confirmação e status | Não | O push segue mantido; o CSV foi 2× mais rápido na medição da #45 |
| 005 — disponibilização | 5. Concorrência degradar o freshness > 24 h | Não | Sem uso concorrente medido |

Só um gatilho disparou no semestre (o do painel, no ADR-005), e a decisão foi revista. O único
perto de disparar é o do CDC sem consumidor (ADR-002).

**Camada semântica (#41, João Paulo).** As métricas da E4 (`dispensacoes_total`,
`dispensacoes_antimicrobiano`, `quantidade_total`, `dispensacoes_por_100k_hab`,
`antimicrobianos_por_100k_hab`, `pct_antimicrobianos`) ficam num único modelo dbt,
`dbt_marts.mrt_metricas`, em todos os grãos que o painel, o Pages e o ETL reverso usam
(município, UF, região e Brasil, por mês e por ano). A surpresa foi a taxa per capita da UF: a
média das taxas dos municípios dá um número diferente da soma das dispensações sobre a soma da
população, e cada aba do painel podia escolher um jeito. Por isso as razões são recalculadas em
cada grão e o consumidor filtra o grão em vez de reagregar. Outra: os municípios sem venda sumiam
do agregado mensal, o que encolhia a população da UF e deslocaria o P95 do ETL reverso; o modelo
cruza todo município com todo mês. Um teste dbt confere que o total da métrica bate com a fato em
todos os grãos, e o `make test-dbt` prova que ele falha quando uma linha diverge. Lista e regras de
uso em `docs/METRICAS.md`; a decisão (mart dbt em vez de MetricFlow) está no ADR-005 revisado.

### E4 — LGPD e privilégio mínimo (#47, João Pedro)

**O que foi medido.** Carregamos o SNGPC 2020 completo (68,3 milhões de linhas) e medimos os grupos
com k < 5. Município, mês, idade e sexo já deixam 86,2% das dispensações de
antimicrobianos dos municípios com menos de 5 mil habitantes em grupos pequenos; com o CID, 46.283
combinações são de uma dispensação só. É o que sustenta o recorte do painel: idade e sexo por UF, CID por UF, e nunca os
dois juntos.

**O que entrou.** `painel_publico` com GRANT por coluna, `analista_uf` com Row-Level Security por UF
(`sql/19`), views com supressão k < 5 e complementar, prazos e descarte (`sql/20`, `scripts/lgpd/descartar.py`,
DAG mensal), análise de reidentificação e dois testes que rodam no CI. Tudo em `docs/LGPD.md`.

**O que surpreendeu.**
- Trocar o nome do município pela renda do Censo não anonimiza: a renda exata identifica sozinha 96,9% dos
  municípios. A base da issue 2 é, na prática, um identificador de município.
- k ≥ 5 não garante sigilo: 55,4% dos grupos com CID e 5 ou mais linhas têm um único diagnóstico.
- A supressão simples devolvia o número escondido por subtração. Foi preciso a complementar.
- A supressão atinge mais os municípios pobres (59,7% no quintil mais pobre, 4,9% no mais rico). Por isso idade e sexo foram
  generalizados para a UF, em vez de suprimidos por município.
- O conselho e o receituário que constam no esquema nunca foram preenchidos pela carga. O controle mais
  barato já existia sem ninguém ter decidido: não coletar.
- O descarte tinha uma brecha: recarregar um CSV renova a data da carga e reiniciaria o prazo. A função
  passou a olhar o log de descartes.

**Decisões.** Papel do analista ligado a uma tabela de permissão, e não a uma variável de sessão, que o próprio
usuário trocaria. Views com o mesmo nome dos agregados e `search_path` próprio, para o painel da #43 não mudar. Descarte
que anula colunas em vez de apagar linhas, para as métricas da #41 não mudarem. DAG nasce pausada porque o
descarte é irreversível.

**Retrospectiva da frente.** A issue parecia de documentação e virou de medição: quase todas
as regras saíram de um número que não esperávamos, como a renda do Censo identificando 96,9% dos municípios
e a supressão simples devolvendo o valor escondido por subtração. O que funcionou foi testar com o login de
cada papel, sem `SET ROLE`, e depois quebrar a proteção de propósito (liberar o sexo, desligar a RLS, tirar a
supressão complementar) para ver o teste falhar. Uma revisão final, rodando de novo o resto do projeto, achou
quatro falhas que o primeiro teste não pegou: reaplicar o `sql/11` apagava as permissões dos papéis, o painel
não conseguia ler o freshness em banco novo, o descarte deixava cópias (benchmark do lakehouse, CSV com nome
antigo, estatísticas do planejador) e um script apagava a evidência quando o banco estava vazio. Parte do
código e dos testes foi feita com apoio de IA (`AI-USAGE.md`), e por isso a revisão testou tudo de novo em
vez de confiar no primeiro resultado. O que eu faria diferente: definir os papéis na E1, junto do esquema. Até a
E4 tudo rodava como superusuário, e cada camada nova (dbt, lakehouse, CDC) criou mais uma cópia do dado
sensível que só agora foi inventariada.

### E4 — painel unificado, agregados de performance e camada semântica (#43, Ruan)

**O que foi medido.** Na base completa do SNGPC 2020 (`68.264.756` dispensações), medimos o tempo
antes e depois das views agregadas (`make benchmark-painel`): a mediana das consultas críticas do
painel caiu de `524.159 ms` (`524,2 s`, máximo `571.972 ms`) para `277 ms` (`0,28 s`, máximo `949 ms`) —
um ganho de `1.894,9×` — com total de dispensações conferido idêntico ao da fato, e a primeira
carga completa das 6 abas ficou em `1.347 ms` (`1,35 s`), bem abaixo do limite de `7 s` do ADR-005.

**O que entrou.** Unificação do `src/dashboard/app.py` (6 abas integrando mapas coropléticos IBGE,
dispersão socioeconômica, motores de psicotrópicos × antimicrobianos, filtros globais por Região e
UF, comparador lado a lado de UFs, recorte de classe/embalagens, evolução mensal, top princípios
ativos por UF e visões LGPD de idade/sexo e CID-10, mantendo o clima de fora); separação em
`src/dashboard/queries.py` e `src/dashboard/analytics.py`; três views materializadas de consumo em
`sql/18_agregados_painel_consumo.sql`; `scripts/benchmark_painel.py`; correção da condição de
corrida no retry de `scripts/carregar_sngpc.js`; integração direta das métricas principais com a
camada semântica `dbt_marts.mrt_metricas` (Issue #41), permissão condicional em
`sql/19_lgpd_acesso.sql` e teste automatizado `make test-consumo-duplo` (`tests/test_consumo_duplo.py`
e `test_consumo_duplo.sh`).

**O que surpreendeu.**
- O primeiro `REFRESH MATERIALIZED VIEW` das views de `sql/18` derramou cerca de 8 GB em arquivos
  temporários (`pgsql_tmp`) sob o `work_mem = 4 MB` padrão. Pré-agregar por chaves inteiras em CTEs
  antes dos `JOIN`s textuais e elevar `work_mem = 512MB` na sessão resolveu o gargalo.
- Dois PRs (#48 e #49) reescreveram o `src/dashboard/app.py` em paralelo: foi preciso alinhar com o
  Eduardo para preservar os achados e mapas da #42 (incluindo a retirada da aba de temperatura) sem
  perder os filtros de região, séries mensais, comparador de UFs e a modularização de `queries.py`.
- Mesmo após resolver a lentidão via `sql/18`, deixar o painel calculando razões sobre as views
  enquanto a #41 publicava `dbt_marts.mrt_metricas` abria margem real para "consumo duplo" — por
  exemplo, `mrt_metricas` inclui municípios sem venda no denominador populacional completo da UF.
- Na carga completa de 2020, `scripts/carregar_sngpc.js` falhava com `ENOENT` ao abortar e retentar
  um download concorrente porque `unlinkSync` executava antes do fechamento completo do stream.

**Decisões.** Adotar `dbt_marts.mrt_metricas` como fonte primária para as métricas canônicas
(`dispensacoes_total`, `dispensacoes_por_100k_hab`, `antimicrobianos_por_100k_hab`,
`pct_antimicrobianos`), lendo o grão exato sem re-agregar razões (`docs/METRICAS.md`), mantendo
`sql/18` como complemento para dimensões não incluídas na `mrt_metricas` (princípios ativos, CID-10
e divisão de embalagens por classe) e como fallback quando o dbt ainda não tiver rodado; conceder
leitura de `mrt_metricas` (e apenas marts territoriais agregados, nunca `fct_venda_medicamento`) a
`painel_publico` de forma condicional em `sql/19`; validar a reconciliação em teste automatizado que
falha sob divergência injetada. Apoio de IA registrado com transparência no `AI-USAGE.md`.

**Retrospectiva da frente.** O que funcionou melhor foi medir tudo na base cheia de 68,3 milhões de
linhas antes e depois de cada mudança, separar consultas/estatística fora do `app.py` e alinhar o
merge com o time antes de empurrar conflitos. O ponto principal a corrigir na condução foi não ter
consumido desde o início o contrato fechado da camada semântica (#41) nem combinado antes a divisão
estrutural do `app.py`, o que gerou retrabalho tanto na integração das abas quanto na troca de fonte
para a `mrt_metricas`. O teste `test-consumo-duplo` fecha essa ponta mantendo painel e camada
semântica travados na mesma verdade.

### E4 — Catálogo, linhagem e dicionário de dados (#46, Paola)

**O que entrou.** Dicionário de dados completo de todas as bases e camadas em `docs/dicionario/` (SNGPC/OLTP, IBGE população 6579 e faixa etária 9514, DATASUS CID-10, indicadores socioeconômicos da issue 2, Star Schema SQL com SCD2, views materializadas `sql/16–18`, estruturas LGPD `sql/19–20`, marts do dbt, `mrt_metricas`, Delta Lake e CDC), descrições completas em todos os `schema.yml` e `sources.yml` do dbt, declaração das três `exposures` (`painel_streamlit`, `painel_github_pages` e `etl_reverso_vigilancia` em `dbt/models/exposures.yml`), linhagem de ponta a ponta com diagrama Mermaid e exemplo trabalhado em `docs/LINHAGEM.md`, geração reproduzível do catálogo estático (`make catalogo` → `docs/catalogo/index.html` com evidência em `docs/evidencias/catalogo_dbt.txt`) e publicação automática via `.github/workflows/pages.yml`.

**O que surpreendeu.**
- Inspecionando `src/dashboard/queries.py` linha a linha para declarar as `exposures`, apareceu uma bifurcação real da arquitetura: embora o plano original previsse um caminho único pela camada semântica, o painel Streamlit lê na prática as cinco views materializadas `agg_*` (`sql/16–18`, ou suas versões com supressão $k \ge 5$ em `painel.agg_*`) para sustentar a 1ª carga em 0,28 s, além de consultar `fct_socioeconomico_*` com fallback nas tabelas `ibge_*`, enquanto o `mrt_metricas` abastece o GitHub Pages e o ETL reverso. Declarar as views SQL e LGPD como `sources` no dbt permitiu que o grafo do catálogo mostrasse o fluxo real sem esconder nenhum elo.
- Várias colunas do DDL de `venda_medicamento` (`id_conselho`, `id_tipo_receituario`, `id_unidade_medida`, `id_unidade_idade`, `numero_notificacao`) têm 100% de nulos na carga padrão por decisão deliberada do loader e por minimização de dados da LGPD, enquanto `codigo_cid10` é ~99,5% nulo por só existir em antimicrobianos. Sem a coluna de "nulos esperados" no dicionário, qualquer consumidor interpretaria esses nulos como falha de ETL.
- Ao gerar o `catalog.json` sobre um banco com todas as migrações `sql/01–20` aplicadas, o verificador pegou duas colunas físicas que não apareciam nos arquivos de criação originais (`sk_tempo` em `periodo` e `sk_medicamento` em `medicamento`, injetadas depois por `ALTER TABLE` no `sql/11`). Conferir o `manifest.json` contra o `catalog.json` real do PostgreSQL evitou que o catálogo subisse com colunas sem descrição.
- O script do CID-10 não baixa do FTP/ZIP do DATASUS, e sim de um espelho CSV público no GitHub para manter a carga determinística; documentar tanto a URL oficial quanto a URL efetiva do script fechou essa lacuna de auditoria.

**Decisões.** Manter `stg_clima_mensal_uf` marcado explicitamente como legado sem uso desde a E4 (em vez de apagá-lo), preservando os 69 checks da suíte `make test-dbt` e o histórico da hipótese refutada. Gerar o `dbt docs generate --static` num banco temporário vazio com `sql/01–20` aplicados (`scripts/gerar_catalogo_dbt.sh`), o que captura 100% dos tipos físicos do PostgreSQL sem embutir nenhuma linha de microdado sensível no HTML público. Validar automaticamente em script (`scripts/checar_catalogo_dbt.py`) que nenhum modelo, source, coluna ou exposure fique sem descrição.

**Retrospectiva da frente.** Documentar a linhagem no fim do projeto funcionou como um teste de integração da arquitetura inteira: seguir uma coluna do painel até a URL pública obrigou a confrontar o que estava escrito nos documentos com o SQL que realmente roda em `queries.py`, nos loaders e nas views de LGPD. A ajuda do resumo deixado pelo Eduardo na issue agilizou muito o encaixe das bases novas do Censo 2022 e a escolha do card "Relação com a renda" como exemplo trabalhado. Parte da escrita, revisão cruzada dos schemas e scripts de validação contou com apoio de IA (`AI-USAGE.md`), sempre conferindo contra o banco real e os logs de evidência versionados. O que eu faria diferente: exigir descrições em `sources.yml` e um script simples de checagem de catálogo no CI já na E3, quando o dbt entrou, para a documentação crescer junto com cada PR em vez de acumular todas as camadas para a última entrega.

### E4 — ETL reverso para a vigilância sanitária (#45, Gabriel)

**Retrospectiva da frente.** Defini a vigilância sanitária municipal como consumidora: a lista mensal acima do P95 serve para ordenar revisão documental e possível fiscalização, nunca para afirmar irregularidade por si só. A DAG atualiza `mrt_metricas`, publica a fila no schema `operacional` e o script consumidor entrega CSV. Usei transação e chave por município/período para suportar retry sem duplicar itens nem apagar o status de revisão. O que eu faria diferente: fechar o contrato com o processo consumidor antes de definir o formato de saída e medir cedo o caminho de push frente ao CSV agendado; por isso deixei uma comparação repetível e os valores no ADR-005 devem vir da execução homologada, não de estimativa.

### E4 — painel público estático no GitHub Pages (#44, Pedro Augusto)

**O que foi medido.** O export do Pages é o ano de 2020, nos grãos que a página desenha (UF/ano e região/mês). São 87 linhas. A soma das UFs é 68.264.756 dispensações, a mesma da fato. O JSON fica em 34.439 bytes e o Parquet em 14.315, abaixo dos 10 MB do gatilho do ADR-005. A série mensal tem os 12 meses.

**O que entrou.** `scripts/exportar_metricas.py` (`make exportar-metricas`) grava JSON e Parquet em `data/painel/`. `docs/painel/index.html` desenha o mapa por UF, o volume, a taxa e a série mensal por região, e o gráfico "Quanto cada fator explica" com os números já medidos da aba 3 (0,72 / 0,40 / 0,67 por município e 0,68 / 0,52 / 0,79 por estado). O workflow do Pages copia a malha e o export para junto da página em `scripts/copiar_painel_pages.sh`. O clone da `main` com um mês (`SNGPC_MESES=202001`) está em `docs/evidencias/clone_main_um_mes.txt`: o `dbt build` passou com PASS=21 e o painel em http://localhost:8501 abriu com o total da carga. A tag `e4` aponta para esse commit.

**O que surpreendeu.**
- O mapa por UF virou um retângulo azul. A página inverte o anel na leitura, a mesma correção de `analytics.py`.
- A página só usa UF no ano e região no mês. Exportar `mrt_metricas` inteira inchava o arquivo sem mudar o gráfico. Com esses dois grãos o ano cabe em 34 KB e a soma das UFs continua 68.264.756.
- Subir o clone só com o banco e o dashboard deixa o painel vazio. O que quebra num clone novo é a carga, o dbt e a fato dimensional: sem `fato_venda_medicamento`, o painel para no freshness mesmo com `mrt_metricas` pronta.

**Decisões.** O Pages lê arquivo, ao invés do warehouse. A página não recalcula taxa: a taxa da UF já vem como soma das dispensações sobre a soma da população. Ficam de fora do export idade, sexo, CID e qualquer linha de paciente. O mapa de acima ou abaixo do esperado pela renda continua no Streamlit; a série por estado desse desvio não estava gravada na evidência, e inventar a cor de cada UF seria pior do que deixar o gráfico de fora.

**Retrospectiva da frente.** O painel público publica o ano de 2020, o mesmo total da fato, 68.264.756 dispensações. O que eu faria diferente: combinar desde o início quais grãos o Pages desenha e não exportar a tabela inteira. Parte da página, do script e desta escrita contou com apoio de IA (`AI-USAGE.md`), conferido contra o total da fato e contra o painel aberto no clone.

### Retrospectiva do ciclo de vida (Squad)

Releitura do caminho inteiro do dado, da fonte pública ao consumidor e de volta, olhando como a
decisão de cada etapa sustentou as seguintes.

**Fonte (Anvisa/SNGPC).** O domínio trouxe volume real (68,3 milhões de dispensações em 2020) e uma
entidade territorial que permitiu cruzar com o IBGE. O primeiro desafio apareceu já na Semana 7:
as colunas reais do CSV não batiam com a documentação da fonte, e o arquivo inteiro exigiu um
parser preparado para esse tamanho. Resolver isso cedo deixou a carga dos 12 meses estável para
todas as entregas seguintes.

**Origem OLTP (E1).** O insert-only normalizado se pagou até o fim. A carga por arquivo, com
rejeição registrada (máximo de 0,07%), virou a base da idempotência da E2, do tratamento de dado
atrasado e do incremental do dbt na E3: as três etapas reaproveitaram a mesma chave,
`arquivo_origem`, sem retrabalho.

**Ingestão e armazenamento (E2).** O lote idempotente, com `DELETE` + `COPY` por arquivo, é o
caminho que alimenta a plataforma: pode ser reexecutado sem duplicar e foi reaproveitado pela DAG
do Airflow. O CDC por decodificação lógica (Debezium) e o Delta Lake particionado com ZSTD ficaram
demonstrados como caminhos em formato aberto, e o ADR-002 registra com gatilhos medidos quando cada
um deve ser revisto. O tratamento de dado atrasado foi validado na base completa: 0 eventos
atrasados nos 12 arquivos de 2020, abaixo do gatilho de 10% do ADR-003.

**Transformação (E3).** O plano de execução orientou a otimização: as surrogate keys com tipo
diferente do da fato levavam a consulta crítica a 40,0 s, e persistir as chaves com o mesmo tipo
levou a 4,9 s (−87,7%). O dbt organizou a transformação em camadas, com o SCD2 da `dim_municipio`
mantido no PL/pgSQL, como decidido no ADR-004. Os testes que mais valeram foram os que provam que
falham: o z-score que detecta um salto injetado na série e o teste da métrica que quebra quando uma
linha diverge.

**Consumo e volta (E4).** A camada semântica garantiu uma definição única para cada métrica: a taxa
per capita é calculada em cada grão (soma das dispensações sobre a soma da população), e o painel,
o Pages e o ETL reverso leem o mesmo número. A primeira carga do painel caiu de 58 s para 0,95 s com
a camada agregada. A hipótese climática da E1 foi testada com os dados de 2020 e substituída pela
renda, que explica onde se compra mais antimicrobiano (0,72): a plataforma permitiu medir antes de
decidir. O ETL reverso fechou o ciclo com um consumidor concreto: a vigilância sanitária recebe, por
mês, os municípios acima do P95, com o mesmo piso de 30 mil habitantes do painel.

**Governança (E4).** O inventário de LGPD cobriu todas as camadas, da fonte ao consumo, e a medição
de reidentificação orientou o desenho do painel: idade e sexo aparecem só por UF, nunca junto com o
CID. A linhagem documentada da coluna do painel até a URL pública confrontou a documentação com o
SQL que realmente roda, e o catálogo publicado valida que nenhum modelo fica sem descrição.

**O que levamos do ciclo.**

1. Decidir com medição. Cada ADR tem gatilhos com valores de referência medidos, e o único que
   disparou no semestre (o do painel) levou à revisão da decisão.
2. Testar a hipótese de gestão com o dado real. A troca do clima pela renda veio de uma medição,
   não de opinião, e ficou registrada em `CORRELACOES.md`.
3. Uma métrica, uma definição. A camada semântica e o teste de consumo duplo garantem que o mesmo
   número aparece em todos os consumidores.

**O que a plataforma permite decidir.** Onde a dispensação de antimicrobianos foge do esperado
para a renda do município, e quais municípios a vigilância sanitária deve revisar primeiro a cada
mês, com o mesmo número no painel, na camada semântica e na fila que chega a quem age.
