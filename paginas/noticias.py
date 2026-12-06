"""Monitor de notícias do agro: coleta RSS e páginas do setor, relevância e sentimento."""
from __future__ import annotations

from datetime import datetime
from html import escape

import altair as alt
import pandas as pd
import streamlit as st

from monitor.estilo import (
    AZUL,
    ICONE_SENTIMENTO,
    LEGENDA_SENTIMENTO,
    MARINHO,
    SENTIMENTOS_CORES,
    SENTIMENTOS_ORDEM,
    TEXTO,
)
from monitor.mn_collector import (
    coletar_agrolink,
    coletar_embrapa,
    coletar_mapa,
    coletar_noticias,
    coletar_revista_cultivar,
)
from monitor.mn_sentiment import analisar_dataframe
from monitor.mn_settings import (
    EMPRESA,
    FEEDS,
    MARCAS_MONITORADAS,
    TEMAS,
    VERSAO_CLASSIFICADOR_RELEVANCIA,
    VERSAO_CLASSIFICADOR_SENTIMENTO,
)
from monitor.snapshot import carregar, rotulo_origem

FONTES_SITES = ["Agrolink", "Embrapa", "MAPA", "Revista Cultivar"]
LIMITE_LISTA = 150


def coletar_tudo() -> pd.DataFrame:
    """Feeds RSS + páginas públicas do setor, numa tabela só."""
    partes = []
    for coletor in (lambda: coletar_noticias(FEEDS, VERSAO_CLASSIFICADOR_RELEVANCIA),
                    coletar_agrolink, coletar_embrapa, coletar_mapa, coletar_revista_cultivar):
        try:
            parte = coletor()
        except Exception:  # uma fonte com layout novo não derruba as outras
            continue
        if not parte.empty:
            partes.append(parte)
    if not partes:
        return pd.DataFrame()
    return pd.concat(partes, ignore_index=True).sort_values("data", ascending=False)


def faixa_de_hoje(df: pd.DataFrame) -> None:
    """Faixa rolante com as notícias relevantes das últimas 24 horas."""
    corte = pd.Timestamp.now(tz="UTC") - pd.Timedelta(hours=24)
    hoje = df[df["data"] >= corte]
    if hoje.empty:
        return
    itens = "".join(
        f'<a class="faixa-item" href="{escape(row["link"], quote=True)}" target="_blank">'
        f'<span class="faixa-ponto" style="background:{SENTIMENTOS_CORES.get(row["sentimento"], SENTIMENTOS_CORES["neutro"])}"></span>'
        f'{escape(row["titulo"])}</a>'
        for _, row in hoje.iterrows()
    )
    st.markdown(
        f"""
<style>
.faixa {{ display:flex; align-items:center; height:40px; overflow:hidden; margin:0 0 1rem;
  border:1px solid #E3E8EF; border-radius:8px; background:#fff; }}
.faixa-rotulo {{ flex-shrink:0; height:100%; display:flex; align-items:center; padding:0 14px;
  background:{MARINHO}; color:#fff; font-size:12px; font-weight:600; letter-spacing:.04em; }}
.faixa-trilho {{ display:flex; white-space:nowrap; animation:faixa {max(20, len(hoje) * 5)}s linear infinite; }}
.faixa-trilho:hover {{ animation-play-state:paused; }}
.faixa-item {{ display:inline-flex; align-items:center; gap:8px; padding:0 22px; height:40px;
  font-size:13px; color:{TEXTO} !important; text-decoration:none !important; border-right:1px solid #E3E8EF; }}
.faixa-item:hover {{ color:{AZUL}; }}
.faixa-ponto {{ width:8px; height:8px; border-radius:50%; flex-shrink:0; }}
@keyframes faixa {{ from {{ transform:translateX(0); }} to {{ transform:translateX(-50%); }} }}
</style>
<div class="faixa"><div class="faixa-rotulo">📰 Últimas 24h</div>
<div style="overflow:hidden;flex:1"><div class="faixa-trilho">{itens * 2}</div></div></div>
""",
        unsafe_allow_html=True,
    )


# ── Cabeçalho e filtros ───────────────────────────────────────────────────────

st.title("Monitor de Notícias do Agro")
st.caption(
    "Notícias de agronegócio, máquinas agrícolas, clima e mercado coletadas de feeds RSS e "
    "de páginas públicas do setor. Cada notícia recebe um **motivo de relevância** e um "
    f"**sentimento** pelo impacto provável para o agronegócio ({LEGENDA_SENTIMENTO}), "
    "calculado por regras de palavras e padrões em português."
)

monitora_empresa = bool(EMPRESA.get("keywords"))
with st.sidebar:
    st.header("Filtros")
    apenas_relevantes = st.toggle("Apenas notícias relevantes", value=True)
    if monitora_empresa:
        so_empresa = st.toggle(f"Apenas com menção a {EMPRESA['nome']}", value=False)
    marcas_filtro = st.multiselect("Marcas citadas", list(MARCAS_MONITORADAS), placeholder="Todas")
    temas_filtro = st.multiselect("Temas", list(TEMAS), placeholder="Todos")
    fontes = [f["fonte"] for f in FEEDS] + FONTES_SITES
    fontes_filtro = st.multiselect("Fontes", fontes, placeholder="Todas")
    sentimento_filtro = st.selectbox("Sentimento", ["todos", *SENTIMENTOS_ORDEM])

# ── Coleta ────────────────────────────────────────────────────────────────────

with st.spinner("Buscando notícias..."):
    df, origem = carregar("noticias", coletar_tudo)
rotulo_origem(origem)

if df.empty:
    st.info("Nenhuma notícia disponível no momento. Tente novamente mais tarde.")
    st.stop()

df = analisar_dataframe(df, VERSAO_CLASSIFICADOR_SENTIMENTO)
faixa_de_hoje(df[df["relevante"]])

for coluna in ("marcas", "temas"):
    df[coluna] = df[coluna].apply(lambda x: x.split("|") if isinstance(x, str) and x else [])

if apenas_relevantes:
    df = df[df["relevante"]]
if monitora_empresa and so_empresa:
    df = df[df["menciona_empresa"]]
if marcas_filtro:
    df = df[df["marcas"].apply(lambda lista: any(m in lista for m in marcas_filtro))]
if temas_filtro:
    df = df[df["temas"].apply(lambda lista: any(t in lista for t in temas_filtro))]
if fontes_filtro:
    df = df[df["fonte"].isin(fontes_filtro)]

# Os gráficos mostram os três sentimentos mesmo com a lista filtrada por um deles.
df_graficos = df.copy()
if sentimento_filtro != "todos":
    df = df[df["sentimento"] == sentimento_filtro]

# ── Números ───────────────────────────────────────────────────────────────────

ultimas_24h = df[df["data"] >= pd.Timestamp.now(tz="UTC") - pd.Timedelta(hours=24)]
com_marca = df[df["marcas"].str.len() > 0]
c1, c2, c3, c4 = st.columns(4)
c1.metric("Notícias no recorte", len(df))
c2.metric("Últimas 24 horas", len(ultimas_24h))
c3.metric("Citam marcas monitoradas", len(com_marca))
c4.metric("Impacto negativo", int((df["sentimento"] == "negativo").sum()))

# ── Gráficos ──────────────────────────────────────────────────────────────────

col_dist, col_dias = st.columns([0.85, 1.5], gap="large")

with col_dist:
    st.markdown("#### Sentimento")
    contagem = (
        df_graficos["sentimento"].value_counts()
        .reindex(SENTIMENTOS_ORDEM, fill_value=0)
        .rename_axis("Sentimento").reset_index(name="Notícias")
    )
    if contagem["Notícias"].sum():
        y = alt.Y("Sentimento:N", title=None, sort=SENTIMENTOS_ORDEM, axis=alt.Axis(domain=False, ticks=False))
        barras = alt.Chart(contagem).mark_bar(cornerRadiusEnd=4, size=22).encode(
            x=alt.X("Notícias:Q", title=None, axis=alt.Axis(grid=False, tickMinStep=1)),
            y=y,
            color=alt.Color("Sentimento:N", legend=None, scale=alt.Scale(
                domain=SENTIMENTOS_ORDEM, range=[SENTIMENTOS_CORES[s] for s in SENTIMENTOS_ORDEM])),
            tooltip=["Sentimento:N", "Notícias:Q"],
        )
        rotulos = alt.Chart(contagem).mark_text(align="left", dx=6, color=TEXTO, fontSize=12).encode(
            x="Notícias:Q", y=y, text="Notícias:Q")
        st.altair_chart((barras + rotulos).properties(height=170), width="stretch")
    else:
        st.caption("Sem notícias para os filtros atuais.")

with col_dias:
    st.markdown("#### Últimos 7 dias")
    periodo = df_graficos[df_graficos["data"] >= pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=7)].copy()
    if periodo.empty:
        st.caption("Sem notícias nos últimos 7 dias para os filtros atuais.")
    else:
        dia_local = pd.to_datetime(periodo["data"], utc=True).dt.tz_convert("America/Sao_Paulo")
        periodo["dia"] = dia_local.dt.strftime("%d/%m")
        ordem_dias = periodo.assign(chave=dia_local.dt.date).drop_duplicates("dia").sort_values("chave")["dia"].tolist()
        diario = periodo.groupby(["dia", "sentimento"]).size().rename("Notícias").reset_index()
        diario["ordem"] = diario["sentimento"].map(SENTIMENTOS_ORDEM.index)
        st.altair_chart(
            alt.Chart(diario).mark_bar(stroke="#ffffff", strokeWidth=2, size=26).encode(
                x=alt.X("dia:N", title=None, sort=ordem_dias, axis=alt.Axis(labelAngle=0)),
                y=alt.Y("Notícias:Q", title=None, stack="zero", axis=alt.Axis(tickMinStep=1)),
                color=alt.Color("sentimento:N", title=None, scale=alt.Scale(
                    domain=SENTIMENTOS_ORDEM, range=[SENTIMENTOS_CORES[s] for s in SENTIMENTOS_ORDEM]),
                    legend=alt.Legend(orient="top")),
                order=alt.Order("ordem:Q"),
                tooltip=[alt.Tooltip("dia:N", title="Dia"),
                         alt.Tooltip("sentimento:N", title="Sentimento"), "Notícias:Q"],
            ).properties(height=200),
            width="stretch",
        )

col_temas, col_marcas = st.columns(2, gap="large")
with col_temas:
    st.markdown("#### Notícias por tema")
    temas = df.explode("temas").dropna(subset=["temas"])
    if temas.empty:
        st.caption("Nenhum tema identificado nos filtros atuais.")
    else:
        st.dataframe(
            temas["temas"].value_counts().rename_axis("Tema").reset_index(name="Notícias"),
            width="stretch", hide_index=True,
        )
with col_marcas:
    st.markdown("#### Sentimento por marca")
    marcas = df.explode("marcas").dropna(subset=["marcas"])
    if marcas.empty:
        st.caption("Nenhuma marca monitorada citada nos filtros atuais.")
    else:
        st.dataframe(
            marcas.groupby(["marcas", "sentimento"]).size().unstack(fill_value=0)
            .reindex(columns=SENTIMENTOS_ORDEM, fill_value=0).rename_axis("Marca").reset_index(),
            width="stretch", hide_index=True,
        )

st.divider()

# ── Lista ─────────────────────────────────────────────────────────────────────


def renderizar(dados: pd.DataFrame) -> None:
    if dados.empty:
        st.info("Nenhuma notícia para os filtros selecionados.")
        return
    if len(dados) > LIMITE_LISTA:
        st.caption(f"Mostrando as {LIMITE_LISTA} mais recentes de {len(dados)}.")
    for _, row in dados.head(LIMITE_LISTA).iterrows():
        data_local = pd.Timestamp(row["data"]).tz_convert("America/Sao_Paulo")
        cabecalho = (
            f"{ICONE_SENTIMENTO.get(row['sentimento'], '⚪')} **{row['fonte']}** · "
            f"{data_local:%d/%m %H:%M} — {row['titulo']}"
        )
        with st.expander(cabecalho):
            if row["resumo"]:
                st.write(row["resumo"])
            detalhes = [f"**Impacto potencial:** {row['sentimento'].capitalize()} (score {row['score_sentimento']})"]
            if row["motivo_relevancia"]:
                detalhes.append(f"**Por que é relevante:** {row['motivo_relevancia']}")
            if row["temas"]:
                detalhes.append("**Temas:** " + ", ".join(f"`{t}`" for t in row["temas"]))
            st.markdown(" · ".join(detalhes))
            st.markdown(f"[Ler notícia completa ↗]({row['link']})")


aba_todas, aba_marcas = st.tabs(["Todas as notícias", f"Citam marcas monitoradas ({len(com_marca)})"])
with aba_todas:
    renderizar(df)
with aba_marcas:
    renderizar(com_marca)

st.download_button(
    "⬇️ Exportar CSV",
    data=df.assign(marcas=df["marcas"].str.join(", "), temas=df["temas"].str.join(", "))
    .drop(columns=["relevante"]).to_csv(index=False).encode("utf-8"),
    file_name=f"noticias_agro_{datetime.now():%Y%m%d_%H%M}.csv",
    mime="text/csv",
)
st.caption(
    "Fontes: " + ", ".join(f["fonte"] for f in FEEDS) + ", " + ", ".join(FONTES_SITES)
    + ". O título e o link levam ao veículo original."
)
