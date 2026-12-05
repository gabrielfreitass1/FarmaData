# Dicionário de Dados — IBGE População, Faixa Etária, Malhas e INMET

Documentação das bases demográficas e cartográficas do **IBGE** usadas para normalização per capita, pirâmide etária e mapas coropléticos (`sql/08`, `sql/10`, `data/geo/`), bem como da base histórica climática do **INMET** (`sql/09`, mantida como legado sem uso analítico desde a E4).

> Os indicadores socioeconômicos do IBGE (PIB municipal 5938, renda domiciliar 10295 e escolaridade 10061) estão documentados em [IBGE_SOCIOECONOMICO.md](IBGE_SOCIOECONOMICO.md).

---

## 1. Fontes públicas e scripts de carga

| Base | Tabela / Endpoint | URL exata consumida | Script | Destino |
|---|---|---|---|---|
| Cadastro oficial de municípios | API Localidades v1 | `https://servicodados.ibge.gov.br/api/v1/localidades/municipios` | `scripts/carregar_ibge_populacao.js` | `public.municipio.codigo_ibge` |
| Estimativas de População | SIDRA **6579**, variável **9324** | `https://servicodados.ibge.gov.br/api/v3/agregados/6579/periodos/{ANO}/variaveis/9324?localidades=N6[all]` | `scripts/carregar_ibge_populacao.js` | `public.ibge_populacao_municipio` |
| População residente por idade | SIDRA **9514** (Censo 2022), variável **93**, classif. **287** | `https://servicodados.ibge.gov.br/api/v3/agregados/9514/periodos/2022/variaveis/93?localidades=N6[all]&classificacao=287[{id_faixa}]` | `scripts/carregar_ibge_faixa_etaria.js` | `public.ibge_populacao_faixa_etaria_municipio` |
| Malhas territoriais do Brasil | API Malhas v3 (GeoJSON) | `https://servicodados.ibge.gov.br/api/v3/malhas/paises/BR?formato=application/vnd.geo+json&qualidade=minima&intrarregiao=UF` (e `=municipio`) | `scripts/baixar_malhas_ibge.py` | `data/geo/br_uf.geojson`, `data/geo/br_municipios.geojson` |
| Dados meteorológicos históricos *(legado)* | INMET — ZIP anual por estação | `https://portal.inmet.gov.br/uploads/dadoshistoricos/{ANO}.zip` | `scripts/carregar_inmet.js` | `public.clima_mensal_uf` |

- **Regra de casamento territorial (`codigo_ibge`):** `carregar_ibge_populacao.js` remove acentos, converte para maiúsculas e casa `(nome_municipio, sigla_uf)` do SNGPC contra a API oficial de localidades do IBGE. Na carga completa de 2020, **5.040 de 5.088 municípios com venda (99,1%)** receberam `codigo_ibge`; os 48 restantes (grafia divergente na origem da Anvisa) ficam com `codigo_ibge IS NULL` e sem linhas nas tabelas `ibge_*`.

---

## 2. Tabelas no PostgreSQL (`schema public`)

### `ibge_populacao_municipio` (`sql/08_ibge_populacao_municipio.sql`)
Grão: município × ano (5.040 municípios casados em 2020). PK: `(id_municipio, ano)`; FK: `id_municipio` → `municipio(id_municipio)`.

| Coluna | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|
| `id_municipio` | `INT` | Identificador interno do município (FK `municipio.id_municipio`) | Casamento por `municipio.codigo_ibge` em `carregar_ibge_populacao.js` | identificador | Não (0% na tabela; os 48 municípios sem `codigo_ibge` não geram linha, resultando em ~0,9% de nulos em `LEFT JOIN`) |
| `ano` | `INT` | Ano de referência da estimativa populacional (`CHECK BETWEEN 2000 AND 2100`) | Parâmetro `ANO_RECORTE` consultado no SIDRA 6579 | ano | Não (0%) |
| `populacao` | `INT` | População residente estimada pelo IBGE (`CHECK >= 0`), denominador oficial das métricas por 1.000 e por 100.000 habitantes | SIDRA tabela 6579, variável 9324 | habitantes | Não (0%) |

### `ibge_populacao_faixa_etaria_municipio` (`sql/10_ibge_populacao_faixa_etaria_municipio.sql`)
Grão: município × ano × faixa etária quinquenal (21 faixas por município no Censo 2022). PK: `(id_municipio, ano, faixa_etaria)`; FK: `id_municipio` → `municipio(id_municipio)`.

| Coluna | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|
| `id_municipio` | `INT` | Identificador interno do município (FK `municipio.id_municipio`) | Casamento por `municipio.codigo_ibge` em `carregar_ibge_faixa_etaria.js` | identificador | Não (0%) |
| `ano` | `INT` | Ano do Censo Demográfico de referência (fixo `2022`, `CHECK BETWEEN 2000 AND 2100`) | SIDRA tabela 9514, período `2022` | ano | Não (0%) |
| `faixa_etaria` | `TEXT` | Rótulo oficial da faixa etária quinquenal do IBGE (`0 a 4 anos`, `5 a 9 anos`, …, `95 a 99 anos`, `100 anos ou mais`) | SIDRA tabela 9514, classificação 287 | faixa de anos | Não (0%) |
| `populacao` | `INT` | População residente do município naquela faixa etária (`CHECK >= 0`) | SIDRA tabela 9514, variável 93 | habitantes | Não (0% na tabela; faixas suprimidas pelo IBGE com `'X'` ou `'..'` por sigilo estatístico em municípios muito pequenos são omitidas pelo loader) |

### `clima_mensal_uf` (`sql/09_clima_mensal_uf.sql`) — *Legado sem uso desde a E4*
Grão: UF × mês (`id_periodo`). PK: `(sigla_uf, id_periodo)`.

> **Status na E4:** Retirada do painel e dos modelos analíticos do dbt após a medição comprovar que a correlação temperatura × antimicrobianos em 2020 refutava a hipótese sazonal ([CORRELACOES.md](../CORRELACOES.md)). Permanece no banco e no staging `stg_clima_mensal_uf` apenas para manter a reprodutibilidade histórica das entregas E2/E3.

| Coluna | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|
| `sigla_uf` | `CHAR(2)` | Sigla da UF lida do cabeçalho dos CSVs das estações meteorológicas | Cabeçalho `UF:` dos CSVs no ZIP anual do INMET | código UF | Não (0%) |
| `id_periodo` | `INT` | Mês de medição no formato `AAAAMM`, FK `periodo(id_periodo)` | Coluna de data das medições horárias agregada ao mês (`carregar_inmet.js`) | AAAAMM | Não (0%) |
| `temp_media_c` | `NUMERIC(5,2)` | Temperatura média simples entre as médias mensais das estações da UF com leitura válida | Coluna de temperatura do bulbo seco (INMET) | °C | Sim (raro; ocorre apenas se nenhuma estação da UF teve leitura válida de temperatura no mês) |
| `precipitacao_media_mm` | `NUMERIC(10,2)` | Precipitação acumulada mensal média entre as estações da UF | Coluna de precipitação total horária somada no mês (INMET) | mm | Sim (raro; se nenhuma estação reportou chuva válida no mês) |
| `qtd_estacoes` | `SMALLINT` | Número de estações automáticas da UF que entraram no cálculo do mês (`CHECK >= 0`) | Contagem de arquivos válidos por UF/mês em `carregar_inmet.js` | estações | Não (0%) |

---

## 3. Arquivos cartográficos versionados (`data/geo/`)

Carregados por `scripts/baixar_malhas_ibge.py` (`make malhas`) e lidos por `src/dashboard/queries.py` (`carregar_malha_geojson`), que ajusta em memória a orientação dos anéis externos (RFC 7946 anti-horário → horário esperado pelo Plotly).

| Arquivo | Coluna / Propriedade | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|---|
| `data/geo/br_uf.geojson` | `properties.codarea` + `geometry` | `string` (2 dígitos) + `Polygon`/`MultiPolygon` | Código IBGE e polígono de cada uma das 27 UFs (casado com `unidade_federativa.codigo_ibge`) | API Malhas v3 (`intrarregiao=UF`) | código IBGE / graus WGS84 | Não (0%) |
| `data/geo/br_municipios.geojson` | `properties.codarea` + `geometry` | `string` (7 dígitos) + `Polygon`/`MultiPolygon` | Código IBGE e polígono de cada um dos 5.570 municípios (casado com `municipio.codigo_ibge`) | API Malhas v3 (`intrarregiao=municipio`) | código IBGE / graus WGS84 | Não (0%) |
