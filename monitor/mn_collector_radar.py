"""Radar de lançamentos de pulverizadores (com foco em costais a bateria) no Google News."""

import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode

import feedparser
import pandas as pd
import requests
import streamlit as st

from monitor.mn_collector import _normalizar, _parse_data
from monitor.mn_collector_latam import _titulo_sem_fonte
from monitor.mn_settings import (
    CONEXAO_S,
    RADAR_BUSCAS,
    RADAR_DIAS,
    RADAR_FONTES_IGNORADAS,
    RADAR_MARCAS,
    RADAR_SEGMENTOS,
    RADAR_TERMOS_BATERIA,
    RADAR_TERMOS_COMBUSTAO,
    RADAR_TERMOS_ESTUDO,
    RADAR_TERMOS_LANCAMENTO,
    RADAR_TERMOS_PRODUTO,
    RADAR_TERMOS_RUIDO,
)

URL_GOOGLE_NEWS = "https://news.google.com/rss/search"
CACHE_TTL_RADAR = 3600
VERSAO_RADAR = "radar-v5"
EDICOES = {"BR": "Brasil", "MX": "México", "CO": "Colômbia", "PE": "Peru", "AR": "Argentina",
           "US": "EUA", "IN": "Índia"}
IDIOMAS_GOOGLE = {"pt": ("pt-BR", "pt-419"), "es": ("es-419", "es-419"), "en": ("en-{edicao}", "en")}
TAMANHO_LOTE_MARCAS = 6  # o Google News aceita bem até ~6 termos em OR

COLUNAS = [
    "data", "titulo", "fonte", "link", "idioma", "edicao", "segmento",
    "energia", "lancamento", "estudo_mercado", "marcas",
]


def _padrao(termos: list[str]) -> re.Pattern:
    alternativas = "|".join(re.escape(_normalizar(t)) for t in sorted(termos, key=len, reverse=True))
    return re.compile(rf"(?<!\w)(?:{alternativas})(?!\w)")


PADRAO_PRODUTO = _padrao(RADAR_TERMOS_PRODUTO)
PADRAO_RUIDO = _padrao(RADAR_TERMOS_RUIDO)
PADRAO_BATERIA = re.compile(_padrao(RADAR_TERMOS_BATERIA).pattern + r"|(?<!\w)\d{1,2}\s?v(?!\w)")
PADRAO_COMBUSTAO = _padrao(RADAR_TERMOS_COMBUSTAO)
PADRAO_LANCAMENTO = _padrao(RADAR_TERMOS_LANCAMENTO)
PADRAO_ESTUDO = _padrao(RADAR_TERMOS_ESTUDO)
PADROES_SEGMENTO = {nome: _padrao(termos) for nome, termos in RADAR_SEGMENTOS.items()}
PADROES_MARCA = {nome: _padrao(termos) for nome, termos in RADAR_MARCAS.items()}


def classificar(titulo: str) -> dict | None:
    """Classifica um título; retorna None quando não é sobre pulverizadores."""
    texto = _normalizar(titulo)
    if not PADRAO_PRODUTO.search(texto) or PADRAO_RUIDO.search(texto):
        return None
    segmento = next((nome for nome, p in PADROES_SEGMENTO.items() if p.search(texto)), "Outros")
    if PADRAO_BATERIA.search(texto):
        energia = "Bateria/elétrico"
    elif PADRAO_COMBUSTAO.search(texto):
        energia = "Combustão"
    else:
        energia = "Não informado"
    return {
        "segmento": segmento,
        "energia": energia,
        "lancamento": bool(PADRAO_LANCAMENTO.search(texto)),
        "estudo_mercado": bool(PADRAO_ESTUDO.search(texto)),
        "marcas": "|".join(nome for nome, p in PADROES_MARCA.items() if p.search(texto)),
    }


def _consultas() -> list[tuple[str, str, str]]:
    """(idioma, edição, consulta) para todas as buscas, incluindo as de marcas."""
    marcas = [termos[0] for termos in RADAR_MARCAS.values()]
    lotes = [marcas[i:i + TAMANHO_LOTE_MARCAS] for i in range(0, len(marcas), TAMANHO_LOTE_MARCAS)]
    consultas = []
    for idioma, cfg in RADAR_BUSCAS.items():
        buscas = list(cfg["consultas"]) + [
            "(" + " OR ".join(f'"{m}"' for m in lote) + f") {cfg['termo_marcas']}" for lote in lotes
        ]
        consultas += [(idioma, edicao, busca) for edicao in cfg["edicoes"] for busca in buscas]
    return consultas


def _buscar(idioma: str, edicao: str, consulta: str, dias: int) -> tuple[list[dict], str | None]:
    hl, ceid = (valor.format(edicao=edicao) for valor in IDIOMAS_GOOGLE[idioma])
    url = URL_GOOGLE_NEWS + "?" + urlencode({
        "q": f"{consulta} when:{dias}d", "hl": hl, "gl": edicao, "ceid": f"{edicao}:{ceid}",
    })
    try:
        resposta = requests.get(url, headers={"User-Agent": "Mozilla/5.0 (compatible; PainelAgroMonitor/1.0)"},
                                timeout=(CONEXAO_S, 20))
        resposta.raise_for_status()
    except requests.RequestException as erro:
        return [], f"{edicao}: {erro}"
    registros = []
    for entrada in feedparser.parse(resposta.content).entries:
        fonte = (entrada.get("source") or {}).get("title", "") or "Google News"
        if any(ignorada in fonte.casefold() for ignorada in RADAR_FONTES_IGNORADAS):
            continue
        titulo = _titulo_sem_fonte(entrada.get("title", ""), fonte)
        classe = classificar(titulo) if titulo else None
        if classe:
            registros.append({"data": _parse_data(entrada), "titulo": titulo, "fonte": fonte,
                              "link": entrada.get("link", ""), "idioma": idioma,
                              "edicao": EDICOES.get(edicao, edicao), **classe})
    return registros, None


@st.cache_data(ttl=CACHE_TTL_RADAR)
def coletar_radar(dias: int = RADAR_DIAS, versao: str = VERSAO_RADAR) -> tuple[pd.DataFrame, list[str]]:
    """Notícias sobre pulverizadores, sem repetição, classificadas. Retorna (dados, erros)."""
    consultas = _consultas()
    with ThreadPoolExecutor(max_workers=6) as executor:
        resultados = list(executor.map(lambda c: _buscar(*c, dias), consultas))
    erros = [erro for _, erro in resultados if erro]
    registros = [r for lista, _ in resultados for r in lista]
    if not registros:
        return pd.DataFrame(columns=COLUNAS), erros

    df = pd.DataFrame(registros, columns=COLUNAS)
    df = df[df["data"] >= pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=dias)]
    df["chave"] = df["titulo"].map(_normalizar).str.replace(r"\W+", " ", regex=True).str.strip()
    df = df.sort_values("data", ascending=False).drop_duplicates("chave")
    return df.drop(columns="chave").reset_index(drop=True), erros
