"""
Exportação dos 5 gráficos estáticos em alta resolução (.png) para o relatório em PDF.
Lê `data/gold/base_fgc_consolidada.parquet` e salva em `reports/figures/`.

Uso:  python src/export_charts.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import charts  # noqa: E402

GOLD_FILE = ROOT / "data" / "gold" / "base_fgc_consolidada.parquet"
OUT_DIR = ROOT / "reports" / "figures"

FIGURES = [
    ("01_depositos_nominal_vs_real.png", lambda df: charts.fig_depositos_nominal_real(df)),
    ("02_composicao_depositos.png", lambda df: charts.fig_composicao(df, real=False)),
    ("03_depositos_reais_vs_juros.png", lambda df: charts.fig_depositos_vs_juros(df)),
    ("04_painel_macro_2x2.png", lambda df: charts.fig_painel_macro(df)),
    ("05_matriz_correlacao.png", lambda df: charts.fig_correlacao(df)),
]


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.read_parquet(GOLD_FILE)
    df["data"] = pd.to_datetime(df["data"])

    for fname, builder in FIGURES:
        fig = builder(df)
        out_path = OUT_DIR / fname
        fig.write_image(str(out_path), width=1100, height=550, scale=2)
        kb = out_path.stat().st_size / 1024
        print(f"OK  {fname:36s} ({kb:7.1f} KB)")

    return 0


if __name__ == "__main__":
    sys.exit(main())
