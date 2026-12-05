#!/usr/bin/env python3
"""Valida cobertura de 100% das descrições e exposures no manifest.json e catalog.json do dbt."""
from __future__ import annotations

import json
import pathlib
import sys


def main() -> int:
    target = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "target")
    manifest = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
    catalog = json.loads((target / "catalog.json").read_text(encoding="utf-8"))

    erros: list[str] = []

    # 1. Modelos (staging, intermediate, marts)
    modelos = {
        k: v
        for k, v in manifest.get("nodes", {}).items()
        if v.get("resource_type") == "model" and v.get("package_name") == "farmadata"
    }
    total_cols_modelos = 0
    for node_id, node in sorted(modelos.items()):
        nome = node["name"]
        if not (node.get("description") or "").strip():
            erros.append(f"Modelo sem description: {nome}")
        cols_manifest = node.get("columns", {})
        cols_catalog = catalog.get("nodes", {}).get(node_id, {}).get("columns", {})
        nomes_colunas = sorted(set(cols_manifest.keys()) | set(cols_catalog.keys()))
        if not nomes_colunas:
            erros.append(f"Modelo sem colunas catalogadas: {nome}")
        for col in nomes_colunas:
            total_cols_modelos += 1
            desc = (cols_manifest.get(col, {}).get("description") or "").strip()
            if not desc:
                erros.append(f"Coluna sem description em modelo {nome}.{col}")

    # 2. Sources (farmadata, farmadata_sql_dimensional, farmadata_lgpd_painel)
    sources = {
        k: v
        for k, v in manifest.get("sources", {}).items()
        if v.get("package_name") == "farmadata"
    }
    total_cols_sources = 0
    for src_id, src in sorted(sources.items()):
        rotulo = f"{src['source_name']}.{src['name']}"
        if not (src.get("description") or "").strip():
            erros.append(f"Source sem description: {rotulo}")
        cols_manifest = src.get("columns", {})
        cols_catalog = catalog.get("sources", {}).get(src_id, {}).get("columns", {})
        nomes_colunas = sorted(set(cols_manifest.keys()) | set(cols_catalog.keys()))
        if not nomes_colunas:
            erros.append(f"Source sem colunas catalogadas: {rotulo}")
        for col in nomes_colunas:
            total_cols_sources += 1
            desc = (cols_manifest.get(col, {}).get("description") or "").strip()
            if not desc:
                erros.append(f"Coluna sem description em source {rotulo}.{col}")

    # 3. Exposures obrigatórias da Issue #46
    exposures = {
        v["name"]: v
        for v in manifest.get("exposures", {}).values()
        if v.get("package_name") == "farmadata"
    }
    obrigatorias = {"painel_streamlit", "painel_github_pages", "etl_reverso_vigilancia"}
    faltantes = obrigatorias - set(exposures.keys())
    if faltantes:
        erros.append(f"Exposures obrigatórias ausentes: {sorted(faltantes)}")
    for nome_exp, exp in sorted(exposures.items()):
        if not (exp.get("description") or "").strip():
            erros.append(f"Exposure sem description: {nome_exp}")
        deps = exp.get("depends_on", {}).get("nodes", [])
        if not deps:
            erros.append(f"Exposure sem depends_on: {nome_exp}")

    print(f"Modelos dbt documentados: {len(modelos)} ({total_cols_modelos} colunas)")
    print(f"Sources dbt documentados: {len(sources)} ({total_cols_sources} colunas)")
    print(f"Exposures declaradas:     {len(exposures)} ({', '.join(sorted(exposures))})")
    for nome_exp, exp in sorted(exposures.items()):
        deps = exp.get("depends_on", {}).get("nodes", [])
        print(f"  - {nome_exp} [{exp.get('type')}]: {len(deps)} dependências")

    if erros:
        print("\nFALHAS ENCONTRADAS:")
        for e in erros:
            print(f"  ✗ {e}")
        return 1

    print("✓ 100% dos modelos, sources, colunas e exposures estão descritos e catalogados sem erros.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
