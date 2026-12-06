"""Página de previsão do tempo e janela de pulverização (Open-Meteo)."""

from datetime import datetime
from zoneinfo import ZoneInfo

import altair as alt
import pandas as pd
import streamlit as st

from monitor.mn_collector_clima import (
    STATUS_DESFAVORAVEL,
    STATUS_FAVORAVEL,
    STATUS_FORA_HORARIO,
    DIAS_ALTA_CONFIANCA,
    LIMIAR_DIA_CHUVOSO_MM,
    chuva_total_por_cidade,
    classificar_janela,
    coletar_previsao,
    coletar_tendencia,
    resumir_por_dia,
    resumir_tendencia_diaria,
    resumir_tendencia_semanal,
)
from monitor.mn_collector_inmet import (
    PORTAL_AVISOS_INMET,
    avisos_por_cidade,
    coletar_avisos_inmet,
    tabela_avisos,
)
from monitor.mn_settings import CIDADES_CLIMA, CRITERIOS_PULVERIZACAO
from monitor.estilo import AMBAR, AZUL, MARINHO, NEUTRO, NEUTRO_CLARO

DIAS_SEMANA = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
CORES_STATUS = {
    STATUS_FAVORAVEL: AZUL,
    STATUS_DESFAVORAVEL: NEUTRO,
    STATUS_FORA_HORARIO: NEUTRO_CLARO,
}
COR_CHUVA = AZUL


def _rotulo_dia(data) -> str:
    return f"{DIAS_SEMANA[data.weekday()]} {data.strftime('%d/%m')}"


c = CRITERIOS_PULVERIZACAO

st.title("Clima e pulverização")
st.subheader("Previsão do tempo e janela de pulverização")
st.caption(
    "Uma hora é considerada **favorável** quando o vento fica entre "
    f"{c['vento_min_kmh']} e {c['vento_max_kmh']} km/h, as rajadas até "
    f"{c['rajada_max_kmh']} km/h, a temperatura até {c['temperatura_max_c']} °C, "
    f"a umidade relativa a partir de {c['umidade_min_pct']}% e não há chuva "
    f"(nem probabilidade acima de {c['prob_chuva_max_pct']}%) nessa hora e nas "
    f"{c['horas_sem_chuva_apos']} seguintes. Só contam as horas entre "
    f"{c['hora_inicio']:02d}h e {c['hora_fim']:02d}h. É uma referência geral: "
    "siga sempre a bula do produto e a recomendação agronômica."
)

# ── Avisos do INMET ───────────────────────────────────────────────────────────

st.markdown("#### Avisos meteorológicos do INMET")

with st.spinner("Consultando os avisos do INMET..."):
    df_avisos = coletar_avisos_inmet()

avisos_cidades = avisos_por_cidade(df_avisos, CIDADES_CLIMA)

if df_avisos.attrs.get("erro"):
    st.info("Os avisos do INMET estão indisponíveis agora (o serviço pode recusar acessos de fora do Brasil). "
            f"Consulte direto no [portal de alertas]({PORTAL_AVISOS_INMET}).")
elif df_avisos.empty:
    st.info("Nenhum aviso meteorológico ativo no momento.")
else:
    if avisos_cidades.empty:
        st.success(
            f"Nenhuma das cidades monitoradas está em área de aviso. "
            f"Há {len(df_avisos)} aviso(s) ativo(s) em outras regiões do país."
        )
    else:
        st.warning(
            f"{avisos_cidades['cidade'].nunique()} cidade(s) monitorada(s) em área de aviso."
        )
        st.dataframe(
            tabela_avisos(avisos_cidades, com_cidade=True),
            width="stretch",
            hide_index=True,
        )

    with st.expander(f"Todos os avisos ativos no Brasil ({len(df_avisos)})"):
        estados = sorted({
            estado.strip()
            for lista in df_avisos["estados"]
            for estado in lista.split(",")
            if estado.strip()
        })
        estados_sel = st.multiselect("Estados", estados, placeholder="Todos os estados")
        df_filtrado = df_avisos
        if estados_sel:
            df_filtrado = df_avisos[df_avisos["estados"].apply(
                lambda lista: any(e.strip() in estados_sel for e in lista.split(","))
            )]
        st.dataframe(tabela_avisos(df_filtrado), width="stretch", hide_index=True)

st.caption(
    f"Fonte dos avisos: [INMET]({PORTAL_AVISOS_INMET}). "
    "🟡 Perigo potencial · 🟠 Perigo · 🔴 Grande perigo."
)

# ── Previsão (Open-Meteo) ─────────────────────────────────────────────────────

with st.spinner("Consultando a previsão do Open-Meteo..."):
    df_horario, df_diario = coletar_previsao(CIDADES_CLIMA)

if df_horario.empty:
    st.info("Previsão indisponível no momento. Tente novamente mais tarde.")
    st.stop()

df_horas = classificar_janela(df_horario, CRITERIOS_PULVERIZACAO)
df_resumo = resumir_por_dia(df_horas, df_diario)

hoje = datetime.now(ZoneInfo("America/Sao_Paulo")).date()
datas = sorted(df_resumo["data"].unique())
amanha = next((d for d in datas if d > hoje), None)

with st.spinner("Consultando a tendência de 30 dias..."):
    df_membros = coletar_tendencia(CIDADES_CLIMA)
chuva_30_dias = chuva_total_por_cidade(df_membros)

# ── Visão geral das cidades ───────────────────────────────────────────────────

st.markdown("#### Visão geral")

linhas = []
for cidade in [c_["nome"] for c_ in CIDADES_CLIMA]:
    da_cidade = df_resumo[df_resumo["cidade"] == cidade].set_index("data")
    if da_cidade.empty:
        continue
    linha = {"Cidade": cidade}
    for rotulo, data in (("Hoje", hoje), ("Amanhã", amanha)):
        if data in da_cidade.index:
            linha[f"{rotulo} — horas favoráveis"] = int(da_cidade.loc[data, "horas_favoraveis"])
            linha[f"{rotulo} — melhor janela"] = da_cidade.loc[data, "melhor_janela"]
    linha["Chuva em 7 dias (mm)"] = round(float(da_cidade["chuva_mm"].sum()), 1)
    if cidade in chuva_30_dias.index:
        linha["Chuva em 30 dias (mm, tendência)"] = round(float(chuva_30_dias[cidade]))
    linha["Máx. hoje (°C)"] = (
        round(float(da_cidade.loc[hoje, "temp_max_c"]), 1) if hoje in da_cidade.index else None
    )
    linhas.append(linha)

st.dataframe(pd.DataFrame(linhas), width="stretch", hide_index=True)

# ── Detalhe por cidade ────────────────────────────────────────────────────────

st.markdown("#### Detalhe por cidade")
cidade_sel = st.selectbox("Cidade", [c_["nome"] for c_ in CIDADES_CLIMA])

horas_cidade = df_horas[df_horas["cidade"] == cidade_sel].copy()
resumo_cidade = df_resumo[df_resumo["cidade"] == cidade_sel].copy()

hoje_cidade = resumo_cidade[resumo_cidade["data"] == hoje]
if not hoje_cidade.empty:
    r = hoje_cidade.iloc[0]
    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("Máx. / mín. hoje", f"{r['temp_max_c']:.0f} / {r['temp_min_c']:.0f} °C")
    col2.metric("Chuva prevista hoje", f"{r['chuva_mm']:.1f} mm")
    col3.metric("Vento máximo hoje", f"{r['vento_max_kmh']:.0f} km/h")
    col4.metric("Horas favoráveis hoje", f"{r['horas_favoraveis']} h")
    col5.metric("Melhor janela hoje", r["melhor_janela"])

if not avisos_cidades.empty:
    avisos_sel = avisos_cidades[avisos_cidades["cidade"] == cidade_sel]
    for _, aviso in avisos_sel.iterrows():
        st.warning(
            f"**Aviso do INMET — {aviso['evento']} ({aviso['severidade']})**, "
            f"de {aviso['inicio']:%d/%m %Hh%M} a {aviso['fim']:%d/%m %Hh%M}. "
            f"{aviso['riscos']}"
        )

# Mapa de horas: uma linha por dia, uma coluna por hora.
horas_cidade["Dia"] = horas_cidade["data"].apply(_rotulo_dia)
horas_cidade["Hora"] = horas_cidade["hora"].map(lambda h: f"{h:02d}h")
ordem_dias = [_rotulo_dia(d) for d in sorted(horas_cidade["data"].unique())]

mapa = (
    alt.Chart(horas_cidade)
    .mark_rect(cornerRadius=3, stroke="#ffffff", strokeWidth=2)
    .encode(
        x=alt.X("Hora:O", title=None, axis=alt.Axis(labelAngle=0, ticks=False, domain=False)),
        y=alt.Y("Dia:O", title=None, sort=ordem_dias, axis=alt.Axis(ticks=False, domain=False)),
        color=alt.Color(
            "status:N",
            title="Condição",
            scale=alt.Scale(domain=list(CORES_STATUS), range=list(CORES_STATUS.values())),
            legend=alt.Legend(orient="top"),
        ),
        tooltip=[
            alt.Tooltip("Dia:O"),
            alt.Tooltip("Hora:O"),
            alt.Tooltip("status:N", title="Condição"),
            alt.Tooltip("motivos:N", title="Motivos"),
            alt.Tooltip("temperatura_c:Q", title="Temperatura (°C)", format=".1f"),
            alt.Tooltip("umidade_pct:Q", title="Umidade (%)", format=".0f"),
            alt.Tooltip("vento_kmh:Q", title="Vento (km/h)", format=".1f"),
            alt.Tooltip("rajada_kmh:Q", title="Rajada (km/h)", format=".1f"),
            alt.Tooltip("chuva_mm:Q", title="Chuva (mm)", format=".1f"),
            alt.Tooltip("prob_chuva_pct:Q", title="Prob. chuva (%)", format=".0f"),
        ],
    )
    .properties(height=36 * len(ordem_dias) + 40, title="Janela de pulverização por hora")
)
st.altair_chart(mapa, width="stretch")

# Chuva diária (série única, sem legenda).
resumo_cidade["Dia"] = resumo_cidade["data"].apply(_rotulo_dia)
chuva = (
    alt.Chart(resumo_cidade)
    .mark_bar(color=COR_CHUVA, cornerRadiusTopLeft=4, cornerRadiusTopRight=4, size=28)
    .encode(
        x=alt.X("Dia:O", title=None, sort=ordem_dias, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("chuva_mm:Q", title="mm", axis=alt.Axis(grid=True, gridOpacity=0.3)),
        tooltip=[
            alt.Tooltip("Dia:O"),
            alt.Tooltip("chuva_mm:Q", title="Chuva (mm)", format=".1f"),
            alt.Tooltip("prob_chuva_max_pct:Q", title="Prob. máx. (%)", format=".0f"),
        ],
    )
    .properties(height=220, title="Chuva prevista por dia")
)
st.altair_chart(chuva, width="stretch")

tabela = resumo_cidade.rename(columns={
    "Dia": "Dia",
    "temp_min_c": "Mín. (°C)",
    "temp_max_c": "Máx. (°C)",
    "chuva_mm": "Chuva (mm)",
    "prob_chuva_max_pct": "Prob. chuva máx. (%)",
    "vento_max_kmh": "Vento máx. (km/h)",
    "et0_mm": "Evapotranspiração ET0 (mm)",
    "horas_favoraveis": "Horas favoráveis",
    "melhor_janela": "Melhor janela",
})[[
    "Dia", "Mín. (°C)", "Máx. (°C)", "Chuva (mm)", "Prob. chuva máx. (%)",
    "Vento máx. (km/h)", "Evapotranspiração ET0 (mm)", "Horas favoráveis", "Melhor janela",
]]
st.dataframe(tabela.round(1), width="stretch", hide_index=True)

# ── Tendência de 30 dias ──────────────────────────────────────────────────────

st.markdown(f"#### Tendência para 30 dias — {cidade_sel}")
st.caption(
    "Baseada nos 31 cenários do modelo de conjunto GFS (NOAA). As barras mostram a "
    "chuva **mediana** dos cenários e o traço vertical, a faixa provável (metade "
    "central dos cenários). A partir do "
    f"{DIAS_ALTA_CONFIANCA + 1}º dia (área sombreada) a confiança cai bastante: use como "
    "tendência de período mais seco ou mais chuvoso, não como previsão do dia."
)

tendencia = resumir_tendencia_diaria(df_membros)
tendencia_cidade = tendencia[tendencia["cidade"] == cidade_sel].copy() if not tendencia.empty else tendencia

if tendencia_cidade.empty:
    st.info("Tendência de 30 dias indisponível no momento.")
else:
    tendencia_cidade["Data"] = pd.to_datetime(tendencia_cidade["data"])
    tendencia_cidade["Faixa"] = tendencia_cidade.apply(
        lambda r: f"{r['chuva_p25']:.1f} a {r['chuva_p75']:.1f} mm", axis=1
    )
    inicio_baixa = tendencia_cidade.loc[
        tendencia_cidade["dia_horizonte"] > DIAS_ALTA_CONFIANCA, "Data"
    ].min()
    fim_baixa = tendencia_cidade["Data"].max() + pd.Timedelta(hours=12)

    eixo_x = alt.X(
        "Data:T", title=None,
        axis=alt.Axis(format="%d/%m", labelAngle=0, tickCount=10, grid=False),
    )
    sombra = (
        alt.Chart(pd.DataFrame({"inicio": [inicio_baixa - pd.Timedelta(hours=12)],
                                "fim": [fim_baixa]}))
        .mark_rect(color="#8a8f8b", opacity=0.10)
        .encode(x="inicio:T", x2="fim:T")
    )
    rotulo_sombra = (
        alt.Chart(pd.DataFrame({"x": [inicio_baixa], "texto": ["menor confiança →"]}))
        .mark_text(align="left", baseline="top", dx=4, dy=4, color="#5f6461", fontSize=11)
        .encode(x="x:T", y=alt.value(0), text="texto:N")
    )

    dicas_chuva = [
        alt.Tooltip("Data:T", format="%d/%m/%Y"),
        alt.Tooltip("chuva_mediana:Q", title="Chuva mediana (mm)", format=".1f"),
        alt.Tooltip("Faixa:N", title="Faixa provável"),
        alt.Tooltip("prob_chuva_pct:Q", title=f"Chance de chuva ≥ {LIMIAR_DIA_CHUVOSO_MM:.0f} mm (%)",
                    format=".0f"),
    ]
    barras = (
        alt.Chart(tendencia_cidade)
        .mark_bar(color=COR_CHUVA, cornerRadiusTopLeft=3, cornerRadiusTopRight=3, size=12)
        .encode(x=eixo_x, y=alt.Y("chuva_mediana:Q", title="mm"), tooltip=dicas_chuva)
    )
    faixa = (
        alt.Chart(tendencia_cidade)
        .mark_rule(color=MARINHO, strokeWidth=1.5)
        .encode(x=eixo_x, y="chuva_p25:Q", y2="chuva_p75:Q", tooltip=dicas_chuva)
    )
    st.altair_chart(
        (sombra + barras + faixa + rotulo_sombra).properties(
            height=240, title="Chuva diária — tendência"
        ),
        width="stretch",
    )

    temperaturas = tendencia_cidade.melt(
        id_vars=["Data"], value_vars=["tmax_mediana", "tmin_mediana"],
        var_name="serie", value_name="valor",
    )
    temperaturas["Série"] = temperaturas["serie"].map(
        {"tmax_mediana": "Máxima", "tmin_mediana": "Mínima"}
    )
    cores_temp = alt.Scale(domain=["Máxima", "Mínima"], range=[AMBAR, AZUL])
    faixa_tmax = (
        alt.Chart(tendencia_cidade)
        .mark_area(color=AMBAR, opacity=0.15)
        .encode(x=eixo_x, y=alt.Y("tmax_p10:Q", title="°C", scale=alt.Scale(zero=False)),
                y2="tmax_p90:Q")
    )
    linhas_temp = (
        alt.Chart(temperaturas)
        .mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=30))
        .encode(
            x=eixo_x,
            y=alt.Y("valor:Q", title="°C", scale=alt.Scale(zero=False)),
            color=alt.Color("Série:N", title=None, scale=cores_temp,
                            legend=alt.Legend(orient="top")),
            tooltip=[
                alt.Tooltip("Data:T", format="%d/%m/%Y"),
                alt.Tooltip("Série:N"),
                alt.Tooltip("valor:Q", title="Mediana (°C)", format=".1f"),
            ],
        )
    )
    st.altair_chart(
        (sombra + faixa_tmax + linhas_temp).properties(
            height=240,
            title="Temperatura — mediana dos cenários (faixa sombreada: variação da máxima)",
        ),
        width="stretch",
    )

    semanal = resumir_tendencia_semanal(df_membros)
    semanal_cidade = semanal[semanal["cidade"] == cidade_sel].drop(columns=["cidade", "periodo"])
    st.markdown("**Resumo por semana**")
    st.dataframe(semanal_cidade.round(1), width="stretch", hide_index=True)

st.caption(
    "Dados meteorológicos: [Open-Meteo.com](https://open-meteo.com/) (CC BY 4.0), "
    "modelos de previsão e conjunto GFS/NOAA. Previsão de 7 dias atualizada a cada "
    "30 minutos e tendência de 30 dias a cada 3 horas no painel."
)
