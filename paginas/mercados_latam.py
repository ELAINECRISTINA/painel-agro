"""Tamanho dos mercados de costais na América Latina e participação do Brasil × China."""

import altair as alt
import pandas as pd
import streamlit as st

from monitor.mn_collector_comtrade import (
    PORTAL_COMTRADE,
    aplicar_perfil_costal,
    coletar_comtrade,
    origens_pais,
    resumo_mercados,
    serie_pais,
)
from monitor.mn_settings import (
    COMTRADE_PAISES,
    PESO_MIN_PERFIL_COSTAL_KG,
    VALOR_MIN_PERFIL_COSTAL_USD,
)
from monitor.estilo import AZUL, MAGENTA, NEUTRO, TEXTO
from monitor.snapshot import carregar, rotulo_origem

# Paleta Inova Data validada para daltonismo: Brasil e China em azul e magenta;
# "Outros" é o cinza neutro de agrupamento.
ORIGENS = ["Brasil", "China", "Outros"]
CORES_ORIGENS = {"Brasil": AZUL, "China": MAGENTA, "Outros": NEUTRO}
COBERTURA_MINIMA = 0.75


def mil(valor) -> float | None:
    return None if valor is None or pd.isna(valor) else round(valor / 1e3, 1)


def usd_mi(valor: float) -> str:
    return f"US$ {valor / 1e6:,.1f} mi".replace(",", "X").replace(".", ",").replace("X", ".")


def barras_origens(dados: pd.DataFrame, eixo: str, ordem: list, titulo: str, horizontal: bool) -> alt.Chart:
    dados = dados.copy()
    dados["Valor (US$ mi)"] = dados["valor_usd"] / 1e6
    dados["Ordem"] = dados["origem"].map(ORIGENS.index)
    campo_categoria = alt.X(f"{eixo}:O", title=None, sort=ordem, axis=alt.Axis(labelAngle=0)) if not horizontal \
        else alt.Y(f"{eixo}:N", title=None, sort=ordem, axis=alt.Axis(domain=False, ticks=False))
    campo_valor = alt.Y("Valor (US$ mi):Q", title="US$ milhões", stack="zero") if not horizontal \
        else alt.X("Valor (US$ mi):Q", title="US$ milhões", stack="zero", axis=alt.Axis(grid=False))
    codificacao = {
        ("x" if not horizontal else "y"): campo_categoria,
        ("y" if not horizontal else "x"): campo_valor,
    }
    return (
        alt.Chart(dados)
        .mark_bar(stroke="#ffffff", strokeWidth=2, **({"size": 18} if horizontal else {}))
        .encode(
            **codificacao,
            color=alt.Color(
                "origem:N", title="Origem",
                scale=alt.Scale(domain=ORIGENS, range=[CORES_ORIGENS[o] for o in ORIGENS]),
                legend=alt.Legend(orient="top"),
            ),
            order=alt.Order("Ordem:Q"),
            tooltip=[
                alt.Tooltip(f"{eixo}:N", title=eixo.capitalize()),
                alt.Tooltip("origem:N", title="Origem"),
                alt.Tooltip("Valor (US$ mi):Q", format=",.2f"),
                alt.Tooltip("participacao:Q", title="Participação (%)", format=".1f"),
            ],
        )
        .properties(title=titulo)
    )


# ── Página ────────────────────────────────────────────────────────────────────

st.title("Mercados da América Latina")
st.subheader("Quanto cada país importa de pulverizadores costais — e de quem")
st.caption(
    "Importações informadas por cada país ao UN Comtrade (código HS 8424.41, "
    "*pulverizadores portáteis para agricultura ou horticultura* — o mesmo produto do "
    "NCM 8424.41.00). Valores em US$, em geral CIF. Como a maioria dos países não fabrica "
    "costais, as importações são uma boa medida do tamanho do mercado."
)

with st.spinner("Consultando o UN Comtrade (a primeira carga do dia pode levar até 1 minuto)..."):
    (df, modo, avisos), origem = carregar("comtrade", coletar_comtrade)
rotulo_origem(origem)

if avisos:
    st.warning("UN Comtrade — algumas consultas falharam: " + " · ".join(avisos[:3]))
if df.empty:
    st.info("Dados do UN Comtrade indisponíveis no momento. Tente novamente mais tarde.")
    st.stop()

# ── Filtros ───────────────────────────────────────────────────────────────────

cobertura = df.groupby("ano")["pais"].nunique()
anos = sorted(cobertura.index, reverse=True)
ano_padrao = next(
    (a for a in anos if cobertura[a] >= COBERTURA_MINIMA * len(COMTRADE_PAISES)), anos[0]
)
col_ano, col_perfil = st.columns([1, 2.4])
ano_sel = col_ano.selectbox(
    "Ano", anos, index=anos.index(ano_padrao),
    format_func=lambda a: f"{a} ({cobertura[a]} de {len(COMTRADE_PAISES)} países)",
    help="Os países publicam com atraso; o ano mais recente pode estar incompleto.",
)
apenas_costal = col_perfil.toggle(
    "Apenas origens com perfil de costal",
    value=False,
    help=(
        f"Considera só as origens com preço médio ≥ US$ {VALOR_MIN_PERFIL_COSTAL_USD:.0f} "
        f"ou peso ≥ {PESO_MIN_PERFIL_COSTAL_KG:.0f} kg por unidade. Tira os borrifadores "
        "pequenos, mas também pode tirar costais baratos de origens que misturam os dois "
        "(ex.: China). Use como uma segunda leitura, não como número exato."
    ),
)

base = aplicar_perfil_costal(df) if apenas_costal else df
resumo = resumo_mercados(base, ano_sel)
if resumo.empty:
    st.info("Sem dados para o ano selecionado.")
    st.stop()

ausentes = sorted(set(COMTRADE_PAISES) - set(resumo["pais"]))
if ausentes:
    st.caption(f"Sem dados publicados para {ano_sel}: {', '.join(ausentes)}.")

# ── Números ───────────────────────────────────────────────────────────────────

total = resumo["mercado_usd"].sum()
total_brasil = resumo["valor_brasil"].sum()
total_china = resumo["valor_china"].sum()
paises_brasil_lider = int((resumo["principal_origem"] == "Brasil").sum())

c1, c2, c3, c4 = st.columns(4)
c1.metric("Mercado somado", usd_mi(total), help="Soma das importações dos países com dados no ano.")
c2.metric("Fatia do Brasil", f"{total_brasil / total * 100:.0f}%".replace(".", ","))
c3.metric("Fatia da China", f"{total_china / total * 100:.0f}%".replace(".", ","))
c4.metric("Países onde o Brasil lidera", f"{paises_brasil_lider} de {len(resumo)}")

# ── Mercados por país ─────────────────────────────────────────────────────────

empilhado = resumo.melt(
    id_vars=["pais", "mercado_usd"],
    value_vars=["valor_brasil", "valor_china", "valor_outros"],
    var_name="origem", value_name="valor_usd",
)
empilhado["origem"] = empilhado["origem"].map(
    {"valor_brasil": "Brasil", "valor_china": "China", "valor_outros": "Outros"}
)
empilhado["participacao"] = empilhado["valor_usd"] / empilhado["mercado_usd"] * 100
ordem_paises = resumo["pais"].tolist()

grafico = barras_origens(
    empilhado, "pais", ordem_paises, f"Importações por país e origem — {ano_sel}", horizontal=True
)
rotulos = (
    alt.Chart(resumo.assign(**{"Total (US$ mi)": resumo["mercado_usd"] / 1e6}))
    .mark_text(align="left", baseline="middle", dx=5, color=TEXTO, fontSize=11)
    .encode(
        x="Total (US$ mi):Q",
        y=alt.Y("pais:N", sort=ordem_paises),
        text=alt.Text("fatia_brasil:Q", format=".0f"),
    )
)
st.markdown("#### Tamanho do mercado e quem abastece")
st.caption("Rótulo ao fim da barra = fatia do Brasil (%).")
st.altair_chart((grafico + rotulos).properties(height=28 * len(resumo) + 60), width="stretch")

st.markdown("#### Oportunidades por país")
st.caption(
    "**Mercado fora do Brasil** = o que o país importa de outras origens: espaço que "
    "exportadores brasileiros ainda não ocupam. O preço médio do Brasil e da China mostra "
    "se as origens competem no mesmo tipo de produto."
)
tabela = pd.DataFrame({
    "País": resumo["pais"],
    "Mercado (US$ mil)": resumo["mercado_usd"].map(mil),
    "Crescimento vs ano anterior (%)": resumo["crescimento"].round(1),
    "Fatia Brasil (%)": resumo["fatia_brasil"].round(1),
    "Fatia China (%)": resumo["fatia_china"].round(1),
    "Mercado fora do Brasil (US$ mil)": resumo["nao_brasil_usd"].map(mil),
    "Principal origem": resumo["principal_origem"],
    "US$/unidade — Brasil": resumo["preco_brasil"].round(2),
    "US$/unidade — China": resumo["preco_china"].round(2),
    "Unidades": resumo["unidades"].round(0),
})
st.dataframe(tabela, width="stretch", hide_index=True)

# ── Detalhe por país ──────────────────────────────────────────────────────────

st.markdown("#### Detalhe por país")
pais_sel = st.selectbox("País", ordem_paises)

serie = serie_pais(base, pais_sel)
if not serie.empty:
    anos_serie = sorted(serie["ano"].unique())
    st.altair_chart(
        barras_origens(serie, "ano", anos_serie, f"{pais_sel} — importações por origem", horizontal=False)
        .properties(height=260),
        width="stretch",
    )

origens = origens_pais(base, pais_sel, ano_sel)
if origens.empty:
    st.info("Sem detalhamento por origem para esse país e ano.")
else:
    st.markdown(f"**Origens das importações de {pais_sel} em {ano_sel}**")
    st.dataframe(
        pd.DataFrame({
            "Origem": origens["parceiro"],
            "Valor (US$ mil)": origens["valor_usd"].map(mil),
            "Participação (%)": origens["participacao"].round(1),
            "Unidades": origens["unidades"].round(0),
            "US$ por unidade": origens["preco_medio"].round(2),
            "kg por unidade": origens["kg_unidade"].round(2),
        }),
        width="stretch",
        hide_index=True,
    )

st.caption(
    f"Fonte: [UN Comtrade]({PORTAL_COMTRADE}) — acesso {modo}. Os números podem diferir "
    "das exportações brasileiras do Comex Stat (página Comércio Exterior): cada país registra "
    "as próprias importações, em geral pelo valor CIF e com diferenças de data e de "
    "classificação. Vários países da América Central não informam a quantidade em unidades."
)
