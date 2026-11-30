# Correlações: o que explica a dispensação per capita

Issue 2 da E4. A professora apontou na avaliação da E3 que a correlação com temperatura não
existia e sugeriu procurar variáveis com mais poder explicativo, como renda ou saneamento. Este
documento registra o que foi medido, o que os números mostram e como reproduzir.

## Resumo

- **A renda domiciliar per capita é o principal fator.** Nos municípios com mais de 30 mil
  habitantes, o Spearman entre renda e dispensação por 1.000 habitantes é **0,69** (forte), e
  chega a **0,73** para antimicrobianos. A correlação é positiva dentro de **todas as 25 UFs** com
  municípios suficientes para calcular.
- **O PIB per capita explica menos que a renda** (0,52 no mesmo recorte). O PIB mede a riqueza
  produzida no município; a renda mede o dinheiro que chega às famílias, e o SNGPC só registra
  venda em farmácia privada, que alguém paga.
- **A idade é o segundo fator, com efeito próprio.** Municípios com mais idosos consomem mais,
  e cerca de dois terços desse efeito continuam depois de descontar a renda (0,56 bruto, 0,37
  descontando a renda). Por paciente, quem tem 80 anos ou mais recebe **4,3 vezes** mais
  antimicrobiano por habitante que uma criança de 5 a 14 anos.
- **Cada tipo de remédio tem um motor diferente, e a escolaridade revela isso.** O SNGPC tem dois
  grupos: antimicrobianos e os controlados da Portaria 344 (psicotrópicos). A renda explica bem os
  antimicrobianos (0,72) e pouco os psicotrópicos (0,40). Somando a idade e a escolaridade dos
  moradores (Censo 2022), os psicotrópicos sobem para **0,67**. Com a mesma renda, os municípios
  com mais adultos sem estudo compram cerca de **2 vezes** mais psicotrópicos, em 20 de 20 UFs.
  Ver seção 6 e a aba 3 do painel.
- **A temperatura não explica o consumo de 2020.** A correlação nacional saiu positiva (meses
  quentes venderam mais), o contrário do que a hipótese da E3 previa, e é fraca dentro de cada
  UF. A queda de abril, causada pelo isolamento, coincide com o começo do frio, então 2020 não
  serve para testar a sazonalidade climática.
- **O saneamento foi testado e não acrescenta à renda.** Esgoto e água da rede (Censo 2022)
  andam junto com a renda (0,61). Descontada a renda, a correlação do esgoto com a dispensação cai
  de 0,48 para 0,10 e a da água vai a zero. Por isso o saneamento não entrou no painel.

## Como foi medido

| Item | Escolha |
|---|---|
| Vendas | SNGPC/Anvisa 2020, `fato_venda_medicamento` (68,3 milhões de dispensações) |
| Alvo | Dispensações por 1.000 hab e antimicrobianos por 1.000 hab |
| Renda | Rendimento nominal médio mensal domiciliar per capita, Censo 2022 (SIDRA, tabela 10295) |
| PIB | PIB a preços correntes 2020 (SIDRA, tabela 5938) dividido pela população 2020 (tabela 6579) |
| Idade | População por faixa etária, Censo 2022; idade e sexo do paciente no SNGPC (só antimicrobianos) |
| Escolaridade | % das pessoas de 25 anos ou mais sem instrução ou com fundamental incompleto, e com superior completo, Censo 2022 (SIDRA, tabela 10061) |
| Coeficientes | **Spearman** (correlação de postos, robusta a valores extremos) e Pearson |
| Leitura de \|r\| | Régua de Evans (1996): ≥ 0,8 muito forte; ≥ 0,6 forte; ≥ 0,4 moderada; ≥ 0,2 fraca; abaixo disso muito fraca |
| Corte | Municípios com mais de 30 mil habitantes. Abaixo disso, poucas vendas viram taxas extremas. É o mesmo corte do painel |
| Per capita de UF | Soma das vendas dividida pela soma da população, nunca a média dos per capita municipais. A renda da UF vem pronta do IBGE, porque média de renda não se soma |

Evidência completa: [`evidencias/correlacao_socioeconomica.txt`](evidencias/correlacao_socioeconomica.txt).

## 1. Renda e PIB

### Por município

| Alvo | Variável | Todos (n = 5.040) | Mais de 30 mil hab (n = 1.134) |
|---|---|---|---|
| Dispensações / 1.000 hab | **Renda per capita** | 0,575 | **0,689** |
| Dispensações / 1.000 hab | PIB per capita | 0,424 | 0,523 |
| Dispensações / 1.000 hab | % da população com 60+ | 0,423 | 0,559 |
| Dispensações / 1.000 hab | População (log) | -0,034 | -0,038 |
| Antimicrobianos / 1.000 hab | **Renda per capita** | 0,536 | **0,729** |
| Antimicrobianos / 1.000 hab | PIB per capita | 0,405 | 0,554 |

Valores de Spearman. O tamanho do município não influencia: cidade grande não consome mais por
habitante só por ser grande.

### Por estado (n = 27)

| Alvo | Renda | PIB |
|---|---|---|
| Dispensações / 1.000 hab | 0,626 | 0,382 |
| Antimicrobianos / 1.000 hab | 0,682 | 0,435 |

Com 27 pontos o coeficiente oscila mais que entre municípios. Serve como confirmação, não
como medida principal.

### Dentro de cada estado

A relação poderia ser só "Sul rico contra Nordeste pobre". Não é: dentro de cada uma das 25
UFs com pelo menos 10 municípios no recorte, os municípios de renda maior também consomem mais
(Spearman positivo em 25 de 25, mediana 0,41). Os mais fortes são MS (0,60), PA (0,57) e TO
(0,54); o mais fraco é SC (0,06).

### Por que a renda explica mais que o PIB

O PIB inclui riqueza que não fica com a população: um município com usina, mineradora ou
refinaria tem PIB per capita alto e famílias de renda média. O SNGPC registra a compra em
farmácia privada, então o que pesa é o dinheiro no bolso. O DF ilustra o limite das duas
medidas: tem o maior PIB e a maior renda do país, e só 131 dispensações por 1.000 habitantes,
porque boa parte da população se trata na rede pública, que o SNGPC não enxerga (ver seção 4).

## 2. Temperatura: a hipótese da E3

A hipótese era que meses mais frios teriam mais dispensação de antimicrobianos (infecções
respiratórias no inverno).

| Recorte | Spearman | Leitura |
|---|---|---|
| Nacional, 12 meses (o que o painel da E3 mostrava) | +0,51 | Moderada **positiva**: meses quentes venderam mais, o contrário da hipótese |
| Dentro de cada UF, ao longo dos meses (mediana das 27) | +0,31 | Fraca, e também no sentido contrário |

Além do sentido errado, 2020 é um ano distorcido: a queda de abril vem do isolamento da
pandemia, não do clima, e coincide com o começo do outono. Por isso este ano não permite
afirmar se o clima influencia o consumo. A temperatura saiu do painel e dos modelos analíticos do dbt na E4 (intermediate e marts; o staging `stg_clima_mensal_uf` continua, sem nenhum modelo que o use). A tabela `clima_mensal_uf` e o loader do INMET continuam no projeto para
manter a carga reproduzível e o histórico da decisão.

## 3. Idade e sexo

### Perfil do paciente

Antimicrobianos vendidos para cada 1.000 pessoas da mesma faixa etária (vendas do SNGPC 2020
divididas pela população da faixa no Censo 2022):

| Faixa etária | Vendas (milhões) | Por 1.000 hab | % para mulheres |
|---|---|---|---|
| 0-4 | 3,13 | 256 | 45% |
| 5-14 | 2,58 | **98** | 50% |
| 15-19 | 1,78 | 128 | 58% |
| 20-29 | 7,54 | 251 | 59% |
| 30-39 | 9,28 | 301 | 58% |
| 40-49 | 7,64 | 263 | 57% |
| 50-59 | 6,60 | 279 | 56% |
| 60-69 | 5,00 | 286 | 55% |
| 70-79 | 2,93 | 309 | 55% |
| 80+ | 1,87 | **416** | 60% |

O consumo tem forma de U: crianças pequenas consomem muito (infecções de ouvido e garganta), o
consumo cai na idade escolar e sobe até os idosos. Uma pessoa com 80 anos ou mais recebe 4,3
vezes mais antimicrobiano por habitante que uma criança de 5 a 14 anos.

As mulheres recebem 56% das vendas. A participação é maior na idade adulta, padrão associado a
infecção urinária, e nos 80+, onde parte do efeito vem de haver mais mulheres que homens nessa
idade. A tabela de população do IBGE usada aqui não separa por sexo, então esse efeito não pode
ser descontado.

O volume absoluto se concentra entre 20 e 59 anos porque é onde está a maior parte da
população. Para comparar idades, vale a coluna por 1.000 habitantes.

### Idade do município, descontando a renda

Municípios com mais idosos tendem a ser também mais ricos (Spearman de 0,46 entre renda e % de
idosos nos municípios com mais de 30 mil habitantes). Para saber se a idade tem efeito próprio,
o painel calcula também a **correlação parcial**: a correlação entre idade e consumo depois de
tirar de ambos o que a renda explica.

| Municípios com mais de 30 mil hab | Bruto | Descontando a renda |
|---|---|---|
| Dispensações / 1.000 hab × % de idosos (60+) | 0,56 | **0,37** |
| Antimicrobianos / 1.000 hab × % de idosos (60+) | 0,53 | **0,32** |

Entre municípios de renda parecida, os mais velhos ainda consomem mais. A renda continua sendo
o fator principal: descontando a idade, a correlação da renda com as dispensações cai pouco, de
0,69 para 0,59.

### Estados comparados com a idade ajustada

Um estado com mais idosos consumiria mais só por isso. Para comparar estados de forma justa, a
aba 4 do painel calcula a taxa **ajustada pela idade** (padronização direta): a taxa que cada
estado teria se a população dele tivesse a mesma distribuição de idades do Brasil, ou seja, a
média das suas taxas por faixa ponderada pela população nacional de cada faixa.

| Consomem mais que o Brasil | | Consomem menos que o Brasil | |
|---|---|---|---|
| **RS** | **73% acima** | **AM** | **61% abaixo** |
| PR | 49% acima | CE | 58% abaixo |
| MG | 40% acima | PI | 57% abaixo |
| GO | 32% acima | MA | 53% abaixo |
| RO | 32% acima | AL | 51% abaixo |

Antimicrobianos por 1.000 habitantes, ajustados pela idade. O Brasil tem 245; o RS tem 423 (432
sem o ajuste). O RS continua em primeiro depois do ajuste: ser um estado mais velho não explica o consumo, ele
consome mais em todas as idades. Entre os idosos de 80+, são 695 antimicrobianos por 1.000 no RS
contra 131 no PI, cinco vezes mais. Combinado com a seção 4, em que o RS também aparece 48% acima
do esperado pela renda, nem a renda nem a idade explicam o RS, e é ali que vale investigar.

## 4. O mapa: consumo acima ou abaixo do esperado pela renda

A aba 2 do painel tem um mapa do Brasil, por estado ou por município, cuja camada padrão é
"acima ou abaixo do esperado pela renda". Ele **não mostra quem consome mais**; mostra **quem
foge do padrão da própria renda**.

### Como é calculado

1. **Reta de tendência.** Os pontos (renda, dispensação por 1.000 hab) recebem a reta que melhor
   passa por eles, com a renda em escala logarítmica. É a mesma reta do gráfico de dispersão que
   fica acima do mapa. Para os 27 estados:

   `esperado = -1.311,6 + 513,5 × log10(renda)`

2. **Esperado.** Para cada local, a reta diz quanto ele deveria consumir com a renda que tem.
3. **Cor.** `(real ÷ esperado − 1) × 100`. Vermelho: consome mais do que a renda explica.
   Azul: consome menos. Branco: está na reta.

Por município a lógica é a mesma, com a reta ajustada aos municípios com mais de 30 mil
habitantes do recorte: com o Brasil inteiro, cada município é comparado aos do país; com uma UF
filtrada, aos do próprio estado. Os municípios abaixo do corte aparecem em cinza.

### Quanto maior a renda, maior a venda esperada, mas cada vez menos

A venda esperada sobe com a renda, mas não na mesma proporção. O que importa é quantas vezes a
renda aumenta: **cada vez que a renda dobra, a venda esperada sobe cerca de 155 dispensações por
1.000 habitantes**.

| Renda per capita | Venda esperada (por 1.000 hab) |
|---|---|
| R$ 1.000 | ~229 |
| R$ 2.000 | ~384 (+155) |
| R$ 3.000 | ~474 (+90) |
| R$ 4.000 | ~538 (+64) |

Com pouca renda, cada real a mais aumenta a chance de comprar o remédio na farmácia. Com renda
alta, a pessoa já compra o que precisa, e o consumo para de acompanhar o dinheiro. Por isso a
renda está em escala logarítmica no gráfico de dispersão.

### Os 27 estados

| UF | Renda per capita | Esperado | Real | Diferença |
|---|---|---|---|---|
| PB | R$ 1.098 | 250 | 388 | **+55%** |
| MG | R$ 1.612 | 336 | 504 | **+50%** |
| RS | R$ 2.042 | 388 | 573 | **+48%** |
| RN | R$ 1.247 | 278 | 404 | **+45%** |
| PR | R$ 1.965 | 380 | 502 | +32% |
| RO | R$ 1.374 | 300 | 394 | +31% |
| GO | R$ 1.697 | 347 | 453 | +31% |
| SC | R$ 2.220 | 407 | 489 | +20% |
| TO | R$ 1.393 | 303 | 344 | +14% |
| MT | R$ 1.825 | 363 | 402 | +11% |
| ES | R$ 1.651 | 341 | 362 | +6% |
| SE | R$ 1.182 | 266 | 280 | +5% |
| MS | R$ 1.710 | 349 | 350 | 0% |
| RR | R$ 1.142 | 259 | 246 | -5% |
| BA | R$ 1.079 | 246 | 225 | -9% |
| AC | R$ 1.068 | 244 | 222 | -9% |
| AP | R$ 1.142 | 259 | 229 | -11% |
| PE | R$ 1.141 | 258 | 219 | -15% |
| MA | R$ 900 | 206 | 166 | -19% |
| SP | R$ 2.093 | 394 | 308 | -22% |
| PA | R$ 994 | 228 | 171 | -25% |
| PI | R$ 1.009 | 231 | 166 | -28% |
| AL | R$ 1.035 | 237 | 164 | -31% |
| CE | R$ 1.056 | 241 | 155 | -36% |
| RJ | R$ 1.846 | 366 | 229 | **-37%** |
| AM | R$ 980 | 224 | 95 | **-58%** |
| DF | R$ 2.999 | 474 | 131 | **-72%** |

Esperado e real em dispensações por 1.000 habitantes.

O exemplo mais claro: **PB e AM têm quase a mesma renda** (R$ 1.098 e R$ 980), mas **a PB
consome 4 vezes mais** (388 contra 95). A renda não explica essa diferença, e é ela que o mapa
torna visível.

### Por que um local foge do padrão (hipóteses, não medidas)

- **Azul pode ser rede pública forte.** O SNGPC só registra farmácia privada. O DF tem a maior
  renda do país e grande parte da população atendida pelo SUS; o RJ provavelmente segue a mesma
  lógica.
- **Azul também pode ser subnotificação.** O consumo do AM é baixo a ponto de valer verificar se
  as farmácias de lá transmitem tudo ao SNGPC.
- **Vermelho pode ser população mais velha.** RS e MG têm mais idosos, e a seção 3 mostrou que a
  idade explica parte do consumo além da renda.
- **Vermelho também pode ser excesso de uso**, que é o que a vigilância sanitária investigaria.

### O que isso permite decidir

Dispensação per capita alta, sozinha, não indica uso indevido: boa parte dela é acesso, ou seja,
renda para comprar. Para priorizar fiscalização, o certo é comparar cada local com outros de
renda parecida. É o que o mapa faz. Vermelho é onde olhar primeiro para excesso; azul pode ser
falta de acesso a medicamento, ou o SUS atendendo onde o SNGPC não enxerga. Essa comparação é a
base sugerida para o ETL reverso da issue 5 (lista de municípios para a vigilância sanitária).

## 5. Saneamento: testado, não acrescenta à renda

A professora sugeriu saneamento ou renda. A renda entrou primeiro; o saneamento foi medido em
seguida para saber se explicava alguma coisa a mais. A hipótese de saúde seria: menos esgoto,
mais infecção, mais antimicrobiano.

**Fonte.** Censo 2022 por município, na mesma API do IBGE usada para a renda, sem precisar do
SNIS (que não tem API estável e organiza os dados por prestador de serviço):

| Tabela SIDRA | Indicador | Municípios |
|---|---|---|
| 6805 | % de domicílios com esgoto ligado à rede (rede geral, pluvial ou fossa ligada à rede) | 5.545 |
| 6803 | % de domicílios ligados à rede geral de água e que a usam como forma principal | 5.562 |

O município típico tem 37,5% dos domicílios com esgoto ligado à rede e 76,7% com água da rede.

**Resultado.** Municípios com mais de 30 mil habitantes (n = 1.118), sem os de dado suspeito:

| | Spearman | Descontando a renda |
|---|---|---|
| Dispensações × esgoto | 0,48 | **0,10** |
| Antimicrobianos × esgoto | 0,51 | **0,13** |
| Dispensações × água | 0,41 | **−0,01** |
| Antimicrobianos × água | 0,45 | **0,03** |
| *Para comparar: dispensações × renda, descontando o esgoto* | 0,68 | **0,56** |
| *Antimicrobianos × renda, descontando o esgoto* | 0,72 | **0,60** |

Em todos os municípios (n ≈ 4.900) a correlação com a renda é mais fraca (0,28 a 0,37) e sobra um
pouco mais para o esgoto: 0,17 nas dispensações e 0,24 nos antimicrobianos, ainda fraca.

**Leitura.**

- **O saneamento é, em boa parte, a renda medida de outro jeito.** Os dois têm correlação de 0,61
  nos municípios maiores. Quase toda a correlação bruta do saneamento desaparece quando a renda é
  descontada, e a renda mantém a maior parte da sua quando o esgoto é descontado.
- **O sinal é o contrário da hipótese de saúde.** Onde há mais esgoto ligado à rede se vende
  mais antimicrobiano, e não menos. Isso combina com urbanização e acesso a farmácia, não com
  mais doença. O SNGPC mede compra, e não doença: o saneamento acompanha o acesso, não a
  infecção.

**Decisão.** O saneamento não entrou no banco nem no painel: deixaria a aba 2 mais complexa sem
trazer informação nova. O teste fica reproduzível na seção [5] da evidência, que lê as duas
tabelas direto da API do IBGE.

## 6. Escolaridade: o que explica cada tipo de remédio

O saneamento não deu certo, então procuramos outro indicador do município, no mesmo espírito da
sugestão da professora, que explicasse algo que a renda não explica. A resposta apareceu quando
separamos os dois grupos de remédio que o SNGPC registra:

- **antimicrobianos** (antibióticos e afins, RDC 20/2011): 72% das vendas;
- **controlados da Portaria 344** (calmantes, antidepressivos, remédios para dormir,
  anticonvulsivantes, opioides…), chamados aqui de **psicotrópicos**: 28% das vendas.

As seções anteriores usam o total, que é dominado pelos antimicrobianos. Separados, os dois
grupos se comportam de formas diferentes.

**Fonte.** Censo 2022, tabela 10061 do SIDRA: % das pessoas de 25 anos ou mais **sem instrução ou
com fundamental incompleto**, e com **superior completo**, por município. Carregada em
`ibge_escolaridade_municipio` pelo mesmo loader da renda, com 99,1% de cobertura (5.040 de 5.088
municípios com venda).

**Como foi medido.** Municípios com mais de 30 mil habitantes, sem os 16 de dado suspeito
(n = 1.118). A medida é a **correlação múltipla em postos**: o quanto os fatores, juntos,
acompanham o consumo dos municípios. Com um fator só, é o próprio Spearman.

| Fatores | Antimicrobianos | Psicotrópicos (Portaria 344) |
|---|---|---|
| Só a renda | **0,72** (forte) | 0,40 (moderada) |
| Renda + idade (% 60+) | 0,75 | 0,52 |
| Renda + idade + escolaridade | 0,76 | **0,67** (forte) |

- **Antibiótico segue a renda.** A renda sozinha já explica os antimicrobianos, e idade e
  escolaridade quase não acrescentam (0,72 → 0,76).
- **Psicotrópico segue a população.** A renda explica pouco (0,40). A idade acrescenta, e a
  escolaridade acrescenta mais ainda (0,52 → 0,67), chegando ao nível da renda nos antibióticos.
- **O sinal é o contrário do que se esperaria olhando o bruto.** Sem descontar nada, a correlação
  entre psicotrópicos e % de adultos sem instrução é zero (+0,01), porque os municípios com menos
  estudo costumam ser mais pobres. **Com a mesma renda**, ela vira **+0,56**, e é positiva dentro
  de **20 das 20 UFs** com municípios suficientes (mediana 0,45).

**Por estado** (27 pontos; consumo por soma/soma; renda e escolaridade da UF prontas do IBGE,
`ibge_escolaridade_uf`), o padrão é o mesmo e ainda mais forte:

| Fatores | Antimicrobianos | Psicotrópicos (Portaria 344) |
|---|---|---|
| Só a renda | 0,68 | 0,52 |
| Renda + idade | 0,69 | 0,65 |
| Renda + idade + escolaridade | 0,73 | **0,79** |

Descontando a renda, psicotrópicos × % de adultos sem instrução dá **+0,68** entre os estados.
Entre os estados de renda alta, DF, SP e RJ têm poucos adultos sem estudo e compram poucos
psicotrópicos (18, 72 e 44 por 1.000 hab); SC, RS e PR têm mais adultos sem estudo e compram
muito (168, 160 e 138). Com 27 pontos os valores oscilam mais do que entre municípios.

**No mapa.** Comparar o mapa dos psicotrópicos com o mapa cru da escolaridade não funciona: o % de
adultos sem estudo anda com a pobreza (−0,78 com a renda) e escurece o Nordeste inteiro, que
compra pouco psicotrópico por falta de renda. Por isso a aba 3 mede **os dois contra o esperado
pela renda**, com a mesma reta em log10(renda): psicotrópicos acima ou abaixo do esperado, e
adultos sem estudo acima ou abaixo do esperado. Os dois mapas ficam parecidos (correlação de 0,74
entre estados e 0,56 entre municípios, calculada pelo painel): AM, RR, AP, SP, RJ e DF em azul
nos dois; MG, RS, RO e PB em vermelho nos dois.

**Mesma renda, escolaridade diferente.** Os municípios foram divididos em quatro faixas de
renda. Em cada uma, comparamos o terço com menos adultos sem instrução com o terço com mais
(psicotrópicos por 1.000 hab, mediana):

| Faixa de renda (renda típica) | Poucos adultos sem estudo | Muitos adultos sem estudo | Razão |
|---|---|---|---|
| 1ª, mais pobres (R$ 750) | 63 | 76 | 1,2× |
| 2ª (R$ 1.134) | 63 | 134 | 2,1× |
| 3ª (R$ 1.568) | 99 | 203 | 2,1× |
| 4ª, mais ricos (R$ 1.973) | 69 | 203 | 2,9× |

Em média, com a mesma renda, os municípios com mais adultos sem estudo compram **2,1 vezes** mais
psicotrópicos por pessoa. Isso não aparece só com a renda.

**Por classe** (classificação pelo princípio ativo, `sql/17`):

| Classe | % dos psicotrópicos | Só a renda | Renda + idade + escolaridade |
|---|---|---|---|
| Antidepressivos | 29% | 0,40 | 0,69 |
| Calmantes e indutores do sono | 16% | 0,24 | 0,64 |
| Anticonvulsivantes e estabilizadores do humor | 15% | 0,27 | 0,61 |
| Antipsicóticos | 10% | 0,11 | 0,61 |
| Opioides | 8% | 0,47 | 0,66 |
| Remédios para demência | 3% | 0,38 | 0,68 |
| Emagrecedores e estimulantes | 2% | 0,66 | 0,74 |
| Outros controlados | 16% | 0,66 | 0,76 |

**Leitura e cuidados.**

- O efeito aparece **em todas as classes**, inclusive opioides e remédios para demência. Se fosse
  só o uso de calmante como substituto de psicoterapia, apareceria nos calmantes e
  antidepressivos e não no resto. Por isso **o número é sólido, mas o porquê é hipótese**. A
  explicação mais provável é o perfil das cidades médias do interior: população menos
  escolarizada, menos acesso a psicólogo e psiquiatra, mais receita de uso contínuo renovada na
  atenção básica.
- Os emagrecedores e estimulantes (sibutramina, metilfenidato) seguem a renda como os
  antibióticos (0,66): são comprados por quem pode pagar.
- **Para os antimicrobianos, a escolaridade repete a renda.** O % com superior completo tem
  correlação de 0,91 com a renda nesses municípios. É por isso que ela não entrou como terceira
  medida de riqueza na aba 2.
- As vendas são de 2020; renda, idade e escolaridade, do Censo 2022.

**Onde está.** Aba 3 do painel ("O que explica cada remédio") e seção [6] da evidência. Os números
desta seção saem do script e do painel com as mesmas regras.

## 7. Limitações

- **Correlação não é causa.** A renda anda junto com urbanização, número de farmácias e de
  médicos, que não foram medidos.
- **Anos diferentes.** As vendas são de 2020; a renda, a escolaridade e a população por faixa etária são do Censo
  2022. Ambas mudam devagar e servem como perfil do município, mas não são do mesmo ano.
- **O SNGPC não vê o SUS.** Onde a rede pública é forte, o consumo real é subestimado.
- **Reta com 27 pontos.** No nível de estado, o mapa serve para ordenar e priorizar, não para
  afirmar quanto cada estado deveria consumir.
- **16 municípios com dado suspeito.** Têm mais de 30 mil habitantes e menos de 10 vendas por
  1.000 hab no ano, menos de 3% da mediana (375). O caso extremo é Luís Correia (PI): 30 mil
  habitantes e 2 vendas em 2020. O mais provável é que as farmácias desses municípios não tenham
  enviado os dados ao SNGPC. No painel, eles saem dos rankings de "acima/abaixo do esperado" e
  ficam cinza no mapa, mas continuam na correlação, para os números deste documento valerem. O
  corte de 10 por 1.000 é uma escolha da squad, e vale confirmar esses casos com a Anvisa.
- **48 municípios sem código IBGE.** O nome no SNGPC não casou com o do IBGE; ficam sem
  população, renda, escolaridade e PIB, e fora das taxas.
- **Saneamento por domicílio, não por qualidade do serviço.** O Censo diz se o domicílio está
  ligado à rede, não se o esgoto é tratado nem se a água falta. Indicadores de tratamento
  (SNIS/SINISA) poderiam se comportar diferente, mas não têm API estável e cobrem os municípios
  de forma desigual.

## Como reproduzir

```bash
make carga-socioeconomico   # PIB, renda e escolaridade do IBGE (idempotente)
make agregados-painel       # agregados das seções 3 (UF, faixa e sexo) e 6 (classes da Portaria 344)
make correlacao             # gera docs/evidencias/correlacao_socioeconomica.txt
make dashboard              # abas 2 a 4 do painel, em http://localhost:8501
```

O script `scripts/correlacao_socioeconomica.py` calcula as seções 1, 2, 5 e 6 (o saneamento é
lido da API do IBGE durante a execução, sem gravar no banco). A correlação descontando a renda
(seção 3) e o mapa (seção 4) são calculados pelo painel (`src/dashboard/app.py`), abas 2 e 4, com
as mesmas regras.
