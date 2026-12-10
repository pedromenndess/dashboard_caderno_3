"""Testes essenciais do pipeline e das salvaguardas do dashboard."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest
from dashboard_caderno_3.aptidao import preparar_aptidao_d2_d3
from dashboard_caderno_3.config import RAIZ_PROJETO, carregar_configuracao
from dashboard_caderno_3.util import garantir_destino_interno, normalizar_codigo_ibge
from dashboard_caderno_3.validacao import validar_pacote


def test_preparacao_aptidao_preserva_zeros_e_cortes() -> None:
    resultado = preparar_aptidao_d2_d3(carregar_configuracao())
    arquivo = RAIZ_PROJETO / "site" / "dados" / "aptidao" / "aptidao_d2_d3.json"
    dados = json.loads(arquivo.read_text(encoding="utf-8"))

    assert resultado["linhas_municipios"] == 224 * 6
    assert resultado["linhas_territorios"] == 12 * 6
    assert resultado["zeros_municipios"] == 910
    assert any(item["area_alta_pct"] == 0 for item in dados["municipios"])
    assert len(dados["cortes"]["municipios"]) == 6
    assert len(dados["cortes"]["territorios"]) == 6
    assert all(len(item["codigo_ibge"]) == 7 for item in dados["municipios"])


def test_pacote_de_dados_validado() -> None:
    preparado = RAIZ_PROJETO / "dados" / "preparados" / "municipios.csv"
    if not preparado.is_file():
        pytest.skip("Execute `python executar.py preparar` para validar o pacote interno.")
    origem_indisponivel = RAIZ_PROJETO / ".fonte_externa_indisponivel_para_teste"
    with patch(
        "dashboard_caderno_3.validacao.resolver_raiz_caderno_3",
        return_value=origem_indisponivel,
    ), patch("dashboard_caderno_3.validacao.escrever_json"):
        resultado = validar_pacote()
    assert resultado["status"] == "aprovado"
    assert resultado["municipios"] == 224


def test_normalizar_codigo_ibge_preserva_sete_caracteres() -> None:
    resultado = normalizar_codigo_ibge(pd.Series([2200053, "2200103", 2200202.0]))
    assert resultado.tolist() == ["2200053", "2200103", "2200202"]


def test_bloqueia_saida_fora_do_dashboard() -> None:
    with pytest.raises(ValueError, match="fora do dashboard"):
        garantir_destino_interno(
            Path("H:/Meu Drive/SUMER/Caderno_3/arquivo.txt"), RAIZ_PROJETO
        )
