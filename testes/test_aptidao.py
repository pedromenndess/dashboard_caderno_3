import json

from dashboard_caderno_3.aptidao import preparar_aptidao_d2_d3
from dashboard_caderno_3.config import RAIZ_PROJETO, carregar_configuracao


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
