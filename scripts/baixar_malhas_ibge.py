"""Baixa as malhas territoriais do IBGE usadas pelo mapa do painel (aba 2).

Fonte: API de Malhas do IBGE, v3 (servicodados.ibge.gov.br/api/docs/malhas?versao=3),
qualidade "minima". Grava em data/geo/, versionado no repositório, para o painel e o
GitHub Pages não dependerem da API no momento da exibição.

As coordenadas são arredondadas para 3 casas decimais (~100 m), o que reduz o arquivo
sem mudar o desenho na escala de um mapa do Brasil ou de um estado. Cada feição guarda
só `codarea` (código IBGE: 2 dígitos para UF, 7 para município), que é a chave de junção
com unidade_federativa.codigo_ibge e municipio.codigo_ibge.

Uso (só biblioteca padrão):
  make malhas
  python scripts/baixar_malhas_ibge.py
"""

import json
import os
import urllib.request

URL = ("https://servicodados.ibge.gov.br/api/v3/malhas/paises/BR"
       "?formato=application/vnd.geo%2Bjson&qualidade=minima&intrarregiao={nivel}")
SAIDA = os.path.join("data", "geo")
ARQUIVOS = {"UF": "br_uf.geojson", "municipio": "br_municipios.geojson"}


def arredondar(coords):
    if isinstance(coords[0], (int, float)):
        return [round(coords[0], 3), round(coords[1], 3)]
    return [arredondar(c) for c in coords]


def main():
    os.makedirs(SAIDA, exist_ok=True)
    for nivel, nome in ARQUIVOS.items():
        with urllib.request.urlopen(URL.format(nivel=nivel), timeout=300) as resp:
            malha = json.load(resp)
        feicoes = []
        for f in malha["features"]:
            codigo = str(f["properties"]["codarea"])
            geom = f["geometry"]
            feicoes.append({
                "type": "Feature",
                "id": codigo,
                "properties": {"codarea": codigo},
                "geometry": {"type": geom["type"], "coordinates": arredondar(geom["coordinates"])},
            })
        caminho = os.path.join(SAIDA, nome)
        with open(caminho, "w", encoding="utf-8") as arq:
            json.dump({"type": "FeatureCollection", "features": feicoes}, arq, separators=(",", ":"))
        print(f"[OK] {caminho}: {len(feicoes)} feições, {os.path.getsize(caminho) / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
