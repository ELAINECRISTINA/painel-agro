"""Cores e ícones do monitor, na identidade visual Inova Data (mesma paleta do painel)."""

MARINHO = "#17365D"   # títulos e textos de destaque
AZUL = "#2F6DB5"      # série principal
MAGENTA = "#C0007F"   # segunda série e destaques
AMBAR = "#D98C00"     # terceira série
NEUTRO = "#C5CAD3"    # "outros" e agrupamentos
NEUTRO_ESCURO = "#7B8494"
NEUTRO_CLARO = "#EEF1F6"
TEXTO = "#4B5563"     # rótulos dentro dos gráficos

# Sentimento: dois polos e um neutro cinza (paleta divergente validada para daltonismo).
SENTIMENTOS_ORDEM = ["positivo", "neutro", "negativo"]
SENTIMENTOS_CORES = {"positivo": AZUL, "neutro": NEUTRO, "negativo": MAGENTA}
ICONE_SENTIMENTO = {"positivo": "🔵", "neutro": "⚪", "negativo": "🟣"}
LEGENDA_SENTIMENTO = "🔵 positivo · ⚪ neutro · 🟣 negativo"


def br(texto: str) -> str:
    """Troca a pontuação numérica para o padrão brasileiro (1.234,5)."""
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")
