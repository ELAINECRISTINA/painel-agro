"""Testes do assistente: ferramentas com os dados do painel e o ciclo de chamadas ao modelo."""
from pathlib import Path

import pytest

from monitor import assistente

DADOS = Path(__file__).resolve().parent.parent / "data" / "lspa.csv"
precisa_dados = pytest.mark.skipif(not DADOS.exists(), reason="snapshot da LSPA ausente")


@precisa_dados
def test_safra_brasil_resolve_nome_da_cultura():
    r = assistente.safra_brasil("milho")
    assert r["cultura"] == "Milho (total)"
    assert r["produção (t)"]["atual"] > 0


@precisa_dados
def test_ranking_estados_soma_participacoes_coerentes():
    r = assistente.ranking_estados("soja", n=5)
    assert len(r["estados"]) == 5
    assert 0 < sum(e["participacao_%"] for e in r["estados"]) <= 100


def test_cultura_inexistente_vira_erro_para_o_modelo():
    r = assistente.executar_ferramenta("safra_brasil", {"cultura": "kiwi"})
    assert "erro" in r


def test_ferramenta_desconhecida_e_parametros_invalidos():
    assert "erro" in assistente.executar_ferramenta("apagar_tudo", {})
    assert "erro" in assistente.executar_ferramenta("diesel", {"x": 1})


def test_ciclo_de_chamadas_usa_ferramenta_e_responde():
    chamadas = []

    def modelo_falso(corpo, chave):
        chamadas.append(corpo)
        if len(chamadas) == 1:
            assert corpo["systemInstruction"]["parts"][0]["text"].startswith("Você é o assistente")
            return {"candidates": [{"content": {"role": "model", "parts": [
                {"functionCall": {"name": "safra_brasil", "args": {"cultura": "kiwi"}}}]}}]}
        resposta = corpo["contents"][-1]["parts"][0]["functionResponse"]
        assert resposta["name"] == "safra_brasil" and "erro" in resposta["response"]["resultado"]
        return {"candidates": [{"content": {"parts": [{"text": "Essa informação não está disponível no painel."}]}}]}

    texto, usadas = assistente.responder("Quanto o Brasil colhe de kiwi?", [], "chave", chamar=modelo_falso)
    assert usadas == ["safra_brasil"]
    assert "não está disponível" in texto
    assert len(chamadas) == 2


def test_limite_de_etapas(monkeypatch):
    monkeypatch.setattr(assistente, "executar_ferramenta", lambda nome, args: {"ok": True})

    def sempre_chama(corpo, chave):
        return {"candidates": [{"content": {"parts": [{"functionCall": {"name": "diesel", "args": {}}}]}}]}

    texto, usadas = assistente.responder("loop", [], "chave", chamar=sempre_chama)
    assert len(usadas) == assistente.MAX_ETAPAS
    assert "consultas demais" in texto
