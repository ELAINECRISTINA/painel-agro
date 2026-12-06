"""Coleta das cotações de atacado da CEAGESP para a capital paulista."""

import json
import re
from datetime import datetime

import pandas as pd
import requests
import streamlit as st
from bs4 import BeautifulSoup

from monitor.mn_settings import CACHE_TTL_FEEDS, CONEXAO_S

CEAGESP_URL = "https://ceagesp.gov.br/cotacoes"

COLUNAS_COTACOES = [
    "Produto",
    "Classificação",
    "Unidade",
    "Menor (R$)",
    "Comum (R$)",
    "Maior (R$)",
]


def _df_vazio() -> pd.DataFrame:
    return pd.DataFrame(columns=COLUNAS_COTACOES)


def _ultima_data_disponivel(html: str) -> str | None:
    script = re.search(r"var Grupos = (\{.*?\});", html, re.DOTALL)
    if not script:
        return None

    try:
        grupos = json.loads(script.group(1))
        datas = grupos.get("LEGUMES") or []
        ultima_data = max(
            datas,
            key=lambda data: datetime.strptime(data, "%d/%m/%Y"),
        )
    except (json.JSONDecodeError, ValueError):
        return None

    return ultima_data


def _preco_decimal(texto: str) -> float:
    return float(texto.strip().replace(".", "").replace(",", "."))


@st.cache_data(ttl=CACHE_TTL_FEEDS)
def coletar_precos_ceagesp() -> tuple[pd.DataFrame, str | None]:
    sessao = requests.Session()
    try:
        resposta = sessao.get(CEAGESP_URL, timeout=(CONEXAO_S, 15))
        resposta.raise_for_status()
    except requests.RequestException as erro:
        st.warning(f"CEAGESP — erro ao consultar as cotações: {erro}")
        return _df_vazio(), None

    data_cotacao = _ultima_data_disponivel(resposta.text)
    if data_cotacao is None:
        st.warning("CEAGESP — não foi possível identificar a data da cotação.")
        return _df_vazio(), None

    try:
        resposta = sessao.post(
            CEAGESP_URL,
            data={"cot_grupo": "LEGUMES", "cot_data": data_cotacao},
            timeout=(CONEXAO_S, 15),
        )
        resposta.raise_for_status()
    except requests.RequestException as erro:
        st.warning(f"CEAGESP — erro ao carregar a cotação de {data_cotacao}: {erro}")
        return _df_vazio(), None

    tabela = BeautifulSoup(resposta.text, "lxml").select_one("table.contacao_lista")
    if tabela is None:
        st.warning("CEAGESP — a tabela de cotações não foi encontrada.")
        return _df_vazio(), data_cotacao

    registros = []
    for linha in tabela.select("tr"):
        celulas = [celula.get_text(" ", strip=True) for celula in linha.select("td")]
        if len(celulas) < 6:
            continue

        produto = celulas[0].upper()
        if not produto.startswith(("TOMATE", "BATATA")):
            continue

        try:
            registros.append({
                "Produto": celulas[0],
                "Classificação": celulas[1],
                "Unidade": celulas[2],
                "Menor (R$)": _preco_decimal(celulas[3]),
                "Comum (R$)": _preco_decimal(celulas[4]),
                "Maior (R$)": _preco_decimal(celulas[5]),
            })
        except ValueError as erro:
            st.warning(f"CEAGESP — preço inválido para {celulas[0]}: {erro}")

    if not registros:
        st.warning("CEAGESP — não há cotações de tomate ou batata na última publicação.")
        return _df_vazio(), data_cotacao

    return pd.DataFrame(registros, columns=COLUNAS_COTACOES), data_cotacao
