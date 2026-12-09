"""Preparação da matriz C5 de aptidão e vulnerabilidade elétrica."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from dashboard_caderno_3.config import RAIZ_PROJETO
from dashboard_caderno_3.util import (
    escrever_json,
    garantir_destino_interno,
    garantir_origem_interna,
    normalizar_codigo_ibge,
    registros_json,
    sha256_arquivo,
)

COLUNAS_COMUNS = [
    "territorio_desenvolvimento",
    "mapa",
    "d2_d3",
    "area_alta_km2",
    "area_alta_pct",
    "quadrante_area_alta",
]
COLUNAS_CORTES = ["mapa", "corte_d2_d3", "corte_area_alta_pct"]
QUADRANTES_ESPERADOS = {
    "Atração imediata",
    "Prioridade estratégica",
    "Prioridade social",
    "Baixa prioridade relativa",
}


def _fonte_configurada(
    configuracao: dict[str, Any],
    nivel: str,
) -> tuple[Path, str]:
    item = configuracao["aptidao_d2_d3"][nivel]
    arquivo = garantir_origem_interna(RAIZ_PROJETO / item["caminho"], RAIZ_PROJETO)
    if not arquivo.is_file():
        raise FileNotFoundError(f"Fonte da matriz C5 não encontrada: {arquivo}")

    hash_esperado = str(item["sha256"]).lower()
    hash_atual = sha256_arquivo(arquivo)
    if hash_atual != hash_esperado:
        raise ValueError(
            f"Hash SHA-256 divergente para a fonte da matriz C5: {arquivo}"
        )
    return arquivo, hash_atual


def _validar_colunas(dados: pd.DataFrame, esperadas: list[str], nome: str) -> None:
    ausentes = sorted(set(esperadas).difference(dados.columns))
    if ausentes:
        raise ValueError(f"Colunas ausentes em {nome}: {', '.join(ausentes)}")


def _ler_nivel(
    arquivo: Path,
    nivel: str,
    unidades_esperadas: int,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    dtype = {"codigo_ibge": "string"} if nivel == "municipios" else None
    dados = pd.read_excel(arquivo, sheet_name="dados", dtype=dtype)
    cortes = pd.read_excel(arquivo, sheet_name="cortes")

    coluna_unidade = (
        "codigo_ibge" if nivel == "municipios" else "territorio_desenvolvimento"
    )
    colunas_dados = (
        ["codigo_ibge", "municipio", *COLUNAS_COMUNS]
        if nivel == "municipios"
        else COLUNAS_COMUNS
    )
    _validar_colunas(dados, colunas_dados, f"dados/{nivel}")
    _validar_colunas(cortes, COLUNAS_CORTES, f"cortes/{nivel}")

    dados = dados[colunas_dados].copy()
    cortes = cortes[COLUNAS_CORTES].copy()
    if nivel == "municipios":
        dados["codigo_ibge"] = normalizar_codigo_ibge(dados["codigo_ibge"])
        if not dados["codigo_ibge"].str.fullmatch(r"\d{7}", na=False).all():
            raise ValueError("Há códigos IBGE inválidos na matriz C5 municipal.")

    numericas = ["d2_d3", "area_alta_km2", "area_alta_pct"]
    dados[numericas] = dados[numericas].apply(pd.to_numeric, errors="raise")
    cortes[["corte_d2_d3", "corte_area_alta_pct"]] = cortes[
        ["corte_d2_d3", "corte_area_alta_pct"]
    ].apply(pd.to_numeric, errors="raise")

    mapas = list(dict.fromkeys(dados["mapa"].astype(str)))
    if set(mapas) != set(cortes["mapa"].astype(str)):
        raise ValueError(f"Os mapas de dados e cortes não coincidem em {nivel}.")
    if cortes["mapa"].duplicated().any():
        raise ValueError(f"Há cortes duplicados por mapa em {nivel}.")
    if dados.duplicated([coluna_unidade, "mapa"]).any():
        raise ValueError(f"Há unidades e mapas duplicados em {nivel}.")
    if dados[coluna_unidade].nunique() != unidades_esperadas:
        raise ValueError(
            f"{nivel}: esperadas {unidades_esperadas} unidades; "
            f"encontradas {dados[coluna_unidade].nunique()}.",
        )
    if len(dados) != unidades_esperadas * len(mapas):
        raise ValueError(f"A cobertura por unidade e mapa está incompleta em {nivel}.")
    if dados[colunas_dados].isna().any().any():
        raise ValueError(f"Há valores ausentes nos campos publicáveis de {nivel}.")
    if not dados["d2_d3"].between(0, 100, inclusive="both").all():
        raise ValueError(f"Há valores de D2+D3 fora da escala 0–100 em {nivel}.")
    if not dados["area_alta_pct"].between(0, 100, inclusive="both").all():
        raise ValueError(f"Há percentuais de área fora da escala 0–100 em {nivel}.")
    if not dados["area_alta_km2"].ge(0).all():
        raise ValueError(f"Há áreas negativas em {nivel}.")
    if set(dados["quadrante_area_alta"].unique()) != QUADRANTES_ESPERADOS:
        raise ValueError(f"Quadrantes inesperados ou ausentes em {nivel}.")

    return (
        dados.sort_values([coluna_unidade, "mapa"]).reset_index(drop=True),
        cortes.sort_values("mapa").reset_index(drop=True),
    )


def _salvar_csv(dados: pd.DataFrame, nome: str) -> None:
    destino = garantir_destino_interno(
        RAIZ_PROJETO / "dados" / "preparados" / "aptidao" / f"{nome}.csv",
        RAIZ_PROJETO,
    )
    destino.parent.mkdir(parents=True, exist_ok=True)
    dados.to_csv(destino, index=False, encoding="utf-8-sig")


def preparar_aptidao_d2_d3(configuracao: dict[str, Any]) -> dict[str, Any]:
    """Valida as planilhas da matriz C5 e gera o JSON consumido pelo navegador."""
    arquivo_municipios, hash_municipios = _fonte_configurada(configuracao, "municipios")
    arquivo_territorios, hash_territorios = _fonte_configurada(
        configuracao, "territorios"
    )
    municipios, cortes_municipios = _ler_nivel(arquivo_municipios, "municipios", 224)
    territorios, cortes_territorios = _ler_nivel(arquivo_territorios, "territorios", 12)

    mapas = list(dict.fromkeys(municipios["mapa"].astype(str)))
    if set(mapas) != set(territorios["mapa"].astype(str)):
        raise ValueError("Os mapas das visões municipal e territorial não coincidem.")

    _salvar_csv(municipios, "municipios")
    _salvar_csv(territorios, "territorios")
    _salvar_csv(cortes_municipios, "cortes_municipios")
    _salvar_csv(cortes_territorios, "cortes_territorios")

    fontes = [
        {
            "nivel": "municipios",
            "arquivo": arquivo_municipios.name,
            "sha256": hash_municipios,
        },
        {
            "nivel": "territorios",
            "arquivo": arquivo_territorios.name,
            "sha256": hash_territorios,
        },
    ]
    publico = {
        "versao": str(configuracao["aptidao_d2_d3"]["versao"]),
        "mapas": mapas,
        "quadrantes": sorted(QUADRANTES_ESPERADOS),
        "municipios": registros_json(municipios),
        "territorios": registros_json(territorios),
        "cortes": {
            "municipios": registros_json(cortes_municipios),
            "territorios": registros_json(cortes_territorios),
        },
        "fontes": fontes,
    }
    destino_publico = RAIZ_PROJETO / "site" / "dados" / "aptidao" / "aptidao_d2_d3.json"
    escrever_json(destino_publico, publico, RAIZ_PROJETO)
    return {
        "versao": publico["versao"],
        "mapas": len(mapas),
        "linhas_municipios": len(municipios),
        "linhas_territorios": len(territorios),
        "zeros_municipios": int(municipios["area_alta_pct"].eq(0).sum()),
        "zeros_territorios": int(territorios["area_alta_pct"].eq(0).sum()),
        "fontes": fontes,
    }
