"""Avisos meteorológicos ativos do INMET e cruzamento com as cidades monitoradas."""

import json

import pandas as pd
import requests
import streamlit as st

from monitor.mn_settings import CACHE_TTL_CLIMA, CONEXAO_S

URL_AVISOS_INMET = "https://apiprevmet3.inmet.gov.br/avisos/ativos"
PORTAL_AVISOS_INMET = "https://alertas2.inmet.gov.br/"

# Ordem crescente de gravidade, com o marcador usado nas tabelas.
SEVERIDADES = {
    "Perigo Potencial": "🟡",
    "Perigo": "🟠",
    "Grande Perigo": "🔴",
}

COLUNAS_AVISOS = [
    "id", "evento", "severidade", "nivel", "inicio", "fim", "estados",
    "regioes", "riscos", "instrucoes", "poligonos",
]


def _rotulo_severidade(severidade: str) -> str:
    return f"{SEVERIDADES.get(severidade, '⚪')} {severidade}"


def _poligonos(geojson: str) -> list:
    """Lista de polígonos (cada um, lista de anéis [[lon, lat], ...])."""
    try:
        geo = json.loads(geojson)
    except (TypeError, ValueError):
        return []
    if geo.get("type") == "Polygon":
        return [geo.get("coordinates", [])]
    if geo.get("type") == "MultiPolygon":
        return geo.get("coordinates", [])
    return []


def _ponto_no_anel(lon: float, lat: float, anel: list) -> bool:
    dentro = False
    for i in range(len(anel)):
        x1, y1 = anel[i][0], anel[i][1]
        x2, y2 = anel[i - 1][0], anel[i - 1][1]
        if (y1 > lat) != (y2 > lat):
            x_cruzamento = x1 + (lat - y1) * (x2 - x1) / (y2 - y1)
            if lon < x_cruzamento:
                dentro = not dentro
    return dentro


def _ponto_no_aviso(lon: float, lat: float, poligonos: list) -> bool:
    for poligono in poligonos:
        if not poligono:
            continue
        externo, buracos = poligono[0], poligono[1:]
        if _ponto_no_anel(lon, lat, externo) and not any(
            _ponto_no_anel(lon, lat, buraco) for buraco in buracos
        ):
            return True
    return False


@st.cache_data(ttl=CACHE_TTL_CLIMA)
def coletar_avisos_inmet() -> pd.DataFrame:
    """Avisos vigentes hoje e previstos para os próximos dias."""
    try:
        resposta = requests.get(URL_AVISOS_INMET, timeout=(CONEXAO_S, 20))
        resposta.raise_for_status()
        dados = resposta.json()
    except (requests.RequestException, ValueError) as erro:
        # O INMET costuma recusar acessos do exterior; a página avisa sem detalhes técnicos.
        vazio = pd.DataFrame(columns=COLUNAS_AVISOS)
        vazio.attrs["erro"] = type(erro).__name__
        return vazio

    registros, vistos = [], set()
    for aviso in (dados.get("hoje") or []) + (dados.get("futuro") or []):
        if aviso.get("encerrado") or aviso.get("id") in vistos:
            continue
        vistos.add(aviso.get("id"))
        severidade = aviso.get("severidade") or ""
        registros.append({
            "id": aviso.get("id"),
            "evento": aviso.get("descricao") or "",
            "severidade": severidade,
            "nivel": list(SEVERIDADES).index(severidade) if severidade in SEVERIDADES else -1,
            "inicio": pd.to_datetime(aviso.get("inicio"), errors="coerce"),
            "fim": pd.to_datetime(aviso.get("fim"), errors="coerce"),
            "estados": aviso.get("estados") or "",
            "regioes": aviso.get("regioes") or "",
            "riscos": " ".join(aviso.get("riscos") or []),
            "instrucoes": " ".join(i.strip() for i in aviso.get("instrucoes") or []),
            "poligonos": _poligonos(aviso.get("poligono")),
        })

    df = pd.DataFrame(registros, columns=COLUNAS_AVISOS)
    return df.sort_values(["nivel", "inicio"], ascending=[False, True]).reset_index(drop=True)


def avisos_por_cidade(df_avisos: pd.DataFrame, cidades: list[dict]) -> pd.DataFrame:
    """Uma linha por par (cidade, aviso) quando a cidade está dentro da área do aviso."""
    linhas = []
    for cidade in cidades:
        for _, aviso in df_avisos.iterrows():
            if _ponto_no_aviso(cidade["lon"], cidade["lat"], aviso["poligonos"]):
                linhas.append({"cidade": cidade["nome"], **aviso.drop("poligonos").to_dict()})
    return pd.DataFrame(linhas)


def tabela_avisos(df: pd.DataFrame, com_cidade: bool = False) -> pd.DataFrame:
    """Formata avisos para exibição."""
    if df.empty:
        return pd.DataFrame()
    tabela = pd.DataFrame({
        "Severidade": df["severidade"].map(_rotulo_severidade),
        "Evento": df["evento"],
        "Início": df["inicio"].dt.strftime("%d/%m %Hh%M"),
        "Fim": df["fim"].dt.strftime("%d/%m %Hh%M"),
        "Estados": df["estados"],
        "Riscos": df["riscos"],
    })
    if com_cidade:
        tabela.insert(0, "Cidade", df["cidade"])
        tabela = tabela.drop(columns="Estados")
    return tabela
