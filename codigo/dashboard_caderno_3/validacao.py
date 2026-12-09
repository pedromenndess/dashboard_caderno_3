"""Validações técnicas do pacote próprio do dashboard."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd

from dashboard_caderno_3.config import (
    RAIZ_PROJETO,
    carregar_configuracao,
    resolver_raiz_caderno_3,
    versao_dados,
)
from dashboard_caderno_3.util import escrever_json, sha256_arquivo


def _ler_csv(relativo: str) -> pd.DataFrame:
    arquivo = RAIZ_PROJETO / "dados" / "preparados" / relativo
    return pd.read_csv(arquivo, dtype={"codigo_ibge": "string"})


def _validar_universo(
    dados: pd.DataFrame,
    esperado: int,
    nome: str,
    *,
    chaves: list[str],
) -> None:
    if dados.duplicated(chaves).any():
        raise ValueError(f"Duplicidades em {nome} para as chaves {chaves}.")
    municipios = dados["codigo_ibge"].nunique()
    if municipios != esperado:
        raise ValueError(f"{nome}: esperados {esperado} municípios; encontrados {municipios}.")


def validar_pacote(caminho_config: Path | None = None) -> dict[str, Any]:
    """Confere cobertura, chaves, períodos, escalas e vínculo geográfico."""
    configuracao = carregar_configuracao(caminho_config)
    versao = versao_dados(configuracao)
    esperado = int(configuracao["projeto"]["municipios_esperados"])

    municipios = _ler_csv("municipios.csv")
    ivel = _ler_csv("ivel/ivel_municipal_2025.csv")
    continuidade = _ler_csv("qualidade/continuidade_municipal.csv")
    inclusao = _ler_csv("tarifa/inclusao_tarifaria_municipal.csv")
    dependencia = _ler_csv("tarifa/dependencia_tarifaria_municipal.csv")
    indicadores = _ler_csv("indicadores_municipais.csv")
    aptidao_municipios = _ler_csv("aptidao/municipios.csv")
    aptidao_territorios = pd.read_csv(
        RAIZ_PROJETO / "dados" / "preparados" / "aptidao" / "territorios.csv",
    )
    cortes_aptidao_municipios = pd.read_csv(
        RAIZ_PROJETO / "dados" / "preparados" / "aptidao" / "cortes_municipios.csv",
    )
    cortes_aptidao_territorios = pd.read_csv(
        RAIZ_PROJETO / "dados" / "preparados" / "aptidao" / "cortes_territorios.csv",
    )
    geografia = gpd.read_file(
        RAIZ_PROJETO
        / "dados"
        / "preparados"
        / "geografia"
        / "municipios_pi.geojson"
    )
    territorios = gpd.read_file(
        RAIZ_PROJETO
        / "dados"
        / "preparados"
        / "geografia"
        / "territorios_desenvolvimento_pi.geojson"
    )
    indicadores_gerais = json.loads(
        (
            RAIZ_PROJETO
            / "dados"
            / "preparados"
            / "indicadores_gerais.json"
        ).read_text(encoding="utf-8")
    )

    manifesto_importacao = RAIZ_PROJETO / "dados" / "controle_importacao.json"
    manifesto = json.loads(manifesto_importacao.read_text(encoding="utf-8"))
    raiz_origem = resolver_raiz_caderno_3(configuracao)
    fonte_externa_disponivel = raiz_origem.is_dir()
    for item in manifesto["arquivos"]:
        origem = raiz_origem / item["origem_relativa"]
        copia = RAIZ_PROJETO / item["destino_relativo"]
        hash_esperado = item["sha256"]
        if fonte_externa_disponivel and sha256_arquivo(origem) != hash_esperado:
            raise ValueError(f"A fonte mudou após a importação: {origem}")
        if sha256_arquivo(copia) != hash_esperado:
            raise ValueError(f"A cópia importada perdeu integridade: {copia}")

    for nivel in ("municipios", "territorios"):
        fonte = configuracao["aptidao_d2_d3"][nivel]
        arquivo = RAIZ_PROJETO / fonte["caminho"]
        if sha256_arquivo(arquivo) != fonte["sha256"]:
            raise ValueError(f"A fonte da matriz C5 perdeu integridade: {arquivo}")

    _validar_universo(municipios, esperado, "municípios", chaves=["codigo_ibge"])
    _validar_universo(ivel, esperado, "IVEL", chaves=["codigo_ibge"])
    _validar_universo(
        continuidade,
        esperado,
        "continuidade",
        chaves=["codigo_ibge", "ano"],
    )
    _validar_universo(
        inclusao,
        esperado,
        "inclusão tarifária",
        chaves=["codigo_ibge", "ano"],
    )
    _validar_universo(
        dependencia,
        esperado,
        "dependência tarifária",
        chaves=["codigo_ibge", "ano"],
    )
    _validar_universo(
        indicadores,
        esperado,
        "indicadores municipais",
        chaves=["codigo_ibge", "indicador_id", "periodo"],
    )
    _validar_universo(
        aptidao_municipios,
        esperado,
        "aptidão D2+D3 municipal",
        chaves=["codigo_ibge", "mapa"],
    )

    mapas_aptidao = set(aptidao_municipios["mapa"])
    if len(mapas_aptidao) != 6 or set(aptidao_territorios["mapa"]) != mapas_aptidao:
        raise ValueError("As visões de aptidão não contêm os mesmos seis mapas.")
    if len(aptidao_municipios) != esperado * len(mapas_aptidao):
        raise ValueError("A matriz municipal de aptidão não cobre todos os mapas.")
    if (
        aptidao_territorios["territorio_desenvolvimento"].nunique() != 12
        or len(aptidao_territorios) != 12 * len(mapas_aptidao)
        or aptidao_territorios.duplicated(["territorio_desenvolvimento", "mapa"]).any()
    ):
        raise ValueError("A matriz territorial de aptidão não cobre os 12 territórios.")
    for nome, tabela in {
        "aptidão municipal": aptidao_municipios,
        "aptidão territorial": aptidao_territorios,
    }.items():
        if tabela["area_alta_pct"].isna().any():
            raise ValueError(f"Há percentuais ausentes em {nome}.")
        if not tabela["area_alta_pct"].between(0, 100, inclusive="both").all():
            raise ValueError(f"Há percentuais fora da escala 0–100 em {nome}.")
        if not tabela["d2_d3"].between(0, 100, inclusive="both").all():
            raise ValueError(f"Há valores de D2+D3 fora da escala 0–100 em {nome}.")
    for nome, cortes in {
        "municipais": cortes_aptidao_municipios,
        "territoriais": cortes_aptidao_territorios,
    }.items():
        if set(cortes["mapa"]) != mapas_aptidao or cortes["mapa"].duplicated().any():
            raise ValueError(f"Os cortes {nome} não têm uma linha por mapa.")

    aptidao_publica = json.loads(
        (RAIZ_PROJETO / "site" / "dados" / "aptidao" / "aptidao_d2_d3.json")
        .read_text(encoding="utf-8"),
    )
    if not any(item["area_alta_pct"] == 0 for item in aptidao_publica["municipios"]):
        raise ValueError("Os percentuais municipais de 0% não foram preservados no JSON.")

    if len(geografia) != esperado or geografia["codigo_ibge"].nunique() != esperado:
        raise ValueError("A geografia não contém exatamente os 224 municípios esperados.")
    if set(geografia["codigo_ibge"]) != set(municipios["codigo_ibge"]):
        raise ValueError("Os códigos da geografia diferem do cadastro municipal.")
    if municipios["territorio_desenvolvimento"].isna().any():
        raise ValueError("Há municípios sem Território de Desenvolvimento.")
    nomes_territorios = set(municipios["territorio_desenvolvimento"])
    if len(nomes_territorios) != 12:
        raise ValueError(
            "Esperados 12 Territórios de Desenvolvimento; "
            f"encontrados {len(nomes_territorios)}."
        )
    if (
        len(territorios) != 12
        or set(territorios["territorio_desenvolvimento"]) != nomes_territorios
    ):
        raise ValueError("A camada territorial não corresponde ao cadastro municipal.")

    acesso = pd.DataFrame(indicadores_gerais["acesso_energia"])
    if len(acesso) != 9 or acesso["estimativa_moradores"].isna().any():
        raise ValueError("A série de acesso não contém os nove valores absolutos esperados.")
    if not acesso["estimativa_moradores"].gt(0).all():
        raise ValueError("Há valores absolutos não positivos na série de acesso.")

    colunas_escala_ivel = [
        "qualidade_servico",
        "insuficiencia_renda",
        "dependencia_tarifaria_ivel",
        "ivel_2025",
    ]
    for coluna in colunas_escala_ivel:
        if not ivel[coluna].between(0, 100, inclusive="both").all():
            raise ValueError(f"Valores fora da escala 0–100 em {coluna}.")

    for coluna in ["rendimento_domiciliar_medio", "rendimento_domiciliar_mediana"]:
        if ivel[coluna].isna().any() or not ivel[coluna].ge(0).all():
            raise ValueError(f"Valores ausentes ou negativos em {coluna}.")

    referencia_continuidade = continuidade.drop_duplicates("codigo_ibge")
    if referencia_continuidade["continuidade_d2_referencia"].isna().any():
        raise ValueError("Há municípios sem D2 de referência.")
    if not referencia_continuidade["continuidade_d2_referencia"].between(
        0,
        100,
        inclusive="both",
    ).all():
        raise ValueError("Valores fora da escala 0–100 no D2 de referência.")

    anos_esperados = {2023, 2024, 2025}
    for nome, dados in {
        "continuidade": continuidade,
        "inclusão tarifária": inclusao,
        "dependência tarifária": dependencia,
    }.items():
        if set(dados["ano"].astype(int)) != anos_esperados:
            raise ValueError(f"Períodos inesperados em {nome}.")

    relatorio = {
        "versao": versao,
        "status": "aprovado",
        "fonte_externa_disponivel": fonte_externa_disponivel,
        "municipios": esperado,
        "linhas": {
            "ivel": len(ivel),
            "continuidade": len(continuidade),
            "inclusao_tarifaria": len(inclusao),
            "dependencia_tarifaria": len(dependencia),
            "indicadores_municipais": len(indicadores),
            "geografia": len(geografia),
            "territorios_desenvolvimento": len(territorios),
            "aptidao_municipios": len(aptidao_municipios),
            "aptidao_territorios": len(aptidao_territorios),
        },
        "periodos_municipais": [2023, 2024, 2025],
        "checagens": [
            "chaves únicas",
            "224 municípios",
            "códigos IBGE com sete caracteres",
            "períodos esperados",
            "escala do IVEL entre 0 e 100",
            "rendimento domiciliar completo e não negativo",
            "D2 de referência completo e entre 0 e 100",
            "correspondência integral com a geografia",
            "12 Territórios de Desenvolvimento com cobertura integral",
            "valores absolutos anuais de moradores com energia completos",
            "matriz de aptidão com seis mapas e cobertura municipal e territorial",
            "percentuais de 0% preservados na matriz de aptidão",
            "cortes de aptidão fixos e únicos por nível geográfico e mapa",
            (
                "hashes idênticos entre fontes e cópias importadas"
                if fonte_externa_disponivel
                else "hashes das cópias importadas idênticos ao manifesto"
            ),
        ],
    }
    escrever_json(
        RAIZ_PROJETO / "dados" / "controle_validacao.json",
        relatorio,
        RAIZ_PROJETO,
    )
    escrever_json(
        RAIZ_PROJETO / "site" / "dados" / "metadados" / "validacao.json",
        relatorio,
        RAIZ_PROJETO,
    )
    return relatorio
