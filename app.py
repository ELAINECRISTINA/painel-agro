"""Painel do Agronegócio · Inova Data — ponto de entrada e navegação entre as páginas."""
from __future__ import annotations

from pathlib import Path

import streamlit as st

ASSETS = Path(__file__).resolve().parent / "assets"
LOGO = str(ASSETS / "inovadata_logo.png")
ICONE = str(ASSETS / "inovadata_icone.png")

st.set_page_config(page_title="Painel do Agronegócio · Inova Data", page_icon=ICONE, layout="wide")
st.logo(LOGO, icon_image=ICONE, size="large")

pagina = st.navigation({
    "Safra e macroeconomia": [
        st.Page("paginas/agro.py", title="Visão do agro", icon=":material/agriculture:", default=True),
    ],
    "Assistente": [
        st.Page("paginas/assistente.py", title="Pergunte ao painel", icon=":material/forum:"),
    ],
    "Monitor de mercado": [
        st.Page("paginas/noticias.py", title="Notícias do agro", icon=":material/newspaper:"),
        st.Page("paginas/america_latina.py", title="América Latina", icon=":material/public:"),
        st.Page("paginas/radar.py", title="Radar de lançamentos", icon=":material/radar:"),
    ],
    "Comércio exterior": [
        st.Page("paginas/resumo_executivo.py", title="Resumo executivo", icon=":material/insights:"),
        st.Page("paginas/comercio_exterior.py", title="Exportação e importação", icon=":material/sailing:"),
        st.Page("paginas/mercados_latam.py", title="Mercados da América Latina", icon=":material/language:"),
        st.Page("paginas/custo_transporte.py", title="Custo de transporte", icon=":material/local_shipping:"),
    ],
    "Campo": [
        st.Page("paginas/clima.py", title="Clima e pulverização", icon=":material/partly_cloudy_day:"),
        st.Page("paginas/cotacoes.py", title="Cotações CEAGESP", icon=":material/storefront:"),
    ],
})

pagina.run()

with st.sidebar:
    st.divider()
    st.caption("Uma solução **Inova Data** · Feito por [Elaine Cristina](https://github.com/ELAINECRISTINA)")
