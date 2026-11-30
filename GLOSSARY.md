# FarmaData — Glossário de Domínio

Vocabulário canônico do domínio de inteligência analítica de medicamentos controlados, antimicrobianos e vigilância farmacológica no Brasil.

## Conceitos de Negócio e Dispensação

**Dispensação**:
O ato privativo registrado no SNGPC de fornecimento e entrega de medicamento sujeito a controle especial ou antimicrobiano ao paciente, mediante apresentação e retenção de receita médica ou notificação de receita.
_Avoid_: Venda no balcão, compra de medicamento, transação comercial.

**Medicamento Controlado**:
Substância ou produto farmacêutico sujeito a controle especial segundo a Portaria SVS/MS nº 344/1998, escriturado obrigatoriamente por drogarias e farmácias.
_Avoid_: Remédio tarja preta, medicamento restrito.

**Psicotrópico (Portaria 344)**:
No painel, o grupo das dispensações do SNGPC que não são antimicrobianos: os controlados da Portaria 344/1998 (antidepressivos, calmantes, indutores do sono, anticonvulsivantes, antipsicóticos, opioides, entre outros). Calculado como total de dispensações menos antimicrobianos.
_Avoid_: Tarja preta, controlados (sozinho, porque antimicrobiano também exige receita retida).

**Antimicrobiano**:
Medicamento que destrói ou inibe a multiplicação de bactérias, cuja escrituração sanitária exige obrigatoriamente a notificação de idade, sexo do paciente e a indicação diagnóstica pelo código CID-10.
_Avoid_: Antibiótico genérico, remédio para infecção.

**Competência da Dispensação**:
O mês e ano civil em que a dispensação foi efetivamente realizada e declarada pelo estabelecimento farmacêutico, independente de quando o arquivo público foi consolidado pela Anvisa.
_Avoid_: Mês de carga, data de chegada, data de processamento.

## Métricas Analíticas e Demografia

**Consumo Per Capita**:
A taxa padronizada obtida pela razão entre o volume total de unidades dispensadas em um município e sua população residente oficial estimada pelo IBGE, usualmente expressa por 1.000 ou 100.000 habitantes.
_Avoid_: Volume bruto municipal, consumo médio relativo.

**Pirâmide Etária Municipal**:
A distribuição quantitativa da população residente de um município segregada por faixas etárias quinquenais, derivada do Censo Demográfico do IBGE.
_Avoid_: Perfil de idade geral, censo demográfico genérico.

**Sazonalidade Climática**:
O padrão cíclico de oscilação na demanda e dispensação de medicamentos associado às flutuações das variáveis meteorológicas de temperatura média e precipitação registradas pelo INMET. Hipótese testada na E3 e retirada na E4, porque a correlação não se sustentou em 2020, ano distorcido pela pandemia (`docs/CORRELACOES.md`).
_Avoid_: Variação de estação, tempo meteorológico.

**PIB per capita**:
O Produto Interno Bruto a preços correntes do município (IBGE, PIB dos Municípios) dividido pela população estimada do mesmo ano. Mede a produção econômica do território, não a renda de quem mora nele: municípios com refinaria, mineração ou hidrelétrica têm PIB per capita alto sem que a população seja rica.
_Avoid_: Renda do município, riqueza da população.

**Renda Domiciliar per Capita**:
O rendimento nominal médio mensal dos moradores de um domicílio dividido pelo número de moradores, apurado pelo Censo Demográfico 2022 do IBGE. É a medida mais próxima do poder de compra da população residente.
_Avoid_: Salário médio, PIB per capita.

**Escolaridade (adultos sem instrução)**:
O percentual das pessoas de 25 anos ou mais sem instrução ou com ensino fundamental incompleto, por município ou UF, apurado pelo Censo Demográfico 2022 do IBGE (tabela 10061). É um perfil do lugar, não de quem compra: o SNGPC não informa a escolaridade do paciente.
_Avoid_: Analfabetismo, escolaridade do paciente.

**Consumo esperado pela renda**:
O consumo per capita que a renda do local prevê, pela reta do consumo sobre o logaritmo da renda entre todos os municípios (ou estados). "Acima do esperado" (vermelho no painel) é consumir mais do que a renda explica; "abaixo" (azul), menos.
_Avoid_: Consumo ideal, meta de consumo.

**Per Capita de UF**:
A soma do numerador de todos os municípios da UF dividida pela soma das suas populações. Nunca é a média dos per capita municipais, que daria a um município de 2 mil habitantes o mesmo peso de uma capital.
_Avoid_: Média dos municípios, per capita médio.

**Correlação de Spearman**:
A correlação entre as posições (postos) de duas variáveis em vez dos seus valores. Vai de -1 a 1 e não é distorcida por poucos valores extremos, por isso é a medida principal quando PIB e dispensação têm caudas longas.
_Avoid_: Correlação linear, Pearson.

**Correlação múltipla**:
O quanto vários fatores juntos (por exemplo, renda, idade e escolaridade) acompanham o consumo: a correlação entre os postos do consumo e o que uma regressão dos postos dos fatores prevê. Vai de 0 a 1; com um fator só, é o Spearman em módulo.
_Avoid_: Soma das correlações, R².

