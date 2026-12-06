"""Notícias de agricultura, economia e clima de países da América Latina."""

from datetime import datetime

import altair as alt
import pandas as pd
import streamlit as st

from monitor.mn_collector_latam import PAIS_REGIONAL, coletar_noticias_latam
from monitor.mn_sentiment import analisar_dataframe
from monitor.mn_settings import (
    DIAS_NOTICIAS_LATAM,
    PAISES_LATAM,
    TEMAS_LATAM,
    VERSAO_CLASSIFICADOR_SENTIMENTO_ES,
)
from monitor.estilo import ICONE_SENTIMENTO, LEGENDA_SENTIMENTO, SENTIMENTOS_CORES, SENTIMENTOS_ORDEM, TEXTO
from monitor.snapshot import carregar, rotulo_origem

TODOS_PAISES = "Todos os países"
PERIODOS = {"Últimas 24 horas": 1, "Últimos 3 dias": 3, f"Últimos {DIAS_NOTICIAS_LATAM} dias": DIAS_NOTICIAS_LATAM}
LIMITE_LISTA = 150

st.title("América Latina")
st.subheader("Agricultura, economia e clima por país")
st.caption(
    "Notícias em espanhol buscadas no Google News para cada país e tema. "
    "**Interesse direto** (🏭) marca as que citam as marcas monitoradas, "
    "máquinas agrícolas, pulverização ou defensivos. O **sentimento** indica o "
    f"impacto potencial para o agronegócio ({LEGENDA_SENTIMENTO}), "
    "por regras em espanhol aplicadas ao título."
)

# ── Filtros ───────────────────────────────────────────────────────────────────

col_pais, col_tema, col_periodo = st.columns([1, 1.6, 1])
pais_sel = col_pais.selectbox(
    "País", [TODOS_PAISES, *PAISES_LATAM, PAIS_REGIONAL],
    help="Cada notícia é atribuída a um único país pelo título. "
         "'Regional' reúne as que não citam um país específico.",
)
temas_sel = col_tema.multiselect("Temas", list(TEMAS_LATAM), default=list(TEMAS_LATAM))
periodo_sel = col_periodo.selectbox("Período", list(PERIODOS), index=len(PERIODOS) - 1)

col_busca, col_sentimento, col_interesse = st.columns([1.6, 1, 1])
busca = col_busca.text_input("Buscar no título", placeholder="ex.: soja, sequía, dólar")
sentimento_sel = col_sentimento.selectbox("Sentimento", ["todos", *SENTIMENTOS_ORDEM])
apenas_interesse = col_interesse.toggle("Apenas interesse direto", value=False)

# ── Coleta ────────────────────────────────────────────────────────────────────

with st.spinner("Buscando notícias da América Latina..."):
    df, origem = carregar("latam", coletar_noticias_latam)
rotulo_origem(origem)

if df.empty:
    st.info("Nenhuma notícia encontrada no momento. Tente novamente mais tarde.")
    st.stop()

df = analisar_dataframe(df, VERSAO_CLASSIFICADOR_SENTIMENTO_ES, idioma="es")
df["temas"] = df["temas"].str.split("|")
df["data_local"] = pd.to_datetime(df["data"], utc=True).dt.tz_convert("America/Sao_Paulo")

corte = pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=PERIODOS[periodo_sel])
df = df[df["data"] >= corte]
if pais_sel != TODOS_PAISES:
    df = df[df["pais"] == pais_sel]
if temas_sel:
    df = df[df["temas"].apply(lambda temas: any(t in temas for t in temas_sel))]
else:
    df = df.iloc[0:0]
if busca.strip():
    df = df[df["titulo"].str.contains(busca.strip(), case=False, regex=False)]

if apenas_interesse:
    df = df[df["interesse_direto"]]

# O gráfico mantém os três sentimentos visíveis, como na página inicial.
df_graficos = df
if sentimento_sel != "todos":
    df = df[df["sentimento"] == sentimento_sel]
df_interesse = df[df["interesse_direto"]]

# ── Números ───────────────────────────────────────────────────────────────────

col1, col2, col3, col4, col5 = st.columns(5)
col1.metric("Notícias no recorte", len(df))
col2.metric("Países com notícias", df.loc[df["pais"] != PAIS_REGIONAL, "pais"].nunique())
col3.metric("Interesse direto", len(df_interesse))
col4.metric("Impacto negativo", int((df["sentimento"] == "negativo").sum()))
col5.metric(
    "Últimas 24 horas",
    int((df["data"] >= pd.Timestamp.now(tz="UTC") - pd.Timedelta(hours=24)).sum()),
)

if df.empty:
    st.info("Nenhuma notícia para os filtros selecionados.")
    st.stop()

# ── Distribuição ──────────────────────────────────────────────────────────────

if pais_sel == TODOS_PAISES:
    base = df_graficos.rename(columns={"pais": "País"})
    titulo_grafico = "Notícias por país e sentimento"
    campo = "País"
else:
    base = (
        df_graficos.explode("temas").query("temas in @temas_sel")
        .rename(columns={"temas": "Tema"})
    )
    titulo_grafico = f"Notícias por tema e sentimento — {pais_sel}"
    campo = "Tema"

contagem = base.groupby([campo, "sentimento"]).size().rename("Notícias").reset_index()
totais = contagem.groupby(campo)["Notícias"].sum().rename("Total").reset_index()
ordem = totais.sort_values("Total", ascending=False)[campo].tolist()
contagem = contagem.merge(totais, on=campo)
contagem["Ordem"] = contagem["sentimento"].map(SENTIMENTOS_ORDEM.index)
contagem["Participação"] = contagem["Notícias"] / contagem["Total"]

barras = (
    alt.Chart(contagem)
    .mark_bar(size=18, stroke="#ffffff", strokeWidth=2)
    .encode(
        x=alt.X("Notícias:Q", title=None, stack="zero",
                axis=alt.Axis(grid=False, tickMinStep=1)),
        y=alt.Y(f"{campo}:N", title=None, sort=ordem, axis=alt.Axis(domain=False, ticks=False)),
        color=alt.Color(
            "sentimento:N", title="Sentimento",
            scale=alt.Scale(domain=SENTIMENTOS_ORDEM,
                            range=[SENTIMENTOS_CORES[s] for s in SENTIMENTOS_ORDEM]),
            legend=alt.Legend(orient="top"),
        ),
        order=alt.Order("Ordem:Q"),
        tooltip=[
            alt.Tooltip(f"{campo}:N"),
            alt.Tooltip("sentimento:N", title="Sentimento"),
            alt.Tooltip("Notícias:Q"),
            alt.Tooltip("Participação:Q", format=".0%"),
        ],
    )
)
rotulos = (
    alt.Chart(totais)
    .mark_text(align="left", baseline="middle", dx=6, color=TEXTO, fontSize=12)
    .encode(x="Total:Q", y=alt.Y(f"{campo}:N", sort=ordem), text="Total:Q")
)
st.markdown(f"#### {titulo_grafico}")
st.altair_chart(
    (barras + rotulos).properties(height=max(120, 32 * len(ordem))),
    width="stretch",
)

# ── Lista ─────────────────────────────────────────────────────────────────────


def renderizar(dataframe: pd.DataFrame):
    if dataframe.empty:
        st.info("Nenhuma notícia para os filtros selecionados.")
        return
    if len(dataframe) > LIMITE_LISTA:
        st.caption(
            f"Mostrando as {LIMITE_LISTA} mais recentes de {len(dataframe)}. "
            "Use os filtros ou a busca para refinar."
        )
    for _, row in dataframe.head(LIMITE_LISTA).iterrows():
        icone = ICONE_SENTIMENTO.get(row["sentimento"], "⚪")
        marcador = " 🏭" if row["interesse_direto"] else ""
        cabecalho = (
            f"{icone}{marcador} **{row['pais']}** · {row['fonte']} · "
            f"{row['data_local']:%d/%m %H:%M} — {row['titulo']}"
        )
        with st.expander(cabecalho):
            st.markdown(
                f"**Impacto potencial:** {row['sentimento'].capitalize()} · "
                "**Temas:** " + ", ".join(f"`{t}`" for t in row["temas"])
            )
            if row["motivo_interesse"]:
                st.caption(f"Por que interessa: {row['motivo_interesse']}")
            st.markdown(f"[Ler notícia completa ↗]({row['link']})")


aba_todas, aba_interesse, *abas_temas = st.tabs(
    ["Todas", f"Interesse direto ({len(df_interesse)})", *temas_sel]
)
with aba_todas:
    renderizar(df)
with aba_interesse:
    renderizar(df[df["interesse_direto"]])
for aba, tema in zip(abas_temas, temas_sel):
    with aba:
        renderizar(df[df["temas"].apply(lambda temas, t=tema: t in temas)])

st.divider()
csv = (
    df.assign(temas=df["temas"].str.join(", "))
    .drop(columns=["data_local"])
    .to_csv(index=False)
    .encode("utf-8")
)
st.download_button(
    "⬇️ Exportar CSV",
    data=csv,
    file_name=f"noticias_latam_{datetime.now():%Y%m%d_%H%M}.csv",
    mime="text/csv",
)
st.caption(
    "Fonte: Google News (busca por país e tema, em espanhol). O título e o link "
    "levam ao veículo original. Atualização a cada 30 minutos."
)
