"""Plano B do monitor: usa um snapshot salvo quando a fonte ao vivo não responde.

Várias fontes do governo (Comex Stat, ANP, CEAGESP, INMET) recusam acessos de fora
do Brasil, e o servidor do Streamlit Community Cloud fica no exterior. Os snapshots
são gerados por scripts/atualizar_monitor.py, rodado de uma conexão no Brasil.
"""
from __future__ import annotations

import pickle
from datetime import datetime
from pathlib import Path
from typing import Any, Callable
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

PASTA = Path(__file__).resolve().parent.parent / "data" / "monitor"
FUSO = ZoneInfo("America/Sao_Paulo")


def _vazio(resultado: Any) -> bool:
    """Resultado sem dados: o primeiro DataFrame (ou o valor principal) está vazio."""
    if isinstance(resultado, pd.DataFrame):
        return resultado.empty
    if isinstance(resultado, tuple) and resultado:
        return _vazio(resultado[0])
    return resultado is None


def salvar(nome: str, resultado: Any) -> Path:
    PASTA.mkdir(parents=True, exist_ok=True)
    arquivo = PASTA / f"{nome}.pkl"
    arquivo.write_bytes(pickle.dumps({
        "gerado_em": datetime.now(FUSO).strftime("%d/%m/%Y %H:%M"),
        "resultado": resultado,
    }))
    return arquivo


def ler(nome: str) -> tuple[Any, str] | None:
    arquivo = PASTA / f"{nome}.pkl"
    if not arquivo.exists():
        return None
    dados = pickle.loads(arquivo.read_bytes())
    return dados["resultado"], dados["gerado_em"]


def carregar(nome: str, coletor: Callable, *args, **kwargs) -> tuple[Any, str]:
    """
    Tenta a fonte ao vivo e, se ela não trouxer dados, usa o snapshot.
    Retorna (resultado, origem), em que origem descreve de onde vieram os dados.
    Os avisos de erro da coleta ao vivo somem quando o snapshot cobre a falha.
    """
    avisos = st.empty()
    with avisos.container():
        resultado = coletor(*args, **kwargs)
    if not _vazio(resultado):
        avisos.empty()
        return resultado, f"ao vivo · {datetime.now(FUSO):%d/%m/%Y %H:%M}"

    # Falha não fica no cache: a próxima visita tenta a fonte de novo.
    if hasattr(coletor, "clear"):
        coletor.clear()
    salvo = ler(nome)
    if salvo is None:
        return resultado, "indisponível"
    avisos.empty()
    return salvo[0], f"snapshot de {salvo[1]}"


def rotulo_origem(origem: str) -> None:
    """Linha discreta que diz se os dados são ao vivo ou do snapshot."""
    if origem.startswith("snapshot"):
        st.caption(f"📦 Fonte fora do ar no momento: exibindo o {origem}.")
    elif origem.startswith("ao vivo"):
        st.caption(f"🟢 Dados {origem}.")
