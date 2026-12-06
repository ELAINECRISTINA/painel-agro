"""Testes das regras do monitor de mercado (relevância, sentimento, radar e clima)."""
import pandas as pd

from monitor.mn_collector import _classificar_relevancia, _menciona_empresa
from monitor.mn_collector_clima import _melhor_janela, classificar_janela
from monitor.mn_collector_radar import classificar
from monitor.mn_sentiment import _sentimento_regras
from monitor.mn_settings import CRITERIOS_PULVERIZACAO
from monitor.snapshot import _vazio


def test_relevancia_por_marca_e_por_contexto():
    assert _classificar_relevancia("Stihl apresenta novo pulverizador") == (True, "Marca: Stihl")
    assert _classificar_relevancia("Geada atinge lavouras de café no Sul de Minas")[0]
    # "clima" em sentido figurado não basta para a notícia ser relevante
    assert _classificar_relevancia("Clima de negócios melhora no varejo") == (False, "")


def test_versao_de_portfolio_nao_monitora_empresa():
    assert not _menciona_empresa("qualquer texto")


def test_sentimento_portugues_e_espanhol():
    assert _sentimento_regras("Safra recorde e crescimento da produção")[0] == "positivo"
    assert _sentimento_regras("Quebra de safra e queda de produção preocupam")[0] == "negativo"
    assert _sentimento_regras("Reunião do setor acontece amanhã")[0] == "neutro"
    assert _sentimento_regras("La sequía afecta los cultivos de maíz", "es")[0] == "negativo"
    assert _sentimento_regras("La inflación se desacelera en marzo", "es")[0] == "positivo"


def test_radar_classifica_e_descarta_ruido():
    item = classificar("Marca lança pulverizador costal a bateria de 18V")
    assert item["segmento"] == "Costal" and item["energia"] == "Bateria/elétrico" and item["lancamento"]
    assert classificar("Avião agrícola cai durante pulverização") is None
    assert classificar("Mercado de soja sobe") is None


def test_melhor_janela_pega_a_maior_sequencia():
    assert _melhor_janela([6, 7, 8, 12, 13]) == "06h–09h"
    assert _melhor_janela([]) == "—"


def test_janela_de_pulverizacao():
    horas = pd.DataFrame({
        "cidade": "Teste",
        "data_hora": pd.date_range("2026-01-01 04:00", periods=6, freq="h"),
        "temperatura_c": [20, 22, 24, 25, 35, 24],
        "umidade_pct": [80, 70, 70, 70, 70, 70],
        "chuva_mm": [0.0] * 6,
        "prob_chuva_pct": [10] * 6,
        "vento_kmh": [5, 5, 5, 15, 5, 5],
        "rajada_kmh": [10] * 6,
    })
    horas["data"] = horas["data_hora"].dt.date
    horas["hora"] = horas["data_hora"].dt.hour
    status = classificar_janela(horas, CRITERIOS_PULVERIZACAO).set_index("hora")["status"]
    assert status[4] == "Fora do horário"
    assert status[5] == "Favorável"
    assert status[7] == "Desfavorável"   # vento forte
    assert status[8] == "Desfavorável"   # temperatura alta


def test_snapshot_reconhece_resultado_vazio():
    assert _vazio(pd.DataFrame())
    assert _vazio((pd.DataFrame(), "modo", []))
    assert not _vazio((pd.DataFrame({"a": [1]}), None))
    assert _vazio((None, None))
