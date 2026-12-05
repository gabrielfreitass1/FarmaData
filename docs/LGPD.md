# LGPD e controle de acesso (issue #47)

O que o FarmaData guarda sobre pessoas, por que pode guardar, por quanto tempo, como descarta, qual é
o risco medido de reidentificar alguém e quem consegue ler o quê.

| Pergunta | Onde está a prova |
|---|---|
| Acesso permitido e negado, por coluna e por linha | [`evidencias/lgpd_acesso.txt`](evidencias/lgpd_acesso.txt) (`make test-lgpd-acesso`) |
| Descarte funcionando | [`evidencias/lgpd_descarte.txt`](evidencias/lgpd_descarte.txt) (`make test-lgpd-descarte`) |
| Grupos com k < 5 na base real | [`evidencias/lgpd_reidentificacao.txt`](evidencias/lgpd_reidentificacao.txt) (`make lgpd-reidentificacao`) |
| Papéis, RLS e views suprimidas | [`sql/19_lgpd_acesso.sql`](https://github.com/gabrielfreitass1/FarmaData/blob/main/sql/19_lgpd_acesso.sql) |
| Prazos e função de descarte | [`sql/20_lgpd_retencao.sql`](https://github.com/gabrielfreitass1/FarmaData/blob/main/sql/20_lgpd_retencao.sql) |

## 1. Isto é dado pessoal?

A Anvisa publica o SNGPC sem nome, CPF ou registro do prescritor. Dado anonimizado sai do alcance da
lei (art. 12), mas só enquanto o processo não puder ser revertido com esforço razoável. A seção 4 mede
isso: **86,2% das dispensações de antimicrobianos em municípios com menos de 5 mil habitantes caem em
grupos com menos de 5 registros** usando só município, mês, idade e sexo. Quem mora na cidade reconhece a
pessoa. Por isso tratamos o microdado como **dado pessoal**, e o que dele revela a saúde (CID, e o
próprio medicamento) como **dado pessoal sensível** (art. 5º, II, e art. 11).

Sexo e idade não são sensíveis sozinhos. Viram parte do tratamento sensível porque estão na mesma
linha que o diagnóstico e o remédio (art. 11, § 1º: vale para todo tratamento que *revele* dado sensível).

O fato de a base ser pública não libera o uso: o art. 7º, § 3º exige considerar a finalidade, a boa-fé e o
interesse público que justificaram a publicação.

## 2. Inventário: dado, base legal, finalidade, retenção e descarte

Base legal de todos os dados do paciente: **estudo por órgão de pesquisa** (art. 7º, IV, para os dados
comuns; art. 11, II, "c", para os sensíveis), com finalidade exclusivamente acadêmica (art. 4º, II, "b",
que mantém os arts. 7º e 11 aplicáveis). Os dois incisos pedem anonimização sempre que possível, e é o
que a seção 5 aplica. Consentimento não serve: não há como contatar os titulares.

| Dado | Classificação | Base legal | Finalidade | Retenção | Descarte |
|---|---|---|---|---|---|
| `codigo_cid10` | **Sensível** (saúde) | art. 11, II, "c" | Para quais diagnósticos se vende antimicrobiano (aba 6) | 180 dias da carga | Coluna anulada por `lgpd.descartar_vencidos()` |
| `sexo_paciente` | Pessoal; sensível em conjunto (art. 11, § 1º) | art. 7º, IV, e art. 11, II, "c" | Perfil de consumo por sexo (aba 5) | 180 dias da carga | Idem; antes, vai para `lgpd.historico_perfil` (UF × faixa × sexo, k ≥ 5) |
| `idade_paciente`, `id_unidade_idade` | Pessoal; sensível em conjunto | art. 7º, IV, e art. 11, II, "c" | Taxa por faixa etária, ajuste por idade entre UFs (aba 5) | 180 dias da carga | Idem |
| `id_municipio` (município **da venda**) | Pessoal indireto (quase-identificador) | art. 7º, IV | Consumo per capita e cruzamento com IBGE (abas 1 a 4) | Sem prazo depois que os demais saem | Fica: sem idade, sexo e CID é contagem territorial. Enquanto eles existem, só o analista da UF vê a combinação |
| `id_medicamento` | **Sensível em conjunto** (o remédio revela a doença) | art. 11, II, "c" | Princípios ativos mais vendidos | Sem prazo depois que os demais saem | Fica sem os dados do paciente; `painel_publico` não lê por linha, só por UF com k ≥ 5 |
| `id_conselho` (conselho do prescritor) | Pessoal indireto do prescritor | art. 7º, IV, se for usado | **Nenhuma hoje** | Não coletado | O loader não grava (0 linhas preenchidas na base real). Se vier a ser gravado, a função de descarte já o anula |
| UF do conselho (só no CSV) | Pessoal indireto do prescritor | — | Nenhuma | 30 dias, no CSV | CSV apagado por `scripts/lgpd/descartar.py` |
| `numero_notificacao` | Pessoal (identificador direto da receita) | — | **Nenhuma** | Não coletado | 0 linhas preenchidas; o CSV não traz. Anulado no descarte se aparecer |
| `id_tipo_receituario` | Pessoal indireto | — | Nenhuma hoje (o loader só deriva `eh_antimicrobiano`) | Não coletado | Anulado no descarte se aparecer |
| `id_periodo`, `data_venda` | Quase-identificador (mês) | art. 7º, IV | Série mensal | Sem prazo depois que os demais saem | Fica: a fonte só informa mês e ano |
| Indicadores IBGE (renda, PIB, escolaridade, população) | Não pessoal sozinho; **quase-identificador do município** (seção 4.3) | — | Correlação (abas 2 e 3) | Sem prazo | Não se aplica |
| Login do analista (`lgpd.analista_uf_permissao`, log do Postgres) | Pessoal da equipe | art. 7º, IX (legítimo interesse na segurança, art. 46) | Saber quem acessou (art. 37) | Enquanto durar o acesso | `lgpd.revogar_analista_uf()` e `DROP ROLE` |

**Por que 180 dias.** É um semestre letivo, o tempo do projeto que justifica o tratamento. Acabada a
finalidade, o art. 15, I manda terminar o tratamento e o art. 16 manda eliminar; a exceção do art. 16, II
para pesquisa pede anonimização, e é só o agregado anonimizado que fica. Se a squad precisar de mais
tempo, muda uma linha em `lgpd.politica_retencao`, com justificativa no diário.

### 2.1 Onde mais o dado está

Descartar só da tabela principal deixaria cópias. Cada uma tem o seu prazo:

| Cópia | O que contém | Retenção | Descarte |
|---|---|---|---|
| `venda_medicamento` | Microdado | 180 dias | `lgpd.descartar_vencidos()` + `VACUUM ANALYZE` (disco e estatísticas) |
| `fato_venda_medicamento` | Microdado | 180 dias | Mesma função + `VACUUM ANALYZE` |
| `dbt_marts.fct_venda_medicamento` | Microdado | 180 dias | Mesma função, se a tabela existir |
| `agg_cid10_uf`, `agg_antimicrobiano_uf_faixa_sexo` | Agregado **com células k < 5** | Segue o microdado | `REFRESH` ao final do descarte |
| `tmp/EDA_Industrializados_*.csv` (e `controlados_*.csv`, nome antigo) | Microdado + conselho do prescritor | 30 dias | `scripts/lgpd/descartar.py` apaga o arquivo |
| `data/lakehouse/delta` e `bench_ingenuo` (cópia do benchmark) | Microdado, com versões antigas (*time travel*) | 180 dias | O script apaga as duas inteiras: apagar só a partição deixaria as versões anteriores |
| Tópico Kafka do CDC | Linhas alteradas. Com `REPLICA IDENTITY FULL`, o `UPDATE` do descarte publica a linha **antiga** em `before` | 7 dias (padrão do Kafka) | Retenção do próprio broker; pause o conector durante o descarte se o CDC estiver ligado |
| Backups | Não existem | — | — |

### 2.2 Como o descarte roda

- `make lgpd-descarte` **simula** e lista o que venceu. `make lgpd-descarte EXECUTAR=1` descarta.
- A DAG `farmadata_lgpd_descarte` (Airflow, `@monthly`) roda o mesmo script: simula e depois descarta. Nasce
  **pausada**, porque é irreversível; alguém da squad confere a simulação e ativa.
- As colunas são anuladas, as linhas ficam. O total de vendas e as métricas per capita continuam exatos.
- Recarregar um CSV já descartado (`SNGPC_FORCE=1`) renova `carregado_em`, mas não reinicia o prazo: a
  função procura o arquivo em `lgpd.descarte_log` e descarta de novo. O teste cobre isso.
- **Efeito no painel:** depois do descarte, a aba de CID fica só com "Não informado" e a de idade/sexo, sem dado real,
  cai no modo de demonstração que o painel já tinha (dado fictício, com aviso na tela). O perfil
  anonimizado continua consultável em `lgpd.historico_perfil`.

## 3. Como o risco foi medido

Base real: SNGPC 2020 completo, **68.264.756** dispensações, 48.836.190 antimicrobianos com sexo e idade
informados, 279.173 deles também com CID. Um grupo é um conjunto de linhas com os mesmos valores nos
quase-identificadores, e *k* é o tamanho dele.

Duas ressalvas que mudam a leitura:

- **k conta dispensações, não pessoas.** A mesma pessoa pode ter várias compras, então o k em pessoas é menor
  ou igual. Todo percentual abaixo é um **piso** do risco.
- **O município é o da farmácia**, não o da residência. Isso atrapalha um pouco quem tenta reidentificar, mas
  não protege quem compra na própria cidade.

## 4. Reidentificação: resultados

### 4.1 Combinando município, mês, idade, sexo e CID

| Nível | Combinação | Grupos com k < 5 | Dispensações em k < 5 |
|---|---|---:|---:|
| A | município, mês, idade, sexo | 64,8% (3.407.379) | 13,12% (6.407.288) |
| C | A + CID | **86,3%** (75.581) | **43,56%** (121.611) |
| D | C com mês → ano | 70,0% | 10,93% |
| E | D com idade → faixa | 72,5% | 3,98% |
| F | E com CID → letra do capítulo | 60,6% | 2,59% |
| H | F com município → UF | 47,9% | 0,73% |
| I | F com município → região | 33,2% | 0,26% |
| J | **UF, ano, faixa, sexo, sem CID** | **0%** | **0%** |
| K | **UF, ano, CID, sem idade e sexo** | 67,9% (1.261) | 0,72% (2.006) |

- Com CID, 46.283 combinações são de **uma única dispensação**.
- Generalizar ajuda, mas **nenhum nível com idade, sexo e CID juntos chega a zero**, nem por região.
- Saída: publicar em dois cortes que não se cruzam, J (idade e sexo, sem CID) e K (CID, sem idade e sexo). O J já nasce
  com k ≥ 5; o K precisa de supressão.

### 4.2 Município pequeno é onde o risco mora

| População | Municípios | % em k < 5 sem CID | % em k < 5 com CID | % únicas com CID |
|---|---:|---:|---:|---:|
| < 5 mil | 1.051 | **86,2%** | 99,3% | 67,7% |
| 5 a 10 mil | 1.067 | 74,9% | 99,1% | 72,0% |
| 10 a 30 mil | 1.787 | 44,5% | 86,8% | 40,7% |
| 30 a 100 mil | 808 | 12,5% | 76,0% | 24,5% |
| 100 mil ou mais | 326 | 1,0% | 24,7% | 8,5% |

**k ≥ 5 também não basta.** Dos 2.041 grupos (município, ano, faixa, sexo) com 5 ou mais dispensações com CID, 1.130
(**55,4%**) têm um CID só. Quem sabe que o vizinho está no grupo sabe o diagnóstico sem precisar achar a linha
dele. É mais um motivo para não publicar município × idade × sexo × CID em nenhuma versão.

### 4.3 Cruzando com a base da issue 2 (renda, PIB, escolaridade)

**Trocar o nome do município pelos indicadores não esconde nada:**

| O que se publicaria no lugar do nome | Municípios identificados sozinhos |
|---|---:|
| Renda exata | 4.884 de 5.039 (**96,9%**) |
| PIB exato | 98,9% |
| UF + renda exata | 99,6% |
| Renda + escolaridade exatas | **100%** |
| UF + porte + quintil de renda + quintil de PIB | 6,2% (312) |
| UF + quintil de renda | 0,3% (15) |
| Região + quintil de renda | **0%** (menor grupo: 3 municípios) |

Um extrato "sem município" com a renda do lado é um extrato **com** município. Regra: indicador do IBGE só
acompanha microdado em **quintil e por região**.

**Cruzando com a população por idade do Censo 2022:** em municípios com menos de 5 mil habitantes, 33,05% das
dispensações são de pacientes cuja idade e sexo têm menos de 20 moradores candidatos. Em 1.151
dispensações do país há, além disso, o CID.

**Quem mais precisa de proteção é quem mais some com ela:** 59,7% das dispensações do quintil de municípios mais
pobres ficam em k < 5 (município, mês, idade, sexo), contra 4,9% no mais rico. Suprimir no nível do município apagaria os mais pobres
da análise. Por isso idade e sexo sobem para a UF, em vez de serem suprimidos por município.

### 4.4 O que não estava na lista e também identifica

- **O medicamento.** Município × mês × princípio ativo, sem idade, sexo ou CID, tem k < 5 em 71,3% dos grupos da
  Portaria 344 (27,22% das dispensações). Remédio para demência em cidade pequena é diagnóstico. Por
  isso `painel_publico` não lê `id_medicamento` por linha.
- **O conselho do prescritor.** Não está no banco, mas está no CSV. Em janeiro de 2020, 25,2% dos municípios com receita de
  dentista e 36,7% dos com receita de veterinário têm menos de 5 no mês; em 8,3% e 15,8% há uma só. Numa
  cidade com um único dentista, isso aponta o profissional. Fica fora do banco, e o CSV sai em 30 dias.

## 5. Supressão e generalização aplicadas

O `painel_publico` lê os agregados por views do schema `painel`:

| View | Generalização | Supressão |
|---|---|---|
| `painel.agg_antimicrobiano_uf_faixa_sexo` | município → UF, idade → 10 faixas, mês → total | k < 5 + complementar |
| `painel.agg_cid10_uf` | município → UF, mês → ano, sem idade e sexo | k < 5 + complementar |
| `painel.agg_portaria344_municipio_classe` | medicamento → 8 classes, mês → total | k < 5 + complementar |
| `painel.agg_principio_ativo_uf` | município → UF, mês → ano | k < 5 + complementar |

**Supressão complementar.** Esconder só a célula pequena não adianta se o total da UF é publicado: total menos as
visíveis devolve o valor. Quando o que foi escondido soma menos de 5, a menor célula restante
sai junto. O teste tem o caso: DF com A50 = 3, J02 = 7, J01 = 10 publica só J01.

Efeito na base real (`lgpd_reidentificacao.txt`, item 8):

| Agregado | Células cruas | Com k < 5 | Células publicadas | Menor célula | Complementares | Volume perdido |
|---|---:|---:|---:|---:|---:|---:|
| UF × faixa × sexo | 540 | 0 | 540 | 918 | 0 | 0% |
| UF × CID | 1.884 | 1.261 | 618 | 5 | 5 | 3,81% |
| Município × classe da Portaria 344 | 38.507 | 1.415 | 36.256 | 5 | 836 | 0,11% |
| UF × princípio ativo | 18.994 | 4.633 | 14.361 | 5 | 0 | 0,01% |

Os 3,81% de UF × CID vêm quase todos de "Não informado": em UF com quase nenhum CID preenchido, ele é a
menor célula restante e precisa sair para não devolver a escondida por subtração. Dos 279 mil diagnósticos
informados, os grupos k < 5 somam 2.006 (0,72%).

As views têm o mesmo nome dos agregados e vêm antes no `search_path` do papel. O painel recebe a versão suprimida
sem mudar nenhuma consulta. Os agregados crus continuam em `public` e nenhum dos dois papéis lê.

## 6. Controle de acesso

| | `painel_publico` | `analista_uf` | dono (`POSTGRES_USER`) |
|---|---|---|---|
| Recorte | **coluna** (GRANT por coluna) | **linha** (RLS) e coluna | nenhum |
| Linhas de venda | todas as UFs | só as UFs em `lgpd.analista_uf_permissao` | todas |
| Município, mês, quantidade, `eh_antimicrobiano` | ✅ | ✅ (na UF) | ✅ |
| Sexo, idade, CID, medicamento por linha | ❌ | ✅ (na UF) | ✅ |
| Conselho, notificação, receituário, `id_venda` | ❌ | ❌ | ✅ |
| Agregado cru (com k < 5) | ❌ | ❌ | ✅ |
| Agregado suprimido (`painel.*`) | ✅ | ❌ | ✅ |
| Escrita, tabela temporária, descarte | ❌ | ❌ | ✅ |
| Acesso registrado no log | — | ✅ (`log_statement = all`) | — |

Decisões que o teste confere:

- **Coluna proibida também não serve de filtro.** `WHERE sexo_paciente = 'F'`, `ORDER BY idade_paciente`, `SELECT v FROM venda v`,
  `COPY` e `pg_stats` são barrados, porque dão para inferir o valor sem exibir a coluna.
- **A UF do analista vem de uma tabela que ele não altera.** Um `SET app.uf = 'SP'` deixaria o próprio usuário escolher.
- **Falha fechada.** Login sem UF cadastrada recebe zero linhas, não todas.
- **Sem senha no repositório.** `painel_publico` nasce sem senha e não entra pela rede até `make lgpd-senha-painel`.

Os testes abrem conexão com o login de cada papel (não usam `SET ROLE`) e rodam no CI. Conferimos que eles **falham**
quando a proteção é retirada: conceder `sexo_paciente` ao painel, remover a RLS da fato ou tirar a supressão
complementar derruba a suíte.

### 6.1 Uso

```bash
make lgpd-acesso           # aplica em banco já criado (idempotente)
make lgpd-senha-painel     # define a senha do painel_publico no terminal
make test-lgpd             # acesso + descarte, em banco temporário
```

```sql
SELECT lgpd.conceder_analista_uf('ana', 'DF');   -- cria o login e libera o DF (senha: \password ana)
SELECT lgpd.revogar_analista_uf('ana', 'DF');    -- corta na consulta seguinte
```

### 6.2 Conferido na base completa

Rodamos as sete consultas do painel (`src/dashboard/queries.py`) conectadas só como `painel_publico`, sobre os 68,3 milhões de
linhas: todas responderam com dado real, inclusive o freshness, sem cair no dado fictício de contingência. Um
analista do DF contou as 850.872 linhas da UF em 0,7 s, usando `idx_venda_municipio_periodo`: a política da RLS vira filtro de
índice, sem varrer as outras 67 milhões.

## 7. Riscos que continuam

| Risco | Situação |
|---|---|
| O microdado é público no site da Anvisa | O descarte aqui não apaga lá. Reduz a nossa cópia e o que republicamos |
| O analista vê grupos k < 5 da própria UF | É o trabalho dele; o acesso é nominal, por UF e registrado em log |
| Total municipal por mês tem células pequenas | `agg_venda_mensal_municipio` não traz idade, sexo, CID nem medicamento; diz só que houve venda |
| A conexão principal do painel ainda é o dono do banco | Por padrão, só as abas de idade/sexo e CID usam o papel restrito, quando `DATABASE_URL_RESTRITO` está definida. O painel já roda inteiro como `painel_publico` (6.2); falta trocar a `DATABASE_URL` do serviço, que hoje também atende ao descarte |
| Senha padrão `postgres` no compose | Aceitável em desenvolvimento local; precisa do `.env` em qualquer outro lugar |
| Homogeneidade (55,4% no nível município) | Resolvida por não publicar o cruzamento; k-anonimato sozinho não resolveria |
| `dbt_marts` sem concessão | Proposital: os dois papéis não leem. Se precisarem, conceder por coluna, não `SELECT` na tabela |

Esta análise foi feita pela squad como trabalho acadêmico e não substitui parecer jurídico nem do encarregado (DPO) da UnB.
