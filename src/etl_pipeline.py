"""
Pipeline ETL – Case FGC (Questão 2a)
====================================
Coleta séries macroeconômicas do Brasil nas APIs oficiais do BCB (SGS),
trata, padroniza em frequência mensal e consolida uma base "Gold".

Camadas (arquitetura medalhão):
    bronze : resposta bruta da API (JSON) + metadados (URL, timestamp, nº linhas)
    silver : cada série limpa, mensal, em unidade padronizada (parquet)
    gold   : base consolidada jan/2022–dez/2025 (parquet + csv)

Janela: coleta desde jan/2021 (para YoY e acumulados 12m de jan/2022 em diante)
e recorta a Gold em jan/2022–dez/2025.

Uso:  python src/etl_pipeline.py
"""
from __future__ import annotations

import json
import logging
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# --------------------------------------------------------------------------- #
# Configuração
# --------------------------------------------------------------------------- #
ROOT = Path(__file__).resolve().parents[1]
BRONZE, SILVER, GOLD = (ROOT / "data" / d for d in ("bronze", "silver", "gold"))

FETCH_START = "01/01/2021"   # buffer de 12 meses para YoY / acumulado 12m
FETCH_END = datetime.today().strftime("%d/%m/%Y")   # coleta dinâmica até hoje
GOLD_START, GOLD_END = pd.Timestamp("2022-01-01"), pd.Timestamp("2025-12-01")
IPCA_BASE_MONTH = pd.Timestamp("2025-12-01")  # índice IPCA: dez/2025 = 100

SGS_URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados"


@dataclass(frozen=True)
class Series:
    key: str            # nome da coluna na base
    name: str           # descrição
    code: int           # código SGS
    unit: str           # unidade ORIGINAL da API
    scale: float        # fator para converter p/ unidade padrão do projeto
    std_unit: str       # unidade padrão após tratamento
    how: str            # agregação p/ mensal: 'last' (estoque/taxa) ou 'mean'


SERIES: list[Series] = [
    Series("dep_vista", "Depósitos à vista (saldo fim de período)", 27790,
           "R$ mil", 1e-3, "R$ milhões", "last"),
    Series("dep_poupanca", "Depósitos de poupança (SBPE + rural, saldo)", 7836,
           "R$ milhões", 1.0, "R$ milhões", "last"),
    Series("dep_prazo", "Depósitos a prazo (saldo fim de período)", 27805,
           "R$ mil", 1e-3, "R$ milhões", "last"),
    Series("pib_mensal", "PIB mensal (valores correntes)", 4380,
           "R$ milhões", 1.0, "R$ milhões", "last"),
    Series("ibc_br", "IBC-Br (índice, com ajuste sazonal; 2002=100)", 24364,
           "índice", 1.0, "índice", "last"),
    Series("selic_meta", "Selic Meta (% a.a., fim de mês)", 432,
           "% a.a. (diária)", 1.0, "% a.a.", "last"),
    Series("selic_efetiva_aa", "Selic acumulada no mês anualizada (base 252)", 4189,
           "% a.a.", 1.0, "% a.a.", "last"),
    Series("ipca_mm", "IPCA – variação mensal", 433,
           "% a.m.", 1.0, "% a.m.", "last"),
    Series("ipca_12m_bcb", "IPCA – acumulado 12 meses (oficial BCB/IBGE)", 13522,
           "% (12m)", 1.0, "% (12m)", "last"),
    Series("desemprego", "Taxa de desocupação PNAD Contínua (trim. móvel)", 24369,
           "% da força de trabalho", 1.0, "%", "last"),
]

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(message)s",
                    datefmt="%H:%M:%S", stream=sys.stdout)
log = logging.getLogger("etl")


# --------------------------------------------------------------------------- #
# Extração (Bronze)
# --------------------------------------------------------------------------- #
def make_session() -> requests.Session:
    """Sessão HTTP com retry exponencial para erros transitórios (429/5xx)."""
    retry = Retry(total=5, backoff_factor=1.5, status_forcelist=(429, 500, 502, 503, 504),
                  allowed_methods=("GET",), raise_on_status=False)
    s = requests.Session()
    s.mount("https://", HTTPAdapter(max_retries=retry))
    s.headers.update({"User-Agent": "case-fgc-etl/1.0", "Accept": "application/json"})
    return s


def fetch_sgs(session: requests.Session, s: Series, attempts: int = 3) -> list[dict]:
    """Baixa uma série do SGS e grava JSON bruto + metadados na camada Bronze."""
    params = {"formato": "json", "dataInicial": FETCH_START, "dataFinal": FETCH_END}
    url = SGS_URL.format(code=s.code)
    last_err: Exception | None = None
    for i in range(1, attempts + 1):
        try:
            r = session.get(url, params=params, timeout=60)
            r.raise_for_status()
            data = r.json()
            if not isinstance(data, list) or not data:
                raise ValueError(f"resposta vazia/inesperada: {str(data)[:120]}")
            meta = {
                "key": s.key, "name": s.name, "sgs_code": s.code, "unit_original": s.unit,
                "url": r.url, "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
                "n_rows": len(data), "first": data[0]["data"], "last": data[-1]["data"],
            }
            (BRONZE / f"sgs_{s.code}_{s.key}.json").write_text(
                json.dumps({"metadata": meta, "data": data}, ensure_ascii=False, indent=1),
                encoding="utf-8")
            log.info("SGS %-6s %-18s OK  (%d linhas, %s → %s)", s.code, s.key,
                     len(data), meta["first"], meta["last"])
            return data
        except (requests.RequestException, ValueError) as e:
            last_err = e
            log.warning("SGS %s tentativa %d/%d falhou: %s", s.code, i, attempts, e)
            time.sleep(2 * i)
    raise RuntimeError(f"Falha definitiva ao coletar SGS {s.code} ({s.key}): {last_err}")


# --------------------------------------------------------------------------- #
# Transformação (Silver)
# --------------------------------------------------------------------------- #
def to_monthly(raw: list[dict], s: Series) -> pd.Series:
    """JSON → série mensal (índice = 1º dia do mês), na unidade padrão."""
    df = pd.DataFrame(raw)
    df["data"] = pd.to_datetime(df["data"], format="%d/%m/%Y")
    df["valor"] = pd.to_numeric(df["valor"], errors="coerce") * s.scale
    df = df.dropna(subset=["valor"]).drop_duplicates("data", keep="last").sort_values("data")
    df["mes"] = df["data"].dt.to_period("M").dt.to_timestamp()
    # Séries diárias (Selic Meta) são reduzidas ao último valor do mês.
    out = df.groupby("mes")["valor"].agg(s.how)
    # Grade mensal contínua até o último mês com dado disponível NESTA série.
    out = out.reindex(pd.date_range(out.index.min(), out.index.max(), freq="MS"))
    out.index.name = "data"
    out.name = s.key
    return out


# --------------------------------------------------------------------------- #
# Consolidação (Gold)
# --------------------------------------------------------------------------- #
def build_gold(m: pd.DataFrame) -> pd.DataFrame:
    df = m.copy()
    deps = ["dep_vista", "dep_poupanca", "dep_prazo"]
    df["depositos_totais"] = df[deps].sum(axis=1, min_count=3)

    # Índice acumulado do IPCA (base dez/2025 = 100), calculado desde jan/2021.
    raw_idx = (1 + df["ipca_mm"] / 100).cumprod()
    df["ipca_indice"] = raw_idx / raw_idx.loc[IPCA_BASE_MONTH] * 100
    df["ipca_12m"] = (raw_idx / raw_idx.shift(12) - 1) * 100   # recomputado (checagem)

    # Séries reais: R$ milhões de dez/2025 (nominal / (índice/100)).
    for c in deps + ["depositos_totais"]:
        df[f"{c}_real"] = df[c] / (df["ipca_indice"] / 100)

    # Variações interanuais (YoY, %), nominais e reais.
    for c in deps + ["depositos_totais", "depositos_totais_real", "pib_mensal", "ibc_br"]:
        df[f"{c}_yoy"] = df[c].pct_change(12) * 100
    # PIB acumulado em 12 meses (soma móvel, R$ milhões correntes).
    df["pib_12m"] = df["pib_mensal"].rolling(12, min_periods=12).sum()
    df["depositos_pib_12m_pct"] = df["depositos_totais"] / df["pib_12m"] * 100
    # Juro real ex-post (Selic efetiva a.a. vs IPCA 12m).
    df["juro_real_ex_post"] = ((1 + df["selic_efetiva_aa"] / 100) / (1 + df["ipca_12m_bcb"] / 100) - 1) * 100

    df.index.name = "data"
    gold = df.loc[GOLD_START:GOLD_END].copy()   # entrega oficial (travada)
    live = df.loc[GOLD_START:].copy()           # fluxo contínuo (até o último mês disponível)
    return gold, live


# --------------------------------------------------------------------------- #
# Orquestração
# --------------------------------------------------------------------------- #
def main() -> int:
    for d in (BRONZE, SILVER, GOLD):
        d.mkdir(parents=True, exist_ok=True)
    session = make_session()
    monthly, report, issues = {}, [], []
    series_errors: dict[str, str | None] = {}

    for s in SERIES:
        try:
            raw = fetch_sgs(session, s)
            ser = to_monthly(raw, s)
            monthly[s.key] = ser
            ser.reset_index().to_parquet(SILVER / f"{s.key}.parquet", index=False)
            series_errors[s.key] = None
            first_api, last_api = raw[0]["data"], raw[-1]["data"]
        except Exception as exc:
            err_msg = str(exc)
            series_errors[s.key] = err_msg
            issues.append(f"{s.key}: falha na coleta ({err_msg}).")
            log.error("Erro ao processar %s (SGS %s): %s", s.key, s.code, err_msg)
            silver_file = SILVER / f"{s.key}.parquet"
            if silver_file.exists():
                cached = pd.read_parquet(silver_file)
                ser = cached.set_index(pd.to_datetime(cached["data"]))[s.key]
                monthly[s.key] = ser
                first_api = ser.index.min().strftime("%d/%m/%Y")
                last_api = f"{ser.index.max():%d/%m/%Y} (cache)"
            else:
                ser = pd.Series(dtype=float, name=s.key)
                monthly[s.key] = ser
                first_api, last_api = "-", "-"

        win = ser.loc[GOLD_START:GOLD_END] if not ser.empty else pd.Series(dtype=float)
        last_obs = ser.dropna().index.max() if ser.notna().any() else pd.NaT
        n_nulls = int(win.isna().sum()) if len(win) == 48 else 48 - int(win.notna().sum())
        report.append({
            "Série": s.name, "Código": f"SGS {s.code}", "Unidade original": s.unit,
            "Unid. padrão": s.std_unit,
            "Início (API)": first_api, "Fim (API)": last_api,
            "Nulos (jan22–dez25)": n_nulls,
        })
        if pd.isna(last_obs) or last_obs < GOLD_END:
            issues.append(f"{s.key}: última observação {last_obs} < dez/2025 (defasagem).")
        if n_nulls > 0:
            issues.append(f"{s.key}: {n_nulls} mês(es) nulo(s) na janela.")

    # DataFrame alinha séries de fins distintos pela união dos índices mensais.
    gold, live = build_gold(pd.DataFrame(monthly))

    # Validações de qualidade
    if len(gold) != 48:
        issues.append(f"Gold com {len(gold)} linhas (esperado 48).")
    diff = (gold["ipca_12m"] - gold["ipca_12m_bcb"]).abs().max()
    log.info("Checagem IPCA 12m (recomputado vs oficial): desvio máx = %.3f p.p.", diff)
    if diff > 0.1:
        issues.append(f"IPCA 12m recomputado diverge do oficial em até {diff:.2f} p.p.")

    out = gold.reset_index()
    out.to_parquet(GOLD / "base_fgc_consolidada.parquet", index=False)
    out.to_csv(GOLD / "base_fgc_consolidada.csv", index=False, encoding="utf-8-sig")
    log.info("Gold (oficial) salva: %d linhas x %d colunas", *out.shape)

    # Gold live + metadados enriquecidos de observabilidade e saúde dos dados.
    live.reset_index().to_parquet(GOLD / "base_fgc_live.parquet", index=False)

    now_utc = datetime.now(timezone.utc)
    now_brt = now_utc.astimezone(timezone(timedelta(hours=-3)))
    ref_period = pd.Period(now_brt.strftime("%Y-%m"), freq="M")
    if not live.empty:
        ref_period = max(ref_period, live.index.max().to_period("M"))

    series_meta: dict[str, dict] = {}
    for s in SERIES:
        v = monthly.get(s.key, pd.Series(dtype=float))
        v_live = v.loc[GOLD_START:].dropna() if not v.empty else pd.Series(dtype=float)
        n_rows_live = int(len(v_live))
        last_dt = v.dropna().index.max() if v.notna().any() else pd.NaT
        last_ym = last_dt.strftime("%Y-%m") if pd.notna(last_dt) else None
        err = series_errors.get(s.key)

        if err is not None or last_ym is None or n_rows_live == 0:
            status = "erro"
        else:
            lag_months = (ref_period - pd.Period(last_ym, freq="M")).n
            status = "defasada" if lag_months > 1 else "ok"

        series_meta[s.key] = {
            "name": s.name,
            "sgs_code": s.code,
            "last_available": last_ym,
            "status": status,
            "last_error": err,
            "n_rows_live": n_rows_live,
        }

    has_error = any(info["status"] == "erro" for info in series_meta.values()) or bool(issues)
    health_summary = "Atenção" if has_error else "Saudável"

    meta = {
        "updated_at_utc": now_utc.isoformat(timespec="seconds"),
        "updated_at_brt": now_brt.strftime("%d/%m/%Y %H:%M:%S BRT"),
        "health_summary": health_summary,
        "live_range": [f"{live.index.min():%Y-%m}", f"{live.index.max():%Y-%m}"],
        "last_available": {k: info["last_available"] for k, info in series_meta.items()},
        "series": series_meta,
    }
    (GOLD / "metadata_atualizacao.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    log.info("Gold live salva: %d linhas (%s → %s) | Saúde: %s",
             len(live), *meta["live_range"], health_summary)

    pd.set_option("display.width", 250, "display.max_columns", 50, "display.max_colwidth", 55)
    print("\n=== SÉRIES COLETADAS ===")
    print(pd.DataFrame(report).to_string(index=False))
    print("\n=== GOLD – 5 primeiras linhas ===")
    print(gold.head().T.round(2).to_string())
    print("\n=== GOLD – 5 últimas linhas ===")
    print(gold.tail().T.round(2).to_string())
    print("\n=== PROBLEMAS / DEFASAGENS ===")
    print("\n".join(f"- {i}" for i in issues) if issues else "Nenhum problema detectado.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

