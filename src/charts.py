"""
Visualizações Plotly reutilizáveis (paleta institucional FGC, localização 100% PT-BR).

Todas as funções recebem um DataFrame da camada Gold (coluna `data` + séries),
aceitam `height: int | None = None` opcional e devolvem um `plotly.graph_objects.Figure`.
"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

NAVY, MAGENTA, BLUE, GRAY = "#0F1D40", "#D61F69", "#1E6091", "#64748B"
LIGHT = "#CBD5E1"

MESES_PT = {
    1: "Jan", 2: "Fev", 3: "Mar", 4: "Abr", 5: "Mai", 6: "Jun",
    7: "Jul", 8: "Ago", 9: "Set", 10: "Out", 11: "Nov", 12: "Dez",
}

LAYOUT = dict(
    template="plotly_white",
    separators=",.",  # decimal com vírgula e milhar com ponto em eixos e hovers
    font=dict(family="Arial", color=NAVY),
    margin=dict(l=55, r=35, t=70, b=45),
    hovermode="x unified",
    legend=dict(orientation="h", y=-0.16),
)

# Colunas usadas na matriz de correlação (rótulo -> coluna)
CORR_ROWS = {
    "Depósitos Totais (nominal)": "depositos_totais",
    "Depósitos Totais (real)": "depositos_totais_real",
}
CORR_COLS = {
    "PIB mensal": "pib_mensal",
    "IBC-Br": "ibc_br",
    "Selic Meta": "selic_meta",
    "Juro Real ex-post": "juro_real_ex_post",
    "IPCA 12m": "ipca_12m_bcb",
    "Desemprego": "desemprego",
}


def fmt_mes(dt: pd.Timestamp) -> str:
    """Formata data como 'Jan/2022', 'Set/2022', 'Dez/2025'."""
    ts = pd.Timestamp(dt)
    return f"{MESES_PT[ts.month]}/{ts.year}"


def fmt_num(val: float, dec: int = 1, signed: bool = False) -> str:
    """Formata número no padrão brasileiro: 3.540,2 ou +58,6."""
    fmt = f"{val:+,.{dec}f}" if signed else f"{val:,.{dec}f}"
    return fmt.replace(",", "X").replace(".", ",").replace("X", ".")


def _select_ticks(labels: list[str], step: int) -> list[str]:
    """Seleciona rótulos espaçados para o eixo X evitando sobreposição."""
    if len(labels) <= 8:
        return labels
    ticks = labels[::step]
    if labels[-1] not in ticks:
        last_idx = len(labels) - 1
        prev_idx = (len(ticks) - 1) * step
        if last_idx - prev_idx < max(2, step // 2):
            ticks[-1] = labels[-1]
        else:
            ticks.append(labels[-1])
    return ticks


def _apply_pt_xaxis(
    fig: go.Figure, labels: list[str], step: int = 6, row: int | None = None, col: int | None = None
) -> None:
    ticks = _select_ticks(labels, step=step)
    fig.update_xaxes(
        type="category",
        categoryorder="array",
        categoryarray=labels,
        tickmode="array",
        tickvals=ticks,
        ticktext=ticks,
        row=row,
        col=col,
    )


def _apply_year_xaxis(
    fig: go.Figure, dates: pd.Series, labels: list[str], row: int | None = None, col: int | None = None
) -> None:
    """Exibe apenas os anos (2022, 2023, ...) com tickangle=0 no modo compacto."""
    dt_ser = pd.to_datetime(dates)
    tickvals, ticktext = [], []
    for yr, grp in dt_ser.groupby(dt_ser.dt.year):
        tickvals.append(fmt_mes(grp.iloc[0]))
        ticktext.append(str(yr))
    if len(tickvals) < 2:
        _apply_pt_xaxis(fig, labels, step=3, row=row, col=col)
        fig.update_xaxes(tickangle=0, row=row, col=col)
        return
    fig.update_xaxes(
        type="category",
        categoryorder="array",
        categoryarray=labels,
        tickmode="array",
        tickvals=tickvals,
        ticktext=ticktext,
        tickangle=0,
        row=row,
        col=col,
    )


def _base(fig: go.Figure, title: str, default_height: int = 450, height: int | None = None) -> go.Figure:
    final_h = height if height is not None else default_height
    compact = height is not None and height <= 500
    cfg = dict(LAYOUT)
    if compact:
        cfg["margin"] = dict(l=46, r=24, t=44, b=36)
        cfg["legend"] = dict(orientation="h", y=-0.21, font=dict(size=11))
    fig.update_layout(
        title=dict(text=title, x=0.01, font=dict(size=14.5 if compact else 17)),
        height=final_h,
        **cfg,
    )
    return fig


def _bi(s: pd.Series) -> pd.Series:
    """R$ milhões → R$ bilhões."""
    return s / 1e3


def fig_depositos_nominal_real(df: pd.DataFrame, height: int | None = None) -> go.Figure:
    """1) Depósitos totais nominais vs. reais (R$ dez/2025), com variação acumulada."""
    compact = height is not None and height <= 500
    d = df.dropna(subset=["depositos_totais", "depositos_totais_real"]).copy()
    x_pt = [fmt_mes(dt) for dt in d["data"]]

    fig = go.Figure()
    fig.add_scatter(
        x=x_pt,
        y=_bi(d["depositos_totais"]),
        name="Nominal",
        line=dict(color=NAVY, width=3),
        hovertemplate="R$ %{y:,.1f} bi",
    )
    fig.add_scatter(
        x=x_pt,
        y=_bi(d["depositos_totais_real"]),
        name="Real (R$ dez/2025)",
        line=dict(color=MAGENTA, width=3),
        hovertemplate="R$ %{y:,.1f} bi",
    )
    if len(d) > 1:
        a, b = d.iloc[0], d.iloc[-1]
        nom = (b.depositos_totais / a.depositos_totais - 1) * 100
        real = (b.depositos_totais_real / a.depositos_totais_real - 1) * 100
        fig.add_annotation(
            xref="paper", yref="paper", x=0.01, y=0.97, xanchor="left", yanchor="top",
            showarrow=False, align="left", bgcolor="rgba(255,255,255,0.92)",
            bordercolor=LIGHT, borderwidth=1,
            borderpad=5 if compact else 7,
            font=dict(size=11.5 if compact else 14),
            text=(
                f"<span style='color:{GRAY}'>Variação acumulada "
                f"{fmt_mes(a['data'])} → {fmt_mes(b['data'])}</span><br>"
                f"<b style='color:{NAVY}'>Nominal: {fmt_num(nom, 1, signed=True)}%</b>   "
                f"<b style='color:{MAGENTA}'>Real: {fmt_num(real, 1, signed=True)}%</b>"
            ),
        )
    _apply_pt_xaxis(fig, x_pt, step=12 if compact else 6)
    fig.update_yaxes(title="R$ bilhões", tickformat=",.0f")
    return _base(fig, "Depósitos Totais: Nominal vs. Real", default_height=450, height=height)


def fig_composicao(df: pd.DataFrame, real: bool = False, height: int | None = None) -> go.Figure:
    """2) Composição dos depósitos: área empilhada em % (esq.) e R$ bi (dir.)."""
    compact = height is not None and height <= 500
    suf = "_real" if real else ""
    comps = [
        ("dep_vista", "À Vista", MAGENTA),
        ("dep_poupanca", "Poupança", BLUE),
        ("dep_prazo", "A Prazo", NAVY),
    ]
    d = df.dropna(subset=[f"{c}{suf}" for c, _, _ in comps]).copy()
    x_pt = [fmt_mes(dt) for dt in d["data"]]
    tot = sum(d[f"{c}{suf}"] for c, _, _ in comps)

    fig = make_subplots(
        rows=1, cols=2,
        subplot_titles=("Participação (%)", "Saldo (R$ bi)"),
        horizontal_spacing=0.14 if compact else 0.09,
    )
    for c, name, color in comps:
        fig.add_scatter(
            x=x_pt, y=d[f"{c}{suf}"] / tot * 100, name=name, stackgroup="p",
            line=dict(width=0.5, color=color), fillcolor=color, legendgroup=name,
            hovertemplate="%{y:,.1f}%", row=1, col=1,
        )
        fig.add_scatter(
            x=x_pt, y=_bi(d[f"{c}{suf}"]), name=name, stackgroup="v",
            line=dict(width=0.5, color=color), fillcolor=color, legendgroup=name,
            showlegend=False, hovertemplate="R$ %{y:,.1f} bi", row=1, col=2,
        )
    step = 24 if compact else 12
    _apply_pt_xaxis(fig, x_pt, step=step, row=1, col=1)
    _apply_pt_xaxis(fig, x_pt, step=step, row=1, col=2)
    if compact:
        fig.update_annotations(font_size=12)
    fig.update_yaxes(ticksuffix="%", tickformat=",.0f", range=[0, 100], row=1, col=1)
    fig.update_yaxes(title="R$ bi" + (" (dez/2025)" if real else ""), tickformat=",.0f", row=1, col=2)
    return _base(
        fig,
        "Composição dos Depósitos" + (" (preços de dez/2025)" if real else " (nominal)"),
        default_height=450,
        height=height,
    )


def fig_depositos_vs_juros(df: pd.DataFrame, height: int | None = None) -> go.Figure:
    """3) Depósitos reais YoY (%) vs. Selic Meta e Juro Real ex-post (eixo duplo)."""
    compact = height is not None and height <= 500
    d = df.dropna(subset=["depositos_totais_real_yoy"]).copy()
    x_pt = [fmt_mes(dt) for dt in d["data"]]

    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_bar(
        x=x_pt,
        y=d["depositos_totais_real_yoy"],
        name="Depósitos YoY" if compact else "Depósitos reais (YoY %)",
        marker_color=LIGHT,
        hovertemplate="%{y:+,.1f}%",
        secondary_y=False,
    )
    fig.add_scatter(
        x=x_pt,
        y=d["selic_meta"],
        name="Selic Meta" if compact else "Selic Meta (% a.a.)",
        line=dict(color=NAVY, width=3),
        hovertemplate="%{y:,.2f}% a.a.",
        secondary_y=True,
    )
    fig.add_scatter(
        x=x_pt,
        y=d["juro_real_ex_post"],
        name="Juro Real" if compact else "Juro real ex-post (%)",
        line=dict(color=MAGENTA, width=3, dash="dash"),
        hovertemplate="%{y:+,.2f}%",
        secondary_y=True,
    )
    _apply_pt_xaxis(fig, x_pt, step=12 if compact else 6)
    fig.update_yaxes(
        title="Depósitos reais YoY (%)", ticksuffix="%", tickformat=",.0f",
        secondary_y=False, zeroline=True,
    )
    fig.update_yaxes(
        title="Juros (% a.a.)", ticksuffix="%", tickformat=",.0f", dtick=3,
        secondary_y=True, showgrid=False,
    )
    fig = _base(fig, "Depósitos Reais (YoY) vs. Juros", default_height=450, height=height)
    if compact:
        fig.update_xaxes(tickangle=0, tickfont=dict(size=10))
        fig.update_layout(
            margin=dict(l=46, r=42, t=44, b=52),
            legend=dict(orientation="h", y=-0.20, x=0.5, xanchor="center", font=dict(size=10.5)),
        )
    return fig


def fig_painel_macro(df: pd.DataFrame, height: int | None = None) -> go.Figure:
    """4) Painel 2x2: Depósitos/PIB, IPCA 12m, Desocupação e IBC-Br (com ajuste sazonal)."""
    compact = height is not None and height <= 500
    panels = [
        ("Depósitos (% PIB)" if compact else "Depósitos Totais (% do PIB 12m)",
         "depositos_pib_12m_pct", NAVY, "%", ",.0f", ",.1f"),
        ("IPCA 12m (%)" if compact else "IPCA acumulado 12m (%)",
         "ipca_12m_bcb", MAGENTA, "%", ",.0f", ",.2f"),
        ("Desocupação (%)" if compact else "Taxa de Desocupação (%)",
         "desemprego", BLUE, "%", ",.0f", ",.1f"),
        ("IBC-Br (2002=100)" if compact else "IBC-Br (com ajuste sazonal; 2002=100)",
         "ibc_br", GRAY, "", ",.0f", ",.2f"),
    ]
    fig = make_subplots(
        rows=2, cols=2,
        subplot_titles=[p[0] for p in panels],
        vertical_spacing=0.22 if compact else 0.15,
        horizontal_spacing=0.14 if compact else 0.09,
    )
    for i, (title, col, color, suf, y_tfmt, h_tfmt) in enumerate(panels):
        r, c = i // 2 + 1, i % 2 + 1
        d = df.dropna(subset=[col]).copy()
        x_pt = [fmt_mes(dt) for dt in d["data"]]
        fig.add_scatter(
            x=x_pt, y=d[col], name=title, line=dict(color=color, width=2.5 if compact else 3),
            showlegend=False, hovertemplate=f"%{{y:{h_tfmt}}}{suf}", row=r, col=c,
        )
        if compact:
            _apply_year_xaxis(fig, d["data"], x_pt, row=r, col=c)
        else:
            _apply_pt_xaxis(fig, x_pt, step=12, row=r, col=c)
        fig.update_yaxes(ticksuffix=suf, tickformat=y_tfmt, row=r, col=c)
    if compact:
        fig.update_annotations(font_size=11.5)
        fig.update_xaxes(tickangle=0, tickfont=dict(size=10))
        fig.update_yaxes(tickfont=dict(size=10))
    fig = _base(fig, "Painel Macroeconômico", default_height=620, height=height)
    if compact:
        fig.update_layout(margin=dict(l=38, r=16, t=46, b=26))
    return fig


def corr_table(df: pd.DataFrame) -> pd.DataFrame:
    """Correlações de Pearson (níveis) entre depósitos e variáveis macro."""
    cols = list(CORR_ROWS.values()) + list(CORR_COLS.values())
    c = df[cols].dropna().corr(method="pearson")
    out = c.loc[list(CORR_ROWS.values()), list(CORR_COLS.values())]
    out.index, out.columns = list(CORR_ROWS), list(CORR_COLS)
    return out


def fig_correlacao(df: pd.DataFrame, height: int | None = None) -> go.Figure:
    """5) Heatmap de correlação de Pearson."""
    c = corr_table(df)
    txt_pt = [[fmt_num(val, 2) for val in row] for row in c.values]
    fig = go.Figure(
        go.Heatmap(
            z=c.values,
            x=list(c.columns),
            y=list(c.index),
            zmin=-1,
            zmax=1,
            colorscale=[[0, MAGENTA], [0.5, "#FFFFFF"], [1, NAVY]],
            text=txt_pt,
            texttemplate="%{text}",
            hovertemplate="%{y} × %{x}: <b>%{text}</b><extra></extra>",
            colorbar=dict(title="ρ", tickformat=",.1f"),
        )
    )
    fig = _base(fig, "Correlação de Pearson (níveis)", default_height=340, height=height)
    fig.update_layout(hovermode="closest")
    fig.update_yaxes(autorange="reversed")
    return fig
