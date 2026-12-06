"""Radar de lançamentos de pulverizadores, com foco na migração para costais a bateria."""

from datetime import datetime

import altair as alt
import pandas as pd
import streamlit as st

from monitor.mn_collector_radar import coletar_radar
from monitor.mn_settings import RADAR_DIAS
from monitor.estilo import AMBAR, AZUL, MAGENTA, NEUTRO, TEXTO
from monitor.snapshot import carregar, rotulo_origem

SEGMENTOS = ["Costal", "Drone", "Grande porte", "Outros"]
CORES_SEGMENTOS = [AZUL, MAGENTA, AMBAR, NEUTRO]
BATERIA = "Bateria/elétrico"
MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]

st.title("Radar de Lançamentos")
st.subheader("Pulverizadores — lançamentos, marcas e a migração para costais a bateria")
st.caption(
    "Notícias do Google News em português (Brasil), espanhol (México, Colômbia, Peru e "
    "Argentina) e inglês (EUA e Índia — lançamentos globais e estudos de mercado) que citam "
    "pulverizadores. Cada título é classificado por segmento, tipo de "
    "energia, se anuncia novidade e quais marcas cita. Anúncios de usados e notícias fora do "
    "tema (acidentes com aviões agrícolas, limpeza doméstica etc.) são descartados."
)

with st.spinner("Buscando notícias de pulverizadores (pode levar até 30 segundos)..."):
    (radar, erros), origem = carregar("radar", coletar_radar)
rotulo_origem(origem)

if erros:
    st.warning(f"Google News: {len(erros)} buscas falharam. Exemplo: {erros[0]}")
if radar.empty:
    st.info("Nenhuma notícia encontrada no momento. Tente novamente mais tarde.")
    st.stop()

radar = radar.copy()
radar["data_local"] = radar["data"].dt.tz_convert("America/Sao_Paulo")
radar["lista_marcas"] = radar["marcas"].map(lambda m: [x for x in m.split("|") if x])

# ── Filtros ───────────────────────────────────────────────────────────────────

with st.sidebar:
    st.header("Filtros do radar")
    periodo = st.select_slider("Período (dias)", options=[30, 60, 90, 180], value=RADAR_DIAS)
    segmentos = st.multiselect("Segmento", SEGMENTOS, default=SEGMENTOS)
    paises = sorted(radar["edicao"].unique())
    paises_sel = st.multiselect("Edição do Google News", paises, default=paises)
    marcas = sorted({m for lista in radar["lista_marcas"] for m in lista})
    marcas_sel = st.multiselect("Marcas", marcas, placeholder="Todas")
    so_bateria = st.toggle("Só bateria / elétrico")
    so_lancamentos = st.toggle("Só lançamentos e novidades")
    busca = st.text_input("Buscar no título")

df = radar[
    (radar["data"] >= pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=periodo))
    & radar["segmento"].isin(segmentos)
    & radar["edicao"].isin(paises_sel)
]
if marcas_sel:
    df = df[df["lista_marcas"].map(lambda lista: bool(set(lista) & set(marcas_sel)))]
if so_bateria:
    df = df[df["energia"] == BATERIA]
if so_lancamentos:
    df = df[df["lancamento"]]
if busca:
    df = df[df["titulo"].str.contains(busca, case=False, regex=False)]

# ── Números ───────────────────────────────────────────────────────────────────

costais = df[df["segmento"] == "Costal"]
bateria = df[df["energia"] == BATERIA]
c1, c2, c3, c4 = st.columns(4)
c1.metric("Notícias", len(df), help=f"Últimos {periodo} dias, com os filtros aplicados.")
c2.metric("Lançamentos e novidades", int(df["lancamento"].sum()))
c3.metric("Sobre costais", len(costais),
          help="Títulos que citam costal, mochila, bomba de espalda ou pulverizador portátil.")
c4.metric("Bateria / elétrico", len(bateria),
          f"{len(bateria) / len(df) * 100:.0f}% do total".replace(".", ",") if len(df) else None,
          delta_color="off")

# ── Destaques: costais e bateria ──────────────────────────────────────────────

destaques = df[(df["segmento"] == "Costal") | (df["energia"] == BATERIA) | df["estudo_mercado"]].copy()
# Prioridade: costal a bateria, costal, estudo de mercado, outros equipamentos a bateria.
destaques["prioridade"] = [
    0 if seg == "Costal" and en == BATERIA else 1 if seg == "Costal" else 2 if est else 3
    for seg, en, est in zip(destaques["segmento"], destaques["energia"], destaques["estudo_mercado"])
]
destaques = destaques.sort_values(["prioridade", "data"], ascending=[True, False])
st.markdown("### 🔋 Costais, equipamentos a bateria e estudos de mercado")
if destaques.empty:
    st.caption("Nenhuma notícia sobre costais ou bateria no período e filtros selecionados.")
else:
    for _, row in destaques.head(10).iterrows():
        marcas_txt = f" · **{', '.join(row['lista_marcas'])}**" if row["lista_marcas"] else ""
        selo = (" · 🚀 novidade" if row["lancamento"] else "") + (" · 📈 estudo de mercado" if row["estudo_mercado"] else "")
        st.markdown(
            f"{'🔋 ' if row['energia'] == BATERIA else ''}[{row['titulo']}]({row['link']})  \n"
            f"<small>{row['data_local']:%d/%m/%Y} · {row['edicao']} · {row['fonte']} · "
            f"{row['segmento']}{marcas_txt}{selo}</small>",
            unsafe_allow_html=True,
        )

st.divider()

# ── Gráficos ──────────────────────────────────────────────────────────────────

col_mes, col_marca = st.columns([1.3, 1], gap="large")

with col_mes:
    st.markdown("#### Notícias por mês e segmento")
    mensal = (
        df.assign(mes=df["data_local"].dt.tz_localize(None).dt.to_period("M").dt.to_timestamp())
        .groupby(["mes", "segmento"]).size().rename("noticias").reset_index()
    )
    if mensal.empty:
        st.caption("Sem dados.")
    else:
        mensal["Mês"] = mensal["mes"].map(lambda d: f"{MESES[d.month - 1]}/{d.year % 100:02d}")
        mensal["ordem"] = mensal["segmento"].map(SEGMENTOS.index)
        ordem_meses = [f"{MESES[d.month - 1]}/{d.year % 100:02d}" for d in sorted(mensal["mes"].unique())]
        st.altair_chart(
            alt.Chart(mensal)
            .mark_bar(stroke="#ffffff", strokeWidth=1.5)
            .encode(
                x=alt.X("Mês:N", sort=ordem_meses, title=None, axis=alt.Axis(labelAngle=0)),
                y=alt.Y("noticias:Q", title="Notícias", stack="zero", axis=alt.Axis(tickMinStep=1)),
                color=alt.Color("segmento:N", title=None,
                                scale=alt.Scale(domain=SEGMENTOS, range=CORES_SEGMENTOS),
                                legend=alt.Legend(orient="top")),
                order=alt.Order("ordem:Q"),
                tooltip=[alt.Tooltip("Mês:N"), alt.Tooltip("segmento:N", title="Segmento"),
                         alt.Tooltip("noticias:Q", title="Notícias")],
            )
            .properties(height=260),
            width="stretch",
        )

with col_marca:
    st.markdown("#### Marcas mais citadas")
    contagem = (
        df.explode("lista_marcas").dropna(subset=["lista_marcas"])
        .groupby("lista_marcas").agg(noticias=("titulo", "size"), lancamentos=("lancamento", "sum"))
        .sort_values("noticias", ascending=False).head(10).rename_axis("marca").reset_index()
    )
    if contagem.empty:
        st.caption("Nenhuma marca citada no período.")
    else:
        ordem = contagem["marca"].tolist()
        y = alt.Y("marca:N", sort=ordem, title=None, axis=alt.Axis(domain=False, ticks=False))
        barras = alt.Chart(contagem).mark_bar(size=16, cornerRadiusEnd=3, color=AZUL).encode(
            x=alt.X("noticias:Q", title="Notícias", axis=alt.Axis(grid=False, tickMinStep=1)),
            y=y,
            tooltip=[alt.Tooltip("marca:N", title="Marca"), alt.Tooltip("noticias:Q", title="Notícias"),
                     alt.Tooltip("lancamentos:Q", title="Lançamentos/novidades")],
        )
        rotulos = alt.Chart(contagem).mark_text(align="left", dx=4, fontSize=11, color=TEXTO).encode(
            x="noticias:Q", y=y, text="noticias:Q")
        st.altair_chart((barras + rotulos).properties(height=26 * len(contagem) + 30), width="stretch")

# ── Lista completa ────────────────────────────────────────────────────────────

st.markdown("#### Todas as notícias")
tabela = pd.DataFrame({
    "Data": df["data_local"].dt.tz_localize(None),
    "Edição": df["edicao"],
    "Idioma": df["idioma"].map({"pt": "Português", "es": "Espanhol", "en": "Inglês"}),
    "Segmento": df["segmento"],
    "Energia": df["energia"],
    "Novidade": df["lancamento"],
    "Estudo de mercado": df["estudo_mercado"],
    "Marcas": df["lista_marcas"].str.join(", "),
    "Título": df["titulo"],
    "Fonte": df["fonte"],
    "Link": df["link"],
})
st.dataframe(
    tabela,
    width="stretch",
    hide_index=True,
    column_config={
        "Data": st.column_config.DatetimeColumn(format="DD/MM/YYYY"),
        "Novidade": st.column_config.CheckboxColumn(),
        "Estudo de mercado": st.column_config.CheckboxColumn(),
        "Título": st.column_config.TextColumn(width="large"),
        "Link": st.column_config.LinkColumn(display_text="Abrir ↗"),
    },
)
st.download_button(
    "⬇️ Exportar CSV",
    data=tabela.to_csv(index=False).encode("utf-8"),
    file_name=f"radar_lancamentos_{datetime.now():%Y%m%d_%H%M}.csv",
    mime="text/csv",
)
st.caption(
    "Fonte: Google News. A classificação usa só o título: uma notícia sobre um costal a bateria "
    "que não cite \"bateria\" no título aparece como \"Não informado\". As buscas e palavras "
    "ficam em monitor/mn_settings.py (bloco Radar de lançamentos). Atualização a cada hora."
)
