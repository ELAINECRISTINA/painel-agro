# 🌾 Painel do Agronegócio Brasileiro

**Dashboard interativo do agro brasileiro: safra por cultura e estado, indicadores macroeconômicos e um monitor de mercado com notícias, clima, comércio exterior e custos. Alimentado por APIs públicas e atualizado automaticamente.**

🔗 **Demo online:** [painel-agro.streamlit.app](https://painel-agro.streamlit.app/)

---

## 🎯 Que perguntas ele responde

- Quanto o Brasil deve colher este ano de soja, milho, algodão, café e outras culturas, e como isso se compara ao ano anterior?
- Quais estados lideram cada cultura e qual a participação de cada um?
- Como andam o dólar, a Selic, o IPCA e o IGP-M, que afetam receita de exportação, custo de insumos e crédito rural?
- O que a imprensa do Brasil e da América Latina está noticiando sobre o agro, e com que tom?
- Quando o tempo favorece a pulverização nas principais regiões produtoras nos próximos dias?
- Para onde o Brasil exporta pulverizadores portáteis, de onde vêm os importados e quanto custa o frete?

## 🧭 Páginas

| Seção | Página | Conteúdo |
|---|---|---|
| Assistente | 💬 **Pergunte ao painel** | Chat com IA (Gemini) que responde só com os dados do painel, citando fonte e período |
| Safra e macroeconomia | 📊 **Visão do agro** | Safra do ano vs anterior, série histórica por cultura, mapa por estado, dólar, Selic e inflação, dados para download |
| Monitor de mercado | 📰 **Notícias do agro** | Feeds RSS e páginas do setor, motivo de relevância, sentimento, temas e marcas citadas |
| | 🌎 **América Latina** | Notícias em espanhol por país e tema (Google News), com sentimento por regras em espanhol |
| | 📡 **Radar de lançamentos** | Lançamentos de pulverizadores por segmento, energia (bateria × combustão) e marca |
| Comércio exterior | 📈 **Resumo executivo** | Indicadores de 12 meses e alertas automáticos de risco e oportunidade |
| | 🚢 **Exportação e importação** | Comex Stat por país, estado, preço e peso médios |
| | 🌐 **Mercados da América Latina** | UN Comtrade: tamanho de cada mercado e fatias de Brasil e China |
| | 🚚 **Custo de transporte** | Diesel semanal (ANP) e frete internacional das importações |
| Campo | 🌦️ **Clima e pulverização** | Previsão horária, janela de pulverização, avisos do INMET e tendência de 30 dias |
| | 🥔 **Cotações CEAGESP** | Preços de atacado de tomate e batata em São Paulo |

## 🏗️ Arquitetura

```
 APIs e páginas públicas            Coleta e regras                 App
┌────────────────────────┐     ┌──────────────────────────┐    ┌───────────────┐
│ IBGE · SIDRA / Malhas  │────▶│ src/   (safra e macro)   │───▶│ app.py        │
│ BCB · SGS e PTAX       │     │ monitor/ (coletores,     │    │ st.navigation │
│ RSS · Google News      │     │   relevância, sentimento,│    │ paginas/*.py  │
│ Open-Meteo · INMET     │     │   alertas, clima)        │    │ Plotly/Altair │
│ Comex Stat · Comtrade  │     └──────────────────────────┘    └──────▲────────┘
│ ANP · CEAGESP          │                                             │ plano B
└────────────────────────┘   scripts/atualizar_*.py ──────────▶ data/ (snapshots)
```

- **Dados ao vivo com cache:** cada fonte é consultada com tempo de conexão curto e guardada em cache (de 10 minutos a 24 horas, conforme a frequência da fonte).
- **Plano B:** se a fonte não responder, o app usa o snapshot versionado em `data/`. Isso é importante porque várias APIs do governo recusam acessos de fora do Brasil, e o Streamlit Community Cloud fica no exterior. A página sempre informa se o dado é ao vivo ou do snapshot.
- **Regras explicáveis:** relevância e sentimento são calculados por listas de termos e padrões em português e espanhol (`monitor/mn_settings.py` e `monitor/mn_sentiment.py`), sem custo de API e fáceis de auditar.
- **Assistente com IA restrito aos dados:** o modelo não responde de memória; ele só pode chamar 10 ferramentas que consultam as mesmas bases das páginas (`monitor/assistente.py`) e é instruído a dizer quando a informação não está no painel. Há limite de perguntas por visitante e por minuto para respeitar a cota gratuita.
- **Configurável:** fontes, marcas, cidades, critérios de pulverização, NCM e regras de alerta ficam em `monitor/mn_settings.py`.
- **Qualidade:** testes automatizados com `pytest`, executados pelo GitHub Actions a cada push.

## 📚 Fontes

| Fonte | Dado |
|---|---|
| IBGE – LSPA (tabela 6588) e Malhas | Área, produção e rendimento por cultura e UF; contorno dos estados |
| Banco Central – SGS e PTAX | Dólar, Selic, IPCA e IGP-M |
| Feeds RSS, Agrolink, Embrapa, MAPA, Revista Cultivar e Google News | Notícias do Brasil e da América Latina |
| Open-Meteo (CC BY 4.0) e INMET | Previsão horária, conjunto GFS de 30 dias e avisos meteorológicos |
| Comex Stat (MDIC) e UN Comtrade | Exportações, importações e frete do NCM 8424.41 (pulverizadores portáteis) |
| ANP e CEAGESP | Preço semanal do diesel e cotações de atacado |

## 🚀 Como rodar

```bash
git clone https://github.com/ELAINECRISTINA/painel-agro.git
cd painel-agro
pip install -r requirements.txt
streamlit run app.py
```

Para ativar o assistente, crie uma chave gratuita no [Google AI Studio](https://aistudio.google.com/apikey) e cadastre em `.streamlit/secrets.toml` (ou em Settings → Secrets no Streamlit Cloud):

```toml
GEMINI_API_KEY = "sua-chave"
```

Testes e atualização dos snapshots (rode de uma conexão no Brasil e faça commit da pasta `data/`):

```bash
python -m pytest
python scripts/atualizar_dados.py     # safra e macro
python scripts/atualizar_monitor.py   # notícias, comércio exterior, diesel e cotações
```

## 🛠️ Stack

`Python` · `Streamlit` · `Gemini API (function calling)` · `Plotly` · `Altair` · `Pandas` · `Requests` · `feedparser` · `BeautifulSoup` · `Pytest` · `GitHub Actions`

## 🗺️ Próximos passos

- [ ] Preços agrícolas (CEPEA) e relação preço × câmbio
- [ ] Atualização automática dos snapshots a partir de um servidor no Brasil
- [ ] Orquestração com Airflow e modelagem com dbt

---

Uma solução **Inova Data** · Feito por **Elaine Cristina** · [LinkedIn](https://www.linkedin.com/in/elaine-cristina-silva-1650bb170/) · [GitHub](https://github.com/ELAINECRISTINA)
