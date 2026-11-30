-- Etapa 9: Agregado dos controlados da Portaria 344 por município e classe (painel, aba 3)
-- Idempotente. Criada vazia no initdb (a fato ainda não existe) e preenchida por
-- `make agregados-painel`, que `make modelo-dimensional` chama ao final.
--
-- O SNGPC tem dois grupos: antimicrobianos (RDC 20/2011) e os controlados da Portaria 344/98
-- (psicotrópicos e afins). Esta view classifica o segundo grupo pelo princípio ativo, para a
-- aba "O que explica cada remédio" mostrar qual classe segue a renda e qual segue a idade e a
-- escolaridade (docs/CORRELACOES.md, seção 6).
--
-- Por que existe: classificar 20 milhões de vendas por expressão regular na hora levaria
-- minutos. A classificação roda sobre a tabela medicamento (poucos milhares de linhas) e a
-- fato só é agrupada. Resultado: ~5.000 municípios x 8 classes.
--
-- LGPD: só totais por município e classe; nenhuma linha de venda, idade, sexo ou CID.

CREATE MATERIALIZED VIEW IF NOT EXISTS agg_portaria344_municipio_classe AS
WITH classe AS MATERIALIZED (
    SELECT id_medicamento,
           CASE
             WHEN principio_ativo ~* '(CLONAZEPAM|ALPRAZOLAM|DIAZEPAM|BROMAZEPAM|LORAZEPAM|CLOBAZAM|FLUNITRAZEPAM|NITRAZEPAM|CLORDIAZEP|ESTAZOLAM|CLOXAZOLAM|FLURAZEPAM|MIDAZOLAM|ZOLPIDEM|ZOPICLONA)'
               THEN 'Calmantes e indutores do sono'
             WHEN principio_ativo ~* '(ESCITALOPRAM|CITALOPRAM|SERTRALINA|FLUOXETINA|PAROXETINA|VENLAFAXINA|DULOXETINA|AMITRIPTILINA|NORTRIPTILINA|BUPROPIONA|MIRTAZAPINA|TRAZODONA|CLOMIPRAMINA|IMIPRAMINA|FLUVOXAMINA|VORTIOXETINA|AGOMELATINA)'
               THEN 'Antidepressivos'
             WHEN principio_ativo ~* '(FENOBARBITAL|TOPIRAMATO|CARBAMAZEPINA|LAMOTRIGINA|VALPRO|OXCARBAZEPINA|GABAPENTINA|PREGABALINA|FENITO|LEVETIRACETAM|LÍTIO)'
               THEN 'Anticonvulsivantes e estabilizadores do humor'
             WHEN principio_ativo ~* '(RISPERIDONA|QUETIAPINA|OLANZAPINA|CLORPROMAZINA|HALOPERIDOL|PERICIAZINA|LEVOMEPROMAZINA|ARIPIPRAZOL|TIORIDAZINA|BIPERIDENO)'
               THEN 'Antipsicóticos'
             WHEN principio_ativo ~* '(CODEÍNA|CODEINA|TRAMADOL|MORFINA|OXICODONA|METADONA|FENTANIL)'
               THEN 'Opioides'
             WHEN principio_ativo ~* '(SIBUTRAMINA|METILFENIDATO|LISDEXANFETAMINA|ANFEPRAMONA|FEMPROPOREX|MAZINDOL)'
               THEN 'Emagrecedores e estimulantes'
             WHEN principio_ativo ~* '(MEMANTINA|DONEPEZILA|GALANTAMINA|RIVASTIGMINA)'
               THEN 'Remédios para demência'
             ELSE 'Outros controlados'
           END AS classe
    FROM medicamento
)
SELECT f.id_municipio, c.classe, count(*) AS vendas
FROM fato_venda_medicamento f
JOIN classe c ON c.id_medicamento = f.id_medicamento
WHERE NOT f.eh_antimicrobiano
GROUP BY 1, 2
WITH NO DATA;

COMMENT ON MATERIALIZED VIEW agg_portaria344_municipio_classe IS
  'Vendas dos controlados da Portaria 344 (não antimicrobianos) por município e classe, classificadas pelo princípio ativo (SNGPC). Agregado do painel, aba 3; atualizar com make agregados-painel';
