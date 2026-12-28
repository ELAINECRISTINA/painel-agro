"""Testes das regras do monitor de mercado (relevância, sentimento e clima)."""
import pandas as pd

from monitor.mn_collector import _classificar_relevancia, _menciona_empresa
from monitor.mn_collector_clima import _melhor_janela, classificar_janela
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


def test_categorias_de_maquinas_cobrem_os_codigos_sem_repetir():
    from monitor.mn_settings import CATEGORIA_POR_SH6, MAQUINAS_AGRICOLAS, SH6_MAQUINAS
    assert len(SH6_MAQUINAS) == len(set(SH6_MAQUINAS)) == len(CATEGORIA_POR_SH6)
    assert CATEGORIA_POR_SH6["870193"] == "Tratores"
    assert CATEGORIA_POR_SH6["843351"] == "Colheita"
    assert all(len(c) == 6 for codigos in MAQUINAS_AGRICOLAS.values() for c in codigos)


def test_resumo_por_categoria_e_alerta_de_importacao():
    from monitor.mn_collector_comex import resumo_por_categoria
    from monitor.mn_resumo import gerar_alertas, importacao_total

    datas = pd.date_range("2024-01-01", "2025-12-01", freq="MS")
    linhas = [{"data": d, "categoria": c, "pais": "Argentina", "fob_usd": v * (2 if d.year == 2025 else 1),
               "kg": 1.0, "unidades": 1.0}
              for d in datas for c, v in (("Tratores", 300.0), ("Colheita", 100.0))]
    df = pd.DataFrame(linhas)
    atual, anterior = df[df["data"].dt.year == 2025], df[df["data"].dt.year == 2024]
    resumo = resumo_por_categoria(atual, anterior)
    assert resumo["categoria"].tolist() == ["Tratores", "Colheita"]
    assert round(resumo["participacao"].iloc[0]) == 75 and round(resumo["variacao"].iloc[0]) == 100

    imp = importacao_total(df, datas.max())
    assert round(imp["variacao"]) == 100 and imp["principal_categoria"] == "Tratores"
    alertas = gerar_alertas(pd.DataFrame(columns=["variacao"]), pd.DataFrame(columns=["variacao"]),
                            imp, pd.DataFrame(), None)
    assert [a.tema for a in alertas] == ["Importados no Brasil"]


def test_base_do_comtrade_ida_e_volta(tmp_path):
    from monitor.mn_collector_comtrade import ler_base, salvar_base

    df = pd.DataFrame({
        "ano": pd.array([2024, 2024, 2024], dtype="Int64"), "pais": ["Paraguai"] * 3,
        "parceiro_codigo": [0, 76, 156], "parceiro": ["Mundo", "Brasil", "China"],
        "valor_usd": [344e6, 264e6, 30e6], "kg": [1e7, 8e6, None],
    })
    arquivo = salvar_base(df, tmp_path / "base.csv")
    base, gerada = ler_base(arquivo)
    assert gerada is not None
    assert base.set_index("parceiro")["valor_usd"].to_dict() == {"Mundo": 344e6, "Brasil": 264e6, "China": 30e6}
    assert base["pais"].unique().tolist() == ["Paraguai"]
