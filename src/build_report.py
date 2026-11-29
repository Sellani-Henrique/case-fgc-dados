"""
Gerador do Relatório Executivo – Case FGC
========================================
1. Lê a base Gold oficial (jan/2022–dez/2025), os metadados de atualização e os
   PNGs de `reports/figures/` (gerados por `src/export_charts.py`).
2. Calcula TODOS os números citados no texto diretamente da base (nada é digitado à mão),
   garantindo consistência entre dados, gráficos e relatório.
3. Renderiza `reports/relatorio_fgc.html` (HTML/CSS) e converte para
   `reports/Case_FGC_Henrique_Sellani.pdf` via Playwright (Chromium headless).

Por que Playwright e não WeasyPrint? No Windows, o WeasyPrint depende das bibliotecas
nativas GTK/Pango (instalação manual, frequentemente quebrada). O Playwright reutiliza o
Google Chrome/Edge já instalados (channel="chrome"/"msedge") – zero dependências nativas.

Uso:  python src/build_report.py            (para editar os links, altere LINKS abaixo)
"""
from __future__ import annotations

import html
import json
import logging
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import charts  # noqa: E402

GOLD = ROOT / "data" / "gold"
REPORTS = ROOT / "reports"
FIG_DIR = REPORTS / "figures"
HTML_OUT = REPORTS / "relatorio_fgc.html"
PDF_OUT = REPORTS / "Case_FGC_Henrique_Sellani.pdf"

# Links definitivos de produção
LINKS = {
    "streamlit": "https://case-fgc-henrique-sellani.streamlit.app",
    "github": "https://github.com/Sellani-Henrique/case-fgc-dados",
}
AUTOR, DATA_RELATORIO = "Henrique Sellani", "Dezembro/2026"

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(message)s",
                    datefmt="%H:%M:%S", stream=sys.stdout)
log = logging.getLogger("report")


# --------------------------------------------------------------------------- #
# Formatação pt-BR
# --------------------------------------------------------------------------- #
def n(x: float, d: int = 1) -> str:
    """Número no padrão brasileiro (1.234,5)."""
    return f"{x:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def sn(x: float, d: int = 1) -> str:
    """Número com sinal explícito (+1,2 / −1,2)."""
    return ("+" if x >= 0 else "−") + n(abs(x), d)


def tri(x_mi: float, d: int = 2) -> str:
    return f"R$ {n(x_mi / 1e6, d)} tri"


def bi(x_mi: float, d: int = 1) -> str:
    return f"R$ {n(x_mi / 1e3, d)} bi"


MES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def ym_pt(ym: str) -> str:
    """'2026-09' -> 'set/26'."""
    y, m = ym.split("-")
    return f"{MES[int(m) - 1]}/{y[2:]}"


# --------------------------------------------------------------------------- #
# Indicadores calculados a partir da base Gold
# --------------------------------------------------------------------------- #
def compute_facts(g: pd.DataFrame) -> dict:
    a, b = g.iloc[0], g.iloc[-1]
    f: dict = {"ini": a, "fim": b}
    f["var_nom"] = (b.depositos_totais / a.depositos_totais - 1) * 100
    f["var_real"] = (b.depositos_totais_real / a.depositos_totais_real - 1) * 100
    for c in ("dep_vista", "dep_poupanca", "dep_prazo"):
        f[f"sh_{c}_ini"] = a[c] / a.depositos_totais * 100
        f[f"sh_{c}_fim"] = b[c] / b.depositos_totais * 100
        f[f"var_{c}_nom"] = (b[c] / a[c] - 1) * 100
        f[f"var_{c}_real"] = (b[f"{c}_real"] / a[f"{c}_real"] - 1) * 100
    f["ipca_acum_47m"] = (b.ipca_indice / a.ipca_indice - 1) * 100
    f["ipca_acum_48m"] = (b.ipca_indice / a.ipca_indice * (1 + a.ipca_mm / 100) - 1) * 100
    pk = g.loc[g["ipca_12m_bcb"].idxmax()]
    f["ipca_pico"], f["ipca_pico_dt"] = pk.ipca_12m_bcb, pk.data
    jr = g.loc[g["juro_real_ex_post"].idxmax()]
    f["jr_max"], f["jr_max_dt"] = jr.juro_real_ex_post, jr.data
    f["selic_max"] = g["selic_meta"].max()
    f["corr"] = charts.corr_table(g)
    # Correlação em variação interanual (YoY) — controla a tendência comum das séries.
    y = g.dropna(subset=["depositos_totais_real_yoy"])
    f["corr_yoy"] = {
        "PIB mensal (YoY)": y["depositos_totais_real_yoy"].corr(y["pib_mensal_yoy"]),
        "IBC-Br (YoY)": y["depositos_totais_real_yoy"].corr(y["ibc_br_yoy"]),
        "Juro Real ex-post": y["depositos_totais_real_yoy"].corr(y["juro_real_ex_post"]),
        "Selic Meta": y["depositos_totais_real_yoy"].corr(y["selic_meta"]),
        "IPCA 12m": y["depositos_totais_real_yoy"].corr(y["ipca_12m_bcb"]),
        "Desemprego": y["depositos_totais_real_yoy"].corr(y["desemprego"]),
    }
    f["n_obs"] = len(g)
    return f


# --------------------------------------------------------------------------- #
# Template
# --------------------------------------------------------------------------- #
CSS = """
@page { size: A4; margin: 18mm 17mm 20mm 17mm; }
* { box-sizing: border-box; }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { font-family: 'Inter', 'Segoe UI', Arial, sans-serif; color: #1F2937; font-size: 9.8pt;
       line-height: 1.5; margin: 0; }
h1, h2, h3, h4 { color: #0F1D40; line-height: 1.25; page-break-after: avoid; }
h2 { font-size: 15.5pt; margin: 0 0 4mm; padding-bottom: 2mm; border-bottom: 2.5px solid #D61F69; }
h3 { font-size: 12pt; margin: 6mm 0 2mm; color: #1E6091; }
h4 { font-size: 10.5pt; margin: 4mm 0 1.5mm; }
p { margin: 0 0 2.6mm; text-align: justify; }
ul, ol { margin: 0 0 3mm; padding-left: 5mm; }
li { margin-bottom: 1mm; }
a { color: #1E6091; }
code { font-family: Consolas, 'Courier New', monospace; font-size: 8.8pt; background: #F1F5F9;
       padding: 0.2mm 1.2mm; border-radius: 2px; color: #0F1D40; }
.section { page-break-before: always; }
.tag { display: inline-block; font-size: 8pt; font-weight: 700; letter-spacing: .08em; color: #D61F69;
       text-transform: uppercase; margin-bottom: 1mm; }

/* Capa */
.cover { height: 244mm; display: flex; flex-direction: column; justify-content: space-between;
         page-break-after: always; }
.cover-band { background: #0F1F4B; color: #fff; padding: 19mm 14mm 16mm; border-radius: 3mm;
              position: relative; }
.cover-accent { position: absolute; top: 0; right: 0; width: 56mm; height: 56mm; pointer-events: none; display: block; }
.cover-band .kicker { font-size: 9pt; letter-spacing: .18em; text-transform: uppercase; color: #F9A8D4;
                      position: relative; z-index: 1; }
.cover-band h1 { color: #fff; font-size: 27pt; margin: 3.5mm 0 2.5mm; max-width: 140mm; position: relative; z-index: 1; }
.cover-band .sub { font-size: 12pt; color: #CBD5E1; max-width: 135mm; position: relative; z-index: 1; }
.cover-meta { display: flex; gap: 10mm; margin-top: 9mm; }
.cover-meta div { border-left: 3px solid #D61F69; padding-left: 4mm; }
.cover-meta .lbl { font-size: 8pt; text-transform: uppercase; letter-spacing: .1em; color: #64748B; }
.cover-meta .val { font-size: 13pt; font-weight: 700; color: #0F1D40; }
.links { border: 1.5px solid #1E6091; border-radius: 3mm; padding: 5mm 7mm; background: #F8FAFC; }
.links h4 { margin-top: 0; }
.links .row { display: flex; align-items: center; gap: 3mm; margin: 2.5mm 0; font-size: 9.8pt; }
.links .row b { flex: 0 0 65mm; color: #0F1D40; }
.links .row a { font-family: Consolas, monospace; font-size: 9.2pt; color: #D61F69; font-weight: 700;
                text-decoration: underline; word-break: break-all; }
.toc { font-size: 10pt; }
.toc ol { padding-left: 5mm; }
.cover-foot { font-size: 8.5pt; color: #64748B; border-top: 1px solid #E2E8F0; padding-top: 3mm; }

/* Componentes */
.box { border-left: 4px solid #1E6091; background: #F1F5F9; padding: 3.5mm 5mm; margin: 3mm 0 4mm;
       border-radius: 0 2mm 2mm 0; page-break-inside: avoid; }
.box.mag { border-left-color: #D61F69; background: #FDF2F8; }
.box.navy { border-left-color: #0F1D40; }
.box p:last-child, .box ul:last-child { margin-bottom: 0; }
.box-title { font-weight: 700; color: #0F1D40; margin-bottom: 1.5mm; font-size: 10pt; }
.grid2 { display: flex; gap: 5mm; page-break-inside: avoid; }
.grid2 > div { flex: 1; }
.kpis { display: flex; gap: 3mm; margin: 3mm 0 5mm; page-break-inside: avoid; }
.kpi { flex: 1; border: 1px solid #E2E8F0; border-top: 3px solid #0F1D40; border-radius: 2mm;
       padding: 3mm; text-align: center; }
.kpi:nth-child(2) { border-top-color: #D61F69; } .kpi:nth-child(3) { border-top-color: #1E6091; }
.kpi .v { font-size: 15pt; font-weight: 800; color: #0F1D40; }
.kpi .l { font-size: 7.8pt; color: #64748B; text-transform: uppercase; letter-spacing: .05em; }
table { width: 100%; border-collapse: collapse; font-size: 8.6pt; margin: 2mm 0 4mm;
        page-break-inside: avoid; }
th { background: #0F1D40; color: #fff; text-align: left; padding: 1.8mm 2mm; font-weight: 600; }
td { padding: 1.5mm 2mm; border-bottom: 1px solid #E2E8F0; vertical-align: top; }
tr:nth-child(even) td { background: #F8FAFC; }
td.num, th.num { text-align: right; white-space: nowrap; }
.pos { color: #1E6091; font-weight: 700; } .neg { color: #D61F69; font-weight: 700; }
figure { margin: 3mm 0 5mm; page-break-inside: avoid; }
figure img { width: 100%; border: 1px solid #E2E8F0; border-radius: 1.5mm; }
figcaption { font-size: 8.8pt; color: #475569; margin-top: 1.5mm; }
figcaption b { color: #0F1D40; }
.flow { display: flex; align-items: stretch; gap: 1.5mm; margin: 3mm 0 4mm; page-break-inside: avoid; }
.flow div { flex: 1; background: #0F1D40; color: #fff; font-size: 8pt; padding: 2.5mm; border-radius: 1.5mm;
            text-align: center; }
.flow div:nth-child(even) { background: #1E6091; }
.flow div b { display: block; color: #F9A8D4; font-size: 7.5pt; margin-bottom: .8mm; }
.refs li { font-size: 9pt; margin-bottom: 2mm; }
.small { font-size: 8.6pt; color: #64748B; }
"""


def build_html(g: pd.DataFrame, f: dict, meta: dict) -> str:
    a, b, corr = f["ini"], f["fim"], f["corr"]
    la = meta.get("last_available", {})
    fig = {p.stem: p.resolve().as_uri() for p in sorted(FIG_DIR.glob("*.png"))}

    def img(key: str) -> str:
        if key not in fig:
            raise FileNotFoundError(f"Figura ausente: {key}.png – rode `python src/export_charts.py`.")
        return fig[key]

    def rho(row: str, col: str) -> str:
        return n(corr.loc[row, col], 3)

    def cls(x: float) -> str:
        return "pos" if x >= 0 else "neg"

    # ---- Tabela de séries ----
    series_rows = [
        ("dep_vista", "Depósitos à vista (saldo fim de período)", "SGS 27790", "R$ mil → R$ milhões",
         "Componente do M1; captação sem remuneração, sensível ao ciclo de transações."),
        ("dep_poupanca", "Depósitos de poupança (SBPE + rural)", "SGS 7836", "R$ milhões",
         "Saldo total da caderneta – principal aplicação do pequeno poupador."),
        ("dep_prazo", "Depósitos a prazo (saldo fim de período)", "SGS 27805", "R$ mil → R$ milhões",
         "Componente do M2 (CDB/RDB); captação remunerada, elegível à garantia do FGC."),
        ("pib_mensal", "PIB mensal – valores correntes", "SGS 4380", "R$ milhões",
         "Única medida mensal do PIB em R$; base para Depósitos/PIB (soma móvel 12m)."),
        ("ibc_br", "IBC-Br (índice, com ajuste sazonal; 2002=100)", "SGS 24364", "índice",
         "Proxy mensal de atividade em volume (real), sem distorção de preços e sazonalidade."),
        ("selic_meta", "Selic Meta", "SGS 432", "% a.a. (diária → fim de mês)",
         "Instrumento de política monetária definido pelo Copom."),
        ("selic_efetiva_aa", "Selic acumulada no mês anualizada (252)", "SGS 4189", "% a.a.",
         "Taxa efetivamente praticada; usada no cálculo do juro real ex-post."),
        ("ipca_mm", "IPCA – variação mensal", "SGS 433", "% a.m.",
         "Índice oficial de inflação (IBGE); base do deflator."),
        ("ipca_12m_bcb", "IPCA – acumulado 12 meses", "SGS 13522", "% (12m)",
         "Série oficial; usada para validar o índice recomputado (desvio máx. 0,005 p.p.)."),
        ("desemprego", "Taxa de desocupação – PNAD Contínua", "SGS 24369", "% (trim. móvel)",
         "Medida oficial do IBGE para o mercado de trabalho (republicada no SGS)."),
    ]
    t_series = "".join(
        f"<tr><td><code>{k}</code></td><td>{d}</td><td>{c}</td><td>{u}</td><td>{j}</td></tr>"
        for k, d, c, u, j in series_rows)

    # ---- Tabela de composição ----
    comp_rows = ""
    for c, name in (("dep_vista", "À vista"), ("dep_poupanca", "Poupança"), ("dep_prazo", "A prazo")):
        dpp = f[f"sh_{c}_fim"] - f[f"sh_{c}_ini"]
        comp_rows += (
            f"<tr><td>{name}</td><td class='num'>{bi(a[c])}</td><td class='num'>{n(f[f'sh_{c}_ini'])}%</td>"
            f"<td class='num'>{bi(b[c])}</td><td class='num'>{n(f[f'sh_{c}_fim'])}%</td>"
            f"<td class='num {cls(dpp)}'>{sn(dpp)} p.p.</td>"
            f"<td class='num {cls(f[f'var_{c}_nom'])}'>{sn(f[f'var_{c}_nom'])}%</td>"
            f"<td class='num {cls(f[f'var_{c}_real'])}'>{sn(f[f'var_{c}_real'])}%</td></tr>")
    comp_rows += (
        f"<tr><td><b>Total</b></td><td class='num'><b>{bi(a.depositos_totais)}</b></td><td class='num'>100%</td>"
        f"<td class='num'><b>{bi(b.depositos_totais)}</b></td><td class='num'>100%</td><td class='num'>–</td>"
        f"<td class='num pos'>{sn(f['var_nom'])}%</td><td class='num pos'>{sn(f['var_real'])}%</td></tr>")

    # ---- Tabela de correlações ----
    corr_head = "".join(f"<th class='num'>{c}</th>" for c in corr.columns)
    corr_body = "".join(
        f"<tr><td><b>{r}</b></td>" + "".join(
            f"<td class='num {cls(corr.loc[r, c])}'>{n(corr.loc[r, c], 3)}</td>" for c in corr.columns) + "</tr>"
        for r in corr.index)
    yoy_head = "".join(f"<th class='num'>{k}</th>" for k in f["corr_yoy"])
    yoy_body = "".join(f"<td class='num {cls(v)}'>{n(v, 3)}</td>" for v in f["corr_yoy"].values())

    # ---- Tabela de defasagens ----
    nomes = {"dep_vista": "Depósitos à vista", "dep_poupanca": "Poupança", "dep_prazo": "Depósitos a prazo",
             "pib_mensal": "PIB mensal", "ibc_br": "IBC-Br", "selic_meta": "Selic Meta",
             "selic_efetiva_aa": "Selic efetiva", "ipca_mm": "IPCA mensal", "ipca_12m_bcb": "IPCA 12m",
             "desemprego": "Desocupação (PNAD)"}
    lag_rows = "".join(f"<tr><td>{nomes.get(k, k)}</td><td class='num'>{ym_pt(v)}</td></tr>"
                       for k, v in la.items() if v)
    upd = meta.get("updated_at_brt") or meta.get("updated_at_utc", "–").replace("T", " ").replace("+00:00", " UTC")

    ini_s, fim_s = f"{a.data:%m/%Y}", f"{b.data:%m/%Y}"
    vist, poup, praz = "dep_vista", "dep_poupanca", "dep_prazo"

    return f"""<!DOCTYPE html>
<html lang="pt-BR"><head><meta charset="utf-8">
<title>Case FGC – Pesquisa, Modelagem e Dados – {AUTOR}</title>
<style>{CSS}</style></head><body>

<!-- ============================== CAPA ============================== -->
<div class="cover">
  <div>
    <div class="cover-band">
      <svg class="cover-accent" viewBox="0 0 56 56" aria-hidden="true">
        <defs>
          <clipPath id="bandCorner">
            <path d="M 0,0 L 53,0 A 3,3 0 0 1 56,3 L 56,56 L 0,56 Z"/>
          </clipPath>
        </defs>
        <circle cx="41" cy="15" r="40" fill="#D61F69" clip-path="url(#bandCorner)"/>
      </svg>
      <div class="kicker">Fundo Garantidor de Créditos · Processo Seletivo</div>
      <h1>Case de Estágio em Pesquisa, Modelagem e Dados</h1>
      <div class="sub">Garantia de depósitos, dinâmica da captação bancária e ciclo macroeconômico
        no Brasil (jan/2022 – dez/2025), com pipeline de dados automatizado.</div>
    </div>
    <div class="cover-meta">
      <div><div class="lbl">Autor</div><div class="val">{AUTOR}</div></div>
      <div><div class="lbl">Data</div><div class="val">{DATA_RELATORIO}</div></div>
      <div><div class="lbl">Fontes</div><div class="val">BCB (SGS) · IBGE</div></div>
    </div>
  </div>

  <div class="links">
    <h4>Acesso aos entregáveis interativos</h4>
    <div class="row"><b>Dashboard Interativo (Streamlit)</b><a href="{html.escape(LINKS['streamlit'])}" target="_blank">{html.escape(LINKS['streamlit'])}</a></div>
    <div class="row"><b>Repositório GitHub (código + dados)</b><a href="{html.escape(LINKS['github'])}" target="_blank">{html.escape(LINKS['github'])}</a></div>
    <p class="small" style="margin:2mm 0 0">O dashboard permite alternar entre o recorte oficial do case
      (2022–2025) e a base contínua atualizada semanalmente, com visão nominal ou real.</p>
  </div>

  <div class="toc">
    <h4>Sumário</h4>
    <ol>
      <li>Questão 1 – Vantagens e desvantagens de um Fundo Garantidor de Depósitos</li>
      <li>Questão 2a – Base de dados e metodologia (arquitetura medalhão)</li>
      <li>Questão 2b – Visualizações</li>
      <li>Questão 2c – Interpretação econômica (jan/2022 – dez/2025)</li>
      <li>Questão 3 – Fluxo de atualização e experiência do usuário final</li>
      <li>Referências</li>
    </ol>
  </div>
  <div class="cover-foot">Todos os números deste relatório são calculados automaticamente a partir da base
    <code>data/gold/base_fgc_consolidada.parquet</code> pelo script <code>src/build_report.py</code>.</div>
</div>

<!-- ============================== Q1 ============================== -->
<div>
<span class="tag">Questão 1</span>
<h2>Vantagens e desvantagens de um Fundo Garantidor de Depósitos</h2>
<p>Bancos transformam passivos líquidos e de curto prazo (depósitos) em ativos ilíquidos e de longo prazo
(crédito). Essa <i>transformação de maturidade</i> é socialmente valiosa, mas torna o sistema vulnerável a
crises de confiança. Um Fundo Garantidor de Depósitos (FGD), como o FGC no Brasil, é um arranjo de
seguro que assegura ao depositante a devolução dos recursos até um limite em caso de intervenção ou
liquidação da instituição.</p>

<h3>Vantagens</h3>
<ol>
  <li><b>Prevenção de corridas bancárias (Diamond &amp; Dybvig, 1983).</b> No modelo, há dois equilíbrios de
    Nash: um eficiente, em que só os depositantes com necessidade de liquidez sacam, e um de corrida, em que
    todos sacam por temerem que os outros o façam – e mesmo um banco solvente quebra. A garantia elimina o
    incentivo ao saque preventivo e seleciona o equilíbrio bom; idealmente, o seguro é quase nunca acionado.</li>
  <li><b>Redução da assimetria de informação.</b> O pequeno depositante não tem capacidade técnica nem
    escala para monitorar a carteira de crédito de um banco. A garantia torna desnecessário esse
    monitoramento custoso e impede que boatos sobre uma instituição se propaguem como pânico.</li>
  <li><b>Proteção ao pequeno depositante.</b> Concentra a proteção em quem tem menor capacidade de
    diversificar e de absorver perdas, com forte componente de inclusão financeira e de proteção da
    poupança das famílias.</li>
  <li><b>Mitigação de risco sistêmico e contágio.</b> Ao conter corridas na origem, evita que a falência de
    uma instituição contamine outras via mercado interbancário, liquidação forçada de ativos (<i>fire sales</i>)
    e perda generalizada de confiança, preservando o canal de crédito e o sistema de pagamentos.</li>
  <li><b>Estímulo à concorrência bancária.</b> Sem garantia, depositantes migrariam para bancos percebidos
    como <i>too big to fail</i>, que contam com resgate implícito do Estado. A garantia explícita nivela o campo
    para bancos médios e pequenos captarem (ex.: CDBs), reduzindo a concentração do setor.</li>
</ol>

<h3>Desvantagens</h3>
<ol>
  <li><b>Risco moral (<i>moral hazard</i>) dos bancos.</b> Com captação garantida, a instituição pode assumir
    mais risco nos ativos: os ganhos ficam com os acionistas e parte das perdas é socializada pelo fundo.
    O incentivo é maior em bancos próximos da insolvência (“apostar na ressurreição”).</li>
  <li><b>Risco moral do depositante e menor disciplina de mercado.</b> Garantidos, os depositantes passam a
    escolher o banco apenas pela maior taxa, sem exigir prêmio de risco nem retirar recursos de instituições
    frágeis – o que permite a bancos arriscados captarem barato e crescerem.</li>
  <li><b>Custo regulatório e repasse ao <i>spread</i>.</b> As contribuições são custo para as instituições e
    tendem a ser repassadas ao tomador (spread maior) ou ao depositante (remuneração menor). Com prêmio fixo,
    bancos prudentes subsidiam os arriscados.</li>
</ol>

<div class="box navy">
  <div class="box-title">Mitigação institucional</div>
  <ul>
    <li><b>Teto de cobertura por CPF/CNPJ e por instituição</b> (no FGC, R$ 250 mil por instituição, com limite global
      de <b>R$ 1 milhão a cada 4 anos por CPF/CNPJ</b>): protege o pequeno poupador e mantém exposto o grande
      investidor, preservando o incentivo a monitorar.</li>
    <li><b>Contribuições ajustadas ao risco (<i>risk-based premiums</i>)</b>: além da contribuição ordinária, o FGC
      aplica mecanismos de <b>contribuição adicional</b> ligados ao perfil de captação e risco das instituições,
      internalizando o custo do risco conforme os IADI Core Principles.</li>
    <li><b>Supervisão prudencial forte (Basileia III / BCB)</b>: requisitos de capital e liquidez (LCR, NSFR),
      intervenção tempestiva e regimes de resolução reduzem a probabilidade e a severidade de acionamento.</li>
  </ul>
</div>
</div>

<!-- ============================== Q2a ============================== -->
<div class="section">
<span class="tag">Questão 2a</span>
<h2>Base de dados e metodologia</h2>
<p>A coleta é feita por um pipeline Python 100% automatizado (<code>src/etl_pipeline.py</code>) que consulta a
API pública do <b>SGS/BCB</b>. As séries do IBGE (IPCA e PNAD Contínua) são obtidas na sua republicação oficial
no SGS, o que unifica o formato, a autenticação e o tratamento de erros sem alterar os valores.
A base final tem <b>{f['n_obs']} meses (jan/2022–dez/2025) e nenhum valor nulo</b>.</p>

<table>
  <tr><th>Coluna</th><th>Série</th><th>Código</th><th>Unidade</th><th>Justificativa</th></tr>
  {t_series}
</table>

<h3>Arquitetura medalhão</h3>
<div class="flow">
  <div><b>BRONZE</b>JSON bruto da API + metadados (URL, timestamp, nº de linhas)</div>
  <div><b>SILVER</b>Tipagem, deduplicação, frequência mensal e unidade padronizada</div>
  <div><b>GOLD</b>Base consolidada, deflacionamento, YoY, Depósitos/PIB, juro real</div>
  <div><b>CONSUMO</b>Dashboard Streamlit, PNGs e este relatório PDF</div>
</div>

<h3>Tratamentos aplicados</h3>
<ul>
  <li><b>Escalas:</b> depósitos à vista (27790) e a prazo (27805) vêm em <b>R$ mil</b> e são divididos por 1.000
    para <b>R$ milhões</b>, mesma unidade da poupança e do PIB. Sem isso a soma dos componentes seria inválida.
    <code>depositos_totais = dep_vista + dep_poupanca + dep_prazo</code>.</li>
  <li><b>Frequência:</b> a Selic Meta (diária) é reduzida ao último valor de cada mês, coerente com os saldos
    de depósitos, que são posições de fim de período.</li>
  <li><b>Janela estendida:</b> a coleta começa em <b>jan/2021</b>. Os 12 meses extras permitem calcular variações
    interanuais (YoY) e o PIB acumulado em 12 meses já em jan/2022, sem perda de observações. Depois o recorte
    é fechado em jan/2022–dez/2025.</li>
  <li><b>Deflacionamento:</b> a partir do IPCA mensal é construído um índice encadeado
    <i>I<sub>t</sub> = ∏ (1 + π<sub>t</sub>)</i>, normalizado em <b>dez/2025 = 100</b>. As séries reais (sufixo <code>_real</code>) são
    <code>nominal / (I_t / 100)</code>, em R$ milhões constantes de dez/2025. O IPCA 12m recomputado bate com a série
    oficial 13522 com desvio máximo de 0,005 p.p.</li>
  <li><b>Derivadas:</b> Depósitos/PIB (% do PIB acumulado em 12m) e juro real ex-post
    <code style="white-space:nowrap">(1 + Selic efetiva) / (1 + IPCA 12m) &minus; 1</code>.</li>
  <li><b>Robustez:</b> retry exponencial para erros HTTP 429/5xx, validação de resposta vazia, log por série e
    checagem automática de nulos e defasagens.</li>
</ul>
<div class="box">
  <div class="box-title">Por que PIB mensal (4380) e IBC-Br (24364)?</div>
  <p>O PIB das Contas Nacionais é trimestral. O SGS 4380 é a estimativa mensal do BCB em valores correntes: tem
  a escala certa para a razão Depósitos/PIB, mas mistura preço e quantidade. O IBC-Br com ajuste sazonal mede a
  atividade em volume, livre de inflação e sazonalidade, e por isso é a melhor proxy mensal do ciclo real.
  Usar os dois separa o efeito nominal do real.</p>
</div>
</div>

<!-- ============================== Q2b ============================== -->
<div class="section">
<span class="tag">Questão 2b</span>
<h2>Visualizações</h2>
<p>Os gráficos são gerados por funções reutilizáveis (<code>src/charts.py</code>) com a paleta institucional e
exportados em alta resolução (2200×1100 px). As mesmas funções alimentam o dashboard interativo.</p>

<figure><img src="{img('01_depositos_nominal_vs_real')}">
<figcaption><b>Figura 1 – Depósitos totais: nominal vs. real (R$ bi de dez/2025).</b> Duas linhas sobre o mesmo
eixo mostram o quanto do crescimento é só inflação. A distância entre elas no início do período é o efeito
acumulado do IPCA. A anotação traz a variação acumulada de cada versão.</figcaption></figure>

<figure><img src="{img('02_composicao_depositos')}">
<figcaption><b>Figura 2 – Composição dos depósitos (participação % e saldo em R$ bi).</b> A área empilhada em
100% mostra a migração entre modalidades independentemente do tamanho total. O painel em R$ bi mostra que essa
migração ocorreu com o estoque total crescendo.</figcaption></figure>

<figure><img src="{img('03_depositos_reais_vs_juros')}">
<figcaption><b>Figura 3 – Depósitos reais (YoY %) vs. Selic Meta e juro real ex-post.</b> Eixo duplo porque as
grandezas têm escalas distintas: barras para o crescimento real dos depósitos e linhas para o ciclo de juros.
Fica visível que a retomada do crescimento real acompanha o juro real, não a Selic nominal.</figcaption></figure>

<figure><img src="{img('04_painel_macro_2x2')}">
<figcaption><b>Figura 4 – Painel macroeconômico.</b> Um painel 2×2 (<i>small multiples</i>), com um eixo
por variável, evita comparar escalas incompatíveis: Depósitos/PIB, IPCA 12m, desocupação e IBC-Br.</figcaption></figure>

<figure><img src="{img('05_matriz_correlacao')}">
<figcaption><b>Figura 5 – Matriz de correlação de Pearson (níveis).</b> O heatmap divergente (magenta negativo,
azul positivo, branco nulo) resume sinal e intensidade das relações. Ele deve ser lido junto com a nota
econométrica da Questão 2c.</figcaption></figure>
</div>

<!-- ============================== Q2c ============================== -->
<div class="section">
<span class="tag">Questão 2c</span>
<h2>Interpretação econômica (jan/2022 – dez/2025)</h2>

<div class="kpis">
  <div class="kpi"><div class="v">{tri(a.depositos_totais)} → {tri(b.depositos_totais)}</div><div class="l">Depósitos totais</div></div>
  <div class="kpi"><div class="v">{sn(f['var_nom'])}%</div><div class="l">Variação nominal</div></div>
  <div class="kpi"><div class="v">{sn(f['var_real'])}%</div><div class="l">Variação real (IPCA)</div></div>
  <div class="kpi"><div class="v">{n(f[f'sh_{praz}_ini'])}% → {n(f[f'sh_{praz}_fim'])}%</div><div class="l">Share depósitos a prazo</div></div>
</div>

<h3>1. Expansão expressiva, inclusive em termos reais</h3>
<p>Os depósitos totais passaram de <b>{tri(a.depositos_totais)}</b> em {ini_s} para <b>{tri(b.depositos_totais)}</b> em
{fim_s}: alta de <b>{sn(f['var_nom'])}% nominal</b> e <b>{sn(f['var_real'])}% real</b>. A inflação explica parte do
crescimento, mas o estoque real cresceu bem acima da atividade. Os depósitos subiram de
<b>{n(a.depositos_pib_12m_pct)}%</b> para <b>{n(b.depositos_pib_12m_pct)}% do PIB</b> (12m), indicando aprofundamento
financeiro. Cabe distinguir os <b>depósitos elegíveis</b> (estoque agregado do SGS analisado aqui) dos
<b>depósitos efetivamente cobertos</b> pelo FGC (parcela abaixo do teto de R$ 250 mil por depositante e instituição).
A Figura 1 mostra que a série real ficou
praticamente estável ao longo de 2022, quando o IPCA chegou a {n(f['ipca_pico'])}% em 12 meses
({MES[f['ipca_pico_dt'].month - 1]}/{f['ipca_pico_dt']:%y}), e acelerou a partir de 2023.</p>

<h3>2. Efeito substituição: da poupança para os depósitos a prazo</h3>
<table>
  <tr><th>Componente</th><th class="num">{ini_s} (R$)</th><th class="num">Share</th><th class="num">{fim_s} (R$)</th>
      <th class="num">Share</th><th class="num">Δ share</th><th class="num">Var. nominal</th><th class="num">Var. real</th></tr>
  {comp_rows}
</table>
<p>A mudança mais marcante é a <b>recomposição da carteira</b>. Os depósitos a prazo saltaram de
<b>{n(f[f'sh_{praz}_ini'])}%</b> para <b>{n(f[f'sh_{praz}_fim'])}%</b> do total
(<b>{sn(f[f'sh_{praz}_fim'] - f[f'sh_{praz}_ini'])} p.p.</b>) e dobraram de tamanho ({sn(f[f'var_{praz}_nom'])}% nominal).
Já a <b>poupança ficou estagnada em termos nominais</b> ({bi(a[poup])} → {bi(b[poup])}), o que corresponde a uma
<b>perda real de {n(abs(f[f'var_{poup}_real']))}%</b>. Os depósitos à vista também perderam peso
({n(f[f'sh_{vist}_ini'])}% → {n(f[f'sh_{vist}_fim'])}%; {sn(f[f'var_{vist}_real'])}% real).</p>
<p>O mecanismo é o custo de oportunidade. A remuneração da poupança é limitada (0,5% a.m. + TR enquanto a Selic
supera 8,5% a.a.), enquanto CDBs e RDBs acompanham o CDI. Com a Selic atingindo o pico de
{n(f['selic_max'], 2)}% a.a. no encerramento do período, o diferencial ficou grande o bastante para a migração. Também pesam a
digitalização (bancos digitais com CDBs de liquidez diária) e a garantia do FGC sobre CDBs até R$ 250 mil, que
reduz o risco percebido de emissores médios.</p>

<h3>3. Juros: o que importa é a taxa real</h3>
<div class="grid2">
<div>
<p>A correlação dos depósitos reais com a <b>Selic nominal é fraca (ρ = {rho('Depósitos Totais (real)', 'Selic Meta')})</b>,
mas com o <b>juro real ex-post é bem mais forte (ρ = {rho('Depósitos Totais (real)', 'Juro Real ex-post')})</b>. A
Selic já estava em {n(f['ini'].selic_meta, 2)}% em {ini_s} e subiu rapidamente, mas com o IPCA acima de 10% o juro
real era negativo ({n(a.juro_real_ex_post)}%). Nessa fase a aplicação “perdia” para a inflação, e os depósitos
reais encolheram. Com a desinflação, o juro real chegou a {n(f['jr_max'])}%
({MES[f['jr_max_dt'].month - 1]}/{f['jr_max_dt']:%y}), favorecendo a acumulação de ativos remunerados.</p>
</div>
<div>
<div class="box mag">
<div class="box-title">Inflação corrói o estoque real</div>
<p>A correlação negativa com o <b>IPCA 12m (ρ = {rho('Depósitos Totais (real)', 'IPCA 12m')})</b> reflete o efeito
mecânico do deflator e o comportamental (uso de reservas sob inflação alta). O IPCA acumulado entre {ini_s} e {fim_s}
(47 meses) foi de <b>{n(f['ipca_acum_47m'])}%</b> (ou {n(f['ipca_acum_48m'])}% nos 48 meses cheios, incluindo {ini_s}),
fechando a relação entre as altas nominal ({sn(f['var_nom'])}%) e real ({sn(f['var_real'])}%).</p>
</div>
</div>
</div>

<h3>4. Mercado de trabalho aquecido e atividade</h3>
<p>A taxa de desocupação caiu de <b>{n(a.desemprego)}%</b> para <b>{n(b.desemprego)}%</b>, mínima da série histórica
da PNAD Contínua, com <b>ρ = {rho('Depósitos Totais (real)', 'Desemprego')}</b> em relação aos depósitos reais.
Mais emprego e renda ampliam a capacidade de poupança das famílias e o fluxo de recursos para o sistema bancário.
A atividade (IBC-Br) também tem correlação alta em nível (ρ = {rho('Depósitos Totais (real)', 'IBC-Br')}).</p>

<table>
  <tr><th>Correlação de Pearson – níveis</th>{corr_head}</tr>
  {corr_body}
</table>

<div class="box navy">
<div class="box-title">Nota econométrica: correlação em nível vs. variação interanual</div>
<p>Correlações em <b>nível</b> entre séries com tendência (depósitos, PIB, IBC-Br e desemprego em queda contínua)
tendem a ser altas mesmo sem relação causal, o problema da <b>regressão espúria</b> (Granger &amp; Newbold, 1974).
Para controlar a tendência comum, recalculamos as correlações com o <b>crescimento real interanual (YoY)</b>
dos depósitos:</p>
<table style="margin-bottom:2mm">
  <tr><th>Depósitos reais (YoY) vs.</th>{yoy_head}</tr>
  <tr><td><b>ρ</b></td>{yoy_body}</tr>
</table>
<p>Em variação, a associação com o crescimento do PIB desaparece ou muda de sinal, indicando que a correlação em nível
decorria da tendência comum. As variáveis de preço do dinheiro preservam o sinal esperado, mas há um <b>efeito
mecânico compartilhado</b>: o termo <code style="white-space:nowrap">&minus;IPCA 12m</code> entra tanto na construção do
<b>juro real ex-post</b> (<code style="white-space:nowrap">&approx; Selic &minus; IPCA 12m</code>) quanto no deflator dos
depósitos reais (YoY), inflando parcialmente a correlação de <b>{sn(f['corr_yoy']['Juro Real ex-post'], 3)}</b>. Com 48
observações mensais (sobrepostas em YoY e PNAD móvel), os números são <b>descritivos e não causais</b>; inferência
formal exigiria testes ADF/cointegração e modelos VAR/VECM.</p>
</div>
</div>

<!-- ============================== Q3 ============================== -->
<div class="section">
<span class="tag">Questão 3</span>
<h2>Fluxo de atualização mensal e experiência do usuário final</h2>
<p>O fluxo não é apenas uma proposta: ele já está <b>implementado e versionado</b> no repositório. O enunciado fala
em atualização mensal, mas optamos por uma <b>cadência semanal</b>, porque BCB e IBGE divulgam em dias diferentes
do mês. Rodar toda semana captura cada divulgação e revisão poucos dias após a publicação, a custo zero.</p>

<div class="flow">
  <div><b>1 · AGENDAMENTO</b>GitHub Actions<br><code style="background:none;color:#fff">0 11 * * 1</code><br>seg 08h BRT + manual</div>
  <div><b>2 · EXTRAÇÃO</b>Runner Ubuntu, Python 3.12, API SGS com retry</div>
  <div><b>3 · TRATAMENTO</b>Bronze → Silver → Gold, validações e deflator</div>
  <div><b>4 · PUBLICAÇÃO</b>Commit condicional <code style="background:none;color:#fff">[skip ci]</code> em <code style="background:none;color:#fff">data/gold/</code></div>
  <div><b>5 · CONSUMO</b>Streamlit Cloud reimplanta e o usuário vê os dados novos</div>
</div>

<h3>Arquitetura em produção</h3>
<ul>
  <li><b>Gatilhos:</b> <code>schedule</code> (<code>cron: '0 11 * * 1'</code>) e <code>workflow_dispatch</code> para
    execução sob demanda (por exemplo, logo após um Copom ou a divulgação do IPCA).</li>
  <li><b>Commit condicional:</b> após o ETL, <code>git diff --staged --quiet data/gold/</code> verifica se algo mudou.
    Só há <code>commit</code>/<code>push</code> quando há dado novo ou revisado, o que evita commits vazios e deixa
    um histórico auditável de cada versão da base. O sufixo <code>[skip ci]</code> evita loops de execução.</li>
  <li><b>Duas saídas Gold:</b> <code>base_fgc_consolidada</code> (recorte fixo 2022–2025, reprodutível para o case) e
    <code>base_fgc_live</code> (até o último mês disponível), além de <code>metadata_atualizacao.json</code>.</li>
  <li><b>Distribuição:</b> o Streamlit Community Cloud fica conectado ao branch principal e reimplanta a cada push.</li>
</ul>

<h3>Experiência do usuário final</h3>
<div class="grid2">
<div>
<ul>
  <li><b>Menu <code>⋮ Saúde dos Dados</code> (observabilidade):</b> posicionado no cabeçalho do painel, exibe o
    <i>badge</i> de status geral do pipeline, o timestamp em <b>BRT</b> ({upd}), a tabela de status por série
    (atualizada vs. defasagem de calendário, lida de <code>metadata_atualizacao.json</code>) e conta com
    <i>fallback</i> automático para o cache Silver caso a API oscile. No caso real observado, o <b>IBC-Br</b>
    encontrava-se em <b>{ym_pt(la.get('ibc_br', '2026-09'))}</b>; <b>depósitos, IPCA e desemprego</b> em
    <b>{ym_pt(la.get('dep_prazo', '2026-10'))}</b>; e a <b>Selic</b> em <b>{ym_pt(la.get('selic_meta', '2026-11'))}</b>.</li>
  <li><b>Central de Downloads (Hub) e filtros:</b> a barra lateral concentra o seletor de base (Oficial vs. Live),
    período, visão <b>Nominal vs. Real</b> (R$ de dez/2025) e o Hub de exportação direta (<b>CSV</b> e
    <b>Parquet</b> da base ativa + download deste <b>Relatório Executivo em PDF</b>).</li>
  <li><b>Leitura rápida e notas metodológicas:</b> cards executivos no topo e caixas sintéticas abaixo de cada
    gráfico destacam o achado econômico imediato e o alerta sobre correlação espúria.</li>
  <li><b>Camada futura – Report PDF e alertas por e-mail:</b> passo adicional no GitHub Actions executando
    <code>export_charts.py</code> + <code>build_report.py</code> e disparando alertas/PDF via SMTP com credenciais em
    <b>GitHub Secrets</b>.</li>
</ul>
</div>
<div style="flex:0 0 52mm">
<table>
  <tr><th>Série</th><th class="num">Última ref.</th></tr>
  {lag_rows}
</table>
</div>
</div>

<h3>Pontos de atenção por etapa</h3>
<table>
  <tr><th style="width:22%">Etapa</th><th style="width:38%">Risco</th><th>Mitigação</th></tr>
  <tr><td><b>Extração</b></td><td>Instabilidade das APIs públicas (timeouts, HTTP 429/5xx, respostas vazias) e mudanças de código ou metodologia de séries.</td>
      <td>Retry com backoff exponencial, validação de payload, falha explícita no log (o Actions notifica por e-mail) e a última base válida continua publicada.</td></tr>
  <tr><td><b>Tratamento</b></td><td><b>Revisões retroativas</b> (PIB mensal, IBC-Br, PNAD) alteram meses passados.</td>
      <td><b>Reprocessamento completo</b> de toda a janela a cada execução, nunca só <i>append</i>, com o diff do Git registrando cada revisão.</td></tr>
  <tr><td><b>Consolidação</b></td><td><b>Assincronia dos calendários</b>: o último mês fica parcialmente preenchido (por exemplo, Selic sem IPCA).</td>
      <td>Recorte oficial fechado, base live com nulos explícitos (sem imputação silenciosa) e metadados por série; os KPIs usam o último mês com depósitos.</td></tr>
  <tr><td><b>Publicação</b></td><td>Commits sem mudança, conflitos de push e loops de CI.</td>
      <td><code>git diff --quiet</code>, <code>[skip ci]</code> e permissão mínima <code>contents: write</code>.</td></tr>
  <tr><td><b>Consumo</b></td><td>Usuário interpretar dado defasado como atual ou nominal como real.</td>
      <td>Datas de referência visíveis, visão Real em destaque e notas metodológicas no próprio painel.</td></tr>
</table>
</div>

<!-- ============================== Referências ============================== -->
<div class="section" style="page-break-before:auto; margin-top:8mm">
<h2>Referências</h2>
<ol class="refs">
  <li>BANCO CENTRAL DO BRASIL. <i>Sistema Gerenciador de Séries Temporais (SGS)</i>. Séries 27790, 7836, 27805, 4380, 24364, 432, 4189, 433, 13522 e 24369. Disponível em: https://www3.bcb.gov.br/sgspub. API: https://api.bcb.gov.br/dados/serie/bcdata.sgs.{{código}}/dados.</li>
  <li>INSTITUTO BRASILEIRO DE GEOGRAFIA E ESTATÍSTICA (IBGE). <i>Índice Nacional de Preços ao Consumidor Amplo – IPCA</i>. Disponível em: https://www.ibge.gov.br/estatisticas/economicas/precos-e-custos/9256-indice-nacional-de-precos-ao-consumidor-amplo.html.</li>
  <li>INSTITUTO BRASILEIRO DE GEOGRAFIA E ESTATÍSTICA (IBGE). <i>Pesquisa Nacional por Amostra de Domicílios Contínua – PNAD Contínua</i>. Disponível em: https://www.ibge.gov.br/estatisticas/sociais/trabalho/9171-pesquisa-nacional-por-amostra-de-domicilios-continua-mensal.html.</li>
  <li>DIAMOND, D. W.; DYBVIG, P. H. Bank Runs, Deposit Insurance, and Liquidity. <i>Journal of Political Economy</i>, v. 91, n. 3, p. 401–419, 1983.</li>
  <li>INTERNATIONAL ASSOCIATION OF DEPOSIT INSURERS (IADI). <i>IADI Core Principles for Effective Deposit Insurance Systems</i>. Basel: IADI, 2014. Disponível em: https://www.iadi.org.</li>
  <li>FUNDO GARANTIDOR DE CRÉDITOS (FGC). <i>Estatuto, Regulamento e informações sobre a garantia ordinária</i>. Disponível em: https://www.fgc.org.br.</li>
  <li>GRANGER, C. W. J.; NEWBOLD, P. Spurious Regressions in Econometrics. <i>Journal of Econometrics</i>, v. 2, n. 2, p. 111–120, 1974.</li>
  <li>BASEL COMMITTEE ON BANKING SUPERVISION (BCBS). <i>Basel III: A global regulatory framework for more resilient banks and banking systems</i>. BIS, 2010 (rev. 2011).</li>
</ol>
<p class="small">Uso de IA: ferramentas de IA generativa foram usadas como apoio à programação e revisão textual, sob
supervisão e com autoria, decisões metodológicas e validação dos resultados pelo autor.</p>
</div>

</body></html>"""


# --------------------------------------------------------------------------- #
# Conversão HTML -> PDF
# --------------------------------------------------------------------------- #
FOOTER = """
<div style="width:100%; font-family:'Segoe UI',Arial,sans-serif; font-size:7.5pt; color:#64748B;
            padding:0 17mm; display:flex; justify-content:space-between;">
  <span>Case FGC · Pesquisa, Modelagem e Dados · Henrique Sellani</span>
  <span><span style="color:#D61F69;font-weight:700" class="pageNumber"></span> / <span class="totalPages"></span></span>
</div>"""


def html_to_pdf(html_path: Path, pdf_path: Path) -> str:
    """Converte via Playwright, tentando Chrome → Edge → Chromium do Playwright."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser, used = None, None
        for channel in ("chrome", "msedge", None):
            try:
                browser = p.chromium.launch(channel=channel) if channel else p.chromium.launch()
                used = channel or "chromium (playwright)"
                break
            except Exception as e:  # navegador não instalado nesse canal
                log.warning("Canal %s indisponível: %s", channel, str(e).splitlines()[0])
        if browser is None:
            raise RuntimeError("Nenhum navegador Chromium encontrado. Rode: playwright install chromium")
        page = browser.new_page()
        page.goto(html_path.resolve().as_uri(), wait_until="networkidle")
        page.pdf(path=str(pdf_path), format="A4", print_background=True, prefer_css_page_size=True,
                 display_header_footer=True, header_template="<div></div>", footer_template=FOOTER,
                 margin={"top": "18mm", "bottom": "20mm", "left": "17mm", "right": "17mm"})
        browser.close()
    return used


def count_pages(pdf_path: Path) -> int:
    data = pdf_path.read_bytes()
    m = re.findall(rb"/Type\s*/Pages\b[^>]*?/Count\s+(\d+)", data)
    return max(map(int, m)) if m else len(re.findall(rb"/Type\s*/Page\b", data))


def main() -> int:
    REPORTS.mkdir(exist_ok=True)
    g = pd.read_parquet(GOLD / "base_fgc_consolidada.parquet")
    g["data"] = pd.to_datetime(g["data"])
    meta_p = GOLD / "metadata_atualizacao.json"
    meta = json.loads(meta_p.read_text(encoding="utf-8")) if meta_p.exists() else {}

    facts = compute_facts(g)
    HTML_OUT.write_text(build_html(g, facts, meta), encoding="utf-8")
    log.info("HTML gerado: %s", HTML_OUT.relative_to(ROOT))

    engine = html_to_pdf(HTML_OUT, PDF_OUT)
    log.info("PDF gerado via Playwright [%s]: %s | %d páginas | %.1f KB", engine,
             PDF_OUT.relative_to(ROOT), count_pages(PDF_OUT), PDF_OUT.stat().st_size / 1024)
    return 0


if __name__ == "__main__":
    sys.exit(main())


