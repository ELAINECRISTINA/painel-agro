"""Custo de transporte: diesel no Brasil (ANP) e frete internacional das importações (Comex Stat)."""

import altair as alt
import pandas as pd
import streamlit as st

from monitor.mn_collector_comex import PORTAL_COMEX
from monitor.mn_collector_frete import (
    PORTAL_ANP,
    coletar_diesel,
    coletar_frete_importacao,
    indicadores_frete,
    variacao_semanas,
)
from monitor.mn_settings import UFS_AGRO
from monitor.estilo import AZUL, NEUTRO, NEUTRO_ESCURO, TEXTO
from monitor.snapshot import carregar, rotulo_origem

COR_S10, COR_S500 = AZUL, NEUTRO_ESCURO
COR_AGRO, COR_NEUTRA = AZUL, NEUTRO
COR_FRETE = AZUL
TOP_ORIGENS = 8


def br(texto: str) -> str:
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


def reais(valor) -> str:
    return "—" if valor is None or pd.isna(valor) else br(f"R$ {valor:,.2f}")


def dolares(valor, casas: int = 2) -> str:
    if valor is None or pd.isna(valor):
        return "—"
    if abs(valor) >= 1e6:
        return br(f"US$ {valor / 1e6:,.1f} mi")
    return br(f"US$ {valor:,.{casas}f}")


def pct(valor, sufixo: str = "") -> str | None:
    return None if valor is None or pd.isna(valor) else br(f"{valor:+.1f}%") + sufixo


st.title("Custo de Transporte")
st.subheader("Diesel no Brasil e frete internacional das importações de máquinas agrícolas")
st.caption(
    "O diesel responde por cerca de 35% a 45% do custo do frete rodoviário: ele antecipa o "
    "custo de distribuição no Brasil e a renda do produtor. O frete internacional mostra quanto "
    "custa trazer máquinas agrícolas do exterior — e, portanto, a competitividade dos importados."
)

aba_diesel, aba_frete = st.tabs(["⛽ Diesel no Brasil", "🚢 Frete internacional"])

# ── Diesel ────────────────────────────────────────────────────────────────────

with aba_diesel:
    with st.spinner("Baixando o levantamento semanal de preços da ANP (até 30 segundos)..."):
        (brasil, estados, erro), origem_diesel = carregar("diesel", coletar_diesel)
    rotulo_origem(origem_diesel)
    if erro or brasil.empty:
        st.info(f"Preços da ANP indisponíveis no momento. {erro or ''}")
    else:
        s10 = brasil[brasil["produto"] == "Diesel S10"]
        s500 = brasil[brasil["produto"] == "Diesel S500"]
        ultima = brasil["data"].max()
        st.caption(f"Preço médio de revenda nos postos — semana encerrada em {ultima:%d/%m/%Y}.")

        uf_ultima = estados[(estados["data"] == estados["data"].max()) & (estados["produto"] == "Diesel S10")]
        agro = uf_ultima[uf_ultima["uf"].isin(UFS_AGRO)].sort_values("preco")

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Diesel S10 — Brasil", reais(s10["preco"].iloc[-1]) + "/l",
                  pct(variacao_semanas(s10, 4), " em 4 semanas"), delta_color="inverse")
        c2.metric("Variação em 12 meses (S10)", pct(variacao_semanas(s10, 52)) or "—",
                  help="Comparação com a mesma semana do ano anterior. A ANTT reajusta o piso "
                       "mínimo de frete quando o diesel varia mais de 5%.")
        c3.metric("Diesel S500 — Brasil", reais(s500["preco"].iloc[-1]) + "/l",
                  pct(variacao_semanas(s500, 52), " em 12 meses"), delta_color="inverse")
        if not agro.empty:
            c4.metric("Estados agrícolas: mais barato → mais caro",
                      f"{agro['uf'].iloc[0]} {reais(agro['preco'].iloc[0])} → "
                      f"{agro['uf'].iloc[-1]} {reais(agro['preco'].iloc[-1])}")

        st.markdown("#### Evolução semanal do preço")
        serie = brasil.assign(Preço=brasil["preco"])
        st.altair_chart(
            alt.Chart(serie)
            .mark_line(strokeWidth=2)
            .encode(
                x=alt.X("data:T", title=None, axis=alt.Axis(format="%m/%Y", grid=False)),
                y=alt.Y("Preço:Q", title="R$ por litro", scale=alt.Scale(zero=False)),
                color=alt.Color("produto:N", title=None,
                                scale=alt.Scale(domain=["Diesel S10", "Diesel S500"], range=[COR_S10, COR_S500]),
                                legend=alt.Legend(orient="top")),
                tooltip=[alt.Tooltip("data:T", title="Semana até", format="%d/%m/%Y"),
                         alt.Tooltip("produto:N", title="Produto"),
                         alt.Tooltip("Preço:Q", format=",.2f")],
            )
            .properties(height=280),
            width="stretch",
        )

        st.markdown("#### Diesel S10 por estado — última semana")
        st.caption("Azul = estados com maior peso no agro (configuráveis em monitor/mn_settings.py, UFS_AGRO).")
        uf_ultima = uf_ultima.sort_values("preco", ascending=False).assign(
            Grupo=lambda d: d["uf"].map(lambda u: "Agro" if u in UFS_AGRO else "Demais"),
            rotulo=lambda d: d["preco"].map(lambda v: br(f"{v:.2f}")),
        )
        ordem = uf_ultima["uf"].tolist()
        minimo = uf_ultima["preco"].min() * 0.95
        barras = alt.Chart(uf_ultima).mark_bar(size=14, cornerRadiusTopLeft=2, cornerRadiusTopRight=2).encode(
            x=alt.X("uf:N", sort=ordem, title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("preco:Q", title="R$ por litro", scale=alt.Scale(domain=[minimo, uf_ultima["preco"].max() * 1.02])),
            color=alt.Color("Grupo:N", scale=alt.Scale(domain=["Agro", "Demais"], range=[COR_AGRO, COR_NEUTRA]),
                            legend=alt.Legend(orient="top", title=None)),
            tooltip=[alt.Tooltip("estado:N", title="Estado"), alt.Tooltip("preco:Q", title="R$/l", format=",.2f"),
                     alt.Tooltip("postos:Q", title="Postos pesquisados")],
        )
        rotulos = alt.Chart(uf_ultima).mark_text(dy=-6, fontSize=9, color=TEXTO).encode(
            x=alt.X("uf:N", sort=ordem), y="preco:Q", text="rotulo:N")
        st.altair_chart((barras + rotulos).properties(height=280), width="stretch")
        st.caption(f"Fonte: [ANP — Levantamento de Preços de Combustíveis]({PORTAL_ANP}). Atualização semanal.")

# ── Frete internacional ───────────────────────────────────────────────────────

with aba_frete:
    with st.spinner("Consultando o Comex Stat..."):
        (frete, erro), origem_frete = carregar("frete", coletar_frete_importacao)
    rotulo_origem(origem_frete)
    if erro or frete.empty:
        st.info(f"Dados de frete indisponíveis no momento. {erro or ''}")
    else:
        ultimo = frete["data"].max()
        inicio = ultimo - pd.DateOffset(months=11)
        atual = frete[frete["data"] >= inicio]
        anterior = frete[(frete["data"] >= ultimo - pd.DateOffset(months=23)) & (frete["data"] < inicio)]
        ind, ind_ant = indicadores_frete(atual), indicadores_frete(anterior)
        st.caption(
            "Importações de máquinas agrícolas (tratores, preparo do solo e plantio, colheita e "
            "pulverização) — frete "
            f"internacional declarado até o porto/aeroporto brasileiro. Últimos 12 meses = "
            f"{inicio:%m/%Y} a {ultimo:%m/%Y}, comparados aos 12 meses anteriores."
        )

        def dif(a, b):
            return None if a is None or b is None else (a / b - 1) * 100 if b else None

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Frete pago — 12 meses", dolares(ind["frete_usd"]),
                  pct(dif(ind["frete_usd"], ind_ant["frete_usd"]), " vs 12 meses anteriores"), delta_color="inverse")
        c2.metric("Frete como % do valor FOB", br(f"{ind['frete_pct_fob']:.1f}%") if ind["frete_pct_fob"] else "—",
                  br(f"{ind['frete_pct_fob'] - ind_ant['frete_pct_fob']:+.1f}") + " p.p."
                  if ind["frete_pct_fob"] and ind_ant["frete_pct_fob"] else None, delta_color="inverse",
                  help="Quanto o frete acrescenta, em média, ao preço de origem do produto importado.")
        c3.metric("Frete por kg", dolares(ind["frete_kg"]),
                  pct(dif(ind["frete_kg"], ind_ant["frete_kg"]), " vs 12 meses anteriores"), delta_color="inverse")
        categorias = []
        for categoria, grupo in atual.groupby("categoria"):
            i = indicadores_frete(grupo)
            categorias.append({"Categoria": categoria, "Valor FOB (US$ mil)": round(i["fob_usd"] / 1e3, 1),
                               "Frete (US$ mil)": round(i["frete_usd"] / 1e3, 1),
                               "Frete/FOB (%)": round(i["frete_pct_fob"], 1) if i["frete_pct_fob"] else None,
                               "Frete US$/kg": round(i["frete_kg"], 2) if i["frete_kg"] else None})
        por_categoria = pd.DataFrame(categorias)
        if not por_categoria.empty and por_categoria["Frete/FOB (%)"].notna().any():
            mais_cara = por_categoria.loc[por_categoria["Frete/FOB (%)"].idxmax()]
            c4.metric("Frete mais pesado", mais_cara["Categoria"],
                      br(f"{mais_cara['Frete/FOB (%)']:.1f}% do FOB"), delta_color="off",
                      help="Categoria em que o frete mais encarece a máquina importada.")

        st.markdown("#### Frete ao longo do tempo")
        mensal = frete.groupby("data")[["fob_usd", "frete_usd", "kg"]].sum().sort_index()
        movel = mensal.rolling(3, min_periods=1).sum()
        serie = pd.DataFrame({
            "data": mensal.index,
            "Frete/FOB (%)": movel["frete_usd"] / movel["fob_usd"].where(movel["fob_usd"] > 0) * 100,
            "Frete US$/kg": movel["frete_usd"] / movel["kg"].where(movel["kg"] > 0),
        })
        col_a, col_b = st.columns(2, gap="large")
        for coluna, campo, titulo in ((col_a, "Frete/FOB (%)", "Frete como % do valor FOB"),
                                      (col_b, "Frete US$/kg", "Frete em US$ por kg")):
            coluna.altair_chart(
                alt.Chart(serie).mark_line(color=COR_FRETE, strokeWidth=2).encode(
                    x=alt.X("data:T", title=None, axis=alt.Axis(format="%Y", grid=False, tickCount="year")),
                    y=alt.Y(f"{campo}:Q", title=None),
                    tooltip=[alt.Tooltip("data:T", title="Mês", format="%m/%Y"),
                             alt.Tooltip(f"{campo}:Q", format=",.2f")],
                ).properties(height=230, title=f"{titulo} (média móvel de 3 meses)"),
                width="stretch",
            )
        st.caption("O pico de 2021–2022 é a crise dos contêineres da pandemia; serve de referência "
                   "para o que acontece com o custo dos importados quando o frete marítimo dispara.")

        if not por_categoria.empty:
            st.markdown("#### Por categoria — últimos 12 meses")
            st.dataframe(por_categoria.sort_values("Valor FOB (US$ mil)", ascending=False),
                         width="stretch", hide_index=True)

        st.markdown("#### Por origem — últimos 12 meses")
        origens = []
        for pais, grupo in atual.groupby("pais"):
            i = indicadores_frete(grupo)
            origens.append({"País": pais, "Valor FOB (US$ mil)": round(i["fob_usd"] / 1e3, 1),
                            "Frete (US$ mil)": round(i["frete_usd"] / 1e3, 1),
                            "Frete/FOB (%)": round(i["frete_pct_fob"], 1) if i["frete_pct_fob"] else None,
                            "Frete US$/kg": round(i["frete_kg"], 2) if i["frete_kg"] else None})
        tabela = pd.DataFrame(origens).sort_values("Valor FOB (US$ mil)", ascending=False).head(TOP_ORIGENS)
        st.dataframe(tabela, width="stretch", hide_index=True)
        st.caption(f"Fonte: [Comex Stat — MDIC]({PORTAL_COMEX}). Valores em US$; frete e seguro informados "
                   "na declaração de importação.")
