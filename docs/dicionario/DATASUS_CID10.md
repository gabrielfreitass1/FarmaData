# Dicionário de Dados — DATASUS / OMS: Catálogo CID-10

Documentação da base oficial da **Classificação Estatística Internacional de Doenças e Problemas Relacionados à Saúde — 10ª Revisão (CID-10)** utilizada para validar e enriquecer as prescrições de antimicrobianos do SNGPC.

---

## 1. Fonte pública e mecanismo de carga

- **Órgão responsável:** Organização Mundial da Saúde (OMS) / Ministério da Saúde — DATASUS.
- **Portal oficial de publicação:** `https://datasus.saude.gov.br/transferencia-de-arquivos/` (Tabelas auxiliares do SUS — `CID10CSV.ZIP`).
- **URLs consumidas na automação (`scripts/carregar_cid10.js`):** como o portal oficial do DATASUS distribui a tabela dentro de pacotes binários/ZIP sem rota HTTP REST direta por arquivo, o script consome um espelho público estático em GitHub contendo os dois CSVs oficiais extraídos sem alteração:
  - Subcategorias: `https://raw.githubusercontent.com/SidneyBissoli/cid10-br-mcp/master/data/CID-10-SUBCATEGORIAS.CSV`
  - Categorias: `https://raw.githubusercontent.com/SidneyBissoli/cid10-br-mcp/master/data/CID-10-CATEGORIAS.CSV`
- **Processo de carga:** `node scripts/carregar_cid10.js` lê ambos os CSVs (`latin1`, separador `;`), normaliza os códigos sem ponto em maiúsculas e gera o arquivo SQL idempotente `sql/05_carga_catalogo_cid10.sql` (`INSERT ... ON CONFLICT (codigo) DO NOTHING`), que tambem já vai montado no `docker-entrypoint-initdb.d` do PostgreSQL.
- **Volume carregado:** **14.233 códigos** únicos (categorias de 3 caracteres + subcategorias de 4 caracteres).

---

## 2. Layout dos CSVs originais do DATASUS

| Arquivo CSV | Coluna bruta | Descrição | Coluna de destino em `public.cid10` |
|---|---|---|---|
| `CID-10-SUBCATEGORIAS.CSV` | `SUBCAT` | Código de 4 caracteres sem ponto (ex.: `J069`) | `codigo` (e os 3 primeiros caracteres geram `categoria`) |
| `CID-10-SUBCATEGORIAS.CSV` | `CLASSIF` | Indicador de classificação cruzada (`+` / `*`) | Ignorada na carga |
| `CID-10-SUBCATEGORIAS.CSV` | `RESTRSEXO` | Restrição por sexo (`M`, `F` ou vazio) | `restricao_sexo` |
| `CID-10-SUBCATEGORIAS.CSV` | `CAUSAOBITO` | Pode ocasionar óbito (`N` ou vazio/S) | `causa_obito` |
| `CID-10-SUBCATEGORIAS.CSV` | `DESCRICAO` | Nome completo da subcategoria em português | `descricao` |
| `CID-10-SUBCATEGORIAS.CSV` | `DESCRABREV` | Nome abreviado (até 50 caracteres no padrão SUS) | `descricao_abreviada` |
| `CID-10-CATEGORIAS.CSV` | `CAT` | Código da categoria de 3 caracteres (ex.: `J06`) | `codigo` e `categoria` |
| `CID-10-CATEGORIAS.CSV` | `DESCRICAO` / `DESCRABREV` | Nome completo e abreviado da categoria | `descricao` / `descricao_abreviada` |

---

## 3. Tabela no PostgreSQL: `public.cid10` (`sql/05_cid10.sql`)

Grão: 1 linha por código CID-10 (categoria ou subcategoria — 14.233 linhas). PK: `codigo`. Índice secundário: `idx_cid10_categoria` em `(categoria)`.

| Coluna | Tipo | Descrição | Origem | Unidade | Nulos esperados |
|---|---|---|---|---|---|
| `codigo` | `VARCHAR(10)` | Código oficial CID-10 em maiúsculas e sem ponto (ex.: `A00`, `J069`, `U071`) — chave primária referenciada por `venda_medicamento.codigo_cid10` | `SUBCAT` (`CID-10-SUBCATEGORIAS.CSV`) e `CAT` (`CID-10-CATEGORIAS.CSV`) | código CID-10 | Não (0%) |
| `descricao` | `TEXT` | Descrição clínica completa em português do diagnóstico ou capítulo | `DESCRICAO` dos CSVs do DATASUS | — | Não (0%) |
| `descricao_abreviada` | `VARCHAR(120)` | Descrição resumida padronizada pelo DATASUS | `DESCRABREV` dos CSVs do DATASUS | — | Sim (raro; apenas caso ausente na tabela oficial) |
| `categoria` | `VARCHAR(4)` | Prefixo de 3 caracteres correspondente à categoria clínica (ex.: `J06` para `J069`), usado na agregação diagnóstica | `LEFT(SUBCAT, 3)` ou `CAT` em `carregar_cid10.js` | código CID-10 | Sim (apenas se código atípico sem categoria) |
| `restricao_sexo` | `CHAR(1)` | Sexo exclusivo ao qual a condição clínica se aplica (`'M'` ou `'F'`); nulo quando aplicável a ambos os sexos | `RESTRSEXO` de `CID-10-SUBCATEGORIAS.CSV` | código (`M`/`F`) | Sim (> 95% nulo: a grande maioria dos diagnósticos não tem restrição de sexo, e as categorias de 3 caracteres não trazem este campo) |
| `causa_obito` | `CHAR(1)` | Sinalizador do DATASUS indicando se a subcategoria pode ser causa básica de óbito (`'S'` ou `'N'`), convertido para booleano em `dbt_staging.stg_cid10` | `CAUSAOBITO` de `CID-10-SUBCATEGORIAS.CSV` | flag (`S`/`N`) | Sim (nulo nas linhas vindas de `CID-10-CATEGORIAS.CSV` e quando em branco no DATASUS) |
