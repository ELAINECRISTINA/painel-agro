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

import pandas as pd  # noqa: E402

from monitor import snapshot  # noqa: E402
from monitor.mn_collector import (  # noqa: E402
    coletar_agrolink, coletar_embrapa, coletar_mapa, coletar_noticias, coletar_revista_cultivar,
)
from monitor.mn_collector_ceagesp import coletar_precos_ceagesp  # noqa: E402
from monitor.mn_collector_comex import coletar_comex  # noqa: E402
from monitor.mn_collector_comtrade import coletar_comtrade  # noqa: E402
from monitor.mn_collector_dolar import coletar_cotacao_dolar  # noqa: E402
from monitor.mn_collector_frete import coletar_diesel, coletar_frete_importacao  # noqa: E402
from monitor.mn_collector_latam import coletar_noticias_latam  # noqa: E402
from monitor.mn_collector_radar import coletar_radar  # noqa: E402
from monitor.mn_settings import FEEDS  # noqa: E402


def noticias() -> pd.DataFrame:
    partes = []
    for coletor in (lambda: coletar_noticias(FEEDS), coletar_agrolink, coletar_embrapa, coletar_mapa,
                    coletar_revista_cultivar):
        try:
            parte = coletor()
        except Exception as erro:
            print(f"  aviso: uma fonte de notícias falhou ({erro})")
            continue
        if not parte.empty:
            partes.append(parte)
    if not partes:
        return pd.DataFrame()
    return pd.concat(partes, ignore_index=True).sort_values("data", ascending=False)


COLETAS = {
    "noticias": noticias,
    "latam": coletar_noticias_latam,
    "radar": coletar_radar,
    "comex": coletar_comex,
    "comtrade": coletar_comtrade,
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


if __name__ == "__main__":
    main()
