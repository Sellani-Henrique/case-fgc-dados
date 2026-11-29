"""Dashboard Streamlit (Oneshot Executivo) – Case FGC.  Execução: streamlit run app/streamlit_app.py"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import charts  # noqa: E402

GOLD = ROOT / "data" / "gold"
PDF_REPORT = ROOT / "reports" / "Case_FGC_Henrique_Sellani.pdf"

NAMES = {
    "dep_vista": "Depósitos à vista",
    "dep_poupanca": "Poupança",
    "dep_prazo": "Depósitos a prazo",
    "pib_mensal": "PIB mensal",
    "ibc_br": "IBC-Br",
    "selic_meta": "Selic Meta",
    "selic_efetiva_aa": "Selic efetiva",
    "ipca_mm": "IPCA mensal",
    "ipca_12m_bcb": "IPCA 12m",
    "desemprego": "Desocupação",
}
STATUS_LABELS = {
    "ok": "🟢 Atualizada",
    "defasada": "🟡 Defasagem de calendário",
    "erro": "🔴 Erro na consulta",
}
TAB_TITLES = [
    "Visão Geral & Composição",
    "Dinâmica Macroeconômica",
    "Correlações & Base de Dados",
]

st.set_page_config(page_title="FGC – Depósitos & Macro", page_icon="📊", layout="wide")
st.markdown(
    f"""<style>
    .block-container {{
        padding-top: 2.4rem !important;
        padding-bottom: 0.5rem !important;
        max-width: 100%;
    }}
    div[data-testid="stVerticalBlock"] > div {{
        gap: 0.45rem;
    }}
    h1, h2, h3, h4 {{ color: {charts.NAVY}; }}

    /* Container 100% largo do Hero Banner + botão ⋮ sobreposto na bolinha magenta */
    .st-key-hero_wrap {{
        position: relative !important;
        margin-bottom: 12px !important;
        gap: 0 !important;
    }}
    .fgc-hero {{
        width: 100%;
        background: {charts.NAVY};
        color: #FFFFFF;
        padding: 14px 72px 14px 22px;
        border-radius: 10px;
        position: relative;
        overflow: hidden;
        box-shadow: 0 3px 10px rgba(15, 29, 64, 0.12);
    }}
    .fgc-hero::after {{
        content: "";
        position: absolute;
        right: -26px;
        top: -30px;
        width: 118px;
        height: 118px;
        border-radius: 50%;
        background: {charts.MAGENTA};
        opacity: 0.95;
        pointer-events: none;
    }}
    .fgc-hero-kicker {{
        font-size: 0.68rem;
        font-weight: 700;
        letter-spacing: 0.14em;
        text-transform: uppercase;
        color: #F9A8D4;
        position: relative;
        z-index: 1;
    }}
    .fgc-hero-title {{
        font-size: 1.35rem;
        font-weight: 700;
        color: #FFFFFF;
        margin: 2px 0 3px 0;
        line-height: 1.22;
        position: relative;
        z-index: 1;
    }}
    .fgc-hero-sub {{
        font-size: 0.81rem;
        color: #CBD5E1;
        position: relative;
        z-index: 1;
    }}

    /* Botão do Popover ⋮ posicionado dentro do círculo magenta (#D61F69) */
    .st-key-health_pop {{
        position: absolute !important;
        top: 14px !important;
        right: 16px !important;
        width: 38px !important;
        z-index: 10 !important;
    }}
    .st-key-health_pop [data-testid="stPopover"],
    .st-key-health_pop [data-testid="stPopover"] > div {{
        width: 38px !important;
    }}
    .st-key-health_pop [data-testid="stPopoverButton"] {{
        width: 38px !important;
        height: 38px !important;
        min-height: 38px !important;
        padding: 0 !important;
        border-radius: 50% !important;
        background: transparent !important;
        border: none !important;
        box-shadow: none !important;
        color: #FFFFFF !important;
        display: flex !important;
        align-items: center !important;
        justify-content: center !important;
        transition: background 0.15s ease;
    }}
    .st-key-health_pop [data-testid="stPopoverButton"]:hover,
    .st-key-health_pop [data-testid="stPopoverButton"]:focus {{
        background: rgba(255, 255, 255, 0.22) !important;
        border: none !important;
        color: #FFFFFF !important;
        box-shadow: none !important;
    }}
    .st-key-health_pop [data-testid="stPopoverButton"] p {{
        font-size: 1.45rem !important;
        font-weight: 700 !important;
        line-height: 1 !important;
        color: #FFFFFF !important;
        margin: 0 !important;
    }}
    .st-key-health_pop [data-testid="stPopoverButton"] svg,
    .st-key-health_pop [data-testid="stPopoverButton"] [data-testid="stIconMaterial"],
    .st-key-health_pop [data-testid="stPopoverButton"] > span:last-child:not(:first-child) {{
        display: none !important;
    }}

    /* Cards Executivos de KPI compactos */
    [data-testid="stMetric"] {{
        background-color: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-top: 3px solid {charts.NAVY};
        border-radius: 8px;
        padding: 8px 14px;
        box-shadow: 0 2px 6px rgba(15, 29, 64, 0.05);
    }}
    div[data-testid="stHorizontalBlock"] > div:nth-child(2) [data-testid="stMetric"],
    div[data-testid="stHorizontalBlock"] > div:nth-child(4) [data-testid="stMetric"] {{
        border-top-color: {charts.MAGENTA};
    }}
    [data-testid="stMetricLabel"] p {{
        font-size: 0.78rem !important;
        color: #475569 !important;
    }}
    [data-testid="stMetricValue"] {{
        color: {charts.NAVY};
        font-weight: 700;
        font-size: 1.26rem !important;
    }}

    /* Botões de navegação de abas (ativa = azul marinho + destaque magenta) */
    button[kind="primary"], [data-testid="stBaseButton-primary"] {{
        background-color: {charts.NAVY} !important;
        border: 1px solid {charts.NAVY} !important;
        border-bottom: 3px solid {charts.MAGENTA} !important;
        color: #FFFFFF !important;
        font-weight: 600 !important;
    }}
    button[kind="secondary"], [data-testid="stBaseButton-secondary"] {{
        border-color: #CBD5E1 !important;
        color: {charts.NAVY} !important;
    }}

    /* Box compacto de Leitura rápida (máx. 2 linhas) */
    .quick-read {{
        background-color: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-left: 3px solid {charts.BLUE};
        border-radius: 6px;
        padding: 6px 11px;
        margin: -6px 0 2px 0;
        font-size: 0.81rem;
        color: #334155;
        line-height: 1.35;
    }}
    .quick-read b {{ color: {charts.NAVY}; }}

    /* Badges de Saúde dos Dados */
    .health-badge-ok {{
        display: inline-block; padding: 4px 10px; border-radius: 999px;
        background: #DCFCE7; color: #166534; font-weight: 600; font-size: 0.84rem;
    }}
    .health-badge-err {{
        display: inline-block; padding: 4px 10px; border-radius: 999px;
        background: #FEE2E2; color: #991B1B; font-weight: 600; font-size: 0.84rem;
    }}

    /* Responsividade exclusiva para telas de notebook (<= 1440px); FHD/QHD permanecem intactos */
    @media (max-width: 1440px) {{
        .block-container {{
            padding-left: 1.5rem !important;
            padding-right: 1.5rem !important;
        }}
        .st-key-hero_wrap {{
            margin-bottom: 6px !important;
        }}
        .fgc-hero {{
            padding: 10px 64px 10px 18px !important;
        }}
        .fgc-hero-title {{
            font-size: 1.20rem !important;
        }}
        [data-testid="stMetric"] {{
            padding: 6px 12px !important;
        }}
        [data-testid="stMetricValue"] {{
            font-size: 1.15rem !important;
        }}
        section[data-testid="stSidebar"] {{
            width: 256px !important;
            min-width: 256px !important;
            max-width: 256px !important;
        }}
        section[data-testid="stSidebar"] > div:first-child {{
            padding-left: 0.85rem !important;
            padding-right: 0.85rem !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stDownloadButton"] button {{
            padding-left: 6px !important;
            padding-right: 6px !important;
            font-size: 0.82rem !important;
        }}
    }}
    </style>""",
    unsafe_allow_html=True,
)


@st.cache_data
def load(path: str, mtime: float) -> pd.DataFrame:
    return pd.read_parquet(path).assign(data=lambda d: pd.to_datetime(d["data"]))


@st.cache_data
def load_bytes(path: str, mtime: float) -> bytes:
    return Path(path).read_bytes()


def load_meta() -> dict:
    p = GOLD / "metadata_atualizacao.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def format_brt(meta: dict) -> str:
    if meta.get("updated_at_brt"):
        return meta["updated_at_brt"]
    utc_str = meta.get("updated_at_utc")
    if not utc_str:
        return "—"
    dt_utc = datetime.fromisoformat(utc_str)
    dt_brt = dt_utc.astimezone(timezone(timedelta(hours=-3)))
    return dt_brt.strftime("%d/%m/%Y %H:%M:%S BRT")


def quick_read(html_text: str) -> None:
    st.markdown(f"<div class='quick-read'><b>Leitura rápida:</b> {html_text}</div>", unsafe_allow_html=True)


def render_health_popover(meta: dict) -> None:
    st.markdown("#### Saúde dos Dados")
    if not meta:
        st.warning("Metadados de atualização não encontrados.")
        return

    saudavel = meta.get("health_summary", "Saudável") == "Saudável"
    badge_cls = "health-badge-ok" if saudavel else "health-badge-err"
    badge_txt = "🟢 Pipeline Saudável" if saudavel else "🔴 Falha detectada"
    st.markdown(f"<span class='{badge_cls}'>{badge_txt}</span>", unsafe_allow_html=True)
    st.caption(f"Última execução: **{format_brt(meta)}**")

    series_info = meta.get("series", {})
    rows = []
    errors = []
    if series_info:
        for k, info in series_info.items():
            st_code = info.get("status", "ok")
            ym = info.get("last_available")
            ym_fmt = charts.fmt_mes(pd.Timestamp(f"{ym}-01")) if ym else "—"
            rows.append({
                "Série": NAMES.get(k, k),
                "Último mês": ym_fmt,
                "Status": STATUS_LABELS.get(st_code, st_code),
            })
            if info.get("last_error"):
                errors.append(f"{NAMES.get(k, k)}: {info['last_error']}")
    else:
        for k, ym in meta.get("last_available", {}).items():
            ym_fmt = charts.fmt_mes(pd.Timestamp(f"{ym}-01")) if ym else "—"
            rows.append({"Série": NAMES.get(k, k), "Último mês": ym_fmt, "Status": "🟢 Atualizada"})

    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    for err in errors:
        st.error(err)
    st.caption(
        "Próxima evolução: alerta automático por e-mail via GitHub Actions "
        "em caso de falha ou atraso fora do calendário."
    )


# ------------------------------ Sidebar ------------------------------------ #
st.sidebar.title("Parâmetros")
base = st.sidebar.radio(
    "Base de dados",
    ["Recorte Oficial do Case (2022–2025)", "Base Contínua Live (incl. 2026)"],
)
oficial = base.startswith("Recorte")
fpath = GOLD / ("base_fgc_consolidada.parquet" if oficial else "base_fgc_live.parquet")
if not fpath.exists():
    st.error(f"Arquivo não encontrado: {fpath.name}. Execute `python src/etl_pipeline.py`.")
    st.stop()
df_all = load(str(fpath), fpath.stat().st_mtime)

months = list(df_all["data"].dt.to_period("M").astype(str))
ini, fim = st.sidebar.select_slider("Período", options=months, value=(months[0], months[-1]))
visao = st.sidebar.radio("Visão", ["Nominal", "Real (R$ dez/2025)"], horizontal=True)
real = visao.startswith("Real")
suf = "_real" if real else ""

st.sidebar.divider()
st.sidebar.subheader("Central de Downloads (Hub)")
base_slug = "consolidada_2022_2025" if oficial else "live_2026"
st.sidebar.caption(
    "Base ativa: **Oficial (2022–2025)**" if oficial else "Base ativa: **Contínua Live (até 2026)**"
)
col_csv, col_pq = st.sidebar.columns(2)
col_csv.download_button(
    "📥 CSV",
    df_all.to_csv(index=False).encode("utf-8-sig"),
    file_name=f"base_fgc_{base_slug}.csv",
    mime="text/csv",
    key="hub_csv",
    width="stretch",
)
col_pq.download_button(
    "📦 Parquet",
    df_all.to_parquet(index=False),
    file_name=f"base_fgc_{base_slug}.parquet",
    mime="application/octet-stream",
    key="hub_parquet",
    width="stretch",
)
if PDF_REPORT.exists():
    st.sidebar.download_button(
        "📄 Relatório Executivo (PDF)",
        load_bytes(str(PDF_REPORT), PDF_REPORT.stat().st_mtime),
        file_name=PDF_REPORT.name,
        mime="application/pdf",
        key="hub_pdf",
        width="stretch",
    )

meta = load_meta()
df = df_all[(df_all["data"] >= ini) & (df_all["data"] <= pd.Period(fim).end_time)]

# ----------------- Hero Banner 100% Largo + Popover ⋮ ---------------------- #
ini_pt = charts.fmt_mes(pd.Timestamp(f"{ini}-01"))
fim_pt = charts.fmt_mes(pd.Timestamp(f"{fim}-01"))
with st.container(key="hero_wrap"):
    st.markdown(
        f"""<div class="fgc-hero">
            <div class="fgc-hero-kicker">Fundo Garantidor de Créditos · Painel Analítico</div>
            <div class="fgc-hero-title">Depósitos no Brasil e Contexto Macroeconômico</div>
            <div class="fgc-hero-sub">Fontes: BCB/SGS &amp; IBGE · {base} · {ini_pt} a {fim_pt} · Visão {visao}</div>
        </div>""",
        unsafe_allow_html=True,
    )
    with st.container(key="health_pop"):
        with st.popover("⋮", help="Saúde dos Dados"):
            render_health_popover(meta)

# ------------------------------ KPIs Compactos ----------------------------- #
dd = df.dropna(subset=["depositos_totais"])
if dd.empty:
    st.warning("Sem dados de depósitos no período selecionado.")
    st.stop()
a, b = dd.iloc[0], dd.iloc[-1]
var_nom = (b.depositos_totais / a.depositos_totais - 1) * 100
var_real = (b.depositos_totais_real / a.depositos_totais_real - 1) * 100
sh_prazo_ini = a[f"dep_prazo{suf}"] / a[f"depositos_totais{suf}"] * 100
sh_prazo_fim = b[f"dep_prazo{suf}"] / b[f"depositos_totais{suf}"] * 100

k1, k2, k3, k4 = st.columns(4)
k1.metric(
    f"Depósitos Totais ({charts.fmt_mes(b['data'])})",
    f"R$ {charts.fmt_num(b[f'depositos_totais{suf}'] / 1e6, 2)} tri",
)
k2.metric(
    "Variação real acumulada",
    f"{charts.fmt_num(var_real, 1, signed=True)}%",
    help="Deflacionada pelo IPCA, no período filtrado",
)
k3.metric("Selic Meta", f"{charts.fmt_num(b.selic_meta, 2)}% a.a.")
k4.metric("Share Depósitos a Prazo", f"{charts.fmt_num(sh_prazo_fim, 1)}%")

# ------------------------ Barra de Navegação (← / →) ----------------------- #
if "aba_idx" not in st.session_state:
    st.session_state["aba_idx"] = 0


def _go_prev() -> None:
    st.session_state["aba_idx"] = (st.session_state["aba_idx"] - 1) % len(TAB_TITLES)


def _go_next() -> None:
    st.session_state["aba_idx"] = (st.session_state["aba_idx"] + 1) % len(TAB_TITLES)


def _go_tab(idx: int) -> None:
    st.session_state["aba_idx"] = idx


nav_prev, nav_t0, nav_t1, nav_t2, nav_next = st.columns([0.055, 0.296, 0.296, 0.298, 0.055])
nav_prev.button("◀", key="btn_prev", help="Aba anterior (←)", on_click=_go_prev, width="stretch")
for i, col_nav in enumerate((nav_t0, nav_t1, nav_t2)):
    is_active = st.session_state["aba_idx"] == i
    col_nav.button(
        f"{i + 1}. {TAB_TITLES[i]}",
        key=f"btn_tab_{i}",
        type="primary" if is_active else "secondary",
        on_click=_go_tab,
        args=(i,),
        width="stretch",
    )
nav_next.button("▶", key="btn_next", help="Próxima aba (→)", on_click=_go_next, width="stretch")

# ------------------- Conteúdo Oneshot (2 Colunas por Aba) ------------------ #
aba = st.session_state["aba_idx"]

if aba == 0:
    col1, col2 = st.columns([1.05, 1])
    with col1:
        st.plotly_chart(charts.fig_depositos_nominal_real(dd, height=470), width="stretch")
        quick_read(
            f"De {charts.fmt_mes(a['data'])} a {charts.fmt_mes(b['data'])}, o estoque cresceu "
            f"<b>{charts.fmt_num(var_nom, 1, signed=True)}%</b> nominalmente e "
            f"<b>{charts.fmt_num(var_real, 1, signed=True)}%</b> acima do IPCA, acelerando em termos reais após 2022."
        )
    with col2:
        st.plotly_chart(charts.fig_composicao(dd, real=real, height=470), width="stretch")
        quick_read(
            f"Migração estrutural para <b>Depósitos a Prazo (CDB/RDB)</b>, cujo share subiu de "
            f"<b>{charts.fmt_num(sh_prazo_ini, 1)}%</b> para <b>{charts.fmt_num(sh_prazo_fim, 1)}%</b> sob Selic elevada e garantia FGC."
        )

elif aba == 1:
    col1, col2 = st.columns([1, 1.1])
    with col1:
        st.plotly_chart(charts.fig_depositos_vs_juros(df, height=480), width="stretch")
        quick_read(
            "O vetor decisivo é o <b>juro real ex-post</b>: quando a desinflação de 2023 converteu a Selic alta "
            "em ganho real expressivo, a expansão interanual dos depósitos acelerou."
        )
    with col2:
        st.plotly_chart(charts.fig_painel_macro(df, height=480), width="stretch")
        quick_read(
            "O avanço de Depósitos/PIB ocorreu junto à desinflação do IPCA 12m e às mínimas de desocupação "
            "na PNAD Contínua, unindo maior massa salarial e retorno atrativo em renda fixa."
        )

else:
    col1, col2 = st.columns([1.1, 1])
    with col1:
        ok = df.dropna(subset=[
            "depositos_totais", "pib_mensal", "ibc_br",
            "selic_meta", "juro_real_ex_post", "ipca_12m_bcb", "desemprego",
        ])
        if len(ok) >= 3:
            st.plotly_chart(charts.fig_correlacao(ok, height=460), width="stretch")
        else:
            st.info("Período curto demais para correlações.")
        quick_read(
            "<b>Nota econométrica:</b> em níveis, a tendência comum infla ρ com PIB/IBC-Br; em variação YoY, "
            "sobressaem o <b>juro real ex-post</b> (+) e a <b>inflação IPCA 12m</b> (−) como drivers efetivos."
        )
    with col2:
        st.dataframe(df, width="stretch", height=460, hide_index=True)
        c1, c2 = st.columns(2)
        c1.download_button(
            "📥 CSV (recorte filtrado)",
            df.to_csv(index=False).encode("utf-8-sig"),
            "base_fgc_filtrada.csv",
            "text/csv",
            key="tab_csv",
            width="stretch",
        )
        c2.download_button(
            "📦 Parquet (recorte filtrado)",
            df.to_parquet(index=False),
            "base_fgc_filtrada.parquet",
            key="tab_parquet",
            width="stretch",
        )

# Listener JS para setas do teclado (ArrowLeft / ArrowRight) sem empilhar eventos
_JS_ARROW_NAV = """<script>
(function() {
  const doc = window.parent.document;
  if (window.parent.__fgcArrowNav) {
    doc.removeEventListener('keydown', window.parent.__fgcArrowNav);
  }
  window.parent.__fgcArrowNav = function(e) {
    const el = e.target;
    const tag = (el && el.tagName) ? el.tagName.toUpperCase() : '';
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || (el && el.isContentEditable)) {
      return;
    }
    if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
      const targetLabel = e.key === 'ArrowLeft' ? '◀' : '▶';
      const btns = doc.querySelectorAll('button');
      for (const b of btns) {
        if (b.innerText.trim() === targetLabel) {
          e.preventDefault();
          b.click();
          break;
        }
      }
    }
  };
  doc.addEventListener('keydown', window.parent.__fgcArrowNav);
})();
</script>"""
if hasattr(st, "iframe"):
    st.iframe(_JS_ARROW_NAV, height=1)
else:
    components.html(_JS_ARROW_NAV, height=0)
