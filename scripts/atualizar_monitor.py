"""Gera os snapshots do monitor de mercado em data/monitor/.

Rode de uma conexão no Brasil (as fontes do governo recusam acessos do exterior)
e faça commit da pasta data/monitor:

    python scripts/atualizar_monitor.py
"""
from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from monitor import snapshot  # noqa: E402
from monitor.mn_collector import coletar_todas_noticias  # noqa: E402
from monitor.mn_collector_ceagesp import coletar_precos_ceagesp  # noqa: E402
from monitor.mn_collector_comex import coletar_comex  # noqa: E402
from monitor.mn_collector_comtrade import coletar_comtrade, salvar_base  # noqa: E402
from monitor.mn_collector_dolar import coletar_cotacao_dolar  # noqa: E402
from monitor.mn_collector_frete import coletar_diesel, coletar_frete_importacao  # noqa: E402
from monitor.mn_collector_latam import coletar_noticias_latam  # noqa: E402


COLETAS = {
    "noticias": coletar_todas_noticias,
    "latam": coletar_noticias_latam,
    "comex": coletar_comex,
    "comtrade": lambda: coletar_comtrade(usar_base=False),
    "frete": coletar_frete_importacao,
    "diesel": coletar_diesel,
    "ceagesp": coletar_precos_ceagesp,
    "dolar": coletar_cotacao_dolar,
}


def main() -> None:
    for nome, coletor in COLETAS.items():
        try:
            resultado = coletor()
        except Exception as erro:  # uma fonte fora do ar não impede as outras
            print(f"✗ {nome}: {erro}")
            continue
        if snapshot._vazio(resultado):
            print(f"✗ {nome}: sem dados (snapshot anterior mantido)")
            continue
        print(f"✓ {nome}: {snapshot.salvar(nome, resultado).relative_to(RAIZ)}")
        if nome == "comtrade" and not resultado[2]:  # base anual só com todas as consultas certas
            print(f"✓ comtrade: {salvar_base(resultado[0]).relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
