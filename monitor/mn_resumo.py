"""Cálculos e alertas do resumo executivo (Comex Stat + UN Comtrade)."""

from dataclasses import dataclass

import pandas as pd

from monitor.mn_collector_comex import janelas_12_meses, resumo_por_categoria, resumo_por_pais, totais, variacao
from monitor.mn_collector_comtrade import resumo_mercados
from monitor.mn_settings import (
    ALERTA_ANOS_COMPARACAO_FATIA,
    ALERTA_DESTINO_MIN_USD,
    ALERTA_IMPORT_VARIACAO_PCT,
    ALERTA_PERDA_FATIA_PP,
    ALERTA_VARIACAO_PCT,
    COMTRADE_PAISES,
    ESPACO_FATIA_BRASIL_MAX,
    ESPACO_MERCADO_MIN_USD,
)

COBERTURA_MINIMA = 0.75
NIVEIS = {"risco": "🔴", "atencao": "🟠", "oportunidade": "🟢"}


@dataclass
class Alerta:
    nivel: str      # risco | atencao | oportunidade
    tema: str
    texto: str
    valor: float = 0.0  # usado para ordenar dentro do mesmo nível


def _usd(valor: float) -> str:
    texto = f"US$ {valor / 1e6:,.1f} mi" if abs(valor) >= 1e6 else f"US$ {valor / 1e3:,.0f} mil"
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


def _pct(valor: float, sinal: bool = True) -> str:
    return (f"{valor:+.0f}%" if sinal else f"{valor:.0f}%").replace(".", ",")


# ── Exportação e importação brasileiras (Comex Stat) ──────────────────────────

def variacao_destinos(exportacao: pd.DataFrame, ultimo: pd.Timestamp) -> pd.DataFrame:
    """Destinos relevantes com valor nos últimos 12 meses e variação vs 12 anteriores."""
    _, atual, anterior = janelas_12_meses(exportacao, ultimo)
    tabela = pd.DataFrame({
        "atual": atual.groupby("pais")["fob_usd"].sum(),
        "anterior": anterior.groupby("pais")["fob_usd"].sum(),
    }).fillna(0.0)
    tabela = tabela[tabela.max(axis=1) >= ALERTA_DESTINO_MIN_USD]
    tabela["variacao"] = (tabela["atual"] / tabela["anterior"].where(tabela["anterior"] > 0) - 1) * 100
    tabela["diferenca"] = tabela["atual"] - tabela["anterior"]
    return tabela.sort_values("anterior", ascending=False).rename_axis("pais").reset_index()


def variacao_estados(df_uf: pd.DataFrame, ultimo: pd.Timestamp) -> pd.DataFrame:
    """Exportação por estado (12 meses), com variação e a categoria de maior valor."""
    exportacao = df_uf[df_uf["fluxo"] == "Exportação"]
    _, atual, anterior = janelas_12_meses(exportacao, ultimo)
    agg = atual.groupby("uf")["fob_usd"].sum()
    if agg.empty:
        return pd.DataFrame()
    ant = anterior.groupby("uf")["fob_usd"].sum().reindex(agg.index)
    por_categoria = atual.groupby(["uf", "categoria"])["fob_usd"].sum()
    principal = por_categoria.groupby(level="uf").idxmax().map(lambda chave: chave[1])
    tabela = pd.DataFrame({
        "atual": agg,
        "anterior": ant,
        "variacao": (agg / ant.where(ant > 0) - 1) * 100,
        "participacao": agg / agg.sum() * 100,
        "principal_categoria": principal.reindex(agg.index),
    })
    return tabela.sort_values("atual", ascending=False).rename_axis("uf").reset_index()


def importacao_total(importacao: pd.DataFrame, ultimo: pd.Timestamp) -> dict:
    """Valor importado em 12 meses, variação e categoria com maior valor."""
    _, atual, anterior = janelas_12_meses(importacao, ultimo)
    t, t_ant = totais(atual), totais(anterior)
    categorias = resumo_por_categoria(atual, anterior)
    return {
        "fob_usd": t["fob_usd"],
        "fob_usd_ant": t_ant["fob_usd"],
        "variacao": variacao(t["fob_usd"], t_ant["fob_usd"]),
        "principal_categoria": categorias["categoria"].iloc[0] if not categorias.empty else None,
    }


# ── Mercados da América Latina (UN Comtrade) ──────────────────────────────────

def ano_referencia(df: pd.DataFrame) -> int | None:
    """Ano mais recente com dados de ao menos 75% dos países."""
    if df.empty:
        return None
    cobertura = df.groupby("ano")["pais"].nunique()
    anos = sorted(cobertura.index, reverse=True)
    return int(next((a for a in anos if cobertura[a] >= COBERTURA_MINIMA * len(COMTRADE_PAISES)), anos[0]))


def evolucao_fatias(df: pd.DataFrame, ano: int) -> pd.DataFrame:
    """Fatias de Brasil e China no ano de referência e N anos antes."""
    atual = resumo_mercados(df, ano)
    base = resumo_mercados(df, ano - ALERTA_ANOS_COMPARACAO_FATIA)
    if atual.empty:
        return pd.DataFrame()
    colunas = ["pais", "fatia_brasil", "fatia_china", "mercado_usd"]
    tabela = atual.merge(
        base[colunas] if not base.empty else pd.DataFrame(columns=colunas),
        on="pais", how="left", suffixes=("", "_base"),
    )
    tabela["delta_brasil"] = tabela["fatia_brasil"] - tabela["fatia_brasil_base"]
    tabela["delta_china"] = tabela["fatia_china"] - tabela["fatia_china_base"]
    tabela["crescimento_periodo"] = (
        tabela["mercado_usd"] / tabela["mercado_usd_base"].where(tabela["mercado_usd_base"] > 0) - 1
    ) * 100
    return tabela


# ── Alertas ───────────────────────────────────────────────────────────────────

def gerar_alertas(
    destinos: pd.DataFrame,
    estados: pd.DataFrame,
    importacao: dict,
    fatias: pd.DataFrame,
    ano_comtrade: int | None,
) -> list[Alerta]:
    alertas: list[Alerta] = []

    for _, d in destinos.iterrows():
        if pd.isna(d["variacao"]):
            if d["atual"] >= ALERTA_DESTINO_MIN_USD:
                alertas.append(Alerta("oportunidade", "Destino novo",
                                      f"**{d['pais']}**: {_usd(d['atual'])} em 12 meses, sem vendas no período anterior.",
                                      d["atual"]))
        elif d["variacao"] <= -ALERTA_VARIACAO_PCT:
            alertas.append(Alerta("risco", "Queda de exportação",
                                  f"**{d['pais']}**: {_pct(d['variacao'])} em 12 meses "
                                  f"({_usd(d['anterior'])} → {_usd(d['atual'])}).",
                                  abs(d["diferenca"])))
        elif d["variacao"] >= ALERTA_VARIACAO_PCT:
            alertas.append(Alerta("oportunidade", "Destino em alta",
                                  f"**{d['pais']}**: {_pct(d['variacao'])} em 12 meses "
                                  f"({_usd(d['anterior'])} → {_usd(d['atual'])}).",
                                  d["diferenca"]))

    for _, e in estados.head(3).iterrows():
        if pd.notna(e["variacao"]) and abs(e["variacao"]) >= ALERTA_VARIACAO_PCT and e["participacao"] >= 10:
            nivel = "atencao" if e["variacao"] < 0 else "oportunidade"
            alertas.append(Alerta(nivel, "Estado exportador",
                                  f"**{e['uf']}** ({_pct(e['participacao'], False)} da exportação, "
                                  f"sobretudo {str(e['principal_categoria']).lower()}): {_pct(e['variacao'])} em 12 meses.",
                                  abs(e["atual"] - (e["anterior"] or 0))))

    if importacao["variacao"] is not None and importacao["variacao"] >= ALERTA_IMPORT_VARIACAO_PCT:
        alertas.append(Alerta("atencao", "Importados no Brasil",
                              f"A importação de máquinas agrícolas subiu **{_pct(importacao['variacao'])}** em 12 meses "
                              f"({_usd(importacao['fob_usd_ant'])} → {_usd(importacao['fob_usd'])}).",
                              importacao["fob_usd"]))

    if ano_comtrade and not fatias.empty:
        ano_base = ano_comtrade - ALERTA_ANOS_COMPARACAO_FATIA
        for _, f in fatias.iterrows():
            if pd.notna(f["delta_brasil"]) and f["delta_brasil"] <= -ALERTA_PERDA_FATIA_PP:
                quem = ""
                if pd.notna(f["delta_china"]) and f["delta_china"] > 0:
                    quem = f"; China {f['fatia_china_base']:.0f}% → {f['fatia_china']:.0f}%"
                alertas.append(Alerta("risco", "Perda de fatia",
                                      f"**{f['pais']}**: Brasil {f['fatia_brasil_base']:.0f}% → "
                                      f"{f['fatia_brasil']:.0f}% entre {ano_base} e {ano_comtrade}{quem}.",
                                      f["mercado_usd"]))
            elif (f["mercado_usd"] >= ESPACO_MERCADO_MIN_USD
                  and f["fatia_brasil"] < ESPACO_FATIA_BRASIL_MAX):
                alertas.append(Alerta("oportunidade", "Mercado pouco explorado",
                                      f"**{f['pais']}**: mercado de {_usd(f['mercado_usd'])} em {ano_comtrade}, "
                                      f"Brasil com só {f['fatia_brasil']:.0f}% (líder: {f['principal_origem']}).",
                                      f["nao_brasil_usd"]))

    ordem = list(NIVEIS)
    return sorted(alertas, key=lambda a: (ordem.index(a.nivel), -a.valor))


def dados_resumo(df_paises: pd.DataFrame, df_uf: pd.DataFrame, df_comtrade: pd.DataFrame) -> dict:
    """Reúne tudo o que a página do resumo executivo mostra."""
    ultimo = df_paises["data"].max()
    exportacao = df_paises[df_paises["fluxo"] == "Exportação"]
    importacao = df_paises[df_paises["fluxo"] == "Importação"]
    _, exp_atual, exp_ant = janelas_12_meses(exportacao, ultimo)

    destinos = variacao_destinos(exportacao, ultimo)
    estados = variacao_estados(df_uf, ultimo) if not df_uf.empty else pd.DataFrame()
    imp = importacao_total(importacao, ultimo)
    ano_ct = ano_referencia(df_comtrade)
    fatias = evolucao_fatias(df_comtrade, ano_ct) if ano_ct else pd.DataFrame()
    return {
        "ultimo": ultimo,
        "exp": totais(exp_atual),
        "exp_ant": totais(exp_ant),
        "resumo_destinos": resumo_por_pais(exp_atual, exp_ant),
        "destinos": destinos,
        "estados": estados,
        "importacao": imp,
        "categorias_exp": resumo_por_categoria(exp_atual, exp_ant),
        "ano_comtrade": ano_ct,
        "fatias": fatias,
        "alertas": gerar_alertas(
            destinos, estados if not estados.empty else pd.DataFrame(columns=["variacao"]),
            imp, fatias, ano_ct,
        ),
    }
