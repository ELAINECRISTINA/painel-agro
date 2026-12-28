"""Custo de transporte: preço do diesel (ANP) e frete internacional das importações (Comex Stat)."""

import io
from datetime import date

import pandas as pd
import requests
import streamlit as st

from monitor.mn_collector_comex import URL_COMEX
from monitor.mn_settings import (
    CACHE_TTL_COMEX,
    CATEGORIA_POR_SH6,
    COMEX_ANO_INICIO,
    CONEXAO_S,
    DIESEL_ANO_INICIO,
    SH6_MAQUINAS,
)

URL_ANP = (
    "https://www.gov.br/anp/pt-br/assuntos/precos-e-defesa-da-concorrencia/arquivos-precos/"
    "precos-revenda-e-de-distribuicao-combustiveis/shlp/semanal/"
)
ARQUIVO_BRASIL = "semanal-brasil-desde-2013.xlsx"
ARQUIVO_ESTADOS = "semanal-estados-desde-2013.xlsx"
PORTAL_ANP = (
    "https://www.gov.br/anp/pt-br/assuntos/precos-e-defesa-da-concorrencia/arquivos-precos/"
    "levantamento-de-precos-de-combustiveis-ultimas-semanas-pesquisadas"
)
CACHE_TTL_DIESEL = 43200  # a ANP publica uma vez por semana
PRODUTOS_DIESEL = {"OLEO DIESEL S10": "Diesel S10", "OLEO DIESEL": "Diesel S500"}

SIGLAS = {
    "ACRE": "AC", "ALAGOAS": "AL", "AMAPA": "AP", "AMAZONAS": "AM", "BAHIA": "BA",
    "CEARA": "CE", "DISTRITO FEDERAL": "DF", "ESPIRITO SANTO": "ES", "GOIAS": "GO",
    "MARANHAO": "MA", "MATO GROSSO": "MT", "MATO GROSSO DO SUL": "MS", "MINAS GERAIS": "MG",
    "PARA": "PA", "PARAIBA": "PB", "PARANA": "PR", "PERNAMBUCO": "PE", "PIAUI": "PI",
    "RIO DE JANEIRO": "RJ", "RIO GRANDE DO NORTE": "RN", "RIO GRANDE DO SUL": "RS",
    "RONDONIA": "RO", "RORAIMA": "RR", "SANTA CATARINA": "SC", "SAO PAULO": "SP",
    "SERGIPE": "SE", "TOCANTINS": "TO",
}


def _ler_planilha_anp(arquivo: str) -> pd.DataFrame:
    resposta = requests.get(URL_ANP + arquivo, headers={"User-Agent": "Mozilla/5.0"}, timeout=(CONEXAO_S, 120))
    resposta.raise_for_status()
    bruto = pd.read_excel(io.BytesIO(resposta.content), header=None)
    # O cabeçalho vem depois de várias linhas de observações.
    linha = bruto.index[bruto[0].astype(str).str.strip().str.upper() == "DATA INICIAL"][0]
    df = bruto.iloc[linha + 1:].copy()
    df.columns = [str(c).strip().upper() for c in bruto.iloc[linha]]
    df = df[df["PRODUTO"].isin(PRODUTOS_DIESEL)]
    return pd.DataFrame({
        "data": pd.to_datetime(df["DATA FINAL"], errors="coerce"),
        "produto": df["PRODUTO"].map(PRODUTOS_DIESEL),
        "preco": pd.to_numeric(df["PREÇO MÉDIO REVENDA"], errors="coerce"),
        "postos": pd.to_numeric(df["NÚMERO DE POSTOS PESQUISADOS"], errors="coerce")
        if "NÚMERO DE POSTOS PESQUISADOS" in df else pd.NA,
        **({"regiao": df["REGIÃO"].str.title(), "estado": df["ESTADO"].str.strip()} if "ESTADO" in df else {}),
    }).dropna(subset=["data", "preco"])


@st.cache_data(ttl=CACHE_TTL_DIESEL)
def coletar_diesel(ano_inicio: int = DIESEL_ANO_INICIO) -> tuple[pd.DataFrame, pd.DataFrame, str | None]:
    """Preço médio semanal de revenda do diesel: (Brasil, estados, erro)."""
    try:
        brasil = _ler_planilha_anp(ARQUIVO_BRASIL)
        estados = _ler_planilha_anp(ARQUIVO_ESTADOS)
    except (requests.RequestException, ValueError, KeyError, IndexError) as erro:
        return pd.DataFrame(), pd.DataFrame(), f"ANP: {erro}"
    inicio = pd.Timestamp(f"{ano_inicio}-01-01")
    brasil = brasil[brasil["data"] >= inicio].sort_values("data").reset_index(drop=True)
    estados = estados[estados["data"] >= inicio].copy()
    estados["uf"] = estados["estado"].map(SIGLAS)
    return brasil, estados.sort_values("data").reset_index(drop=True), None


def variacao_semanas(serie: pd.DataFrame, semanas: int) -> float | None:
    """Variação (%) do último preço contra o de N semanas antes."""
    serie = serie.sort_values("data")
    if len(serie) <= semanas:
        return None
    atual, anterior = serie["preco"].iloc[-1], serie["preco"].iloc[-1 - semanas]
    return (atual / anterior - 1) * 100 if anterior else None


# ── Frete internacional das importações (Comex Stat) ──────────────────────────

@st.cache_data(ttl=CACHE_TTL_COMEX)
def coletar_frete_importacao(
    sh6: tuple[str, ...] = tuple(SH6_MAQUINAS),
    ano_inicio: int = COMEX_ANO_INICIO,
) -> tuple[pd.DataFrame, str | None]:
    """Importações mensais por país com FOB, frete e seguro internacionais (US$)."""
    corpo = {
        "flow": "import",
        "monthDetail": True,
        "period": {"from": f"{ano_inicio}-01", "to": f"{date.today().year}-12"},
        "filters": [{"filter": "subHeading", "values": list(sh6)}],
        "details": ["country", "ncm"],
        "metrics": ["metricFOB", "metricFreight", "metricInsurance", "metricCIF",
                    "metricKG", "metricStatistic"],
    }
    try:
        resposta = requests.post(URL_COMEX, params={"language": "pt"}, json=corpo, timeout=(CONEXAO_S, 90))
        resposta.raise_for_status()
        lista = resposta.json()["data"]["list"]
    except (requests.RequestException, ValueError, KeyError) as erro:
        return pd.DataFrame(), f"Comex Stat: {erro}"
    df = pd.DataFrame(lista)
    if df.empty:
        return df, None
    numeros = {"metricFOB": "fob_usd", "metricFreight": "frete_usd", "metricInsurance": "seguro_usd",
               "metricCIF": "cif_usd", "metricKG": "kg", "metricStatistic": "unidades"}
    for origem, destino in numeros.items():
        df[destino] = pd.to_numeric(df[origem], errors="coerce").fillna(0.0)
    df["data"] = pd.to_datetime(df["year"] + "-" + df["monthNumber"].astype(str).str.zfill(2) + "-01")
    df["pais"] = df["country"]
    df["categoria"] = df["coNcm"].astype(str).str[:6].map(CATEGORIA_POR_SH6).fillna("Outras")
    return df[["data", "pais", "categoria", *numeros.values()]], None


def indicadores_frete(df: pd.DataFrame) -> dict:
    """Frete como % do FOB, por kg e por unidade."""
    fob, frete, kg, un = (df[c].sum() for c in ("fob_usd", "frete_usd", "kg", "unidades"))
    return {
        "fob_usd": fob,
        "frete_usd": frete,
        "frete_pct_fob": frete / fob * 100 if fob else None,
        "frete_kg": frete / kg if kg else None,
        "frete_unidade": frete / un if un else None,
        "kg_unidade": kg / un if un else None,
    }
