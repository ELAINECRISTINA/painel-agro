"""Comércio exterior brasileiro de pulverizadores costais (NCM 8424.41.00)."""

import altair as alt
import pandas as pd
import streamlit as st

from monitor.mn_collector_comex import (
    PORTAL_COMEX,
    coletar_comex,
    janelas_12_meses,
    resumo_por_pais,
    totais,
    variacao,
)
from monitor.mn_settings import NCM_COSTAIS, PESO_MIN_PERFIL_COSTAL_KG
from monitor.estilo import AZUL, MAGENTA, NEUTRO, TEXTO
from monitor.snapshot import carregar, rotulo_origem

MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
COR_PRINCIPAL = AZUL
COR_SECUNDARIA = MAGENTA
COR_NEUTRA = NEUTRO
AMERICA_LATINA = {
    "Argentina", "Bolívia", "Chile", "Colômbia", "Equador", "México", "Paraguai",
    "Peru", "Uruguai", "Venezuela", "Guatemala", "Honduras", "Nicarágua",
    "El Salvador", "Costa Rica", "Panamá", "República Dominicana", "Cuba", "Haiti",
}
TOP_PAISES = 12
TOP_RESUMO = 5


def usd(valor: float | None, casas: int = 1) -> str:
    if valor is None or pd.isna(valor):
        return "—"
    if abs(valor) >= 1e6:
        texto = f"US$ {valor / 1e6:,.{casas}f} mi"
    elif abs(valor) >= 1e3:
        texto = f"US$ {valor / 1e3:,.{casas}f} mil"
    else:
        texto = f"US$ {valor:,.2f}"
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


def numero(valor: float | None, sufixo: str = "") -> str:
    if valor is None or pd.isna(valor):
        return "—"
    if abs(valor) >= 1e6:
        texto = f"{valor / 1e6:,.2f} mi"
    elif abs(valor) >= 1e3:
        texto = f"{valor / 1e3:,.1f} mil"
    else:
        texto = f"{valor:,.1f}"
    return texto.replace(",", "X").replace(".", ",").replace("X", ".") + sufixo


def delta(valor: float | None) -> str | None:
    if valor is None or pd.isna(valor):
        return None
    return f"{valor:+.1f}% vs 12 meses anteriores".replace(".", ",")


def mes_ano(data: pd.Timestamp) -> str:
    return f"{MESES[data.month - 1]}/{data.year}"


def metricas(df: pd.DataFrame, rotulo: str) -> None:
    _, atual, anterior = janelas_12_meses(df, ULTIMO_MES)
    t, t_ant = totais(atual), totais(anterior)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric(f"{rotulo} — valor FOB", usd(t["fob_usd"]), delta(variacao(t["fob_usd"], t_ant["fob_usd"])))
    c2.metric("Unidades", numero(t["unidades"]), delta(variacao(t["unidades"], t_ant["unidades"])))
    c3.metric(
        "Preço médio por unidade",
        usd(t["preco_medio"]),
        delta(variacao(t["preco_medio"], t_ant["preco_medio"])),
        help="Valor FOB ÷ unidades. Reflete o mix de produtos, não só o preço.",
    )
    c4.metric("Peso médio por unidade", numero(t["kg_unidade"], " kg"),
              help="Ajuda a separar costais (4 a 6 kg) de pulverizadores pequenos (< 1 kg).")


def grafico_mensal(df: pd.DataFrame, titulo: str, cor: str) -> None:
    mensal = (
        df.groupby("data")[["fob_usd", "kg", "unidades"]].sum()
        .reindex(pd.date_range(df["data"].min(), df["data"].max(), freq="MS"), fill_value=0)
        .rename_axis("data").reset_index()
    )
    mensal["Mês"] = mensal["data"].map(mes_ano)
    mensal["Valor (US$ mi)"] = mensal["fob_usd"] / 1e6
    mensal["Preço médio (US$/un)"] = mensal["fob_usd"] / mensal["unidades"].where(mensal["unidades"] > 0)
    # Média de 3 meses ponderada pelas unidades, para suavizar o mix mensal.
    soma3 = mensal[["fob_usd", "unidades"]].rolling(3, min_periods=1).sum()
    mensal["Preço médio 3 meses"] = soma3["fob_usd"] / soma3["unidades"].where(soma3["unidades"] > 0)

    eixo_x = alt.X("data:T", title=None, axis=alt.Axis(format="%m/%Y", labelAngle=0, grid=False))
    valor = (
        alt.Chart(mensal)
        .mark_bar(color=cor, cornerRadiusTopLeft=2, cornerRadiusTopRight=2)
        .encode(
            x=eixo_x,
            y=alt.Y("Valor (US$ mi):Q", title="US$ milhões"),
            tooltip=[
                alt.Tooltip("Mês:N"),
                alt.Tooltip("Valor (US$ mi):Q", format=",.2f"),
                alt.Tooltip("unidades:Q", title="Unidades", format=",.0f"),
            ],
        )
        .properties(height=230, title=f"{titulo} — valor mensal")
    )
    preco = (
        alt.Chart(mensal)
        .mark_line(color=cor, strokeWidth=2)
        .encode(
            x=eixo_x,
            y=alt.Y("Preço médio 3 meses:Q", title="US$ por unidade", scale=alt.Scale(zero=False)),
            tooltip=[
                alt.Tooltip("Mês:N"),
                alt.Tooltip("Preço médio (US$/un):Q", title="Preço no mês (US$/un)", format=",.2f"),
                alt.Tooltip("Preço médio 3 meses:Q", title="Média 3 meses (US$/un)", format=",.2f"),
            ],
        )
        .properties(height=200, title=f"{titulo} — preço médio por unidade (média móvel de 3 meses)")
    )
    st.altair_chart(valor, width="stretch")
    st.altair_chart(preco, width="stretch")


def ranking_paises(resumo: pd.DataFrame, titulo: str) -> None:
    top = resumo.head(TOP_PAISES).copy()
    top["Região"] = top["pais"].map(lambda p: "América Latina" if p in AMERICA_LATINA else "Outros países")
    top["Valor (US$ mi)"] = top["fob_usd"] / 1e6
    ordem = top["pais"].tolist()
    barras = (
        alt.Chart(top)
        .mark_bar(size=16, cornerRadiusEnd=3)
        .encode(
            x=alt.X("Valor (US$ mi):Q", title="US$ milhões (últimos 12 meses)",
                    axis=alt.Axis(grid=False)),
            y=alt.Y("pais:N", title=None, sort=ordem, axis=alt.Axis(domain=False, ticks=False)),
            color=alt.Color(
                "Região:N", title=None,
                scale=alt.Scale(domain=["América Latina", "Outros países"],
                                range=[COR_PRINCIPAL, COR_NEUTRA]),
                legend=alt.Legend(orient="top"),
            ),
            tooltip=[
                alt.Tooltip("pais:N", title="País"),
                alt.Tooltip("Valor (US$ mi):Q", format=",.2f"),
                alt.Tooltip("participacao:Q", title="Participação (%)", format=".1f"),
                alt.Tooltip("unidades:Q", title="Unidades", format=",.0f"),
                alt.Tooltip("preco_medio:Q", title="US$ por unidade", format=",.2f"),
                alt.Tooltip("kg_unidade:Q", title="kg por unidade", format=".2f"),
                alt.Tooltip("variacao:Q", title="Variação 12 meses (%)", format="+.1f"),
            ],
        )
    )
    rotulos = (
        alt.Chart(top)
        .mark_text(align="left", baseline="middle", dx=5, color=TEXTO, fontSize=11)
        .encode(x="Valor (US$ mi):Q", y=alt.Y("pais:N", sort=ordem),
                text=alt.Text("participacao:Q", format=".0f"))
    )
    st.markdown(f"**{titulo}** · rótulo = participação %")
    st.altair_chart((barras + rotulos).properties(height=28 * len(top) + 40), width="stretch")


def grafico_top(df: pd.DataFrame, campo: str, titulo: str, cor: str, n: int = TOP_RESUMO) -> None:
    """Barras horizontais com os n maiores em valor FOB nos últimos 12 meses."""
    _, atual, _ = janelas_12_meses(df, ULTIMO_MES)
    agg = atual.groupby(campo)[["fob_usd", "unidades"]].sum()
    total = agg["fob_usd"].sum()
    if atual.empty or not total:
        st.info(f"{titulo}: sem dados nos últimos 12 meses.")
        return
    top = agg.nlargest(n, "fob_usd").reset_index().rename(columns={campo: "nome"})
    top["participacao"] = top["fob_usd"] / total * 100
    top["Valor (US$ mi)"] = top["fob_usd"] / 1e6
    top["rotulo"] = [f"{usd(v)} · {p:.0f}%" for v, p in zip(top["fob_usd"], top["participacao"])]
    ordem = top["nome"].tolist()
    limite = top["Valor (US$ mi)"].max() * 1.45  # espaço para o rótulo à direita
    eixo_y = alt.Y("nome:N", title=None, sort=ordem, axis=alt.Axis(domain=False, ticks=False, labelLimit=160))
    barras = (
        alt.Chart(top)
        .mark_bar(color=cor, size=20, cornerRadiusEnd=3)
        .encode(
            x=alt.X("Valor (US$ mi):Q", title=None, scale=alt.Scale(domain=[0, limite]),
                    axis=alt.Axis(grid=False, labels=False, ticks=False, domain=False)),
            y=eixo_y,
            tooltip=[
                alt.Tooltip("nome:N", title="Nome"),
                alt.Tooltip("Valor (US$ mi):Q", format=",.2f"),
                alt.Tooltip("participacao:Q", title="Participação (%)", format=".1f"),
                alt.Tooltip("unidades:Q", title="Unidades", format=",.0f"),
            ],
        )
    )
    rotulos = (
        alt.Chart(top)
        .mark_text(align="left", baseline="middle", dx=5, color=TEXTO, fontSize=11)
        .encode(x="Valor (US$ mi):Q", y=alt.Y("nome:N", sort=ordem), text="rotulo:N")
    )
    fatia_top = top["participacao"].sum()
    st.markdown(f"**{titulo}**")
    st.caption(f"Os {len(top)} primeiros somam {fatia_top:.0f}% de {usd(total)}.")
    st.altair_chart((barras + rotulos).properties(height=36 * len(top) + 20), width="stretch")


def tabela_paises(resumo: pd.DataFrame) -> None:
    tabela = pd.DataFrame({
        "País": resumo["pais"],
        "América Latina": resumo["pais"].isin(AMERICA_LATINA).map({True: "Sim", False: ""}),
        "Valor 12 meses (US$ mil)": (resumo["fob_usd"] / 1e3).round(1),
        "Participação (%)": resumo["participacao"].round(1),
        "Variação vs 12 meses anteriores (%)": resumo["variacao"].replace([float("inf")], pd.NA).round(1),
        "Unidades": resumo["unidades"].round(0),
        "US$ por unidade": resumo["preco_medio"].round(2),
        "kg por unidade": resumo["kg_unidade"].round(2),
    })
    st.dataframe(tabela, width="stretch", hide_index=True)


# ── Página ────────────────────────────────────────────────────────────────────

st.title("Comércio Exterior")
st.subheader("Pulverizadores costais — exportações e importações do Brasil")
st.caption(
    f"Dados oficiais do Comex Stat (MDIC) para o NCM {NCM_COSTAIS[:4]}.{NCM_COSTAIS[4:6]}."
    f"{NCM_COSTAIS[6:]} — *pulverizadores portáteis para agricultura ou horticultura*. "
    "O código reúne **costais** (manuais e motorizados) e **pulverizadores pequenos de mão**; "
    "o peso médio por unidade ajuda a distinguir os dois. Valores em US$ FOB."
)

with st.spinner("Consultando o Comex Stat..."):
    (df_paises, df_uf), origem = carregar("comex", coletar_comex)
rotulo_origem(origem)

if df_paises.empty:
    st.info("Dados do Comex Stat indisponíveis no momento. Tente novamente mais tarde.")
    st.stop()

ultimo_mes = ULTIMO_MES = df_paises["data"].max()
st.caption(
    f"Últimos 12 meses = {mes_ano(ultimo_mes - pd.DateOffset(months=11))} a "
    f"{mes_ano(ultimo_mes)} (último mês publicado), comparados aos 12 meses anteriores."
)

exportacao = df_paises[df_paises["fluxo"] == "Exportação"]
importacao = df_paises[df_paises["fluxo"] == "Importação"]

aba_geral, aba_exp, aba_imp, aba_uf = st.tabs(
    ["📊 Visão geral", "🚢 Exportação", "📦 Importação", "🗺️ Estados"]
)

# ── Visão geral ───────────────────────────────────────────────────────────────

with aba_geral:
    st.markdown(
        '<p class="section-note">Os 5 maiores em valor FOB nos últimos 12 meses. '
        "Rótulo = valor · participação no total do fluxo.</p>",
        unsafe_allow_html=True,
    )
    uf_exp = df_uf[df_uf["fluxo"] == "Exportação"]
    uf_imp = df_uf[df_uf["fluxo"] == "Importação"]

    col_e, col_i = st.columns(2, gap="large")
    with col_e:
        grafico_top(uf_exp, "uf", "Estados que mais exportam", COR_PRINCIPAL)
        grafico_top(exportacao, "pais", "Países para onde mais exportamos", COR_PRINCIPAL)
    with col_i:
        grafico_top(uf_imp, "uf", "Estados que mais importam", COR_SECUNDARIA)
        grafico_top(importacao, "pais", "Países de onde mais importamos", COR_SECUNDARIA)
    st.caption(
        "Importação = total do NCM, incluindo pulverizadores pequenos de mão. "
        "Para ver só o perfil de costal, use a aba Importação."
    )

# ── Exportação ────────────────────────────────────────────────────────────────

with aba_exp:
    st.markdown(
        '<p class="section-note">Para onde o Brasil vende costais: tamanho e crescimento '
        "de cada destino e preço praticado. Base para priorizar a expansão em países.</p>",
        unsafe_allow_html=True,
    )
    metricas(exportacao, "Exportação")

    _, exp_atual, exp_ant = janelas_12_meses(exportacao, ULTIMO_MES)
    resumo_exp = resumo_por_pais(exp_atual, exp_ant)
    fatia_latam = resumo_exp.loc[resumo_exp["pais"].isin(AMERICA_LATINA), "participacao"].sum()
    st.caption(
        f"América Latina = **{fatia_latam:.0f}%** do valor exportado nos últimos 12 meses, "
        f"para {resumo_exp['pais'].nunique()} países de destino no total."
    )

    col_rank, col_mensal = st.columns([1, 1.25], gap="large")
    with col_rank:
        ranking_paises(resumo_exp, "Principais destinos")
    with col_mensal:
        destinos = ["Todos os destinos", *resumo_exp["pais"].tolist()]
        destino_sel = st.selectbox("Evolução para o destino", destinos)
        serie = exportacao if destino_sel == "Todos os destinos" else exportacao[exportacao["pais"] == destino_sel]
        grafico_mensal(serie, "Exportação" if destino_sel == "Todos os destinos" else f"Exportação → {destino_sel}",
                       COR_PRINCIPAL)

    st.markdown("**Todos os destinos — últimos 12 meses**")
    tabela_paises(resumo_exp)

# ── Importação ────────────────────────────────────────────────────────────────

with aba_imp:
    st.markdown(
        '<p class="section-note">O que entra no Brasil, de onde e a que preço. '
        "Mostra a pressão de importados sobre o mercado interno.</p>",
        unsafe_allow_html=True,
    )
    apenas_costal = st.toggle(
        f"Apenas fluxos com perfil de costal (≥ {PESO_MIN_PERFIL_COSTAL_KG:.0f} kg por unidade)",
        value=True,
        help="Considera cada combinação país × mês pelo peso médio por unidade. "
             "Remove a maior parte dos borrifadores pequenos, que dominam o volume importado.",
    )
    imp = importacao
    if apenas_costal:
        peso = imp["kg"] / imp["unidades"].where(imp["unidades"] > 0)
        imp = imp[peso >= PESO_MIN_PERFIL_COSTAL_KG]
        # A janela de 12 meses usa o último mês do total, para comparar o mesmo período.
        inicio_12m = ultimo_mes - pd.DateOffset(months=11)
        total_12m = importacao.loc[importacao["data"] >= inicio_12m, "fob_usd"].sum()
        costal_12m = imp.loc[imp["data"] >= inicio_12m, "fob_usd"].sum()
        if total_12m:
            st.caption(
                f"Perfil de costal = {costal_12m / total_12m * 100:.0f}% do valor importado "
                f"nos últimos 12 meses ({usd(costal_12m)} de {usd(total_12m)})."
            )

    if imp.empty:
        st.info("Não há importações com esse perfil no período.")
    else:
        metricas(imp, "Importação")
        _, imp_atual, imp_ant = janelas_12_meses(imp, ULTIMO_MES)
        resumo_imp = resumo_por_pais(imp_atual, imp_ant)

        col_rank, col_mensal = st.columns([1, 1.25], gap="large")
        with col_rank:
            ranking_paises(resumo_imp, "Principais origens")
        with col_mensal:
            origens = ["Todas as origens", *resumo_imp["pais"].tolist()]
            origem_sel = st.selectbox("Evolução da origem", origens)
            serie = imp if origem_sel == "Todas as origens" else imp[imp["pais"] == origem_sel]
            grafico_mensal(serie, "Importação" if origem_sel == "Todas as origens" else f"Importação ← {origem_sel}",
                           COR_SECUNDARIA)

        st.markdown("**Todas as origens — últimos 12 meses**")
        tabela_paises(resumo_imp)

# ── Estados ───────────────────────────────────────────────────────────────────

with aba_uf:
    st.markdown(
        '<p class="section-note">Estado de origem do produto exportado e estado de destino '
        "do importado, por ano.</p>",
        unsafe_allow_html=True,
    )
    if df_uf.empty:
        st.info("Dados por estado indisponíveis no momento.")
    else:
        anos = sorted(df_uf["ano"].unique())[-4:]
        rotulo_ano = {
            a: (f"{a} (até {MESES[ultimo_mes.month - 1]})" if a == ultimo_mes.year and ultimo_mes.month < 12 else str(a))
            for a in anos
        }
        for fluxo in ["Exportação", "Importação"]:
            dados = df_uf[(df_uf["fluxo"] == fluxo) & (df_uf["ano"].isin(anos))]
            if dados.empty:
                continue
            tabela = (
                dados.pivot_table(index="uf", columns="ano", values="fob_usd", aggfunc="sum", fill_value=0)
                .div(1e3).round(1)
            )
            tabela = tabela.sort_values(anos[-1], ascending=False)
            tabela.columns = [f"{rotulo_ano[a]} (US$ mil)" for a in tabela.columns]
            st.markdown(f"**{fluxo} por estado**")
            st.dataframe(tabela.rename_axis("Estado").reset_index(), width="stretch", hide_index=True)

st.caption(f"Fonte: [Comex Stat — MDIC]({PORTAL_COMEX}). Dados mensais, atualizados no painel a cada 12 horas.")
