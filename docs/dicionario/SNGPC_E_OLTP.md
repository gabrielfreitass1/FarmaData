# Dicionário de Dados — SNGPC (Anvisa) e Tabelas OLTP / Controle

Documentação das colunas originais dos arquivos abertos do **SNGPC/Anvisa**, das tabelas normalizadas do esquema transacional OLTP (`sql/01` a `sql/04`, `sql/06`, `sql/07`) e das tabelas operacionais de controle (`carga_arquivo` e `controle_build`, `sql/13`).

---

## 1. Fonte pública: CSV mensal do SNGPC / Anvisa

- **Conjunto de dados:** Venda de Medicamentos Controlados e Antimicrobianos — Medicamentos Industrializados (SNGPC/Anvisa).
- **URL de catálogo (dados.gov.br):** `https://dados.gov.br/dados/conjuntos-dados/venda-de-medicamentos-controlados-e-antimicrobianos---medicamentos-industrializados`
- **URL direta de download dos arquivos:** `https://dados.anvisa.gov.br/dados/SNGPC/Industrializados/EDA_Industrializados_{AAAAMM}.csv`
- **Codificação e formato:** `Windows-1252` (`latin1`), separador `;`, valores decimais com vírgula.
- **Script de carga:** `scripts/carregar_sngpc.js` (`make carga-sngpc` / `make carga-incremental`).

### Layout do arquivo bruto (`EDA_Industrializados_AAAAMM.csv`)

| Coluna no CSV | Tipo bruto | Descrição | Destino no PostgreSQL | Unidade | Nulos / Regras na carga |
|---|---|---|---|---|---|
| `NU_ANO_VENDA` | texto numérico | Ano em que ocorreu a dispensação na farmácia | `venda_medicamento.id_periodo` e `data_venda` | ano | Obrigatório; fora de `periodo` rejeita linha (`periodo_fora_do_recorte`) |
| `NU_MES_VENDA` | texto numérico | Mês em que ocorreu a dispensação (1 a 12). Define a janela real do evento mesmo quando chega em CSV posterior (ADR-003) | `venda_medicamento.id_periodo` e `data_venda` | mês | Obrigatório; divergência frente ao nome do CSV contabiliza em `carga_arquivo.eventos_atrasados` |
| `SG_UF_VENDA` | texto (2 letras) | Sigla da UF do estabelecimento farmacêutico | `municipio.sigla_uf` | código UF | Obrigatório; UF fora das 27 oficiais rejeita linha (`uf_invalida`) |
| `NO_MUNICIPIO_VENDA` | texto | Nome do município da farmácia dispensadora | `municipio.nome_municipio` → `venda_medicamento.id_municipio` | — | Obrigatório; vazio rejeita linha (`sem_municipio`) |
| `DS_PRINCIPIO_ATIVO` | texto | Nome do princípio ativo (DCB) do medicamento dispensado | `medicamento.principio_ativo` → `venda_medicamento.id_medicamento` | — | Obrigatório; vazio rejeita linha (`sem_principio_ativo`) |
| `DS_DESCRICAO_APRESENTACAO` | texto | Apresentação comercial (concentração, forma farmacêutica e embalagem) | `medicamento.descricao_apresentacao` → `venda_medicamento.id_medicamento` | — | Obrigatório; vazio rejeita linha (`sem_apresentacao`) |
| `QTD_VENDIDA` (ou `QT_VENDIDA`) | texto decimal | Quantidade comercial dispensada | `venda_medicamento.quantidade_vendida` | embalagens / unidades | Obrigatório; valor $\le 0$ ou não numérico rejeita linha (`quantidade_invalida`) |
| `DS_UNIDADE_MEDIDA` | texto / código | Unidade física da embalagem no dicionário Anvisa | Não gravada pelo loader (`id_unidade_medida` fica `NULL`) | — | Ignorada na carga em lote |
| `SG_CONSELHO_PROFISSIONAL` | texto | Sigla do conselho de classe do prescritor (CRM, CRO, CRMV etc.) | Não gravada por minimização LGPD (`id_conselho` fica `NULL`) | — | Não coletada no banco |
| `TP_RECEITUARIO` | código numérico | Tipo de receituário; código `'5'` identifica antimicrobianos no dicionário atualizado da Anvisa | Usado para derivar `venda_medicamento.eh_antimicrobiano` | código | Sim; quando vazio, `eh_antimicrobiano` também é verdadeiro se houver CID, sexo ou idade |
| `CO_CID10` | texto | Código CID-10 informado na receita de antimicrobiano | `venda_medicamento.codigo_cid10` (validado contra `cid10.codigo`) | código CID-10 | ~99,5% vazio/nulo; códigos inexistentes em `cid10` viram `NULL` |
| `SG_SEXO` | código (`1`/`2`) | Sexo do paciente (`1` = Masculino, `2` = Feminino), exclusivo de antimicrobianos | `venda_medicamento.sexo_paciente` (`'M'` / `'F'`) | — | 100% vazio em Portaria 344; ~25% vazio em antimicrobianos |
| `NU_IDADE` | texto inteiro | Valor numérico da idade do paciente na receita de antimicrobiano | `venda_medicamento.idade_paciente` (convertido para anos) | anos ou meses | 100% vazio em Portaria 344; ~25,2% vazio em antimicrobianos; idade convertida $> 130$ anos vira `NULL` |
| `NU_UNIDADE_IDADE` | código (`1`/`2`) | Unidade da idade (`1` = Anos, `2` = Meses) | Usada na conversão de `idade_paciente` (`1`: mantém; `2`: $\lfloor\text{idade}/12\rfloor$) | código | Sem `1` ou `2`, `idade_paciente` é gravada como `NULL` |

---

## 2. Tabelas OLTP de dimensões e domínios (`public`)

### `unidade_federativa` (`sql/01_geografia_uf.sql`)
Grão: 1 linha por Unidade da Federação (27 linhas fixas). PK: `sigla`; UNIQUE: `codigo_ibge`.

| Coluna | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|
| `sigla` | `CHAR(2)` | Sigla oficial da Unidade da Federação (PK) | Domínio fixo IBGE (`sql/01_geografia_uf.sql`) | código UF | Não (0%) |
| `codigo_ibge` | `INT` | Código numérico oficial de 2 dígitos da UF no IBGE (ex.: `35` = SP, `53` = DF) | Domínio fixo IBGE (`sql/01_geografia_uf.sql`) | código IBGE | Não (0%) |
| `nome` | `VARCHAR(50)` | Nome oficial por extenso da UF | Domínio fixo IBGE (`sql/01_geografia_uf.sql`) | — | Não (0%) |
| `regiao` | `VARCHAR(20)` | Macrorregião geográfica oficial (`Norte`, `Nordeste`, `Sudeste`, `Sul`, `Centro-Oeste`) | Domínio fixo IBGE (`sql/01_geografia_uf.sql`) | — | Não (0%) |

### `municipio` (`sql/02_geografia_municipio.sql`)
Grão: 1 linha por par `(nome_municipio, sigla_uf)` observado nos CSVs do SNGPC (5.088 municípios em 2020). PK: `id_municipio`; FK: `sigla_uf` → `unidade_federativa(sigla)`.

| Coluna | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|
| `id_municipio` | `SERIAL` (`INT`) | Identificador interno sequencial do município (PK) | Gerado no PostgreSQL na 1ª passada de `carregar_sngpc.js` | identificador | Não (0%) |
| `nome_municipio` | `VARCHAR(150)` | Nome do município exatamente como consta no SNGPC | CSV SNGPC (`NO_MUNICIPIO_VENDA`) | — | Não (0%) |
| `sigla_uf` | `CHAR(2)` | Sigla da UF do município | CSV SNGPC (`SG_UF_VENDA`) | código UF | Não (0%) |
| `codigo_ibge` | `INT` | Código oficial de 7 dígitos do município no IBGE, preenchido posteriormente por casamento normalizado de nome + UF | API IBGE Localidades (`carregar_ibge_populacao.js`) | código IBGE | Sim (~0,9%: 48 de 5.088 municípios sem casamento por divergência de grafia) |

### `periodo` (`sql/03_tempo_periodo.sql` + `sql/11_dimensional_dim_municipio_scd.sql`)
Grão: 1 linha por mês do ano de recorte (12 linhas para 2020). PK: `id_periodo`; UNIQUE: `(ano, mes)`.

| Coluna | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|
| `id_periodo` | `INT` | Chave numérica do mês no formato `AAAAMM` (ex.: `202001`) | Bloco PL/pgSQL em `sql/03_tempo_periodo.sql` | AAAAMM | Não (0%) |
| `ano` | `INT` | Ano civil (`CHECK BETWEEN 2000 AND 2100`) | `sql/03_tempo_periodo.sql` | ano | Não (0%) |
| `mes` | `INT` | Número do mês no calendário (`CHECK BETWEEN 1 AND 12`) | `sql/03_tempo_periodo.sql` | mês | Não (0%) |
| `nome_mes` | `VARCHAR(20)` | Nome do mês em português (`Janeiro` a `Dezembro`) | `sql/03_tempo_periodo.sql` | — | Não (0%) |
| `trimestre` | `INT` | Trimestre civil do ano (`1` a `4`) | Calculado `CEIL(mes / 3.0)` em `sql/03` | trimestre | Não (0%) |
| `semestre` | `INT` | Semestre civil do ano (`1` ou `2`) | Calculado em `sql/03` | semestre | Não (0%) |
| `data_inicio` | `DATE` | Primeiro dia do mês (`AAAA-MM-01`) | `make_date(ano, mes, 1)` em `sql/03` | data ISO | Não (0%) |
| `data_fim` | `DATE` | Último dia calendário do mês | Calculado em `sql/03` | data ISO | Não (0%) |
| `sk_tempo` | `CHAR(32)` | Surrogate key MD5 persistida (`GENERATED ALWAYS AS sk_hash('tempo', id_periodo) STORED`) para joins sem cast com a fato | `sql/11_dimensional_dim_municipio_scd.sql` | hash MD5 | Não (0%) |

### `medicamento` (`sql/04_medicamento.sql` + `sql/11_dimensional_dim_municipio_scd.sql`)
Grão: 1 linha por combinação única `(principio_ativo, descricao_apresentacao)` (1.231 princípios ativos distintos na carga de 2020). PK: `id_medicamento`.

| Coluna | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|
| `id_medicamento` | `BIGSERIAL` (`BIGINT`) | Identificador interno sequencial do medicamento (PK) | Gerado no PostgreSQL em `carregar_sngpc.js` | identificador | Não (0%) |
| `principio_ativo` | `TEXT` | Nome do princípio ativo dispensado | CSV SNGPC (`DS_PRINCIPIO_ATIVO`) | — | Não (0%) |
| `descricao_apresentacao` | `TEXT` | Apresentação comercial completa do produto | CSV SNGPC (`DS_DESCRICAO_APRESENTACAO`) | — | Não (0%) |
| `sk_medicamento` | `CHAR(32)` | Surrogate key MD5 persistida (`GENERATED ALWAYS AS sk_hash('medicamento', id_medicamento) STORED`) | `sql/11_dimensional_dim_municipio_scd.sql` | hash MD5 | Não (0%) |

### Domínios fixos do dicionário Anvisa (`sql/06_prescritor_listas.sql`)

| Tabela | Coluna | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|---|
| `conselho_profissional` | `id_conselho` | `SMALLINT` | Chave primária do conselho (`1` a `8`) | Domínio Anvisa (`sql/06`) | identificador | Não (0%) |
| `conselho_profissional` | `sigla` | `VARCHAR(10)` | Sigla oficial (`CRM`, `CRO`, `CRMV`, `CRF`, `COREN`, `CRN`, `CREFITO`, `CRP`) | Domínio Anvisa (`sql/06`) | sigla | Não (0%) |
| `conselho_profissional` | `descricao` | `VARCHAR(80)` | Nome por extenso do conselho profissional | Domínio Anvisa (`sql/06`) | — | Não (0%) |
| `tipo_receituario` | `id_tipo_receituario` | `SMALLINT` | Chave primária do tipo de receituário (`1` a `5`) | Domínio Anvisa (`sql/06`) | identificador | Não (0%) |
| `tipo_receituario` | `codigo` | `VARCHAR(5)` | Código regulatório (`A`, `B1`, `B2`, `C1`, `D`) | Domínio Anvisa (`sql/06`) | código Anvisa | Não (0%) |
| `tipo_receituario` | `descricao` | `VARCHAR(100)` | Descrição normativa da receita ou notificação | Domínio Anvisa (`sql/06`) | — | Não (0%) |
| `unidade_medida` | `id_unidade_medida` | `SMALLINT` | Chave primária da unidade de apresentação (`1` a `6`) | Domínio Anvisa (`sql/06`) | identificador | Não (0%) |
| `unidade_medida` | `descricao` | `VARCHAR(30)` | Tipo de embalagem (`Caixa`, `Frasco`, `Ampola`, `Bisnaga`, `Envelope`, `Tubo`) | Domínio Anvisa (`sql/06`) | — | Não (0%) |
| `unidade_idade` | `id_unidade_idade` | `SMALLINT` | Chave primária da unidade de idade (`1` ou `2`) | Domínio Anvisa (`sql/06`) | identificador | Não (0%) |
| `unidade_idade` | `descricao` | `VARCHAR(20)` | Unidade temporal (`Anos` ou `Meses`) | Domínio Anvisa (`sql/06`) | — | Não (0%) |

---

## 3. Tabela fato OLTP: `venda_medicamento` (`sql/07_venda_medicamento.sql`)

Grão: 1 linha por registro de dispensação nos CSVs mensais do SNGPC (68.264.756 linhas nos 12 arquivos de 2020). PK: `id_venda`. Constraint `chk_antimicrobiano_campos` garante que registros com `eh_antimicrobiano = FALSE` tenham `codigo_cid10`, `sexo_paciente` e `idade_paciente` nulos.

| Coluna | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|
| `id_venda` | `BIGSERIAL` (`BIGINT`) | Chave primária sequencial gerada na inserção; **não é estável entre recargas** (`DELETE` + `COPY` gera novos IDs) | Sequência PostgreSQL em `carregar_sngpc.js` | identificador | Não (0%) |
| `id_periodo` | `INT` | Mês de competência da dispensação (`AAAAMM`), FK para `periodo(id_periodo)` (respeita mês real da venda — ADR-003) | CSV SNGPC (`NU_ANO_VENDA`, `NU_MES_VENDA`) | AAAAMM | Não (0%) |
| `data_venda` | `DATE` | Data representativa da venda fixada no dia `01` do mês de competência (`AAAA-MM-01`) | Derivada de `NU_ANO_VENDA` e `NU_MES_VENDA` em `carregar_sngpc.js` | data ISO | Não (0%) |
| `id_municipio` | `INT` | Município da farmácia dispensadora, FK para `municipio(id_municipio)` | CSV SNGPC (`NO_MUNICIPIO_VENDA` + `SG_UF_VENDA`) | identificador | Não (0%) |
| `id_medicamento` | `BIGINT` | Medicamento dispensado, FK para `medicamento(id_medicamento)` | CSV SNGPC (`DS_PRINCIPIO_ATIVO` + `DS_DESCRICAO_APRESENTACAO`) | identificador | Não (0%) |
| `id_conselho` | `SMALLINT` | FK para `conselho_profissional(id_conselho)` | Não preenchida pela carga padrão (minimização LGPD) | identificador | Sim (100% na carga padrão) |
| `id_tipo_receituario` | `SMALLINT` | FK para `tipo_receituario(id_tipo_receituario)` | Não preenchida no `COPY` de `carregar_sngpc.js` | identificador | Sim (100% na carga padrão) |
| `quantidade_vendida` | `NUMERIC(10,3)` | Quantidade comercial dispensada (`CHECK > 0`); mistura apresentações distintas quando `id_unidade_medida` é nulo | CSV SNGPC (`QTD_VENDIDA` / `QT_VENDIDA`) | embalagens / unidades | Não (0%) |
| `id_unidade_medida` | `SMALLINT` | FK para `unidade_medida(id_unidade_medida)` | Não preenchida no `COPY` de `carregar_sngpc.js` | identificador | Sim (100% na carga padrão) |
| `codigo_cid10` | `VARCHAR(10)` | Código CID-10 em maiúsculas sem ponto, FK para `cid10(codigo)`. Exclusivo de antimicrobianos; anulado após 180 dias pelo descarte LGPD | CSV SNGPC (`CO_CID10`), validado contra `cid10` | código CID-10 | Sim (~99,5% do total; preenchido em ~0,5% das linhas, todas de antimicrobianos) |
| `sexo_paciente` | `CHAR(1)` | Sexo do paciente (`'M'` ou `'F'`), exclusivo de antimicrobianos; anulado após 180 dias pelo descarte LGPD | CSV SNGPC (`SG_SEXO`: `1`→`M`, `2`→`F`) | código (`M`/`F`) | Sim (100% em Portaria 344; ~25% nos antimicrobianos) |
| `idade_paciente` | `SMALLINT` | Idade do paciente já convertida para anos completos (`CHECK >= 0`, $> 130$ descartado para `NULL`); anulada após 180 dias pelo descarte LGPD | CSV SNGPC (`NU_IDADE` + `NU_UNIDADE_IDADE`) | anos | Sim (100% em Portaria 344; ~25,2% nos antimicrobianos — preenchida em 74,8% do mês de referência) |
| `id_unidade_idade` | `SMALLINT` | FK para `unidade_idade(id_unidade_idade)` | Não gravada no `COPY` (idade já entra normalizada em anos) | identificador | Sim (100% na carga padrão) |
| `eh_antimicrobiano` | `BOOLEAN` | `TRUE` para antimicrobianos (RDC 20/2011) e `FALSE` para controlados da Portaria 344/98 | Derivada em `carregar_sngpc.js` (`TP_RECEITUARIO = '5'` ou presença de CID/sexo/idade) | booleano | Não (0%) |
| `numero_notificacao` | `VARCHAR(30)` | Identificador de notificação; não existe no CSV público agregado, usado apenas como marca de rastreio na demo de CDC | `scripts/cdc/demo_cdc.js` (`CDC-DEMO-...`) | — | Sim (100% na carga SNGPC em lote) |
| `arquivo_origem` | `VARCHAR(80)` | Nome do arquivo CSV mensal que originou o registro (ex.: `EDA_Industrializados_202001.csv`); **chave de idempotência** | Nome do arquivo em `carregar_sngpc.js` | nome de arquivo | Não na carga em lote (0%) |

---

## 4. Tabelas operacionais de controle (`public`)

### `carga_arquivo` (criada por `scripts/carregar_sngpc.js`)
Grão: 1 linha por arquivo CSV mensal carregado. PK: `arquivo`.

| Coluna | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|
| `arquivo` | `TEXT` | Nome do CSV carregado (PK, ex.: `EDA_Industrializados_202001.csv`) | `scripts/carregar_sngpc.js` | nome de arquivo | Não (0%) |
| `linhas_lidas` | `BIGINT` | Total de linhas de dados lidas do CSV no processamento | Contador de `carregar_sngpc.js` | linhas | Não (0%) |
| `linhas_inseridas` | `BIGINT` | Total de linhas efetivamente gravadas via `COPY` em `venda_medicamento` | Contador de `carregar_sngpc.js` | linhas | Não (0%) |
| `linhas_rejeitadas` | `BIGINT` | Total de linhas descartadas por violação de domínio (`linhas_lidas - linhas_inseridas`) | Contador de `carregar_sngpc.js` | linhas | Não (0%) |
| `motivos_rejeicao` | `JSONB` | Mapa `{motivo: contagem}` das rejeições (ex.: `periodo_fora_do_recorte`, `quantidade_invalida`) | Agregado em `carregar_sngpc.js` | JSON | Não (default `'{}'::jsonb`) |
| `eventos_atrasados` | `JSONB` | Contagem total e por período das vendas realocadas quando o mês da venda difere do mês do arquivo (ADR-003) | Agregado em `carregar_sngpc.js` | JSON | Não (default `'{}'::jsonb`) |
| `carregado_em` | `TIMESTAMPTZ` | Data/hora do commit da carga; usada pelo SLA de freshness (`checar_freshness`) e pelo prazo de retenção LGPD (180 dias) | `now()` na transação de `carregar_sngpc.js` | timestamp UTC | Não (0%) |

### `controle_build` (`sql/13_controle_build.sql`)
Grão: 1 linha por execução de reconstrução de tabela/camada de consumo. PK: `(tabela, construido_em)`.

| Coluna | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|
| `tabela` | `TEXT` | Nome do alvo construído (ex.: `fato_venda_medicamento`, `agregados_painel`) | `registrar_build()` em `sql/12` e `Makefile` | identificador | Não (0%) |
| `construido_em` | `TIMESTAMPTZ` | Momento da conclusão da construção, comparado com `max(carga_arquivo.carregado_em)` por `checar_freshness()` | `now()` em `registrar_build()` | timestamp UTC | Não (0%) |
| `linhas` | `BIGINT` | Quantidade de linhas materializadas na execução | Parâmetro `p_linhas` de `registrar_build()` | linhas | Sim (opcional na assinatura da função) |
