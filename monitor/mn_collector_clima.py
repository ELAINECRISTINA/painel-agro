"""Previsão do tempo (Open-Meteo) e janela de pulverização por cidade."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import requests
import streamlit as st

from monitor.mn_settings import CACHE_TTL_CLIMA, CACHE_TTL_TENDENCIA, CONEXAO_S

URL_OPEN_METEO = "https://api.open-meteo.com/v1/forecast"
URL_ENSEMBLE = "https://ensemble-api.open-meteo.com/v1/ensemble"
# Conjunto do GFS (NOAA): 31 cenários, até 35 dias à frente.
MODELO_ENSEMBLE = "gfs_seamless"
LIMIAR_DIA_CHUVOSO_MM = 1.0
DIAS_ALTA_CONFIANCA = 10

VARIAVEIS_ENSEMBLE = {
    "precipitation_sum": "chuva_mm",
    "temperature_2m_max": "tmax_c",
    "temperature_2m_min": "tmin_c",
}

VARIAVEIS_HORARIAS = {
    "temperature_2m": "temperatura_c",
    "relative_humidity_2m": "umidade_pct",
    "precipitation": "chuva_mm",
    "precipitation_probability": "prob_chuva_pct",
    "wind_speed_10m": "vento_kmh",
    "wind_gusts_10m": "rajada_kmh",
}

VARIAVEIS_DIARIAS = {
    "temperature_2m_max": "temp_max_c",
    "temperature_2m_min": "temp_min_c",
    "precipitation_sum": "chuva_mm",
    "precipitation_probability_max": "prob_chuva_max_pct",
    "wind_speed_10m_max": "vento_max_kmh",
    "et0_fao_evapotranspiration": "et0_mm",
}

STATUS_FAVORAVEL = "Favorável"
STATUS_DESFAVORAVEL = "Desfavorável"
STATUS_FORA_HORARIO = "Fora do horário"


@st.cache_data(ttl=CACHE_TTL_CLIMA)
def coletar_previsao(cidades: list[dict], dias: int = 7) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Retorna (previsão horária, previsão diária) de todas as cidades."""
    vazio = pd.DataFrame(), pd.DataFrame()
    if not cidades:
        return vazio

    try:
        resposta = requests.get(
            URL_OPEN_METEO,
            params={
                "latitude": ",".join(str(c["lat"]) for c in cidades),
                "longitude": ",".join(str(c["lon"]) for c in cidades),
                "hourly": ",".join(VARIAVEIS_HORARIAS),
                "daily": ",".join(VARIAVEIS_DIARIAS),
                "timezone": "America/Sao_Paulo",
                "wind_speed_unit": "kmh",
                "forecast_days": dias,
            },
            timeout=(CONEXAO_S, 20),
        )
        resposta.raise_for_status()
        dados = resposta.json()
    except requests.RequestException as erro:
        st.warning(f"Open-Meteo — não foi possível consultar a previsão ({type(erro).__name__}).")
        return vazio
    except ValueError as erro:
        st.warning(f"Open-Meteo — resposta inválida: {erro}")
        return vazio

    # Com uma única coordenada a API devolve um objeto; com várias, uma lista.
    if isinstance(dados, dict):
        dados = [dados]
    if len(dados) != len(cidades):
        st.warning("Open-Meteo — a resposta não trouxe todas as cidades solicitadas.")
        return vazio

    horarios, diarios = [], []
    for cidade, local in zip(cidades, dados):
        try:
            df_h = pd.DataFrame(local["hourly"]).rename(columns=VARIAVEIS_HORARIAS)
            df_d = pd.DataFrame(local["daily"]).rename(columns=VARIAVEIS_DIARIAS)
        except (KeyError, TypeError, ValueError) as erro:
            st.warning(f"Open-Meteo — dados incompletos para {cidade['nome']}: {erro}")
            continue
        df_h.insert(0, "cidade", cidade["nome"])
        df_d.insert(0, "cidade", cidade["nome"])
        horarios.append(df_h)
        diarios.append(df_d)

    if not horarios:
        return vazio

    df_horario = pd.concat(horarios, ignore_index=True)
    df_horario["data_hora"] = pd.to_datetime(df_horario.pop("time"))
    df_horario["data"] = df_horario["data_hora"].dt.date
    df_horario["hora"] = df_horario["data_hora"].dt.hour

    df_diario = pd.concat(diarios, ignore_index=True)
    df_diario["data"] = pd.to_datetime(df_diario.pop("time")).dt.date

    return df_horario, df_diario


def _maximo_a_frente(serie: pd.Series, horas: int) -> pd.Series:
    """Máximo entre a hora atual e as `horas` seguintes."""
    return serie[::-1].rolling(horas + 1, min_periods=1).max()[::-1]


def classificar_janela(df_horario: pd.DataFrame, criterios: dict) -> pd.DataFrame:
    """Marca cada hora como favorável ou não à pulverização, com os motivos."""
    if df_horario.empty:
        return df_horario.assign(status=pd.Series(dtype=str), motivos=pd.Series(dtype=str))

    df = df_horario.sort_values(["cidade", "data_hora"]).reset_index(drop=True)
    horas_apos = criterios["horas_sem_chuva_apos"]
    por_cidade = df.groupby("cidade")
    chuva_a_frente = por_cidade["chuva_mm"].transform(
        lambda s: _maximo_a_frente(s.fillna(0), horas_apos)
    )
    prob_a_frente = por_cidade["prob_chuva_pct"].transform(
        lambda s: _maximo_a_frente(s.fillna(0), horas_apos)
    )

    regras = [
        (df["vento_kmh"] < criterios["vento_min_kmh"], "vento fraco (risco de inversão)"),
        (df["vento_kmh"] > criterios["vento_max_kmh"], "vento forte (deriva)"),
        (df["rajada_kmh"] > criterios["rajada_max_kmh"], "rajadas fortes"),
        (df["temperatura_c"] > criterios["temperatura_max_c"], "temperatura alta"),
        (df["umidade_pct"] < criterios["umidade_min_pct"], "umidade baixa"),
        (chuva_a_frente > 0, "chuva prevista"),
        (prob_a_frente > criterios["prob_chuva_max_pct"], "probabilidade de chuva alta"),
    ]

    motivos = pd.Series([[] for _ in range(len(df))], index=df.index)
    for condicao, texto in regras:
        for indice in df.index[condicao.fillna(False)]:
            motivos[indice].append(texto)

    dentro_horario = df["hora"].between(criterios["hora_inicio"], criterios["hora_fim"])
    df["motivos"] = motivos.apply(", ".join)
    df["status"] = STATUS_FAVORAVEL
    df.loc[df["motivos"] != "", "status"] = STATUS_DESFAVORAVEL
    df.loc[~dentro_horario, "status"] = STATUS_FORA_HORARIO
    df.loc[~dentro_horario, "motivos"] = "fora da janela de trabalho"
    return df


def _melhor_janela(horas_favoraveis: list[int]) -> str:
    """Maior sequência contínua de horas favoráveis, no formato 06h–10h."""
    melhor_inicio, melhor_tamanho = None, 0
    inicio, anterior = None, None
    for hora in sorted(horas_favoraveis):
        if anterior is None or hora != anterior + 1:
            inicio = hora
        tamanho = hora - inicio + 1
        if tamanho > melhor_tamanho:
            melhor_inicio, melhor_tamanho = inicio, tamanho
        anterior = hora
    if melhor_inicio is None:
        return "—"
    return f"{melhor_inicio:02d}h–{melhor_inicio + melhor_tamanho:02d}h"


def resumir_por_dia(df_classificado: pd.DataFrame, df_diario: pd.DataFrame) -> pd.DataFrame:
    """Junta a previsão diária com as horas favoráveis e a melhor janela do dia."""
    if df_classificado.empty or df_diario.empty:
        return pd.DataFrame()

    favoraveis = df_classificado[df_classificado["status"] == STATUS_FAVORAVEL]
    janelas = (
        favoraveis.groupby(["cidade", "data"])["hora"]
        .agg(horas_favoraveis="count", melhor_janela=lambda h: _melhor_janela(list(h)))
        .reset_index()
    )
    resumo = df_diario.merge(janelas, on=["cidade", "data"], how="left")
    resumo["horas_favoraveis"] = resumo["horas_favoraveis"].fillna(0).astype(int)
    resumo["melhor_janela"] = resumo["melhor_janela"].fillna("—")
    return resumo


# ── Tendência de 30 dias (conjunto de cenários) ───────────────────────────────

@st.cache_data(ttl=CACHE_TTL_TENDENCIA)
def coletar_tendencia(cidades: list[dict], dias: int = 30) -> pd.DataFrame:
    """Um registro por cidade, dia e cenário do conjunto (chuva, máx. e mín.)."""
    colunas = ["cidade", "data", "membro", *VARIAVEIS_ENSEMBLE.values()]
    vazio = pd.DataFrame(columns=colunas)
    if not cidades:
        return vazio

    try:
        resposta = requests.get(
            URL_ENSEMBLE,
            params={
                "latitude": ",".join(str(c["lat"]) for c in cidades),
                "longitude": ",".join(str(c["lon"]) for c in cidades),
                "models": MODELO_ENSEMBLE,
                "daily": ",".join(VARIAVEIS_ENSEMBLE),
                "timezone": "America/Sao_Paulo",
                "forecast_days": 35,
            },
            timeout=(CONEXAO_S, 40),
        )
        resposta.raise_for_status()
        dados = resposta.json()
    except requests.RequestException as erro:
        st.warning(f"Open-Meteo — não foi possível consultar a tendência de 30 dias ({type(erro).__name__}).")
        return vazio
    except ValueError as erro:
        st.warning(f"Open-Meteo — resposta de tendência inválida: {erro}")
        return vazio

    if isinstance(dados, dict):
        dados = [dados]
    if len(dados) != len(cidades):
        st.warning("Open-Meteo — a tendência não trouxe todas as cidades solicitadas.")
        return vazio

    hoje = datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    ultimo_dia = hoje + timedelta(days=dias - 1)

    partes = []
    for cidade, local in zip(cidades, dados):
        diario = local.get("daily") or {}
        if "time" not in diario:
            st.warning(f"Open-Meteo — tendência incompleta para {cidade['nome']}.")
            continue
        datas = pd.to_datetime(diario["time"]).date
        por_membro: dict[str, dict] = {}
        for chave, valores in diario.items():
            for variavel, coluna in VARIAVEIS_ENSEMBLE.items():
                if chave == variavel:
                    membro = "controle"
                elif chave.startswith(variavel + "_member"):
                    membro = chave.removeprefix(variavel + "_")
                else:
                    continue
                por_membro.setdefault(membro, {})[coluna] = valores
        for membro, valores in por_membro.items():
            df = pd.DataFrame({"data": datas, **valores})
            df.insert(0, "cidade", cidade["nome"])
            df.insert(2, "membro", membro)
            partes.append(df)

    if not partes:
        return vazio

    df = pd.concat(partes, ignore_index=True)
    df = df[(df["data"] >= hoje) & (df["data"] <= ultimo_dia)]
    return df.dropna(subset=list(VARIAVEIS_ENSEMBLE.values()), how="all")[colunas]


def _quantis(serie: pd.Series, prefixo: str, niveis: dict[str, float]) -> dict:
    return {f"{prefixo}_{nome}": serie.quantile(q) for nome, q in niveis.items()}


def resumir_tendencia_diaria(df_membros: pd.DataFrame) -> pd.DataFrame:
    """Mediana e faixa de incerteza por cidade e dia, e chance de chuva."""
    if df_membros.empty:
        return pd.DataFrame()

    linhas = []
    for (cidade, data), grupo in df_membros.groupby(["cidade", "data"]):
        chuva = grupo["chuva_mm"].dropna()
        linhas.append({
            "cidade": cidade,
            "data": data,
            **_quantis(chuva, "chuva", {"p25": 0.25, "mediana": 0.5, "p75": 0.75}),
            "prob_chuva_pct": (chuva >= LIMIAR_DIA_CHUVOSO_MM).mean() * 100,
            **_quantis(grupo["tmax_c"].dropna(), "tmax", {"p10": 0.1, "mediana": 0.5, "p90": 0.9}),
            **_quantis(grupo["tmin_c"].dropna(), "tmin", {"p10": 0.1, "mediana": 0.5, "p90": 0.9}),
        })
    df = pd.DataFrame(linhas)
    df["dia_horizonte"] = df.groupby("cidade").cumcount() + 1
    return df


def _periodos(datas: list) -> dict:
    """Agrupa os dias em semanas; o último período absorve os dias restantes."""
    datas = sorted(datas)
    semanas_completas, sobra = divmod(len(datas), 7)
    # Sobra de até 3 dias entra na última semana (30 dias → 7, 7, 7 e 9 dias).
    ultimo = max(semanas_completas - 1, 0) if sobra <= 3 else semanas_completas
    return {data: min(i // 7, ultimo) for i, data in enumerate(datas)}


def resumir_tendencia_semanal(df_membros: pd.DataFrame) -> pd.DataFrame:
    """Chuva acumulada por período (somada em cada cenário) e temperaturas médias."""
    if df_membros.empty:
        return pd.DataFrame()

    df = df_membros.copy()
    mapa = _periodos(df["data"].unique().tolist())
    df["periodo"] = df["data"].map(mapa)

    por_membro = (
        df.groupby(["cidade", "periodo", "membro"])
        .agg(chuva_mm=("chuva_mm", "sum"), tmax_c=("tmax_c", "mean"), tmin_c=("tmin_c", "mean"))
        .reset_index()
    )
    dias_chuvosos = (
        df.assign(chuvoso=df["chuva_mm"] >= LIMIAR_DIA_CHUVOSO_MM)
        .groupby(["cidade", "periodo", "membro"])["chuvoso"].sum()
        .groupby(["cidade", "periodo"]).median()
    )
    datas = df.groupby("periodo")["data"].agg(["min", "max", "nunique"])

    linhas = []
    for (cidade, periodo), grupo in por_membro.groupby(["cidade", "periodo"]):
        inicio, fim, n_dias = datas.loc[periodo]
        linhas.append({
            "cidade": cidade,
            "periodo": periodo,
            "Período": f"{inicio:%d/%m} a {fim:%d/%m}",
            "Dias": int(n_dias),
            "Chuva mediana (mm)": grupo["chuva_mm"].median(),
            "Faixa provável (mm)": (
                f"{grupo['chuva_mm'].quantile(0.25):.0f} a {grupo['chuva_mm'].quantile(0.75):.0f}"
            ),
            "Dias com chuva (mediana)": dias_chuvosos.loc[(cidade, periodo)],
            "Máx. média (°C)": grupo["tmax_c"].median(),
            "Mín. média (°C)": grupo["tmin_c"].median(),
        })
    return pd.DataFrame(linhas)


def chuva_total_por_cidade(df_membros: pd.DataFrame) -> pd.Series:
    """Chuva acumulada no horizonte inteiro (mediana dos cenários), por cidade."""
    if df_membros.empty:
        return pd.Series(dtype=float)
    return (
        df_membros.groupby(["cidade", "membro"])["chuva_mm"].sum()
        .groupby("cidade").median()
    )
