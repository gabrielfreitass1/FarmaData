# Bases públicas complementares

> Levantamento para a Entrega 2 (issue #10): a professora pediu para confrontar o SNGPC com
> outras fontes, respondendo perguntas que a base isolada não permite (ex.: correlacionar
> venda de medicamentos com indicadores externos).

## Contexto da base atual

A granularidade do `venda_medicamento` é por **município × período (mês/ano de recorte) × medicamento
× (CID-10 quando antimicrobiano)**. Qualquer base externa só agrega valor se puder ser
cruzada numa dessas chaves.

**Chave de cruzamento:** o SNGPC identifica o município só pelo nome e pela UF. O
`scripts/carregar_ibge_populacao.js` casa esse nome com o cadastro do IBGE e preenche
`municipio.codigo_ibge`, que é a chave de todas as bases do IBGE abaixo. Hoje 5.040 dos 5.088
municípios com venda (99,1%) têm o código; os 48 restantes têm grafia diferente nas duas fontes e
ficam fora das taxas per capita (gatilho 4 do ADR-001).

## Bases avaliadas

### 1. IBGE — População por município (Estimativas de População / Censo 2022) ✅ incorporada
- **URL:** https://sidra.ibge.gov.br/ (SIDRA, tabela 6579 ou Censo 2022)
- **Granularidade:** município, anual
- **Formato/licença:** API REST ou CSV, dados abertos (sem restrição de uso)
- **Pergunta nova:** dispensações per capita por município — hoje só temos volume absoluto, que
  favorece município populoso independente de padrão de consumo real.
- **Pré-requisito:** popular `codigo_ibge` em `municipio`.
- **Status:** incorporada nesta entrega. `scripts/carregar_ibge_populacao.js` preenche
  `municipio.codigo_ibge` (casando nome normalizado + UF contra a lista oficial de municípios
  do IBGE) e grava a população do ano de recorte em `ibge_populacao_municipio`
  (`sql/08_ibge_populacao_municipio.sql`). O casamento por nome é best-effort — municípios com
  grafia muito divergente entre Anvisa e IBGE ficam sem `codigo_ibge` e sem população; o script
  loga quantos casaram e quantos não.

### 2. IBGE — Censo 2022, população por faixa etária e município ✅ incorporada
- **URL:** https://sidra.ibge.gov.br/ (Censo 2022, tabela 9514 — população por idade)
- **Granularidade:** município, faixa etária (grupos de 5 anos)
- **Formato/licença:** API REST, dados abertos
- **Pergunta nova:** a base já tem `idade_paciente`/`unidade_idade` para antimicrobianos —
  cruzando com a pirâmide etária do município dá para saber se o consumo por faixa etária é
  proporcional à população daquela faixa ou desproporcional (ex.: idosos consumindo mais que
  sua fração populacional).
- **Pré-requisito:** mesmo de #1 (`codigo_ibge`).
- **Status:** incorporada nesta entrega. `scripts/carregar_ibge_faixa_etaria.js` grava em
  `ibge_populacao_faixa_etaria_municipio` (`sql/10_ibge_populacao_faixa_etaria_municipio.sql`),
  reaproveitando o `codigo_ibge` preenchido pelo script da base #1. A API da tabela 9514 rejeita
  pedir todas as 21 faixas etárias numa única chamada (HTTP 500 por excesso de combinações) — o
  script faz uma chamada por faixa. Dado é do Censo 2022 (não varia por `ANO_RECORTE`, só existe
  esse ano). Municípios muito pequenos têm faixas com sigilo estatístico do IBGE (valor não
  numérico) — essas ficam sem registro para a faixa em questão.

### 3. INMET — Dados climáticos ✅ incorporada
- **URL:** https://portal.inmet.gov.br/dadoshistoricos
- **Granularidade:** estação meteorológica (não município), horária
- **Formato/licença:** ZIP anual com um CSV por estação, dados públicos
- **Pergunta nova:** sazonalidade de antimicrobianos por região/mês (ex.: pico de infecções
  respiratórias no inverno).
- **Observação:** granularidade por estação exige mapear estação → município/UF antes de
  juntar — maior esforço de ETL que as demais opções, e a correlação é só por UF/região, não
  por município.
- **Status:** incorporada nesta entrega. A API JSON do INMET (`apitempo.inmet.gov.br`) se
  mostrou instável nos testes (rotas documentadas respondendo `404`/`204`/`500` de forma
  inconsistente); o caminho usado foi o ZIP histórico estático
  (`portal.inmet.gov.br/uploads/dadoshistoricos/{ano}.zip`), que é confiável. O cabeçalho de
  cada CSV já traz a UF da estação, então `scripts/carregar_inmet.js` agrega direto por
  UF/mês — sem precisar resolver estação → município — e grava em `clima_mensal_uf`
  (`sql/09_clima_mensal_uf.sql`).
- **Revisão na E4:** em 2020 a hipótese não se sustenta. Na visão nacional a correlação temperatura ×
  antimicrobianos saiu positiva (Spearman 0,51: meses quentes venderam mais, o contrário do
  previsto), dentro de cada UF ela é fraca (mediana 0,31), e a série de 2020 é distorcida pela queda
  de abril na pandemia. A professora apontou isso na avaliação da E3, e a
  temperatura saiu do painel e dos modelos analíticos do dbt (intermediate e marts; o staging
  `stg_clima_mensal_uf` continua, sem nenhum modelo que o use). A tabela `clima_mensal_uf` e o loader continuam no
  projeto para manter a carga reproduzível e o histórico da decisão. Números em
  [`CORRELACOES.md`](CORRELACOES.md).

### 4. IBGE — PIB dos Municípios ✅ incorporada (E4)
- **URL:** https://sidra.ibge.gov.br/tabela/5938 (API: `servicodados.ibge.gov.br/api/v3/agregados/5938`)
- **Variável:** 37 — Produto Interno Bruto a preços correntes, em mil R$
- **Granularidade:** município, anual (2002 a 2023 em 23/11/2026); 5.570 municípios em 2020
- **Formato/licença:** API REST JSON do SIDRA, dados públicos
- **Pergunta nova:** municípios e estados com mais atividade econômica dispensam mais por habitante?
- **Observação:** mede produção do território, não renda de quem mora nele. O PIB per capita é
  calculado no dbt com a população da tabela 6579, a mesma do per capita de dispensação.
- **Status:** incorporada. `scripts/carregar_ibge_socioeconomico.js` grava em `ibge_pib_municipio`
  (`sql/15_ibge_socioeconomico.sql`) pelo `codigo_ibge`; os 48 municípios do SNGPC sem código
  casado ficam sem PIB, a mesma cobertura da população.

### 5. IBGE — Renda domiciliar per capita (Censo 2022) ✅ incorporada (E4)
- **URL:** https://sidra.ibge.gov.br/tabela/10295 (API: `servicodados.ibge.gov.br/api/v3/agregados/10295`)
- **Variável:** 13431 — rendimento nominal médio mensal domiciliar per capita, em R$
- **Granularidade:** município (N6) e UF (N3), só 2022; 5.570 municípios
- **Formato/licença:** API REST JSON do SIDRA, dados públicos
- **Pergunta nova:** a mesma do PIB, com uma medida mais próxima do poder de compra da população.
- **Observação:** é de 2022 contra vendas de 2020, então serve para o perfil do município, não para
  tendência no tempo (mesma situação da faixa etária). A tabela 10315, que aparece primeiro na
  busca, só tem o nível Brasil; a 10295 é a que tem município. A renda da UF vem pronta do IBGE
  (`ibge_renda_uf`), porque média de renda não se soma a partir dos municípios.
- **Status:** incorporada junto com o PIB, no mesmo script e no mesmo SQL.

### 6. Saneamento (água e esgoto) 🧪 testado na E4, não incorporado
- **Pergunta nova:** cobertura de esgoto explica dispensação de antimicrobianos (infecções)?
- **Fonte usada no teste:** Censo 2022, SIDRA tabelas 6805 (esgoto) e 6803 (água), na mesma API do
  IBGE da renda. O SNIS foi descartado: download de planilha, sem API estável, dados por prestador.
- **Resultado:** o saneamento acompanha a renda (Spearman 0,61). Descontada a renda, a correlação
  do esgoto com a dispensação cai de 0,48 para 0,10 e a da água vai a zero, nos municípios com mais
  de 30 mil habitantes. Detalhes na seção 5 de [CORRELACOES.md](CORRELACOES.md).

### 7. IBGE — Escolaridade dos adultos (Censo 2022) ✅ incorporada (E4), no lugar do saneamento
- **URL:** https://sidra.ibge.gov.br/tabela/10061 (API: `servicodados.ibge.gov.br/api/v3/agregados/10061`)
- **Variável:** 1002667 — % das pessoas de 25 anos ou mais, por nível de instrução; usadas as
  categorias "sem instrução e fundamental incompleto" (9493) e "superior completo" (99713)
- **Granularidade:** município (N6), só 2022; 5.570 municípios
- **Formato/licença:** API REST JSON do SIDRA, dados públicos
- **Pergunta nova:** o que explica cada grupo do SNGPC? A renda explica bem os antimicrobianos
  (0,72) e pouco os controlados da Portaria 344 (0,40); somando idade e escolaridade, os
  controlados chegam a 0,67. Com a mesma renda, municípios com mais adultos sem estudo compram
  cerca de 2 vezes mais psicotrópicos, em 20 de 20 UFs.
- **Observação:** para os antimicrobianos, a escolaridade repete a renda (% com superior completo
  tem correlação de 0,91 com a renda). O efeito nos psicotrópicos aparece em todas as classes, então
  o porquê é hipótese (perfil das cidades médias do interior), não medida.
- **Status:** incorporada no mesmo script e no mesmo SQL da renda (`ibge_escolaridade_municipio` e,
  pronta do IBGE por UF, `ibge_escolaridade_uf`),
  com staging e colunas novas no dbt e a aba 3 do painel. Detalhes na seção 6 de
  [CORRELACOES.md](CORRELACOES.md).

## Recomendação para esta entrega

Priorizar **IBGE — população por município (#1)**: mesma chave de integração (`codigo_ibge`),
API REST pronta para uso, resolve a dívida técnica do `codigo_ibge` em `municipio` como
subproduto, e responde diretamente à pergunta de per capita citada pela professora.

**INMET — clima mensal por UF (#3)** entrou também: o ZIP histórico é estável e o cabeçalho de
cada CSV já traz a UF, então não precisou resolver estação → município como o esforço inicial
sugeria.

**IBGE — população por faixa etária (#2)** entrou numa rodada seguinte: mesma chave
(`codigo_ibge`), mesma API, custo de integração baixo.

Essas três foram **incorporadas ao banco** (ver `sql/08_ibge_populacao_municipio.sql` +
`scripts/carregar_ibge_populacao.js`, `sql/09_clima_mensal_uf.sql` + `scripts/carregar_inmet.js`,
e `sql/10_ibge_populacao_faixa_etaria_municipio.sql` + `scripts/carregar_ibge_faixa_etaria.js`).
