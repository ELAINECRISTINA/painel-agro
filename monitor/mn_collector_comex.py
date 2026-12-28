"""Exportações e importações brasileiras de máquinas agrícolas (Comex Stat / MDIC)."""

from datetime import date

import pandas as pd
import requests
import streamlit as st

from monitor.mn_settings import CACHE_TTL_COMEX, CATEGORIA_POR_SH6, COMEX_ANO_INICIO, CONEXAO_S, SH6_MAQUINAS

URL_COMEX = "https://api-comexstat.mdic.gov.br/general"
PORTAL_COMEX = "https://comexstat.mdic.gov.br/"

FLUXOS = {"export": "Exportação", "import": "Importação"}
COLUNAS_PAISES = ["fluxo", "data", "ano", "pais", "categoria", "ncm", "fob_usd", "kg", "unidades"]
COLUNAS_UF = ["fluxo", "data", "ano", "uf", "categoria", "ncm", "fob_usd", "kg", "unidades"]


def _consultar(fluxo: str, detalhe: str, mensal: bool, sh6: list[str], ano_inicio: int) -> list[dict]:
    corpo = {
        "flow": fluxo,
        "monthDetail": mensal,
        "period": {"from": f"{ano_inicio}-01", "to": f"{date.today().year}-12"},
        "filters": [{"filter": "subHeading", "values": list(sh6)}],
        # A quantidade em unidades (metricStatistic) exige o NCM nos detalhes;
        # o NCM também indica a categoria da máquina.
        "details": [detalhe, "ncm"],
        "metrics": ["metricFOB", "metricKG", "metricStatistic"],
    }
    resposta = requests.post(URL_COMEX, params={"language": "pt"}, json=corpo, timeout=(CONEXAO_S, 90))
    resposta.raise_for_status()
    dados = resposta.json()
    if "data" not in dados:
        raise ValueError(dados.get("error", {}).get("message", "resposta sem dados"))
    return dados["data"].get("list", [])


def _numeros(df: pd.DataFrame) -> pd.DataFrame:
    df["fob_usd"] = pd.to_numeric(df.pop("metricFOB"), errors="coerce").fillna(0.0)
    df["kg"] = pd.to_numeric(df.pop("metricKG"), errors="coerce").fillna(0.0)
    df["unidades"] = pd.to_numeric(df.pop("metricStatistic"), errors="coerce").fillna(0.0)
    df["ano"] = df["year"].astype(int)
    df["ncm"] = df["coNcm"].astype(str)
    df["categoria"] = df["ncm"].str[:6].map(CATEGORIA_POR_SH6).fillna("Outras")
    return df


def _data(df: pd.DataFrame) -> pd.Series:
    return pd.to_datetime(df["year"] + "-" + df["monthNumber"].astype(str).str.zfill(2) + "-01")


@st.cache_data(ttl=CACHE_TTL_COMEX)
def coletar_comex(
    sh6: tuple[str, ...] = tuple(SH6_MAQUINAS),
    ano_inicio: int = COMEX_ANO_INICIO,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Retorna (mensal por país, mensal por UF) para exportação e importação, por NCM."""
    vazio = pd.DataFrame(columns=COLUNAS_PAISES), pd.DataFrame(columns=COLUNAS_UF)
    paises, ufs = [], []
    try:
        for fluxo, rotulo in FLUXOS.items():
            df = pd.DataFrame(_consultar(fluxo, "country", True, sh6, ano_inicio))
            if not df.empty:
                df = _numeros(df)
                df["fluxo"] = rotulo
                df["pais"] = df["country"]
                df["data"] = _data(df)
                paises.append(df[COLUNAS_PAISES])

            df = pd.DataFrame(_consultar(fluxo, "state", True, sh6, ano_inicio))
            if not df.empty:
                df = _numeros(df)
                df["fluxo"] = rotulo
                df["uf"] = df["state"]
                df["data"] = _data(df)
                ufs.append(df[COLUNAS_UF])
    except (requests.RequestException, ValueError) as erro:
        st.warning(f"Comex Stat — erro ao consultar os dados: {erro}")
        return vazio

    if not paises:
        return vazio
    df_paises = pd.concat(paises, ignore_index=True)
    df_uf = pd.concat(ufs, ignore_index=True) if ufs else vazio[1]
    return df_paises, df_uf


def janelas_12_meses(
    df: pd.DataFrame,
    ultimo: pd.Timestamp | None = None,
) -> tuple[pd.Timestamp, pd.DataFrame, pd.DataFrame]:
    """Último mês, últimos 12 meses e os 12 meses anteriores (ancorados em `ultimo`)."""
    ultimo = df["data"].max() if ultimo is None else ultimo
    inicio_atual = ultimo - pd.DateOffset(months=11)
    inicio_anterior = ultimo - pd.DateOffset(months=23)
    atual = df[df["data"] >= inicio_atual]
    anterior = df[(df["data"] >= inicio_anterior) & (df["data"] < inicio_atual)]
    return ultimo, atual, anterior


def totais(df: pd.DataFrame) -> dict:
    fob, kg, unidades = df["fob_usd"].sum(), df["kg"].sum(), df["unidades"].sum()
    return {
        "fob_usd": fob,
        "unidades": unidades,
        "preco_medio": fob / unidades if unidades else None,
        "kg_unidade": kg / unidades if unidades else None,
    }


def variacao(atual, anterior) -> float | None:
    if atual is None or not anterior:
        return None
    return (atual / anterior - 1) * 100


def resumo_por_pais(atual: pd.DataFrame, anterior: pd.DataFrame) -> pd.DataFrame:
    """Valor, quantidade, preço e peso médios por país nos últimos 12 meses."""
    if atual.empty:
        return pd.DataFrame()
    agg = atual.groupby("pais")[["fob_usd", "kg", "unidades"]].sum()
    agg_ant = anterior.groupby("pais")["fob_usd"].sum()
    resumo = pd.DataFrame({
        "fob_usd": agg["fob_usd"],
        "unidades": agg["unidades"],
        "preco_medio": agg["fob_usd"] / agg["unidades"].where(agg["unidades"] > 0),
        "kg_unidade": agg["kg"] / agg["unidades"].where(agg["unidades"] > 0),
        "participacao": agg["fob_usd"] / agg["fob_usd"].sum() * 100,
        "variacao": (agg["fob_usd"] / agg_ant.reindex(agg.index).where(lambda s: s > 0) - 1) * 100,
    })
    return resumo.sort_values("fob_usd", ascending=False).reset_index()


def resumo_por_categoria(atual: pd.DataFrame, anterior: pd.DataFrame) -> pd.DataFrame:
    """Valor, unidades e preço médio por categoria de máquina nos últimos 12 meses."""
    if atual.empty:
        return pd.DataFrame()
    agg = atual.groupby("categoria")[["fob_usd", "unidades"]].sum()
    agg_ant = anterior.groupby("categoria")[["fob_usd", "unidades"]].sum().reindex(agg.index)
    resumo = pd.DataFrame({
        "fob_usd": agg["fob_usd"],
        "unidades": agg["unidades"],
        "preco_medio": agg["fob_usd"] / agg["unidades"].where(agg["unidades"] > 0),
        "participacao": agg["fob_usd"] / agg["fob_usd"].sum() * 100,
        "variacao": (agg["fob_usd"] / agg_ant["fob_usd"].where(agg_ant["fob_usd"] > 0) - 1) * 100,
    })
    return resumo.sort_values("fob_usd", ascending=False).reset_index()
