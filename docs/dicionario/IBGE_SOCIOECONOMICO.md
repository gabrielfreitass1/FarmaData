# Dicionário de dados — Indicadores socioeconômicos do IBGE (issue 2)

Contribuição da issue 2 para o dicionário de dados da issue 6. Cobre as tabelas criadas para a
correlação entre dispensação e renda/PIB, os modelos dbt derivados delas e o agregado de idade e
sexo usado pelo painel.

## Fontes

| Fonte | Tabela SIDRA | Variável | URL da API | Ano |
|---|---|---|---|---|
| PIB dos Municípios | 5938 | 37 (PIB a preços correntes) | `https://servicodados.ibge.gov.br/api/v3/agregados/5938/periodos/2020/variaveis/37?localidades=N6[all]` | `ANO_RECORTE` (2020); se ainda não publicado, o ano anterior mais recente |
| Censo 2022, rendimento | 10295 | 13431 (rendimento nominal médio mensal domiciliar per capita) | `https://servicodados.ibge.gov.br/api/v3/agregados/10295/periodos/2022/variaveis/13431?localidades=N6[all]` (município) e `N3[all]` (UF) | 2022 (fixo) |
| Malhas territoriais | — | — | `https://servicodados.ibge.gov.br/api/v3/malhas/paises/BR?formato=application/vnd.geo+json&qualidade=minima&intrarregiao=UF` (e `=municipio`) | versão vigente |

- **Licença:** dados públicos do IBGE, uso livre com citação da fonte.
- **Carga:** `scripts/carregar_ibge_socioeconomico.js` (`make carga-socioeconomico`, também dentro do `docker compose up`). É idempotente: reexecutar atualiza os valores (`ON CONFLICT DO UPDATE`).
- **Chave de junção:** `municipio.codigo_ibge`, preenchido por `scripts/carregar_ibge_populacao.js` ao casar o nome do município do SNGPC com o do IBGE. Os 48 municípios que não casaram ficam sem PIB e sem renda.
- **Cobertura (carga de 2020):** 5.040 de 5.088 municípios com venda (99,1%) e as 27 UFs. Coberta pelo teste `dbt/tests/assert_socioeconomico_cobertura_join.sql`, que falha abaixo de 95%.

## Tabelas de origem (PostgreSQL, schema `public`, `sql/15_ibge_socioeconomico.sql`)

### `ibge_pib_municipio`
Grão: município × ano. Chave primária: (`id_municipio`, `ano`).

| Coluna | Tipo | Descrição | Origem | Unidade | Nulos |
|---|---|---|---|---|---|
| `id_municipio` | INT | Município (FK `municipio.id_municipio`) | casamento por `codigo_ibge` | — | não |
| `ano` | INT | Ano de referência do PIB | período da tabela 5938 | ano | não |
| `pib_mil_reais` | NUMERIC | PIB a preços correntes | tabela 5938, variável 37 | mil R$ | não (`CHECK >= 0`) |

### `ibge_renda_municipio`
Grão: município × ano. Chave primária: (`id_municipio`, `ano`).

| Coluna | Tipo | Descrição | Origem | Unidade | Nulos |
|---|---|---|---|---|---|
| `id_municipio` | INT | Município (FK `municipio.id_municipio`) | casamento por `codigo_ibge` | — | não |
| `ano` | INT | Ano do censo | sempre 2022 | ano | não |
| `renda_media_per_capita` | NUMERIC | Rendimento nominal médio mensal domiciliar per capita | tabela 10295, variável 13431, totais de sexo, cor/raça e idade | R$ por mês | não (`CHECK >= 0`) |

### `ibge_renda_uf`
Grão: UF × ano. Chave primária: (`sigla_uf`, `ano`).

| Coluna | Tipo | Descrição | Origem | Unidade | Nulos |
|---|---|---|---|---|---|
| `sigla_uf` | CHAR(2) | UF (FK `unidade_federativa.sigla`) | `unidade_federativa.codigo_ibge` | — | não |
| `ano` | INT | Ano do censo | sempre 2022 | ano | não |
| `renda_media_per_capita` | NUMERIC | Mesma variável no nível UF, pronta do IBGE (média de renda não se soma a partir dos municípios) | tabela 10295, variável 13431 | R$ por mês | não (`CHECK >= 0`) |

## Agregado do painel (`sql/16_agregado_perfil_etario.sql`)

### `agg_antimicrobiano_uf_faixa_sexo` (view materializada)
Grão: UF × faixa etária × sexo, cerca de 540 linhas. Atualizada por `make agregados-painel`, que roda ao fim de `make modelo-dimensional`. Por LGPD, guarda só totais, sem linha de venda, município ou CID.

| Coluna | Tipo | Descrição | Origem | Unidade | Nulos |
|---|---|---|---|---|---|
| `sigla_uf` | CHAR(2) | UF do município da venda | `dim_municipio.sigla_uf` | — | não |
| `faixa` | TEXT | Faixa etária do paciente: 0-4, 5-14, 15-19, 20-29, …, 70-79, 80+ | `fato_venda_medicamento.idade_paciente` (meses viram anos; acima de 110 anos é descartado) | anos | não |
| `sexo` | CHAR(1) | Sexo do paciente (`F`/`M`) | `fato_venda_medicamento.sexo_paciente` | — | raro |
| `vendas` | BIGINT | Vendas de antimicrobianos | `count(*)` na fato, só `eh_antimicrobiano` | vendas | não |

Só entram municípios com população por faixa etária no Censo 2022, para o numerador cobrir o mesmo território do denominador.

## Modelos dbt

| Modelo | Camada | Grão | O que faz |
|---|---|---|---|
| `stg_ibge_pib_municipio` | staging (view) | município × ano | Lê `ibge_pib_municipio` sem transformação |
| `stg_ibge_renda_municipio` | staging (view) | município × ano | Lê `ibge_renda_municipio` |
| `stg_ibge_renda_uf` | staging (view) | UF × ano | Lê `ibge_renda_uf` |
| `int_socioeconomico_municipio` | intermediate (view) | município × ano | Soma as vendas do ano e junta população, PIB, renda e fração de idosos |
| `fct_socioeconomico_municipio` | marts (tabela) | município × ano | Base da correlação (colunas abaixo) |
| `fct_socioeconomico_uf` | marts (tabela) | UF × ano | Mesmo conteúdo por UF, com per capita por soma/soma e renda pronta do IBGE |

### Colunas de `fct_socioeconomico_municipio`

| Coluna | Tipo | Descrição | Unidade | Nulos |
|---|---|---|---|---|
| `ano` | INT | Ano das vendas | ano | não |
| `id_municipio` | INT | Chave de `dim_municipio` | — | não |
| `sigla_uf` | TEXT | UF | — | não |
| `regiao` | TEXT | Região do país | — | não |
| `total_dispensacoes` | BIGINT | Dispensações no ano | vendas | não |
| `dispensacoes_antimicrobiano` | BIGINT | Dispensações de antimicrobiano no ano | vendas | não |
| `populacao` | BIGINT | População estimada do ano (tabela 6579) | habitantes | sim, nos 48 municípios sem `codigo_ibge` |
| `dispensacoes_por_mil_habitantes` | NUMERIC | `total_dispensacoes` × 1.000 / `populacao` | por 1.000 hab | sim, sem população |
| `antimicrobianos_por_mil_habitantes` | NUMERIC | Mesma regra, só antimicrobianos | por 1.000 hab | sim, sem população |
| `pib_mil_reais` | NUMERIC | PIB a preços correntes do mesmo ano | mil R$ | sim, sem `codigo_ibge` |
| `pib_per_capita_reais` | NUMERIC | `pib_mil_reais` × 1.000 / `populacao` | R$ | sim |
| `ano_renda` | INT | Ano do censo de onde vem a renda (2022) | ano | sim |
| `renda_media_per_capita` | NUMERIC | Rendimento médio mensal domiciliar per capita | R$ por mês | sim |
| `pct_populacao_60_mais` | NUMERIC | % da população com 60 anos ou mais (Censo 2022) | % | sim |

`fct_socioeconomico_uf` tem as mesmas colunas, exceto `id_municipio` e `pct_populacao_60_mais`. O per capita da UF é a soma do numerador dividida pela soma da população, e a renda vem direto de `ibge_renda_uf`.

### Testes

| Teste | Garante |
|---|---|
| `not_null` nas chaves e valores dos `stg_` e `fct_` | Nenhuma linha sem município, ano ou valor |
| `assert_socioeconomico_grao_municipio_ano` | Uma linha por município e ano |
| `assert_socioeconomico_uf_soma_municipios` | O total da UF é a soma exata dos municípios |
| `assert_socioeconomico_cobertura_join` | Pelo menos 95% dos municípios com venda têm PIB e renda |
| `tests/qualidade_dados.sql` (suíte SQL) | PIB e renda não negativos e sem ano futuro |

## Linhagem

```
API SIDRA (5938, 10295) ──> scripts/carregar_ibge_socioeconomico.js ──> ibge_pib_municipio
                                                                     ├─> ibge_renda_municipio
                                                                     └─> ibge_renda_uf
   ├─> dbt: stg_ibge_* ──> int_socioeconomico_municipio ──> fct_socioeconomico_municipio / _uf
   └─> painel, aba 2 (src/dashboard/app.py) e scripts/correlacao_socioeconomica.py
```

O painel e o script de correlação leem as tabelas de origem, com as mesmas regras de per capita
dos modelos `fct_socioeconomico_*`, e não os modelos dbt. Fazer o painel ler da camada
semântica é tarefa da issue 1.

Resultados e interpretação em [`CORRELACOES.md`](../CORRELACOES.md).
