"""
mn_sentiment.py — Análise de sentimento para textos de notícias.

Três backends disponíveis (configure em mn_settings.py):
  - "regras"       : baseado em palavras-chave PT-BR, sem dependências extras
  - "transformers" : modelo HuggingFace multilíngue local
  - "api_llm"      : Claude (Anthropic API)
"""

import time
import re
import unicodedata

import pandas as pd
import streamlit as st

from monitor.mn_settings import (
    CACHE_TTL_SENTIMENT,
    SENTIMENT_BACKEND,
    VERSAO_CLASSIFICADOR_SENTIMENTO,
)


# ── Backend 1: Regras ─────────────────────────────────────────────────────────

_PALAVRAS_POSITIVAS = [
    "crescimento", "lucro", "expansão", "parceria", "inovação", "recorde",
    "aprovação", "conquista", "liderança", "investimento", "alta", "acordo",
    "premiação", "sustentável", "eficiência", "aumento", "sucesso", "ganho",
    "favorável", "favoráveis", "perspectiva positiva", "cenário positivo",
    "boa safra", "safra promissora", "produtividade acima",
    "crescimento da produção",
]

_PALAVRAS_NEGATIVAS = [
    "queda", "prejuízo", "demissão", "crise", "fraude", "multa", "processo",
    "reclamação", "falência", "escândalo", "perda", "declínio", "investigação",
    "problema", "redução", "corte", "baixa", "dívida", "risco", "falha",
    "desfavorável", "desfavoráveis", "perspectiva negativa", "cenário negativo",
    "safra ruim", "quebra de safra", "risco de quebra", "queda de produção",
    "produtividade abaixo",
]

_PADROES_NEGATIVOS_AGRO = [
    r"\b(pirataria|pirateamento)\b",
    r"\bimportacoes de maquinas agricolas.{0,30}\b(sobem|crescem|aumentam|avancam|disparam)\b",
    r"\bimportacao de maquinas agricolas.{0,30}\b(sobe|cresce|aumenta|avanca|dispara)\b",
    r"\b(importacoes?|vendas?) de maquinas agricolas\b.{0,40}\b(sobem|sobiu|crescem|cresceu|aumentam|aumentou|avancam|avancou|disparam|disparou)\b",
    r"\bsafra\b.{0,35}\b(chuvas? afetam|chuvas? prejudicam|excesso de chuvas? compromete)",
    r"\bexcesso de chuvas?\b.{0,60}\b(limita|limitam|limitou|limitaram|impede|impedem|impediu|impediram|atrasa|atrasam|atrasou|atrasaram|restringe|restringem|restringiu|restringiram)\b.{0,40}\b(plantio|semeadura|cultivo)\b",
    r"\bchuvas? afetam culturas\b",
    r"\bexcesso de chuvas? compromete lavouras?\b",
    r"\bchuvas? (prejudicam|comprometem) (culturas|lavouras)\b",
]


def _normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto.casefold())
    return "".join(caractere for caractere in texto if not unicodedata.combining(caractere))


def _contar_termos(texto: str, termos: list[str]) -> int:
    texto_normalizado = _normalizar(texto)
    return sum(
        bool(re.search(
            r"(?<!\w)" + re.escape(_normalizar(termo)) + r"(?!\w)",
            texto_normalizado,
        ))
        for termo in termos
    )


# ── Regras em espanhol (notícias da América Latina) ───────────────────────────
# "baja" isolado fica de fora por causa de "Baja California"; "alza" e "aumenta"
# dependem do contexto (inflação em alta é ruim) e são tratados nos padrões.

_PALAVRAS_POSITIVAS_ES = [
    "crecimiento", "crece", "crecen", "creció", "crecieron", "récord", "expansión",
    "inversión", "inversiones", "acuerdo", "acuerdos", "alianza", "innovación",
    "liderazgo", "ganancia", "ganancias", "éxito", "favorable", "favorables",
    "mejora", "mejoras", "mejoró", "recuperación", "se recupera", "repunte",
    "superávit", "nuevo mercado", "nuevos mercados", "apertura de mercado",
    "alivio", "impulso", "impulsa", "beneficio", "beneficios", "sostenible",
    "eficiencia", "productividad", "buena cosecha", "cosecha récord",
    "perspectiva positiva", "escenario positivo", "premio", "premiación",
    "celebra", "celebran", "financiamiento", "apoyo", "subsidio", "subsidios",
]

_PALAVRAS_NEGATIVAS_ES = [
    "caída", "cae", "caen", "cayó", "cayeron", "a la baja", "en baja", "bajan",
    "descenso", "desplome", "se desploma", "pérdida", "pérdidas", "crisis",
    "quiebra", "despidos", "recesión", "deuda", "deudas", "multa", "fraude",
    "escándalo", "riesgo", "amenaza", "amenazan", "alerta", "sequía", "helada",
    "heladas", "granizo", "inundación", "inundaciones", "plaga", "plagas",
    "daños", "afecta", "afectan", "afectó", "golpea", "golpe", "arrasó",
    "destruye", "recorte", "recortes", "embargo", "embargos", "déficit",
    "desfavorable", "desfavorables", "menor producción", "mala cosecha", "merma",
    "mermas", "escasez", "conflicto", "paro", "huelga", "bloqueo", "bloqueos",
    "incertidumbre", "perspectiva negativa", "escenario negativo", "pierde",
    "pierden", "perdió", "perdieron", "temen", "temor", "preocupa", "preocupación",
    "advierte", "advierten", "dificultades",
]

_FENOMENOS_ES = r"(sequia|heladas?|granizo|inundacion(es)?|lluvias?|tormentas?|el nino|la nina|ola de calor)"
_INDICADORES_ES = r"(produccion|cosecha|exportaciones|ventas|rendimientos?|siembra|area sembrada|actividad)"

_PADROES_NEGATIVOS_ES = [
    r"\binflacion\b.{0,30}\b(sube|suben|subio|aumenta|aumento|se acelera|repunta|en alza|al alza)\b",
    r"\b(costos?|precios? de (los )?insumos|fertilizantes|combustibles?)\b.{0,30}\b(suben|subieron|aumentan|aumentaron|en alza|al alza|se disparan)\b",
    r"\b(suben|subieron|aumentan|aumentaron|se disparan)\b.{0,15}\b(costos?|precios? de (los )?insumos|fertilizantes|combustibles?)\b",
    _FENOMENOS_ES + r".{0,60}\b(afecta|afectan|afecto|afectaron|golpea|golpean|arraso|arrasa|destruye|danos|perdidas|amenaza|amenazan|compromete|comprometen|reduce|reducen|retrasa|retrasan)\b",
    r"\b(cae|caen|cayo|cayeron|caida|bajan|bajo|se desploma|desplome)\b.{0,30}\b" + _INDICADORES_ES + r"\b",
    _INDICADORES_ES + r"\b.{0,30}\b(cae|caen|cayo|cayeron|se desploma|bajan|bajo|se reduce|se reducen|disminuye|disminuyen)\b",
    r"\bimportaciones de maquinaria agricola\b.{0,30}\b(suben|crecen|aumentan|se disparan)\b",
    r"\b(suba|aumento|alza) de (los )?(aranceles|impuestos|retenciones|tasas de interes)\b",
    r"\b(economia|crecimiento|pib|actividad)\b.{0,40}\bdesaceler\w*",
    r"\bdesaceler\w*\b.{0,40}\b(economia|crecimiento|pib|actividad)\b",
]

_PADROES_POSITIVOS_ES = [
    _INDICADORES_ES + r"\b.{0,30}\b(crece|crecen|crecio|crecieron|aumenta|aumentan|aumento|record|sube|suben|se recupera|repunta)\b",
    r"\binflacion\b.{0,30}\b(baja|bajo|cae|cede|cedio|se desacelera|desacelera|se modera)\b",
    r"\blluvias?\b.{0,40}\b(alivian|alivio|favorecen|benefician|mejoran|recuperan)\b",
    r"\b(recorte|baja|reduccion|reducen|bajan) de (las )?tasas?( de interes)?\b",
    r"\b(eliminacion|baja|reduccion|recorte) de (las )?(retenciones|aranceles|impuestos)\b",
    r"\b(freno|suspension|fin) (a|de) (los )?embargos\b",
    r"\b(amplia|amplio|ampliaron|ampliacion|otorga|otorgo|lanza|lanzo|nuevas?|nuevos?) (de )?(los |las )?(creditos?|lineas? de credito|financiamiento|subsidios?)\b",
    r"\bproteccion contra (el |la |las |los )?(granizo|heladas?|sequia|inundaciones|plagas?)\b",
    r"\b(seguro|seguros) (agricola|agricolas|contra)\b",
]

_REGRAS = {
    "pt": (_PALAVRAS_POSITIVAS, _PALAVRAS_NEGATIVAS, [], _PADROES_NEGATIVOS_AGRO),
    "es": (_PALAVRAS_POSITIVAS_ES, _PALAVRAS_NEGATIVAS_ES, _PADROES_POSITIVOS_ES, _PADROES_NEGATIVOS_ES),
}


def _sentimento_regras(texto: str, idioma: str = "pt") -> tuple[str, float]:
    positivas, negativas, padroes_pos, padroes_neg = _REGRAS.get(idioma, _REGRAS["pt"])
    texto_normalizado = _normalizar(texto)
    padrao_neg = any(re.search(padrao, texto_normalizado) for padrao in padroes_neg)
    padrao_pos = any(re.search(padrao, texto_normalizado) for padrao in padroes_pos)
    # Um padrão de contexto decide sozinho; se houver dos dois tipos, vale a contagem.
    if padrao_neg and not padrao_pos:
        return "negativo", -1.0
    if padrao_pos and not padrao_neg:
        return "positivo", 1.0

    pos = _contar_termos(texto, positivas)
    neg = _contar_termos(texto, negativas)
    total = pos + neg

    if total == 0:
        return "neutro", 0.0

    score = (pos - neg) / total
    if score > 0.2:
        label = "positivo"
    elif score < -0.2:
        label = "negativo"
    else:
        label = "neutro"

    return label, round(score, 2)


# ── Backend 2: Transformers ───────────────────────────────────────────────────

@st.cache_resource
def _carregar_modelo_transformers():
    from transformers import pipeline
    return pipeline(
        "text-classification",
        model="lxyuan/distilbert-base-multilingual-cased-sentiments-student",
        top_k=1,
    )


def _sentimento_transformers(texto: str) -> tuple[str, float]:
    clf      = _carregar_modelo_transformers()
    resultado = clf(texto[:512])[0][0]
    label    = resultado["label"].lower()
    score    = round(resultado["score"], 2)
    mapa     = {"positive": "positivo", "negative": "negativo", "neutral": "neutro"}
    return mapa.get(label, "neutro"), score


# ── Backend 3: API LLM (Claude) ───────────────────────────────────────────────

def _sentimento_api_llm(texto: str) -> tuple[str, float]:
    import anthropic
    client = anthropic.Anthropic(api_key=st.secrets["ANTHROPIC_API_KEY"])
    prompt = (
        "Classifique o sentimento do texto abaixo em relação a uma empresa ou marca.\n"
        "Responda APENAS com uma das três opções: positivo | negativo | neutro\n\n"
        f"Texto: {texto[:1000]}\n\nSentimento:"
    )
    resposta = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=10,
        messages=[{"role": "user", "content": prompt}],
    )
    label = resposta.content[0].text.strip().lower()
    if label not in ("positivo", "negativo", "neutro"):
        label = "neutro"
    return label, 0.9


# ── Dispatcher ────────────────────────────────────────────────────────────────

def analisar_sentimento(texto: str, idioma: str = "pt") -> tuple[str, float]:
    # Os backends "transformers" (multilíngue) e "api_llm" já entendem espanhol.
    if SENTIMENT_BACKEND == "transformers":
        return _sentimento_transformers(texto)
    if SENTIMENT_BACKEND == "api_llm":
        return _sentimento_api_llm(texto)
    return _sentimento_regras(texto, idioma)


@st.cache_data(ttl=CACHE_TTL_SENTIMENT)  # ← sem hash_funcs
def analisar_dataframe(
    df: pd.DataFrame,
    versao_classificador: str = VERSAO_CLASSIFICADOR_SENTIMENTO,
    idioma: str = "pt",
) -> pd.DataFrame:
    df = df.copy()
    sentimentos, scores = [], []

    barra = st.progress(0, text="Analisando sentimento das notícias...")

    for i, (_, row) in enumerate(df.iterrows()):
        texto        = f"{row.get('titulo', '')} {row.get('resumo', '')}"
        label, score = analisar_sentimento(texto, idioma)
        sentimentos.append(label)
        scores.append(score)
        barra.progress((i + 1) / len(df), text=f"Analisando {i + 1}/{len(df)}...")
        if SENTIMENT_BACKEND == "api_llm":
            time.sleep(0.3)

    barra.empty()
    df["sentimento"]       = sentimentos
    df["score_sentimento"] = scores
    return df