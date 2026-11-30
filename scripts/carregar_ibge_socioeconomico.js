// Etapa 8: Indicadores socioeconômicos por município e UF (IBGE/SIDRA)
// Uso: DATABASE_URL=postgres://... node scripts/carregar_ibge_socioeconomico.js
//
// Roda depois de carregar_ibge_populacao.js (precisa de municipio.codigo_ibge já preenchido).
//  1. PIB a preços correntes por município (tabela 5938, variável 37, mil R$) no ANO_RECORTE.
//     Se o IBGE ainda não publicou esse ano, usa o mais recente anterior e avisa no log.
//  2. Rendimento médio domiciliar per capita do Censo 2022 (tabela 10295, variável 13431, R$),
//     por município (N6) e por UF (N3). Sem filtro de classificação a API devolve o "Total"
//     de sexo, cor ou raça e grupo de idade, que é o valor que interessa.
//  3. Nível de instrução das pessoas de 25 anos ou mais, Censo 2022 (tabela 10061, variável
//     1002667 = %): % sem instrução ou com fundamental incompleto e % com superior completo.
// Idempotente: reexecutar atualiza os valores (ON CONFLICT DO UPDATE).

'use strict';

const https = require('https');
const { Client } = require('pg');

const ANO = parseInt(process.env.ANO_RECORTE || '2020', 10);
const ANO_RENDA = 2022;
const API = 'https://servicodados.ibge.gov.br/api/v3/agregados';
const PIB_TABELA = 5938;
const PIB_VARIAVEL = 37;
const RENDA_TABELA = 10295;
const RENDA_VARIAVEL = 13431;
const ESCOLARIDADE_TABELA = 10061;
const ESCOLARIDADE_VARIAVEL = 1002667;          // % do total de pessoas de 25 anos ou mais
const ESCOLARIDADE_IDADE = '58[108866]';        // grupo de idade: 25 anos ou mais
const SEM_INSTRUCAO = 9493;                     // sem instrução e fundamental incompleto
const SUPERIOR = 99713;                         // superior completo
const urlEscolaridade = (categoria, nivel = 'N6') =>
  `${API}/${ESCOLARIDADE_TABELA}/periodos/${ANO_RENDA}/variaveis/${ESCOLARIDADE_VARIAVEL}` +
  `?localidades=${nivel}[all]&classificacao=1568[${categoria}]|${ESCOLARIDADE_IDADE}`;

function buscarJSON(url) {
  return new Promise((resolve, reject) => {
    https.get(url, (res) => {
      if (res.statusCode !== 200) {
        res.resume();
        return reject(new Error(`HTTP ${res.statusCode} ao buscar ${url}`));
      }
      const chunks = [];
      res.on('data', (c) => chunks.push(c));
      res.on('end', () => {
        try {
          resolve(JSON.parse(Buffer.concat(chunks).toString('utf8')));
        } catch (err) {
          reject(err);
        }
      });
      res.on('error', reject);
    }).on('error', reject);
  });
}

// Converte a resposta do SIDRA em Map<código da localidade, valor>. Valores não numéricos
// ("-", "...", "X" para sigilo) são descartados.
function seriePorLocalidade(resposta, ano) {
  const serie = resposta?.[0]?.resultados?.[0]?.series || [];
  const valores = new Map();
  for (const s of serie) {
    const v = parseFloat(s.serie?.[String(ano)]);
    if (Number.isFinite(v)) valores.set(parseInt(s.localidade.id, 10), v);
  }
  return valores;
}

async function anoPibDisponivel() {
  const periodos = await buscarJSON(`${API}/${PIB_TABELA}/periodos`);
  const anos = periodos.map((p) => parseInt(p.id, 10)).filter((a) => a <= ANO);
  if (!anos.length) throw new Error(`Nenhum ano do PIB dos Municípios até ${ANO}`);
  const ano = Math.max(...anos);
  if (ano !== ANO) console.warn(`[AVISO] PIB ${ANO} ainda não publicado; usando ${ano}.`);
  return ano;
}

async function gravarPorMunicipio(client, tabela, coluna, linhas, ano) {
  let gravadas = 0;
  for (let i = 0; i < linhas.length; i += 2000) {
    const parte = linhas.slice(i, i + 2000);
    await client.query(
      `INSERT INTO ${tabela} (id_municipio, ano, ${coluna})
       SELECT id_municipio, $3, valor FROM unnest($1::int[], $2::numeric[]) AS v(id_municipio, valor)
       ON CONFLICT (id_municipio, ano) DO UPDATE SET ${coluna} = EXCLUDED.${coluna}`,
      [parte.map((p) => p[0]), parte.map((p) => p[1]), ano]
    );
    gravadas += parte.length;
  }
  return gravadas;
}

// Mais de um id_municipio pode ter o mesmo codigo_ibge (municípios duplicados na origem
// SNGPC): o Map por id_municipio garante uma linha por chave no mesmo INSERT.
function casarPorMunicipio(municipios, valoresPorCodigo) {
  const porId = new Map();
  for (const m of municipios) {
    const v = valoresPorCodigo.get(m.codigo_ibge);
    if (v !== undefined) porId.set(m.id_municipio, v);
  }
  return [...porId.entries()];
}

async function main() {
  const anoPib = await anoPibDisponivel();
  console.log(`===> Buscando PIB ${anoPib} e renda do Censo ${ANO_RENDA} (IBGE/SIDRA)...`);
  const [pibResp, rendaMunResp, rendaUfResp, semInstrResp, superiorResp, semInstrUfResp, superiorUfResp] = await Promise.all([
    buscarJSON(`${API}/${PIB_TABELA}/periodos/${anoPib}/variaveis/${PIB_VARIAVEL}?localidades=N6[all]`),
    buscarJSON(`${API}/${RENDA_TABELA}/periodos/${ANO_RENDA}/variaveis/${RENDA_VARIAVEL}?localidades=N6[all]`),
    buscarJSON(`${API}/${RENDA_TABELA}/periodos/${ANO_RENDA}/variaveis/${RENDA_VARIAVEL}?localidades=N3[all]`),
    buscarJSON(urlEscolaridade(SEM_INSTRUCAO)),
    buscarJSON(urlEscolaridade(SUPERIOR)),
    buscarJSON(urlEscolaridade(SEM_INSTRUCAO, 'N3')),
    buscarJSON(urlEscolaridade(SUPERIOR, 'N3'))
  ]);
  const pibPorCodigo = seriePorLocalidade(pibResp, anoPib);
  const rendaPorCodigo = seriePorLocalidade(rendaMunResp, ANO_RENDA);
  const rendaPorCodigoUf = seriePorLocalidade(rendaUfResp, ANO_RENDA);
  const semInstrPorCodigo = seriePorLocalidade(semInstrResp, ANO_RENDA);
  const superiorPorCodigo = seriePorLocalidade(superiorResp, ANO_RENDA);
  const semInstrPorCodigoUf = seriePorLocalidade(semInstrUfResp, ANO_RENDA);
  const superiorPorCodigoUf = seriePorLocalidade(superiorUfResp, ANO_RENDA);
  console.log(`[OK] IBGE: ${pibPorCodigo.size} municípios com PIB, ${rendaPorCodigo.size} com renda, ` +
    `${semInstrPorCodigo.size} com escolaridade, ${rendaPorCodigoUf.size} UFs com renda.`);

  const client = new Client({ connectionString: process.env.DATABASE_URL });
  await client.connect();
  try {
    const { rows: municipios } = await client.query(
      'SELECT id_municipio, codigo_ibge FROM municipio WHERE codigo_ibge IS NOT NULL'
    );
    if (!municipios.length) {
      throw new Error('municipio.codigo_ibge vazio: rode scripts/carregar_ibge_populacao.js antes deste script');
    }

    const pibRows = casarPorMunicipio(municipios, pibPorCodigo);
    const rendaRows = casarPorMunicipio(municipios, rendaPorCodigo);
    const nPib = await gravarPorMunicipio(client, 'ibge_pib_municipio', 'pib_mil_reais', pibRows, anoPib);
    const nRenda = await gravarPorMunicipio(client, 'ibge_renda_municipio', 'renda_media_per_capita', rendaRows, ANO_RENDA);
    console.log(`[OK] ${nPib} municípios com PIB e ${nRenda} com renda gravados.`);

    // Escolaridade: as duas categorias numa linha; só entra o município que tem as duas.
    const supPorId = new Map(casarPorMunicipio(municipios, superiorPorCodigo));
    const escRows = casarPorMunicipio(municipios, semInstrPorCodigo)
      .filter(([id]) => supPorId.has(id))
      .map(([id, semInstr]) => [id, semInstr, supPorId.get(id)]);
    for (let i = 0; i < escRows.length; i += 2000) {
      const parte = escRows.slice(i, i + 2000);
      await client.query(
        `INSERT INTO ibge_escolaridade_municipio (id_municipio, ano, pct_sem_instrucao, pct_superior)
         SELECT id_municipio, $4, sem, sup FROM unnest($1::int[], $2::numeric[], $3::numeric[]) AS v(id_municipio, sem, sup)
         ON CONFLICT (id_municipio, ano) DO UPDATE
           SET pct_sem_instrucao = EXCLUDED.pct_sem_instrucao, pct_superior = EXCLUDED.pct_superior`,
        [parte.map((p) => p[0]), parte.map((p) => p[1]), parte.map((p) => p[2]), ANO_RENDA]
      );
    }
    console.log(`[OK] ${escRows.length} municípios com escolaridade gravados.`);

    const { rows: ufs } = await client.query('SELECT sigla, codigo_ibge FROM unidade_federativa');
    const ufRows = ufs
      .filter((u) => rendaPorCodigoUf.has(u.codigo_ibge))
      .map((u) => [u.sigla, rendaPorCodigoUf.get(u.codigo_ibge)]);
    await client.query(
      `INSERT INTO ibge_renda_uf (sigla_uf, ano, renda_media_per_capita)
       SELECT sigla_uf, $3, valor FROM unnest($1::char(2)[], $2::numeric[]) AS v(sigla_uf, valor)
       ON CONFLICT (sigla_uf, ano) DO UPDATE SET renda_media_per_capita = EXCLUDED.renda_media_per_capita`,
      [ufRows.map((u) => u[0]), ufRows.map((u) => u[1]), ANO_RENDA]
    );
    console.log(`[OK] ${ufRows.length} UFs com renda gravadas.`);

    const escUf = ufs.filter((u) => semInstrPorCodigoUf.has(u.codigo_ibge) && superiorPorCodigoUf.has(u.codigo_ibge));
    await client.query(
      `INSERT INTO ibge_escolaridade_uf (sigla_uf, ano, pct_sem_instrucao, pct_superior)
       SELECT sigla_uf, $4, sem, sup FROM unnest($1::char(2)[], $2::numeric[], $3::numeric[]) AS v(sigla_uf, sem, sup)
       ON CONFLICT (sigla_uf, ano) DO UPDATE
         SET pct_sem_instrucao = EXCLUDED.pct_sem_instrucao, pct_superior = EXCLUDED.pct_superior`,
      [escUf.map((u) => u.sigla), escUf.map((u) => semInstrPorCodigoUf.get(u.codigo_ibge)),
        escUf.map((u) => superiorPorCodigoUf.get(u.codigo_ibge)), ANO_RENDA]
    );
    console.log(`[OK] ${escUf.length} UFs com escolaridade gravadas.`);

    // Cobertura: municípios que têm venda mas ficaram sem indicador (sem codigo_ibge
    // casado ou ausentes no IBGE). Ficam com per capita nulo nos marts, não somem.
    const { rows: [cob] } = await client.query(
      `SELECT count(*)                                         AS com_venda,
              count(*) FILTER (WHERE p.id_municipio IS NULL)    AS sem_pib,
              count(*) FILTER (WHERE r.id_municipio IS NULL)    AS sem_renda
       FROM municipio m
       LEFT JOIN ibge_pib_municipio p   ON p.id_municipio = m.id_municipio AND p.ano = $1
       LEFT JOIN ibge_renda_municipio r ON r.id_municipio = m.id_municipio AND r.ano = $2`,
      [anoPib, ANO_RENDA]
    );
    console.log(`[SUCESSO] Cobertura: ${cob.com_venda} municípios na base, ${cob.sem_pib} sem PIB, ${cob.sem_renda} sem renda.`);
  } finally {
    await client.end();
  }
}

main().catch((err) => {
  console.error('[ERRO CRÍTICO]:', err);
  process.exit(1);
});
