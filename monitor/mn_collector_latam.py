"""Notícias de agricultura, economia e clima de países da América Latina (Google News)."""

import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode

import feedparser
import pandas as pd
import requests
import streamlit as st

from monitor.mn_collector import (
    _contem_palavra_ou_expressao,
    _detectar_marcas,
    _menciona_empresa,
    _normalizar,
    _parse_data,
)
from monitor.mn_settings import (
    CONEXAO_S,
    DIAS_NOTICIAS_LATAM,
    GEO_OUTROS_PAISES,
    GEO_PAISES_LATAM,
    PAISES_LATAM,
    PALAVRAS_INTERESSE_LATAM,
    TEMAS_LATAM,
)

URL_GOOGLE_NEWS = "https://news.google.com/rss/search"
CACHE_TTL_LATAM = 1800
VERSAO_COLETOR_LATAM = "latam-v2"
PAIS_REGIONAL = "Regional"
# Países com edição própria no Google News: os resultados vêm da imprensa local.
PAISES_COM_EDICAO = {"AR", "CL", "CO", "MX", "PE"}

COLUNAS_LATAM = [
    "data", "pais", "titulo", "fonte", "link", "temas", "marcas",
    "menciona_empresa", "interesse_direto", "motivo_interesse",
]


def _url_busca(pais: dict, termos: str, dias: int) -> str:
    codigo = pais["codigo"]
    consulta = f'{termos} "{pais["busca"]}" when:{dias}d'
    return URL_GOOGLE_NEWS + "?" + urlencode({
        "q": consulta,
        "hl": "es-419",
        "gl": codigo,
        "ceid": f"{codigo}:es-419",
    })


def _titulo_sem_fonte(titulo: str, fonte: str) -> str:
    """O Google News acrescenta ' - Fonte' ao fim do título."""
    sufixo = f" - {fonte}"
    if fonte and titulo.endswith(sufixo):
        return titulo[: -len(sufixo)].strip()
    return titulo.strip()


def _classificar_interesse(texto: str) -> tuple[bool, str]:
    if _menciona_empresa(texto):
        return True, "Menção à empresa monitorada"
    marcas = _detectar_marcas(texto)
    if marcas:
        return True, "Marca: " + ", ".join(marcas.split("|"))
    if _contem_palavra_ou_expressao(texto, PALAVRAS_INTERESSE_LATAM):
        return True, "Máquinas agrícolas / pulverização"
    return False, ""


def _contar_citacoes(texto_normalizado: str, termos: list[str]) -> int:
    return sum(
        len(re.findall(r"(?<!\w)" + re.escape(_normalizar(termo)) + r"(?!\w)", texto_normalizado))
        for termo in termos
    )


def _atribuir_pais(titulo: str, encontrados_em: set[str]) -> str | None:
    """
    Decide o país da notícia. Retorna None quando o título só cita países que
    não acompanhamos (a notícia é descartada).
    """
    texto = _normalizar(titulo)
    citacoes = {
        pais: _contar_citacoes(texto, termos) for pais, termos in GEO_PAISES_LATAM.items()
    }
    maximo = max(citacoes.values())
    if maximo > 0:
        citados = [pais for pais, n in citacoes.items() if n == maximo]
        # Empate: prefere o país em cuja busca a notícia apareceu.
        preferidos = [pais for pais in citados if pais in encontrados_em]
        return (preferidos or citados)[0]

    if _contar_citacoes(texto, GEO_OUTROS_PAISES):
        return None
    if len(encontrados_em) == 1:
        return next(iter(encontrados_em))
    com_edicao = [p for p in encontrados_em if PAISES_LATAM[p]["codigo"] in PAISES_COM_EDICAO]
    if len(com_edicao) == 1:
        return com_edicao[0]
    return PAIS_REGIONAL


def _buscar(nome_pais: str, tema: str, dias: int) -> tuple[list[dict], str | None]:
    url = _url_busca(PAISES_LATAM[nome_pais], TEMAS_LATAM[tema], dias)
    try:
        resposta = requests.get(
            url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; PainelAgroMonitor/1.0)"},
            timeout=(CONEXAO_S, 20),
        )
        resposta.raise_for_status()
    except requests.RequestException as erro:
        return [], f"{nome_pais} / {tema}: {erro}"

    registros = []
    for entrada in feedparser.parse(resposta.content).entries:
        fonte = (entrada.get("source") or {}).get("title", "") or "Google News"
        titulo = _titulo_sem_fonte(entrada.get("title", ""), fonte)
        if not titulo:
            continue
        interesse, motivo = _classificar_interesse(titulo)
        registros.append({
            "data": _parse_data(entrada),
            "pais": nome_pais,
            "titulo": titulo,
            "fonte": fonte,
            "link": entrada.get("link", ""),
            "temas": tema,
            "marcas": _detectar_marcas(titulo),
            "menciona_empresa": _menciona_empresa(titulo),
            "interesse_direto": interesse,
            "motivo_interesse": motivo,
        })
    return registros, None


@st.cache_data(ttl=CACHE_TTL_LATAM)
def coletar_noticias_latam(
    dias: int = DIAS_NOTICIAS_LATAM,
    versao: str = VERSAO_COLETOR_LATAM,
) -> pd.DataFrame:
    """Busca cada combinação país × tema e junta os resultados sem repetição."""
    consultas = [(pais, tema) for pais in PAISES_LATAM for tema in TEMAS_LATAM]
    with ThreadPoolExecutor(max_workers=6) as executor:
        resultados = list(executor.map(lambda c: _buscar(c[0], c[1], dias), consultas))

    erros = [erro for _, erro in resultados if erro]
    if erros:
        st.warning(
            f"Google News — {len(erros)} de {len(consultas)} buscas falharam. "
            f"Exemplo: {erros[0]}"
        )

    registros = [registro for lista, _ in resultados for registro in lista]
    if not registros:
        return pd.DataFrame(columns=COLUNAS_LATAM)

    df = pd.DataFrame(registros, columns=COLUNAS_LATAM)
    # O Google News nem sempre respeita o "when:"; descarta o que for antigo.
    df = df[df["data"] >= pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=dias)]
    if df.empty:
        return pd.DataFrame(columns=COLUNAS_LATAM)
    # A mesma notícia aparece em vários temas e nas buscas de vários países:
    # junta tudo numa linha só e escolhe um único país pelo título.
    df["chave"] = df["titulo"].map(_normalizar).str.replace(r"\W+", " ", regex=True).str.strip()
    agrupado = df.groupby("chave")
    temas = agrupado["temas"].agg(
        lambda t: "|".join(sorted(set(t), key=list(TEMAS_LATAM).index))
    )
    encontrados_em = agrupado["pais"].agg(set)
    df = df.sort_values("data", ascending=False).drop_duplicates("chave")
    df["temas"] = df["chave"].map(temas)
    df["pais"] = [
        _atribuir_pais(titulo, encontrados_em[chave])
        for titulo, chave in zip(df["titulo"], df["chave"])
    ]
    df = df.dropna(subset=["pais"])
    return df.drop(columns="chave").reset_index(drop=True)
