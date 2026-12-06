"""
mn_collector.py — Coleta de notícias via feeds RSS/Atom e páginas públicas do setor.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import re
import unicodedata
from html import unescape
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

import feedparser
import pandas as pd
import requests
import streamlit as st
from bs4 import BeautifulSoup

from monitor.mn_settings import (
    CACHE_TTL_FEEDS,
    CONEXAO_S,
    EMPRESA,
    MARCAS_MONITORADAS,
    PALAVRAS_CAMPO_AFETADO,
    PALAVRAS_CICLO_AGRICOLA,
    PALAVRAS_CLIMA_LAVOURA,
    PALAVRAS_CONTEXTO_AGRICOLA,
    PALAVRAS_CULTURAS_AGRICOLAS,
    PALAVRAS_MAQUINAS_AGRICOLAS,
    TEMAS,
    VERSAO_CLASSIFICADOR_RELEVANCIA,
)


# ── Helpers de detecção ───────────────────────────────────────────────────────

def _normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto.casefold())
    return "".join(caractere for caractere in texto if not unicodedata.combining(caractere))


def _contem_palavra_ou_expressao(texto: str, palavras: list[str]) -> bool:
    texto_normalizado = _normalizar(texto)
    return any(
        re.search(r"(?<!\w)" + re.escape(_normalizar(palavra)) + r"(?!\w)", texto_normalizado)
        for palavra in palavras
    )


def _limpar_html(texto: str) -> str:
    soup = BeautifulSoup(unescape(texto), "lxml")
    for elemento in soup(["script", "style"]):
        elemento.decompose()
    return re.sub(r"\s+", " ", soup.get_text(" ", strip=True)).strip()


def _termos_agricolas_na_mesma_frase(
    texto: str,
    primeiro_grupo: list[str],
    segundo_grupo: list[str],
) -> bool:
    frases = re.split(r"(?<=[.!?;])\s+|\n+", texto)
    return any(
        _contem_palavra_ou_expressao(frase, primeiro_grupo)
        and _contem_palavra_ou_expressao(frase, segundo_grupo)
        for frase in frases
    )


def _detectar_marcas(texto: str) -> str:
    encontrados = [
        nome for nome, palavras in MARCAS_MONITORADAS.items()
        if _contem_palavra_ou_expressao(texto, palavras)
    ]
    return "|".join(encontrados)


def _detectar_temas(texto: str) -> str:
    encontrados = [
        tema for tema, palavras in TEMAS.items()
        if _contem_palavra_ou_expressao(texto, palavras)
    ]
    return "|".join(encontrados)


def _menciona_empresa(texto: str) -> bool:
    palavras = EMPRESA.get("keywords") or []
    return bool(palavras) and _contem_palavra_ou_expressao(texto, palavras)


def _classificar_relevancia(texto: str) -> tuple[bool, str]:
    if _menciona_empresa(texto):
        return True, "Menção à empresa monitorada"

    marcas = _detectar_marcas(texto)
    if marcas:
        return True, "Marca: " + ", ".join(marcas.split("|"))

    if _termos_agricolas_na_mesma_frase(
        texto,
        PALAVRAS_MAQUINAS_AGRICOLAS,
        PALAVRAS_CONTEXTO_AGRICOLA,
    ):
        return True, "Máquinas agrícolas / pulverização"

    if _termos_agricolas_na_mesma_frase(
        texto,
        PALAVRAS_CULTURAS_AGRICOLAS,
        PALAVRAS_CICLO_AGRICOLA,
    ):
        return True, "Perspectiva de safra / cultura agrícola"

    if _termos_agricolas_na_mesma_frase(
        texto,
        PALAVRAS_CLIMA_LAVOURA,
        PALAVRAS_CONTEXTO_AGRICOLA + PALAVRAS_CULTURAS_AGRICOLAS + PALAVRAS_CAMPO_AFETADO,
    ):
        return True, "Clima e lavouras"

    return False, ""


def _parse_data(entry) -> datetime:
    for campo in ("published", "updated"):
        valor = getattr(entry, campo, None)
        if valor:
            try:
                return parsedate_to_datetime(valor).astimezone(timezone.utc)
            except Exception:
                pass
    return datetime.now(timezone.utc)


def _detalhes_agrolink(session: requests.Session, url: str) -> tuple[datetime | None, str]:
    """Data de publicação e descrição da matéria. Falhas são ignoradas em silêncio."""
    try:
        resposta = session.get(url, timeout=(CONEXAO_S, 10))
        resposta.raise_for_status()
    except requests.RequestException:
        return None, ""

    html = resposta.text
    soup = BeautifulSoup(html, "lxml")
    descricao_el = soup.select_one("meta[name='description'], meta[property='og:description']")
    descricao = (descricao_el.get("content") or "").strip() if descricao_el else ""

    # A data fica nos dados estruturados (JSON-LD); <time> é o formato antigo.
    encontrada = re.search(r'"datePublished"\s*:\s*"([^"]+)"', html)
    if encontrada:
        valor = encontrada.group(1)
    else:
        elemento_data = soup.select_one("time[datetime]")
        valor = elemento_data.get("datetime", "") if elemento_data else ""

    try:
        data = datetime.fromisoformat(re.sub(r"\s+", "", valor).replace("Z", "+00:00"))
    except ValueError:
        return None, descricao

    if data.tzinfo is None:
        data = data.replace(tzinfo=ZoneInfo("America/Sao_Paulo"))
    return data.astimezone(timezone.utc), descricao


def _data_local(data_texto: str, formatos: tuple[str, ...]) -> datetime | None:
    for formato in formatos:
        try:
            data = datetime.strptime(data_texto, formato)
            return data.replace(tzinfo=ZoneInfo("America/Sao_Paulo")).astimezone(timezone.utc)
        except ValueError:
            continue
    return None


def _registro_site(
    fonte: str,
    titulo: str,
    resumo: str,
    link: str,
    data: datetime | None,
) -> dict | None:
    texto = f"{titulo} {resumo}"
    relevante, motivo_relevancia = _classificar_relevancia(texto)
    if not titulo or not relevante or data is None:
        return None

    return {
        "data": data,
        "titulo": titulo,
        "resumo": resumo[:400],
        "link": link,
        "fonte": fonte,
        "marcas": _detectar_marcas(texto),
        "temas": _detectar_temas(texto),
        "menciona_empresa": _menciona_empresa(texto),
        "relevante": relevante,
        "motivo_relevancia": motivo_relevancia,
    }


def _buscar_pagina(session: requests.Session, url: str, fonte: str) -> BeautifulSoup | None:
    try:
        resposta = session.get(url, timeout=(CONEXAO_S, 15))
        resposta.raise_for_status()
    except requests.RequestException as erro:
        st.warning(f"{fonte} — erro ao acessar notícias: {erro}")
        return None
    return BeautifulSoup(resposta.text, "lxml")


def _data_embrapa(texto: str) -> datetime | None:
    encontrado = re.search(r"Data de publica[cç][aã]o:\s*(\d{2}/\d{2}/\d{2,4})", texto)
    if not encontrado:
        return None
    return _data_local(encontrado.group(1), ("%d/%m/%y", "%d/%m/%Y"))


# ── Coleta principal ──────────────────────────────────────────────────────────

@st.cache_data(ttl=CACHE_TTL_FEEDS)
def coletar_noticias(
    feeds: list,
    versao_classificador: str = VERSAO_CLASSIFICADOR_RELEVANCIA,
) -> pd.DataFrame:
    """
    Coleta notícias de todos os feeds RSS/Atom definidos em mn_settings.FEEDS.
    Retorna DataFrame no formato padrão do monitor. A versão também invalida
    o cache quando os critérios de relevância mudam.
    """
    registros = []

    for feed_cfg in feeds:
        try:
            resposta = requests.get(
                feed_cfg["url"],
                headers={"User-Agent": "Mozilla/5.0 (compatible; PainelAgroMonitor/1.0)"},
                timeout=(CONEXAO_S, 15),
            )
            resposta.raise_for_status()
            parsed = feedparser.parse(resposta.content)
        except Exception as e:
            st.warning(f"{feed_cfg['fonte']} — erro ao ler o feed: {e}")
            continue

        for entry in parsed.entries:
            titulo = entry.get("title",   "").strip()
            resumo_html = entry.get("summary", entry.get("description", ""))
            resumo = _limpar_html(resumo_html)
            link   = entry.get("link",    feed_cfg["url"])

            if not titulo:
                continue

            texto_completo = f"{titulo} {resumo}"
            marcas   = _detectar_marcas(texto_completo)
            temas          = _detectar_temas(texto_completo)
            empresa        = _menciona_empresa(texto_completo)
            relevante, motivo_relevancia = _classificar_relevancia(texto_completo)

            registros.append({
                "data":           _parse_data(entry),
                "titulo":         titulo,
                "resumo":         resumo[:400],
                "link":           link,
                "fonte":          feed_cfg["fonte"],
                "marcas":   marcas,
                "temas":          temas,
                "menciona_empresa": empresa,
                "relevante":      relevante,
                "motivo_relevancia": motivo_relevancia,
            })

    if not registros:
        return pd.DataFrame(columns=[
            "data", "titulo", "resumo", "link", "fonte",
            "marcas", "temas", "menciona_empresa", "relevante",
            "motivo_relevancia",
        ])

    df = pd.DataFrame(registros)
    return df.sort_values("data", ascending=False).reset_index(drop=True)


@st.cache_data(ttl=CACHE_TTL_FEEDS)
def coletar_agrolink() -> pd.DataFrame:
    """Coleta notícias relevantes da página pública de últimas notícias do Agrolink."""
    colunas = [
        "data", "titulo", "resumo", "link", "fonte",
        "marcas", "temas", "menciona_empresa", "relevante",
        "motivo_relevancia",
    ]
    url_noticias = "https://www.agrolink.com.br/noticias/"
    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0 (compatible; PainelAgroMonitor/1.0)"})

    try:
        resposta = session.get(url_noticias, timeout=(CONEXAO_S, 15))
        resposta.raise_for_status()
    except requests.RequestException as erro:
        st.warning(f"Agrolink — erro ao acessar notícias: {erro}")
        return pd.DataFrame(columns=colunas)

    # As notícias são localizadas pelo formato do link (/noticias/titulo_123456.html),
    # que é mais estável que as classes de layout do site.
    soup = BeautifulSoup(resposta.text, "lxml")
    noticias = {}
    for link_el in soup.select("a[href]"):
        href = link_el["href"]
        if not re.search(r"/noticias/[^/?#]+_\d+\.html", href):
            continue
        titulo_el = link_el.select_one("h1, h2, h3, h4")
        if titulo_el is None:
            continue
        link = urljoin(url_noticias, href.split("?", 1)[0].split("#", 1)[0])
        noticias.setdefault(link, titulo_el.get_text(" ", strip=True))
        if len(noticias) >= 30:
            break

    if not noticias:
        return pd.DataFrame(columns=colunas)

    with ThreadPoolExecutor(max_workers=6) as executor:
        detalhes = list(executor.map(lambda link: _detalhes_agrolink(session, link), noticias))

    registros = []
    for (link, titulo), (data, resumo) in zip(noticias.items(), detalhes):
        texto = f"{titulo} {resumo}"
        relevante, motivo_relevancia = _classificar_relevancia(texto)
        if not titulo or not relevante or data is None:
            continue

        registros.append({
            "data": data,
            "titulo": titulo,
            "resumo": resumo[:400],
            "link": link,
            "fonte": "Agrolink",
            "marcas": _detectar_marcas(texto),
            "temas": _detectar_temas(texto),
            "menciona_empresa": _menciona_empresa(texto),
            "relevante": relevante,
            "motivo_relevancia": motivo_relevancia,
        })

    if not registros:
        return pd.DataFrame(columns=colunas)

    return pd.DataFrame(registros, columns=colunas).sort_values(
        "data", ascending=False
    ).reset_index(drop=True)


@st.cache_data(ttl=CACHE_TTL_FEEDS)
def coletar_embrapa() -> pd.DataFrame:
    """Coleta notícias relevantes da busca pública de notícias da Embrapa."""
    url = "https://www.embrapa.br/busca-de-noticias"
    fonte = "Embrapa"
    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0 (compatible; PainelAgroMonitor/1.0)"})
    soup = _buscar_pagina(session, url, fonte)
    if soup is None:
        return pd.DataFrame()

    registros = []
    cards = [card for card in soup.select("div.conteudo") if card.select_one("a[href*='/noticia/']")]
    if not cards:
        st.warning("Embrapa — nenhum card de notícia encontrado na página.")

    for card in cards[:20]:
        link_el = card.select_one("a[href*='/noticia/']")
        if link_el is None:
            continue

        titulo = link_el.get_text(" ", strip=True)
        resumo = card.get_text(" ", strip=True).replace(titulo, "", 1)
        resumo = re.sub(r"Data de publica[cç][aã]o:.*$", "", resumo).strip(" |.-")
        link = urljoin(url, link_el["href"].split("?", 1)[0].split("#", 1)[0])
        registro = _registro_site(fonte, titulo, resumo, link, _data_embrapa(card.get_text(" ", strip=True)))
        if registro:
            registros.append(registro)

    return pd.DataFrame(registros)


@st.cache_data(ttl=CACHE_TTL_FEEDS)
def coletar_mapa() -> pd.DataFrame:
    """Coleta notícias relevantes da página pública de notícias do MAPA."""
    url = "https://www.gov.br/agricultura/pt-br/assuntos/noticias"
    fonte = "MAPA"
    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0 (compatible; PainelAgroMonitor/1.0)"})
    soup = _buscar_pagina(session, url, fonte)
    if soup is None:
        return pd.DataFrame()

    registros = []
    # soupsieve 4 não aceita seletores compostos dentro de :has(); filtramos em Python.
    cards = [card for card in soup.select("div.conteudo") if card.select_one("h2 a[href]")]
    if not cards:
        st.warning("MAPA — nenhum card de notícia encontrado na página.")

    for card in cards[:20]:
        titulo_el = card.select_one("h2 a[href]")
        data_el = card.select_one(".data")
        if titulo_el is None or data_el is None:
            continue

        titulo = titulo_el.get_text(" ", strip=True)
        resumo_el = card.select_one(".descricao")
        resumo = resumo_el.get_text(" ", strip=True) if resumo_el else ""
        data = _data_local(data_el.get_text(" ", strip=True), ("%d/%m/%Y",))
        registro = _registro_site(
            fonte,
            titulo,
            resumo,
            urljoin(url, titulo_el["href"]),
            data,
        )
        if registro:
            registros.append(registro)

    return pd.DataFrame(registros)


@st.cache_data(ttl=CACHE_TTL_FEEDS)
def coletar_revista_cultivar() -> pd.DataFrame:
    """Coleta notícias relevantes da página inicial da Revista Cultivar."""
    url = "https://revistacultivar.com.br/"
    fonte = "Revista Cultivar"
    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0 (compatible; PainelAgroMonitor/1.0)"})
    soup = _buscar_pagina(session, url, fonte)
    if soup is None:
        return pd.DataFrame()

    registros = []
    links = soup.select("a[href*='/noticias/']")
    if not links:
        st.warning("Revista Cultivar — nenhum card de notícia encontrado na página.")

    links_vistos = set()
    for link_el in links:
        link = link_el.get("href", "")
        if link in links_vistos or "/noticias?" in link:
            continue

        titulo_el = link_el.select_one("h2, h3")
        if titulo_el is None:
            continue
        links_vistos.add(link)
        titulo = titulo_el.get_text(" ", strip=True)
        resumo_el = link_el.select_one("p")
        resumo = resumo_el.get_text(" ", strip=True) if resumo_el else ""
        texto_card = link_el.get_text(" ", strip=True)
        data_encontrada = re.search(
            r"(\d{2}\.\d{2}\.\d{4})\s*\|\s*(\d{2}:\d{2})\s*\(UTC\s*-3\)",
            texto_card,
        )
        data = None
        if data_encontrada:
            data = _data_local(
                f"{data_encontrada.group(1)} {data_encontrada.group(2)}",
                ("%d.%m.%Y %H:%M",),
            )
        registro = _registro_site(
            fonte,
            titulo,
            resumo,
            urljoin(url, link),
            data,
        )
        if registro:
            registros.append(registro)
        if len(links_vistos) >= 40:
            break

    return pd.DataFrame(registros)

def coletar_todas_noticias(feeds: list | None = None) -> pd.DataFrame:
    """Feeds RSS + páginas públicas do setor numa tabela só; uma fonte com erro não derruba as outras."""
    from monitor.mn_settings import FEEDS

    partes = []
    for coletor in (lambda: coletar_noticias(feeds or FEEDS, VERSAO_CLASSIFICADOR_RELEVANCIA),
                    coletar_agrolink, coletar_embrapa, coletar_mapa, coletar_revista_cultivar):
        try:
            parte = coletor()
        except Exception:  # layout novo de um site não interrompe a coleta
            continue
        if not parte.empty:
            partes.append(parte)
    if not partes:
        return pd.DataFrame()
    return pd.concat(partes, ignore_index=True).sort_values("data", ascending=False)
