"""Resumo executivo: pulverizadores costais no comércio exterior e nos mercados da LATAM."""

import altair as alt
import pandas as pd
import streamlit as st

from monitor.mn_collector_comex import PORTAL_COMEX, coletar_comex, variacao
from monitor.mn_collector_comtrade import PORTAL_COMTRADE, coletar_comtrade
from monitor.mn_resumo import NIVEIS, dados_resumo
from monitor.mn_settings import (
    ALERTA_ANOS_COMPARACAO_FATIA,
    ALERTA_DESTINO_MIN_USD,
    ALERTA_VARIACAO_PCT,
)
from monitor.estilo import AZUL, MAGENTA, NEUTRO, TEXTO
from monitor.snapshot import carregar, rotulo_origem

MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
COR_ALTA = AZUL
COR_QUEDA = MAGENTA
COR_BASE = NEUTRO
COR_TEXTO = TEXTO
MAX_ALERTAS_POR_COLUNA = 6
TOP_DESTINOS = 10


def br(texto: str) -> str:
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


def usd(valor) -> str:
    if valor is None or pd.isna(valor):
        return "—"
    if abs(valor) >= 1e6:
        return br(f"US$ {valor / 1e6:,.1f} mi")
    return br(f"US$ {valor / 1e3:,.0f} mil")


def delta_pct(valor, sufixo: str = "vs 12 meses anteriores") -> str | None:
    return None if valor is None or pd.isna(valor) else br(f"{valor:+.1f}% {sufixo}")


def mes_ano(data: pd.Timestamp) -> str:
    return f"{MESES[data.month - 1]}/{data.year}"


# ── Dados ─────────────────────────────────────────────────────────────────────

st.title("Resumo Executivo")
st.subheader("Pulverizadores costais — exportação, importação e mercados da América Latina")

with st.spinner("Consultando Comex Stat e UN Comtrade..."):
    (df_paises, df_uf), origem = carregar("comex", coletar_comex)
    (df_comtrade, _, _), _ = carregar("comtrade", coletar_comtrade)
rotulo_origem(origem)

if df_paises.empty:
    st.info("Dados do Comex Stat indisponíveis no momento. Tente novamente mais tarde.")
    st.stop()

r = dados_resumo(df_paises, df_uf, df_comtrade)
ultimo, ano_ct, fatias = r["ultimo"], r["ano_comtrade"], r["fatias"]

st.caption(
    f"**Brasil (Comex Stat):** últimos 12 meses = {mes_ano(ultimo - pd.DateOffset(months=11))} a "
    f"{mes_ano(ultimo)}, comparados aos 12 meses anteriores. "
    + (f"**Mercados LATAM (UN Comtrade):** {ano_ct}, comparado a {ano_ct - ALERTA_ANOS_COMPARACAO_FATIA}. "
       if ano_ct else "")
    + "NCM/HS 8424.41 — inclui costais e pulverizadores pequenos de mão."
)

# ── Números principais ────────────────────────────────────────────────────────

exp, exp_ant, imp = r["exp"], r["exp_ant"], r["imp_costal"]
c1, c2, c3, c4 = st.columns(4)
c1.metric("Exportação do Brasil — 12 meses", usd(exp["fob_usd"]),
          delta_pct(variacao(exp["fob_usd"], exp_ant["fob_usd"])))
c2.metric("Preço médio exportado", br(f"US$ {exp['preco_medio']:,.2f}") if exp["preco_medio"] else "—",
          delta_pct(variacao(exp["preco_medio"], exp_ant["preco_medio"])),
          help="Valor FOB ÷ unidades de todos os exportadores brasileiros. Muda com o mix de produtos.")
if ano_ct and not fatias.empty:
    total = fatias["mercado_usd"].sum()
    fatia_br = fatias["valor_brasil"].sum() / total * 100
    base = fatias.dropna(subset=["fatia_brasil_base"])
    fatia_br_base = (
        (base["fatia_brasil_base"] * base["mercado_usd_base"]).sum() / base["mercado_usd_base"].sum()
        if not base.empty else None
    )
    c3.metric(
        f"Fatia do Brasil na LATAM — {ano_ct}", br(f"{fatia_br:.0f}%"),
        br(f"{fatia_br - fatia_br_base:+.1f}") + f" p.p. vs {ano_ct - ALERTA_ANOS_COMPARACAO_FATIA}"
        if fatia_br_base is not None else None,
        help=f"Participação do Brasil nas importações somadas dos países (mercado de {usd(total)}).",
    )
c4.metric("Importados com perfil de costal", br(f"{imp['unidades']:,.0f}") + " un.",
          delta_pct(imp["variacao_unidades"]), delta_color="inverse",
          help="Unidades que entraram no Brasil com ≥ 2 kg por unidade, em 12 meses.")

# ── Alertas ───────────────────────────────────────────────────────────────────

st.markdown("### Alertas e oportunidades")
st.caption(
    f"Gerados automaticamente a cada atualização. Destinos com variação de ±{ALERTA_VARIACAO_PCT}% "
    f"(e ao menos {usd(ALERTA_DESTINO_MIN_USD)} em 12 meses), estados exportadores relevantes, "
    "perda de fatia do Brasil nos mercados da LATAM e mercados grandes com pouca presença brasileira."
)
titulos = {"risco": "Riscos", "atencao": "Atenção", "oportunidade": "Oportunidades"}
colunas = st.columns(3, gap="large")
for coluna, nivel in zip(colunas, NIVEIS):
    itens = [a for a in r["alertas"] if a.nivel == nivel]
    with coluna:
        st.markdown(f"#### {NIVEIS[nivel]} {titulos[nivel]} ({len(itens)})")
        if not itens:
            st.caption("Nada a destacar.")
        for alerta in itens[:MAX_ALERTAS_POR_COLUNA]:
            st.markdown(f"<small>{alerta.tema.upper()}</small>", unsafe_allow_html=True)
            st.markdown(alerta.texto)
        if len(itens) > MAX_ALERTAS_POR_COLUNA:
            with st.expander(f"Mais {len(itens) - MAX_ALERTAS_POR_COLUNA}"):
                for alerta in itens[MAX_ALERTAS_POR_COLUNA:]:
                    st.markdown(f"{alerta.tema}: {alerta.texto}")

st.divider()

# ── Destinos e fatias ─────────────────────────────────────────────────────────

col_dest, col_fatia = st.columns(2, gap="large")

with col_dest:
    st.markdown("#### Principais destinos — variação em 12 meses")
    st.caption("Exportação brasileira; destinos ordenados pelo valor dos 12 meses anteriores.")
    dest = r["destinos"].dropna(subset=["variacao"]).head(TOP_DESTINOS).copy()
    if dest.empty:
        st.info("Sem destinos com dados suficientes.")
    else:
        dest["Sentido"] = dest["variacao"].map(lambda v: "Alta" if v >= 0 else "Queda")
        dest["rotulo"] = [br(f"{v:+.0f}% · {usd(a)}") for v, a in zip(dest["variacao"], dest["atual"])]
        dest["Atual (US$ mi)"] = dest["atual"] / 1e6
        dest["Anterior (US$ mi)"] = dest["anterior"] / 1e6
        ordem = dest["pais"].tolist()
        limite = max(dest["variacao"].abs().max(), 10) * 1.9
        y = alt.Y("pais:N", title=None, sort=ordem, axis=alt.Axis(domain=False, ticks=False, labelLimit=140))
        barras = (
            alt.Chart(dest)
            .mark_bar(size=16, cornerRadiusEnd=3)
            .encode(
                x=alt.X("variacao:Q", title="Variação (%)", scale=alt.Scale(domain=[-limite, limite]),
                        axis=alt.Axis(grid=False, values=[-100, -50, 0, 50, 100])),
                y=y,
                color=alt.Color("Sentido:N", scale=alt.Scale(domain=["Alta", "Queda"], range=[COR_ALTA, COR_QUEDA]),
                                legend=None),
                tooltip=[
                    alt.Tooltip("pais:N", title="Destino"),
                    alt.Tooltip("variacao:Q", title="Variação (%)", format="+.1f"),
                    alt.Tooltip("Anterior (US$ mi):Q", format=",.2f"),
                    alt.Tooltip("Atual (US$ mi):Q", format=",.2f"),
                ],
            )
        )
        rotulos = alt.layer(*[
            alt.Chart(dest)
            .transform_filter(filtro)
            .mark_text(baseline="middle", fontSize=11, color=COR_TEXTO, align=alinhamento, dx=desloc)
            .encode(x="variacao:Q", y=y, text="rotulo:N")
            for filtro, alinhamento, desloc in (("datum.variacao >= 0", "left", 5),
                                                ("datum.variacao < 0", "right", -5))
        ])
        zero = alt.Chart(pd.DataFrame({"x": [0]})).mark_rule(color=COR_TEXTO, strokeWidth=1).encode(x="x:Q")
        st.altair_chart((barras + rotulos + zero).properties(height=30 * len(dest) + 40), width="stretch")

with col_fatia:
    if ano_ct and not fatias.empty:
        ano_base = ano_ct - ALERTA_ANOS_COMPARACAO_FATIA
        st.markdown(f"#### Fatia do Brasil por país — {ano_base} → {ano_ct}")
        st.caption("Participação do Brasil nas importações de cada país (UN Comtrade). "
                   "Cinza = início, cor = ano mais recente.")
        f = fatias.dropna(subset=["fatia_brasil_base"]).sort_values("mercado_usd", ascending=False).copy()
        f["Sentido"] = f["delta_brasil"].map(lambda v: "Ganhou" if v >= 0 else "Perdeu")
        f["Mercado (US$ mi)"] = f["mercado_usd"] / 1e6
        ordem = f["pais"].tolist()
        y = alt.Y("pais:N", title=None, sort=ordem, axis=alt.Axis(domain=False, ticks=False, labelLimit=140))
        dica = [
            alt.Tooltip("pais:N", title="País"),
            alt.Tooltip("fatia_brasil_base:Q", title=f"Brasil {ano_base} (%)", format=".1f"),
            alt.Tooltip("fatia_brasil:Q", title=f"Brasil {ano_ct} (%)", format=".1f"),
            alt.Tooltip("fatia_china:Q", title=f"China {ano_ct} (%)", format=".1f"),
            alt.Tooltip("Mercado (US$ mi):Q", format=",.1f"),
        ]
        linha = alt.Chart(f).mark_rule(strokeWidth=2, color=COR_BASE).encode(
            x=alt.X("fatia_brasil_base:Q", title="Fatia do Brasil (%)", scale=alt.Scale(domain=[0, 100]),
                    axis=alt.Axis(grid=False)),
            x2="fatia_brasil:Q", y=y, tooltip=dica,
        )
        inicio = alt.Chart(f).mark_circle(size=60, color=COR_BASE, opacity=1).encode(
            x="fatia_brasil_base:Q", y=y, tooltip=dica)
        fim = alt.Chart(f).mark_circle(size=110, opacity=1).encode(
            x="fatia_brasil:Q", y=y, tooltip=dica,
            color=alt.Color("Sentido:N", scale=alt.Scale(domain=["Ganhou", "Perdeu"], range=[COR_ALTA, COR_QUEDA]),
                            legend=alt.Legend(orient="top", title=None)),
        )
        st.altair_chart((linha + inicio + fim).properties(height=30 * len(f) + 60), width="stretch")
    else:
        st.info("Dados do UN Comtrade indisponíveis no momento.")

# ── Estados ───────────────────────────────────────────────────────────────────

estados = r["estados"]
if not estados.empty:
    st.markdown("#### Estados exportadores — últimos 12 meses")
    st.caption(
        "O preço e o peso por unidade mostram o tipo de produto de cada estado: valores altos "
        "indicam motorizados/a bateria; perto de US$ 40–50 e 5 kg, costais manuais. "
        "Uma queda no total do Brasil pode ser só mudança de mix."
    )
    st.dataframe(
        pd.DataFrame({
            "Estado": estados["uf"],
            "Exportação 12 meses (US$ mil)": (estados["atual"] / 1e3).round(0),
            "Variação (%)": estados["variacao"].round(1),
            "Participação (%)": estados["participacao"].round(1),
            "US$ por unidade": estados["preco_medio"].round(2),
            "kg por unidade": estados["kg_unidade"].round(1),
        }).head(6),
        width="stretch", hide_index=True,
    )

st.caption(
    f"Fontes: [Comex Stat — MDIC]({PORTAL_COMEX}) e [UN Comtrade]({PORTAL_COMTRADE}). "
    "A exportação brasileira inclui todos os fabricantes. No Comtrade, preço médio "
    "chinês abaixo de US$ 10/unidade indica sobretudo borrifadores pequenos, não costais. "
    "Detalhes nas páginas Comércio Exterior e Mercados LATAM."
)
