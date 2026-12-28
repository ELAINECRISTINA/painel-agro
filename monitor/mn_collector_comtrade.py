"""Importações de máquinas agrícolas pelos países da América Latina (UN Comtrade)."""

import os
import time
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import requests
import streamlit as st

from monitor.mn_settings import (
    CACHE_TTL_COMTRADE,
    COMTRADE_ANO_INICIO,
    COMTRADE_ORIGENS,
    COMTRADE_PAISES,
    CONEXAO_S,
    SH6_MAQUINAS,
)

URL_PUBLICA = "https://comtradeapi.un.org/public/v1/preview/C/A/HS"
URL_COM_CHAVE = "https://comtradeapi.un.org/data/v1/get/C/A/HS"
URL_PARCEIROS = "https://comtradeapi.un.org/files/v1/app/reference/partnerAreas.json"
PORTAL_COMTRADE = "https://comtradeplus.un.org/"

CODIGO_MUNDO, CODIGO_BRASIL, CODIGO_CHINA = 0, 76, 156
MAX_LINHAS_PUBLICA = 500

COLUNAS = ["ano", "pais", "parceiro_codigo", "parceiro", "valor_usd", "kg"]

# Base salva no repositório. Os dados são anuais e mudam pouco, e a API pública pode
# levar minutos para responder; com a base, as páginas abrem na hora. Ela é refeita
# por scripts/atualizar_monitor.py e só é trocada pela consulta ao vivo depois de vencida.
ARQUIVO_BASE = Path(__file__).resolve().parent.parent / "data" / "comtrade_maquinas.csv"
BASE_VALIDADE_DIAS = 120
COLUNAS_BASE = ["ano", "pais_codigo", "parceiro_codigo", "valor_usd", "kg"]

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


def _montar(bruto: pd.DataFrame, nomes: dict[int, str]) -> pd.DataFrame:
    """Converte as colunas da API (ou da base salva) no formato usado pelas páginas."""
    paises = {codigo: nome for nome, codigo in COMTRADE_PAISES.items()}
    parceiro = pd.to_numeric(bruto["parceiro_codigo"], errors="coerce").astype("Int64")
    df = pd.DataFrame({
        "ano": pd.to_numeric(bruto["ano"], errors="coerce").astype("Int64"),
        "pais": pd.to_numeric(bruto["pais_codigo"], errors="coerce").map(paises),
        "parceiro_codigo": parceiro,
        "parceiro": parceiro.map(lambda c: nomes.get(int(c), f"Código {c}") if pd.notna(c) else None),
        "valor_usd": pd.to_numeric(bruto["valor_usd"], errors="coerce"),
        "kg": pd.to_numeric(bruto["kg"], errors="coerce").where(lambda v: v > 0),
    })
    df = df.dropna(subset=["pais", "valor_usd", "parceiro_codigo"])
    df["parceiro_codigo"] = df["parceiro_codigo"].astype(int)
    # Em caso de linhas repetidas para o mesmo país/origem/ano, fica a de maior valor.
    df = (
        df.sort_values("valor_usd", ascending=False)
        .drop_duplicates(["ano", "pais", "parceiro_codigo"])
        .reset_index(drop=True)
    )
    return df[COLUNAS]


def ler_base(arquivo: Path = ARQUIVO_BASE) -> tuple[pd.DataFrame, date | None]:
    """Base salva e a data em que foi gerada (primeira linha: '# gerado_em: AAAA-MM-DD')."""
    if not arquivo.exists():
        return pd.DataFrame(columns=COLUNAS), None
    with arquivo.open(encoding="utf-8") as f:
        cabecalho = f.readline()
    try:
        gerada = datetime.strptime(cabecalho.split(":", 1)[1].strip(), "%Y-%m-%d").date()
    except (IndexError, ValueError):
        gerada = None
    bruto = pd.read_csv(arquivo, comment="#")
    return _montar(bruto, {**PARCEIROS_PT}), gerada


def salvar_base(df: pd.DataFrame, arquivo: Path = ARQUIVO_BASE) -> Path:
    """Grava a base no formato de ler_base (códigos, sem nomes)."""
    codigos = dict(COMTRADE_PAISES)
    base = pd.DataFrame({
        "ano": df["ano"], "pais_codigo": df["pais"].map(codigos), "parceiro_codigo": df["parceiro_codigo"],
        "valor_usd": df["valor_usd"].round(2), "kg": df["kg"].round(1),
    })
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    with arquivo.open("w", encoding="utf-8", newline="") as f:
        f.write(f"# gerado_em: {date.today():%Y-%m-%d}\n")
        base[COLUNAS_BASE].to_csv(f, index=False)
    return arquivo


@st.cache_data(ttl=CACHE_TTL_COMTRADE)
def coletar_comtrade(
    hs: tuple[str, ...] = tuple(SH6_MAQUINAS),
    ano_inicio: int = COMTRADE_ANO_INICIO,
    usar_base: bool = True,
) -> tuple[pd.DataFrame, str, list[str]]:
    """
    Importações de máquinas agrícolas (valor e peso, somando os códigos) de cada país
    por origem e ano. Usa a base salva enquanto ela estiver dentro da validade.
    Retorna (dados, modo de acesso, avisos).
    """
    salva, gerada = ler_base() if usar_base else (pd.DataFrame(columns=COLUNAS), None)
    if not salva.empty and gerada and (date.today() - gerada).days <= BASE_VALIDADE_DIAS:
        return salva, f"base salva em {gerada:%d/%m/%Y}", []

    chave = _chave_api()
    anos = [str(a) for a in range(ano_inicio, date.today().year)]
    codigos = {codigo: nome for nome, codigo in COMTRADE_PAISES.items()}
    base = {
        "reporterCode": ",".join(str(c) for c in codigos),
        "partnerCode": ",".join(str(c) for c in COMTRADE_ORIGENS),
        "cmdCode": ",".join(hs),
        # Soma os códigos de produto: uma linha por país, origem e ano.
        "aggregateBy": "cmdCode",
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
        if not salva.empty:  # a fonte não respondeu: fica a base, mesmo vencida
            return salva, f"base salva em {gerada:%d/%m/%Y}" if gerada else "base salva", avisos
        return pd.DataFrame(columns=COLUNAS), modo, avisos

    bruto = pd.DataFrame(linhas).rename(columns={
        "period": "ano", "reporterCode": "pais_codigo", "partnerCode": "parceiro_codigo",
        "primaryValue": "valor_usd", "netWgt": "kg",
    })
    return _montar(bruto, _nomes_parceiros()), modo, avisos


# ── Análise ───────────────────────────────────────────────────────────────────

def _total(grupo: pd.DataFrame) -> float:
    mundo = grupo.loc[grupo["parceiro_codigo"] == CODIGO_MUNDO, "valor_usd"]
    if not mundo.empty:
        return float(mundo.iloc[0])
    return float(grupo["valor_usd"].sum())


def _origem(grupo: pd.DataFrame, codigo: int) -> pd.Series:
    linha = grupo[grupo["parceiro_codigo"] == codigo]
    return linha.iloc[0] if not linha.empty else None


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
        linhas.append({
            "pais": pais,
            "mercado_usd": total,
            "crescimento": (total / total_ant - 1) * 100 if total_ant else None,
            "valor_brasil": valor_brasil,
            "valor_china": valor_china,
            "valor_outros": max(total - valor_brasil - valor_china, 0.0),
            "fatia_brasil": valor_brasil / total * 100,
            "fatia_china": valor_china / total * 100,
            "nao_brasil_usd": total - valor_brasil,
            "principal_origem": principal["parceiro"] if principal is not None else "—",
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
    """Principais origens de um país em um ano (o resto em "Demais origens"), com a participação."""
    grupo = df[(df["pais"] == pais) & (df["ano"] == ano)]
    total = _total(grupo)
    origens = grupo[grupo["parceiro_codigo"] != CODIGO_MUNDO].copy()
    if origens.empty or not total:
        return pd.DataFrame()
    origens = origens.sort_values("valor_usd", ascending=False)
    demais = total - origens["valor_usd"].sum()
    if demais > 0.005 * total:
        origens = pd.concat([origens, pd.DataFrame([{
            "ano": ano, "pais": pais, "parceiro_codigo": -1, "parceiro": "Demais origens",
            "valor_usd": demais, "kg": None,
        }])], ignore_index=True)
    origens["participacao"] = origens["valor_usd"] / total * 100
    return origens.reset_index(drop=True)
