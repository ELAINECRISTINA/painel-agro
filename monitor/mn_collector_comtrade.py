"""Importações de pulverizadores costais pelos países da América Latina (UN Comtrade)."""

import os
import time
from datetime import date

import pandas as pd
import requests
import streamlit as st

from monitor.mn_settings import (
    CACHE_TTL_COMTRADE,
    COMTRADE_ANO_INICIO,
    COMTRADE_PAISES,
    CONEXAO_S,
    HS_COSTAIS,
    PESO_MIN_PERFIL_COSTAL_KG,
    VALOR_MIN_PERFIL_COSTAL_USD,
)

URL_PUBLICA = "https://comtradeapi.un.org/public/v1/preview/C/A/HS"
URL_COM_CHAVE = "https://comtradeapi.un.org/data/v1/get/C/A/HS"
URL_PARCEIROS = "https://comtradeapi.un.org/files/v1/app/reference/partnerAreas.json"
PORTAL_COMTRADE = "https://comtradeplus.un.org/"

CODIGO_MUNDO, CODIGO_BRASIL, CODIGO_CHINA = 0, 76, 156
UNIDADE_NUMERO = 5  # qtyUnitCode 5 = número de itens
MAX_LINHAS_PUBLICA = 500

COLUNAS = ["ano", "pais", "parceiro_codigo", "parceiro", "valor_usd", "unidades", "kg"]

PARCEIROS_PT = {
    0: "Mundo", 76: "Brasil", 156: "China", 344: "Hong Kong", 490: "Taiwan",
    842: "Estados Unidos", 276: "Alemanha", 724: "Espanha", 380: "Itália",
    392: "Japão", 764: "Tailândia", 170: "Colômbia", 484: "México", 32: "Argentina",
    152: "Chile", 604: "Peru", 218: "Equador", 600: "Paraguai", 858: "Uruguai",
    68: "Bolívia", 251: "França", 250: "França", 826: "Reino Unido", 356: "Índia",
    410: "Coreia do Sul", 704: "Vietnã", 458: "Malásia", 360: "Indonésia",
    792: "Turquia", 528: "Países Baixos", 56: "Bélgica", 124: "Canadá",
    752: "Suécia", 756: "Suíça", 40: "Áustria", 620: "Portugal", 616: "Polônia",
    203: "Tchéquia", 208: "Dinamarca", 246: "Finlândia", 372: "Irlanda", 376: "Israel",
    36: "Austrália", 554: "Nova Zelândia", 710: "África do Sul", 699: "Índia",
    188: "Costa Rica", 214: "República Dominicana", 222: "El Salvador",
    320: "Guatemala", 340: "Honduras", 558: "Nicarágua", 591: "Panamá",
    862: "Venezuela", 608: "Filipinas", 50: "Bangladesh", 586: "Paquistão",
}


def _chave_api() -> str | None:
    """Chave do Comtrade em .streamlit/secrets.toml ou na variável de ambiente."""
    try:
        chave = st.secrets.get("COMTRADE_API_KEY")
    except Exception:
        chave = None
    chave = (chave or os.environ.get("COMTRADE_API_KEY") or "").strip()
    # Ignora o texto de exemplo deixado no secrets.toml.
    if not chave or chave.upper().startswith("COLE-SUA-CHAVE"):
        return None
    return chave


@st.cache_data(ttl=30 * 86400)
def _nomes_parceiros() -> dict[int, str]:
    try:
        resposta = requests.get(URL_PARCEIROS, timeout=(CONEXAO_S, 30))
        resposta.raise_for_status()
        nomes = {int(p["id"]): p["text"] for p in resposta.json().get("results", [])}
    except (requests.RequestException, ValueError, KeyError, TypeError):
        nomes = {}
    nomes.update(PARCEIROS_PT)
    return nomes


def _get(url: str, params: dict, cabecalhos: dict) -> dict:
    """GET com uma nova tentativa quando a API limita a frequência (429)."""
    for tentativa in range(3):
        resposta = requests.get(url, params=params, headers=cabecalhos, timeout=(CONEXAO_S, 90))
        if resposta.status_code == 429 and tentativa < 2:
            time.sleep(3 * (tentativa + 1))
            continue
        resposta.raise_for_status()
        dados = resposta.json()
        if dados.get("error"):
            raise ValueError(dados["error"])
        return dados
    return {}


@st.cache_data(ttl=CACHE_TTL_COMTRADE)
def coletar_comtrade(
    hs: str = HS_COSTAIS,
    ano_inicio: int = COMTRADE_ANO_INICIO,
) -> tuple[pd.DataFrame, str, list[str]]:
    """
    Importações (valor, unidades e peso) de cada país por origem e ano.
    Retorna (dados, modo de acesso, avisos).
    """
    chave = _chave_api()
    anos = [str(a) for a in range(ano_inicio, date.today().year)]
    codigos = {codigo: nome for nome, codigo in COMTRADE_PAISES.items()}
    base = {
        "reporterCode": ",".join(str(c) for c in codigos),
        "cmdCode": hs,
        "flowCode": "M",
        # Totais sem quebra por regime aduaneiro, modal ou segundo parceiro.
        "partner2Code": 0,
        "customsCode": "C00",
        "motCode": 0,
    }

    if chave:
        url, cabecalhos, modo = URL_COM_CHAVE, {"Ocp-Apim-Subscription-Key": chave}, "com chave"
        lotes = [anos[i:i + 12] for i in range(0, len(anos), 12)]  # até 12 anos por consulta
    else:
        url, cabecalhos, modo = URL_PUBLICA, {}, "pública (sem chave)"
        lotes = [[ano] for ano in anos]  # a consulta pública aceita um ano por vez

    linhas, avisos = [], []
    for lote in lotes:
        try:
            dados = _get(url, {**base, "period": ",".join(lote)}, cabecalhos)
        except (requests.RequestException, ValueError) as erro:
            avisos.append(f"{', '.join(lote)}: {erro}")
            continue
        registros = dados.get("data") or []
        if not chave and len(registros) >= MAX_LINHAS_PUBLICA:
            avisos.append(f"{lote[0]}: resultado cortado no limite de {MAX_LINHAS_PUBLICA} linhas da consulta pública.")
        linhas.extend(registros)
        if not chave:
            time.sleep(1)  # respeita a frequência da consulta pública

    if not linhas:
        return pd.DataFrame(columns=COLUNAS), modo, avisos

    nomes = _nomes_parceiros()
    df = pd.DataFrame(linhas)
    df = pd.DataFrame({
        "ano": pd.to_numeric(df["period"], errors="coerce").astype("Int64"),
        "pais": df["reporterCode"].map(codigos),
        "parceiro_codigo": df["partnerCode"].astype(int),
        "parceiro": df["partnerCode"].astype(int).map(lambda c: nomes.get(c, f"Código {c}")),
        "valor_usd": pd.to_numeric(df["primaryValue"], errors="coerce"),
        "unidades": pd.to_numeric(df["qty"], errors="coerce").where(df["qtyUnitCode"] == UNIDADE_NUMERO),
        "kg": pd.to_numeric(df["netWgt"], errors="coerce").where(lambda s: s > 0),
    })
    df = df.dropna(subset=["pais", "valor_usd"])
    # Em caso de linhas repetidas para o mesmo país/origem/ano, fica a de maior valor.
    df = (
        df.sort_values("valor_usd", ascending=False)
        .drop_duplicates(["ano", "pais", "parceiro_codigo"])
        .reset_index(drop=True)
    )
    return df[COLUNAS], modo, avisos


# ── Análise ───────────────────────────────────────────────────────────────────

def aplicar_perfil_costal(df: pd.DataFrame) -> pd.DataFrame:
    """Mantém só as origens com perfil de costal (preço ou peso médio por unidade)."""
    origens = df[df["parceiro_codigo"] != CODIGO_MUNDO]
    preco = origens["valor_usd"] / origens["unidades"].where(origens["unidades"] > 0)
    peso = origens["kg"] / origens["unidades"].where(origens["unidades"] > 0)
    return origens[(preco >= VALOR_MIN_PERFIL_COSTAL_USD) | (peso >= PESO_MIN_PERFIL_COSTAL_KG)]


def _total(grupo: pd.DataFrame) -> float:
    mundo = grupo.loc[grupo["parceiro_codigo"] == CODIGO_MUNDO, "valor_usd"]
    if not mundo.empty:
        return float(mundo.iloc[0])
    return float(grupo["valor_usd"].sum())


def _origem(grupo: pd.DataFrame, codigo: int) -> pd.Series:
    linha = grupo[grupo["parceiro_codigo"] == codigo]
    return linha.iloc[0] if not linha.empty else None


def _preco(linha) -> float | None:
    if linha is None or not linha["unidades"] or pd.isna(linha["unidades"]):
        return None
    return linha["valor_usd"] / linha["unidades"]


def resumo_mercados(df: pd.DataFrame, ano: int) -> pd.DataFrame:
    """Uma linha por país: tamanho, crescimento, fatias de Brasil e China e principal origem."""
    linhas = []
    for pais, grupo in df[df["ano"] == ano].groupby("pais"):
        total = _total(grupo)
        if not total:
            continue
        anterior = df[(df["ano"] == ano - 1) & (df["pais"] == pais)]
        total_ant = _total(anterior) if not anterior.empty else None
        origens = grupo[grupo["parceiro_codigo"] != CODIGO_MUNDO]
        principal = origens.sort_values("valor_usd", ascending=False).iloc[0] if not origens.empty else None
        brasil, china = _origem(grupo, CODIGO_BRASIL), _origem(grupo, CODIGO_CHINA)
        valor_brasil = float(brasil["valor_usd"]) if brasil is not None else 0.0
        valor_china = float(china["valor_usd"]) if china is not None else 0.0
        mundo = _origem(grupo, CODIGO_MUNDO)
        linhas.append({
            "pais": pais,
            "mercado_usd": total,
            "crescimento": (total / total_ant - 1) * 100 if total_ant else None,
            "unidades": mundo["unidades"] if mundo is not None else origens["unidades"].sum(min_count=1),
            "valor_brasil": valor_brasil,
            "valor_china": valor_china,
            "valor_outros": max(total - valor_brasil - valor_china, 0.0),
            "fatia_brasil": valor_brasil / total * 100,
            "fatia_china": valor_china / total * 100,
            "nao_brasil_usd": total - valor_brasil,
            "principal_origem": principal["parceiro"] if principal is not None else "—",
            "preco_brasil": _preco(brasil),
            "preco_china": _preco(china),
        })
    return pd.DataFrame(linhas).sort_values("mercado_usd", ascending=False).reset_index(drop=True) if linhas else pd.DataFrame()


def serie_pais(df: pd.DataFrame, pais: str) -> pd.DataFrame:
    """Valor importado por ano, dividido entre Brasil, China e outras origens."""
    linhas = []
    for ano, grupo in df[df["pais"] == pais].groupby("ano"):
        total = _total(grupo)
        brasil = _origem(grupo, CODIGO_BRASIL)
        china = _origem(grupo, CODIGO_CHINA)
        valor_brasil = float(brasil["valor_usd"]) if brasil is not None else 0.0
        valor_china = float(china["valor_usd"]) if china is not None else 0.0
        for origem, valor in (("Brasil", valor_brasil), ("China", valor_china),
                              ("Outros", max(total - valor_brasil - valor_china, 0.0))):
            linhas.append({"ano": int(ano), "origem": origem, "valor_usd": valor,
                           "participacao": valor / total * 100 if total else 0.0})
    return pd.DataFrame(linhas)


def origens_pais(df: pd.DataFrame, pais: str, ano: int) -> pd.DataFrame:
    """Todas as origens de um país em um ano, com preço e peso médios."""
    grupo = df[(df["pais"] == pais) & (df["ano"] == ano)]
    total = _total(grupo)
    origens = grupo[grupo["parceiro_codigo"] != CODIGO_MUNDO].copy()
    if origens.empty or not total:
        return pd.DataFrame()
    unidades = origens["unidades"].where(origens["unidades"] > 0)
    origens["participacao"] = origens["valor_usd"] / total * 100
    origens["preco_medio"] = origens["valor_usd"] / unidades
    origens["kg_unidade"] = origens["kg"] / unidades
    return origens.sort_values("valor_usd", ascending=False).reset_index(drop=True)
