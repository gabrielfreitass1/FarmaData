"""Correlação da dispensação per capita com PIB e renda (Issue 2 da E4).

Pergunta: o que explica a diferença de dispensação per capita entre municípios e entre
estados? A hipótese da E3 (temperatura, INMET) é recalculada aqui só como base de
comparação; as variáveis novas são PIB per capita (IBGE, tabela 5938) e renda
domiciliar per capita (Censo 2022, tabela 10295).

Mede Pearson e Spearman em três níveis:
  1. município (com e sem o corte de população do painel, POP_MIN_PER_CAPITA);
  2. UF (27 pontos; per capita = soma/soma, a mesma regra de fct_socioeconomico_uf);
  3. dentro de cada UF (Spearman por estado).

Seção 5: saneamento (Censo 2022, tabelas 6805 e 6803), lido direto da API do IBGE sem
gravar no banco, para testar se explica a dispensação além da renda (correlação parcial).

Lê o star schema (fato_venda_medicamento + dim_municipio), como o painel, numa única
varredura agregada por município e mês. As regras de per capita são as mesmas dos
modelos dbt fct_socioeconomico_municipio e fct_socioeconomico_uf.

Pré-requisitos: make modelo-dimensional e make carga-socioeconomico.

Uso:
  make correlacao
  python scripts/correlacao_socioeconomica.py
"""

import io
import json
import math
import os
import urllib.request
from datetime import datetime

import pandas as pd
from sqlalchemy import create_engine, text

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql+psycopg2://postgres:postgres@localhost:5432/farmadata"
)
for prefixo in ("postgresql://", "postgres://"):
    if DATABASE_URL.startswith(prefixo):
        DATABASE_URL = DATABASE_URL.replace(prefixo, "postgresql+psycopg2://", 1)

ANO_RECORTE = int(os.environ.get("ANO_RECORTE", "2020"))
POP_MIN_PER_CAPITA = 30000  # mesmo corte do painel (src/dashboard/app.py)
MIN_MUNICIPIOS_UF = 10      # abaixo disso o Spearman dentro da UF não é reportado
SAIDA = os.path.join("docs", "evidencias", "correlacao_socioeconomica.txt")

SQL_VENDAS = """
SELECT m.id_municipio, f.id_periodo,
       COUNT(*)                                    AS dispensacoes,
       COUNT(*) FILTER (WHERE f.eh_antimicrobiano) AS antimicrobianos
FROM fato_venda_medicamento f
JOIN dim_municipio m ON m.sk_municipio = f.sk_municipio
GROUP BY m.id_municipio, f.id_periodo
"""

SQL_MUNICIPIOS = """
SELECT mu.id_municipio, mu.codigo_ibge, mu.sigla_uf, uf.regiao,
       pop.populacao, pib.pib_mil_reais, r.renda_media_per_capita,
       idade.pct_60_mais
FROM municipio mu
JOIN unidade_federativa uf ON uf.sigla = mu.sigla_uf
LEFT JOIN ibge_populacao_municipio pop ON pop.id_municipio = mu.id_municipio AND pop.ano = :ano
LEFT JOIN ibge_pib_municipio pib       ON pib.id_municipio = mu.id_municipio AND pib.ano = :ano
LEFT JOIN ibge_renda_municipio r       ON r.id_municipio = mu.id_municipio
       AND r.ano = (SELECT max(ano) FROM ibge_renda_municipio)
LEFT JOIN (
    SELECT id_municipio,
           100.0 * SUM(populacao) FILTER (WHERE split_part(faixa_etaria, ' ', 1)::int >= 60)
                 / NULLIF(SUM(populacao), 0) AS pct_60_mais
    FROM ibge_populacao_faixa_etaria_municipio GROUP BY id_municipio
) idade ON idade.id_municipio = mu.id_municipio
"""

SQL_RENDA_UF = """
SELECT sigla_uf, renda_media_per_capita AS renda_uf
FROM ibge_renda_uf WHERE ano = (SELECT max(ano) FROM ibge_renda_uf)
"""

SQL_CLIMA = "SELECT sigla_uf, id_periodo, temp_media_c FROM clima_mensal_uf"

# Saneamento, Censo 2022 (variável 1000381 = % de domicílios). Lido da API, não do banco:
# o teste mostrou que acrescenta pouco à renda, então não virou tabela (docs/CORRELACOES.md).
API_SIDRA = "https://servicodados.ibge.gov.br/api/v3/agregados"
SANEAMENTO = {
    # 46290 = rede geral, rede pluvial ou fossa ligada à rede; 72144 = ligado à rede e a usa
    "pct_esgoto": ("% domicílios com esgoto ligado à rede", 6805, 11558, 46290),
    "pct_agua": ("% domicílios ligados à rede geral de água", 6803, 1821, 72144),
}
MIN_VENDAS_POR_MIL = 10.0  # mesmo corte de dado suspeito do painel (src/dashboard/app.py)

ALVOS = {
    "disp_mil": "Dispensações / 1.000 hab",
    "anti_mil": "Antimicrobianos / 1.000 hab",
}
EXPLICATIVAS = {
    "pib_pc": "PIB per capita",
    "renda_pc": "Renda domiciliar per capita",
    "log_pop": "População (log)",
    "pct_60_mais": "% população 60+",
}


def spearman(x, y):
    # Spearman = Pearson dos postos; evita depender do scipy.
    return x.rank().corr(y.rank())


def forca(r):
    if r is None or math.isnan(r):
        return "sem dados"
    a = abs(r)
    # Régua de Evans (1996): >= 0,8 muito forte; >= 0,6 forte; >= 0,4 moderada; >= 0,2 fraca.
    nivel = ("muito forte" if a >= 0.8 else "forte" if a >= 0.6 else "moderada" if a >= 0.4
             else "fraca" if a >= 0.2 else "muito fraca")
    return f"{nivel} {'positiva' if r > 0 else 'negativa'}"


def spearman_parcial(df, y, x, z):
    """Spearman de y com x descontando z: correlação dos resíduos dos postos regredidos em z."""
    r = df[[y, x, z]].dropna().rank()
    if len(r) < 4:
        return float("nan")

    def residuo(c):
        b = r[c].cov(r[z]) / r[z].var()
        return r[c] - (r[c].mean() + b * (r[z] - r[z].mean()))

    return residuo(y).corr(residuo(x))


def baixar_saneamento(tabela, classificacao, categoria):
    url = (f"{API_SIDRA}/{tabela}/periodos/2022/variaveis/1000381?localidades=N6[all]"
           f"&classificacao={classificacao}[{categoria}]")
    with urllib.request.urlopen(url, timeout=300) as resp:
        dados = json.loads(resp.read())
    valores = {}
    for serie in dados[0]["resultados"][0]["series"]:
        v = serie["serie"].get("2022")
        if v not in (None, "-", "..", "...", "X"):
            valores[int(serie["localidade"]["id"])] = float(v)
    return pd.Series(valores, dtype=float)


def tabela_correlacoes(df, explicativas):
    linhas = []
    for alvo, nome_alvo in ALVOS.items():
        for col, nome in explicativas.items():
            par = df[[alvo, col]].dropna()
            if len(par) < 3:
                continue
            p = par[alvo].corr(par[col])
            s = spearman(par[alvo], par[col])
            linhas.append((nome_alvo, nome, len(par), p, s, forca(s)))
    return pd.DataFrame(linhas, columns=["alvo", "variável", "n", "pearson", "spearman", "leitura (spearman)"])


def main():
    out = io.StringIO()

    def emitir(texto=""):
        print(texto)
        out.write(texto + "\n")

    engine = create_engine(DATABASE_URL)
    with engine.connect() as conn:
        vendas = pd.read_sql(text(SQL_VENDAS), conn)
        mun = pd.read_sql(text(SQL_MUNICIPIOS), conn, params={"ano": ANO_RECORTE})
        renda_uf = pd.read_sql(text(SQL_RENDA_UF), conn)
        clima = pd.read_sql(text(SQL_CLIMA), conn)

    if vendas.empty:
        raise SystemExit("fato_venda_medicamento vazia: rode make modelo-dimensional antes.")
    if mun["pib_mil_reais"].notna().sum() == 0:
        raise SystemExit("ibge_pib_municipio vazia: rode make carga-socioeconomico antes.")

    emitir(f"=== Correlação socioeconômica — {datetime.now().astimezone().isoformat(timespec='seconds')} ===")
    emitir(f"Ano de recorte das vendas: {ANO_RECORTE}; renda: Censo 2022; PIB: {ANO_RECORTE}.")
    emitir("Spearman = correlação de postos (robusta a valores extremos); Pearson = linear nos valores brutos.")
    emitir("Leitura por |r| (Evans, 1996): >= 0,8 muito forte; >= 0,6 forte; >= 0,4 moderada; "
           ">= 0,2 fraca; abaixo disso muito fraca.")

    # ---------------- Nível 1: município ----------------
    ano = vendas.groupby("id_municipio", as_index=False)[["dispensacoes", "antimicrobianos"]].sum()
    df = mun.merge(ano, on="id_municipio", how="inner")
    df = df[df["populacao"].fillna(0) > 0].copy()
    df["disp_mil"] = df["dispensacoes"] * 1000 / df["populacao"]
    df["anti_mil"] = df["antimicrobianos"] * 1000 / df["populacao"]
    df["pib_pc"] = df["pib_mil_reais"] * 1000 / df["populacao"]
    df["renda_pc"] = df["renda_media_per_capita"].astype(float)
    df["log_pop"] = df["populacao"].apply(math.log10)
    df["pct_60_mais"] = df["pct_60_mais"].astype(float)

    emitir()
    emitir(f"[1] Município — todos com população (n={len(df)})")
    emitir(tabela_correlacoes(df, EXPLICATIVAS).round(3).to_string(index=False))

    grandes = df[df["populacao"] > POP_MIN_PER_CAPITA]
    emitir()
    emitir(f"[1b] Município — só população > {POP_MIN_PER_CAPITA:,} (n={len(grandes)}), mesmo corte do painel".replace(",", "."))
    emitir(tabela_correlacoes(grandes, EXPLICATIVAS).round(3).to_string(index=False))

    # ---------------- Nível 2: UF (soma/soma) ----------------
    df["pib_reais"] = df["pib_mil_reais"] * 1000
    df["pop_com_pib"] = df["populacao"].where(df["pib_reais"].notna(), 0)
    uf = df.groupby(["sigla_uf", "regiao"], as_index=False).agg(
        dispensacoes=("dispensacoes", "sum"),
        antimicrobianos=("antimicrobianos", "sum"),
        populacao=("populacao", "sum"),
        pib_reais=("pib_reais", "sum"),
        pop_com_pib=("pop_com_pib", "sum"),
    )
    uf["disp_mil"] = uf["dispensacoes"] * 1000 / uf["populacao"]
    uf["anti_mil"] = uf["antimicrobianos"] * 1000 / uf["populacao"]
    uf["pib_pc"] = uf["pib_reais"] / uf["pop_com_pib"]
    uf = uf.merge(renda_uf, on="sigla_uf", how="left")
    uf["renda_pc"] = uf["renda_uf"].astype(float)

    emitir()
    emitir(f"[2] UF — per capita por soma/soma (n={len(uf)}; amostra pequena, ler com cautela)")
    emitir(tabela_correlacoes(uf, {"pib_pc": "PIB per capita", "renda_pc": "Renda domiciliar per capita"})
           .round(3).to_string(index=False))
    emitir()
    emitir("Ranking das UFs por dispensações / 1.000 hab:")
    rank = uf.sort_values("disp_mil", ascending=False)[["sigla_uf", "regiao", "disp_mil", "pib_pc", "renda_pc"]]
    emitir(rank.round(1).to_string(index=False))

    # ---------------- Nível 3: dentro de cada UF ----------------
    emitir()
    emitir(f"[3] Dentro de cada UF — Spearman com dispensações / 1.000 hab (UFs com >= {MIN_MUNICIPIOS_UF} municípios)")
    linhas = []
    for sigla, g in df.groupby("sigla_uf"):
        if len(g) < MIN_MUNICIPIOS_UF:
            continue
        linhas.append((sigla, len(g),
                       spearman(g["disp_mil"], g["renda_pc"]),
                       spearman(g["disp_mil"], g["pib_pc"])))
    dentro = pd.DataFrame(linhas, columns=["uf", "n", "spearman_renda", "spearman_pib"]).sort_values("spearman_renda", ascending=False)
    emitir(dentro.round(3).to_string(index=False))
    if not dentro.empty:
        positivas = (dentro["spearman_renda"] > 0).sum()
        emitir(f"Renda: correlação positiva em {positivas} de {len(dentro)} UFs; "
               f"mediana {dentro['spearman_renda'].median():.3f}.")

    # ---------------- Base de comparação: temperatura (E3) ----------------
    emitir()
    emitir("[4] Base de comparação — hipótese da E3 (temperatura × antimicrobianos)")
    if clima.empty:
        emitir("clima_mensal_uf vazia: comparação não medida.")
    else:
        mensal = vendas.merge(mun[["id_municipio", "sigla_uf"]], on="id_municipio")
        uf_mes = mensal.groupby(["sigla_uf", "id_periodo"], as_index=False)["antimicrobianos"].sum()
        # População fixa da UF (todos os municípios), igual em todos os meses: somar só os
        # municípios com venda no mês faria o denominador oscilar de um mês para o outro.
        pop_uf = mun.groupby("sigla_uf")["populacao"].sum().rename("populacao")
        uf_mes = uf_mes.merge(pop_uf, on="sigla_uf")
        uf_mes["anti_mil"] = uf_mes["antimicrobianos"] * 1000 / uf_mes["populacao"]
        uf_mes = uf_mes.merge(clima, on=["sigla_uf", "id_periodo"]).dropna()
        nacional = uf_mes.groupby("id_periodo").agg(antimicrobianos=("antimicrobianos", "sum"),
                                                    temp=("temp_media_c", "mean"))
        r_nac = spearman(nacional["temp"], nacional["antimicrobianos"])
        # Dentro de cada UF ao longo dos meses: isola a sazonalidade da diferença entre estados.
        r_uf = [spearman(g["temp_media_c"], g["anti_mil"]) for _, g in uf_mes.groupby("sigla_uf") if len(g) >= 6]
        emitir(f"Nacional, 12 meses (o que o painel da E3 mostrava): Spearman {r_nac:.3f} ({forca(r_nac)})")
        if r_uf:
            mediana = pd.Series(r_uf).median()
            emitir(f"Dentro de cada UF ao longo dos meses: mediana do Spearman {mediana:.3f} ({forca(mediana)}), {len(r_uf)} UFs")

    # ---------------- Saneamento: explica além da renda? ----------------
    emitir()
    emitir("[5] Saneamento (Censo 2022) — explica a dispensação além da renda?")
    emitir(f"Exclui municípios com menos de {MIN_VENDAS_POR_MIL:.0f} dispensações / 1.000 hab "
           "(dado suspeito, como no painel).")
    try:
        for col, (_, tabela, classif, categ) in SANEAMENTO.items():
            df[col] = df["codigo_ibge"].map(baixar_saneamento(tabela, classif, categ))
    except Exception as erro:  # sem rede: o resto da evidência continua valendo
        emitir(f"API do IBGE indisponível ({erro}); seção não medida.")
    else:
        base = df[df["disp_mil"] >= MIN_VENDAS_POR_MIL]
        recortes = [("todos", base),
                    (f"população > {POP_MIN_PER_CAPITA:,}".replace(",", "."),
                     base[base["populacao"] > POP_MIN_PER_CAPITA])]
        for nome_recorte, g in recortes:
            emitir()
            emitir(f"Recorte: {nome_recorte} (municípios com esgoto: {g['pct_esgoto'].notna().sum()})")
            linhas = []
            for col, (nome, *_) in SANEAMENTO.items():
                for alvo, nome_alvo in ALVOS.items():
                    par = g[[alvo, col]].dropna()
                    linhas.append((nome_alvo, nome, len(par),
                                   spearman(g[col], g["renda_pc"]),
                                   spearman(par[alvo], par[col]),
                                   spearman_parcial(g, alvo, col, "renda_pc")))
            emitir(pd.DataFrame(linhas, columns=["alvo", "variável", "n", "spearman_com_renda",
                                                 "spearman", "descontando_renda"])
                   .round(3).to_string(index=False))
            for alvo, nome_alvo in ALVOS.items():
                emitir(f"Renda x {nome_alvo}: Spearman {spearman(g[alvo], g['renda_pc']):.3f}; "
                       f"descontando o esgoto {spearman_parcial(g, alvo, 'renda_pc', 'pct_esgoto'):.3f}")
        emitir()
        emitir(f"Mediana de domicílios com esgoto ligado à rede: {df['pct_esgoto'].median():.1f}%; "
               f"água da rede: {df['pct_agua'].median():.1f}%.")

    os.makedirs(os.path.dirname(SAIDA), exist_ok=True)
    with open(SAIDA, "w", encoding="utf-8") as f:
        f.write(out.getvalue())
    print(f"\nEvidência gravada em {SAIDA}")


if __name__ == "__main__":
    main()
