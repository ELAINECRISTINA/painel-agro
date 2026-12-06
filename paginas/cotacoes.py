"""Página de cotações de tomate e batata da CEAGESP em São Paulo."""

import streamlit as st

from monitor.mn_collector_ceagesp import coletar_precos_ceagesp
from monitor.snapshot import carregar, rotulo_origem

st.title("Cotações de hortifrúti")
st.subheader("Tomate e batata — CEAGESP São Paulo")
st.caption(
    "Preços de atacado da CEAGESP na capital, em R$ por unidade/peso informado. "
    "A tabela apresenta os valores menor, comum (mais praticado) e maior. "
    "A cotação é publicada em dias específicos e pode não ser do dia atual."
)

with st.spinner("Consultando a última cotação da CEAGESP..."):
    (df_precos, data_precos), origem = carregar("ceagesp", coletar_precos_ceagesp)
rotulo_origem(origem)

if df_precos.empty:
    st.info("Nenhuma cotação de tomate ou batata disponível no momento.")
else:
    st.caption(f"Data da cotação: {data_precos} · Fonte: CEAGESP")
    if not df_precos["Produto"].str.contains("BATATA INGLESA", case=False).any():
        st.info(
            "A última cotação inclui batata-doce, mas não apresenta preço "
            "para batata inglesa."
        )
    st.dataframe(df_precos, width="stretch", hide_index=True)
