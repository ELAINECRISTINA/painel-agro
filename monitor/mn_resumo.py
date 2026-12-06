"""Cálculos e alertas do resumo executivo (Comex Stat + UN Comtrade)."""

from dataclasses import dataclass

import pandas as pd

from monitor.mn_collector_comex import janelas_12_meses, resumo_por_pais, totais, variacao
from monitor.mn_collector_comtrade import resumo_mercados
from monitor.mn_settings import (
    ALERTA_ANOS_COMPARACAO_FATIA,
    ALERTA_DESTINO_MIN_USD,
    ALERTA_IMPORT_COSTAL_UNIDADES,
    ALERTA_PERDA_FATIA_PP,
    ALERTA_VARIACAO_PCT,
    COMTRADE_PAISES,
    ESPACO_FATIA_BRASIL_MAX,
    ESPACO_MERCADO_MIN_USD,
    PESO_MIN_PERFIL_COSTAL_KG,
    PRECO_CHINA_PEQUENOS_USD,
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
    """Exportação por estado (12 meses), com variação e preço/peso médios."""
    exportacao = df_uf[df_uf["fluxo"] == "Exportação"]
    _, atual, anterior = janelas_12_meses(exportacao, ultimo)
    agg = atual.groupby("uf")[["fob_usd", "kg", "unidades"]].sum()
    if agg.empty:
        return pd.DataFrame()
    ant = anterior.groupby("uf")["fob_usd"].sum().reindex(agg.index)
    unidades = agg["unidades"].where(agg["unidades"] > 0)
    tabela = pd.DataFrame({
        "atual": agg["fob_usd"],
        "anterior": ant,
        "variacao": (agg["fob_usd"] / ant.where(ant > 0) - 1) * 100,
        "participacao": agg["fob_usd"] / agg["fob_usd"].sum() * 100,
        "preco_medio": agg["fob_usd"] / unidades,
        "kg_unidade": agg["kg"] / unidades,
    })
    return tabela.sort_values("atual", ascending=False).rename_axis("uf").reset_index()


def importacao_costal(importacao: pd.DataFrame, ultimo: pd.Timestamp) -> dict:
    """Totais de 12 meses da importação com perfil de costal (peso por unidade)."""
    peso = importacao["kg"] / importacao["unidades"].where(importacao["unidades"] > 0)
    costal = importacao[peso >= PESO_MIN_PERFIL_COSTAL_KG]
    _, atual, anterior = janelas_12_meses(costal, ultimo)
    _, total_atual, _ = janelas_12_meses(importacao, ultimo)
    t, t_ant = totais(atual), totais(anterior)
    return {
        "fob_usd": t["fob_usd"],
        "unidades": t["unidades"],
        "unidades_ant": t_ant["unidades"],
        "variacao_unidades": variacao(t["unidades"], t_ant["unidades"]),
        "fatia_do_total": t["fob_usd"] / total_atual["fob_usd"].sum() * 100 if total_atual["fob_usd"].sum() else None,
        "preco_medio": t["preco_medio"],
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
    # Preço médio chinês muito baixo indica borrifadores pequenos, não costais.
    tabela["china_pequenos"] = tabela["preco_china"] < PRECO_CHINA_PEQUENOS_USD
    return tabela


# ── Alertas ───────────────────────────────────────────────────────────────────

def gerar_alertas(
    destinos: pd.DataFrame,
    estados: pd.DataFrame,
    imp_costal: dict,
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
                                  f"US$ {e['preco_medio']:,.0f}/unidade): {_pct(e['variacao'])} em 12 meses.",
                                  abs(e["atual"] - (e["anterior"] or 0))))

    if imp_costal["unidades"] >= ALERTA_IMPORT_COSTAL_UNIDADES:
        alertas.append(Alerta("atencao", "Importados no Brasil",
                              f"Entraram **{imp_costal['unidades']:,.0f} unidades** com perfil de costal "
                              f"em 12 meses (limite de atenção: {ALERTA_IMPORT_COSTAL_UNIDADES:,}).".replace(",", "."),
                              imp_costal["fob_usd"]))

    if ano_comtrade and not fatias.empty:
        ano_base = ano_comtrade - ALERTA_ANOS_COMPARACAO_FATIA
        for _, f in fatias.iterrows():
            if pd.notna(f["delta_brasil"]) and f["delta_brasil"] <= -ALERTA_PERDA_FATIA_PP:
                quem = ""
                if pd.notna(f["delta_china"]) and f["delta_china"] > 0:
                    quem = f"; China {f['fatia_china_base']:.0f}% → {f['fatia_china']:.0f}%"
                    if f["china_pequenos"]:
                        quem += " (sobretudo borrifadores pequenos)"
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
    imp_costal = importacao_costal(importacao, ultimo)
    ano_ct = ano_referencia(df_comtrade)
    fatias = evolucao_fatias(df_comtrade, ano_ct) if ano_ct else pd.DataFrame()
    return {
        "ultimo": ultimo,
        "exp": totais(exp_atual),
        "exp_ant": totais(exp_ant),
        "resumo_destinos": resumo_por_pais(exp_atual, exp_ant),
        "destinos": destinos,
        "estados": estados,
        "imp_costal": imp_costal,
        "ano_comtrade": ano_ct,
        "fatias": fatias,
        "alertas": gerar_alertas(
            destinos, estados if not estados.empty else pd.DataFrame(columns=["variacao"]),
            imp_costal, fatias, ano_ct,
        ),
    }
