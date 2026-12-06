"""Pergunte ao painel: assistente que responde só com os dados das páginas."""
from __future__ import annotations

import streamlit as st

from monitor.assistente import ROTULOS, chave_api, responder, verificar_limites

EXEMPLOS = [
    "Quanto o Brasil deve colher de soja este ano e como isso se compara ao ano passado?",
    "Quais são os 5 estados que mais produzem milho?",
    "Como evoluíram o dólar e a Selic nos últimos 6 meses?",
    "Qual é a janela de pulverização para amanhã em Sorriso (MT)?",
    "Para quais países o Brasil mais exportou pulverizadores portáteis nos últimos 12 meses?",
    "Quanto está o diesel S10 e quais estados têm o preço mais alto?",
]

st.title("Pergunte ao painel")
st.caption(
    "Assistente de IA que consulta as mesmas bases das páginas do painel (IBGE, Banco Central, "
    "Comex Stat, UN Comtrade, ANP, CEAGESP, Open-Meteo e notícias) e responde **apenas com esses "
    "dados**, citando fonte e período. Perguntas fora desse escopo recebem a resposta de que a "
    "informação não está disponível."
)

chave = chave_api()
if not chave:
    st.info(
        "O assistente ainda não foi ativado: falta cadastrar a chave da API do Gemini em "
        "**Settings → Secrets** do app no Streamlit Cloud (`GEMINI_API_KEY = \"...\"`)."
    )
    st.stop()

if "conversa" not in st.session_state:
    st.session_state["conversa"] = []

with st.sidebar:
    if st.button("🧹 Nova conversa", width="stretch"):
        st.session_state["conversa"] = []
        st.rerun()
    st.caption(
        "Usa o modelo Gemini (Google) na cota gratuita: as perguntas são enviadas ao Google e "
        "podem ser usadas para melhorar os produtos dele. Não digite dados pessoais."
    )

for mensagem in st.session_state["conversa"]:
    with st.chat_message("user" if mensagem["papel"] == "usuario" else "assistant"):
        st.markdown(mensagem["texto"])
        if mensagem.get("consultas"):
            st.caption("Consultei: " + " · ".join(mensagem["consultas"]))

pergunta = st.chat_input("Pergunte sobre safra, mercado, clima, comércio exterior...")
if not st.session_state["conversa"] and not pergunta:
    st.markdown("**Exemplos para começar:**")
    colunas = st.columns(2)
    for i, exemplo in enumerate(EXEMPLOS):
        if colunas[i % 2].button(exemplo, key=f"exemplo_{i}", width="stretch"):
            pergunta = exemplo

if pergunta:
    historico = list(st.session_state["conversa"])
    st.session_state["conversa"].append({"papel": "usuario", "texto": pergunta})
    with st.chat_message("user"):
        st.markdown(pergunta)
    with st.chat_message("assistant"):
        bloqueio = verificar_limites()
        if bloqueio:
            texto, consultas = bloqueio, []
        else:
            with st.spinner("Consultando os dados do painel..."):
                try:
                    texto, nomes = responder(pergunta, historico, chave)
                    consultas = list(dict.fromkeys(ROTULOS.get(n, n) for n in nomes))
                except Exception as erro:  # noqa: BLE001
                    texto = ("O serviço de IA do Google não respondeu agora (a cota gratuita às vezes fica "
                             "sobrecarregada). Tente de novo em alguns instantes.")
                    consultas = []
                    st.caption(f"Detalhe técnico: {erro}")
        st.markdown(texto)
        if consultas:
            st.caption("Consultei: " + " · ".join(consultas))
    st.session_state["conversa"].append({"papel": "assistente", "texto": texto, "consultas": consultas})
