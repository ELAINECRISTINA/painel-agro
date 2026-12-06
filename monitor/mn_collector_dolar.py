"""Consulta a cotação PTAX de venda do dólar publicada pelo Banco Central."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import requests
import streamlit as st

from monitor.mn_settings import CONEXAO_S

URL_PTAX = (
    "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/"
    "CotacaoDolarDia(dataCotacao=@dataCotacao)"
)


def coletar_cotacao_dolar() -> tuple[float | None, str | None]:
    hoje = datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    data_consulta = hoje - timedelta(days=1)

    for _ in range(7):
        data_api = data_consulta.strftime("%m-%d-%Y")
        try:
            resposta = requests.get(
                URL_PTAX,
                params={"@dataCotacao": f"'{data_api}'", "$format": "json"},
                timeout=(CONEXAO_S, 15),
            )
            resposta.raise_for_status()
            boletins = resposta.json().get("value", [])
        except requests.RequestException as erro:
            st.warning(f"Banco Central — erro ao consultar a cotação do dólar: {erro}")
            return None, None
        except (ValueError, AttributeError, TypeError) as erro:
            st.warning(f"Banco Central — resposta de cotação inválida: {erro}")
            return None, None

        if boletins:
            try:
                cotacao = float(boletins[-1]["cotacaoVenda"])
            except (KeyError, TypeError, ValueError) as erro:
                st.warning(f"Banco Central — valor de cotação inválido: {erro}")
                return None, None
            return cotacao, data_consulta.strftime("%d/%m/%Y")

        data_consulta -= timedelta(days=1)

    return None, None
