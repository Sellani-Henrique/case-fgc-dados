# Case Técnico FGC — Pesquisa, Modelagem e Dados

![Python 3.12](https://img.shields.io/badge/Python-3.12-0F1D40?logo=python&logoColor=white)
[![Streamlit](https://img.shields.io/badge/Dashboard-Streamlit-D61F69?logo=streamlit&logoColor=white)](https://case-fgc-henrique-sellani.streamlit.app)
[![ETL Semanal](https://img.shields.io/badge/CI%2FCD-GitHub%20Actions-1E6091?logo=githubactions&logoColor=white)](https://github.com/Sellani-Henrique/case-fgc-dados/actions)
![Status](https://img.shields.io/badge/Pipeline-Saud%C3%A1vel-16A34A)
![License](https://img.shields.io/badge/Finalidade-Case%20T%C3%A9cnico%20FGC-64748B)

> **Links de Produção:**
> - **Dashboard Interativo (Streamlit Cloud):** https://case-fgc-henrique-sellani.streamlit.app
> - **Repositório Oficial (GitHub):** https://github.com/Sellani-Henrique/case-fgc-dados
> - **Relatório Executivo (PDF):** [`reports/Case_FGC_Henrique_Sellani.pdf`](reports/Case_FGC_Henrique_Sellani.pdf)

Pipeline 100% automatizado de engenharia de dados, painel analítico interativo e geração programática de relatório executivo (PDF) para monitoramento dos **depósitos bancários no Brasil** (à vista, poupança e a prazo) e de seus condicionantes macroeconômicos (**PIB mensal, IBC-Br, Selic, IPCA e Desocupação**) via API oficial do **Banco Central do Brasil (SGS)**.

---

## 1. Arquitetura Medalhão & Fluxo Ponta a Ponta

```mermaid
flowchart LR
    API["API Oficial BCB / SGS<br/>(10 Séries · Retry HTTP)"] --> B["Camada Bronze<br/>data/bronze/*.json<br/>Payload bruto + Metadados"]
    B --> S["Camada Silver<br/>data/silver/*.parquet<br/>Padronização mensal & escala"]
    S --> G["Camada Gold<br/>data/gold/*.parquet + .csv<br/>Deflator IPCA · YoY · Observabilidade"]
    G --> ST["Dashboard Streamlit<br/>KPIs · Saúde dos Dados · Hub"]
    G --> RP["Relatório Executivo PDF<br/>Kaleido PNGs + Playwright"]
```

### Estrutura do Repositório

```text
case-fgc-dados/
├── data/
│   ├── bronze/   # Respostas brutas da API SGS em JSON + metadados de coleta (URL, timestamp, linhas)
│   ├── silver/   # Séries individuais limpas, padronizadas em frequência mensal (.parquet)
│   └── gold/     # Bases consolidadas + indicadores derivados (YoY, deflacionamento IPCA, juro real)
│       ├── base_fgc_consolidada.parquet / .csv   # Recorte oficial do Case (jan/2022 – dez/2025, 48 meses)
│       ├── base_fgc_live.parquet                 # Base contínua atualizada até o último mês disponível
│       └── metadata_atualizacao.json             # Saúde do pipeline, timestamp BRT e status por série
├── src/
│   ├── etl_pipeline.py    # Coleta com retry HTTP, fallback Silver, deflacionamento e observabilidade
│   ├── charts.py          # Visualizações Plotly 100% PT-BR na paleta institucional FGC
│   ├── export_charts.py   # Exportação de figuras estáticas em alta resolução (PNG, 2200x1100 px)
│   └── build_report.py    # Geração automatizada do Relatório Executivo (HTML/CSS → PDF via Playwright)
├── app/
│   └── streamlit_app.py   # Dashboard com menu '⋮ Saúde dos Dados', Central de Downloads e Leitura Rápida
├── reports/
│   ├── figures/                       # 5 gráficos PNG em alta resolução (PT-BR)
│   ├── relatorio_fgc.html             # Código-fonte renderizado do relatório
│   └── Case_FGC_Henrique_Sellani.pdf  # Relatório Executivo final paginado (A4)
└── .github/workflows/
    └── update_data.yml    # Automação semanal via GitHub Actions (segundas às 08h00 BRT + manual)
```

### Séries Coletadas (BCB/SGS)

| Coluna | Série | Código SGS | Unidade Original | Unidade na Base Gold |
|---|---|---|---|---|
| `dep_vista` | Depósitos à vista (saldo fim de período) | 27790 | R$ mil | R$ milhões |
| `dep_poupanca` | Depósitos de poupança (SBPE + rural, saldo) | 7836 | R$ milhões | R$ milhões |
| `dep_prazo` | Depósitos a prazo (saldo fim de período) | 27805 | R$ mil | R$ milhões |
| `pib_mensal` | PIB mensal (valores correntes) | 4380 | R$ milhões | R$ milhões |
| `ibc_br` | IBC-Br (índice, com ajuste sazonal; 2002=100) | 24364 | índice | índice |
| `selic_meta` | Taxa Selic Meta (fim de mês) | 432 | % a.a. (diária) | % a.a. |
| `selic_efetiva_aa` | Taxa Selic acumulada no mês anualizada (base 252) | 4189 | % a.a. | % a.a. |
| `ipca_mm` | IPCA — variação mensal | 433 | % a.m. | % a.m. |
| `ipca_12m_bcb` | IPCA — acumulado em 12 meses | 13522 | % (12m) | % (12m) |
| `desemprego` | Taxa de desocupação PNAD Contínua (trim. móvel) | 24369 | % | % |

* **Janela de coleta:** inicia em **jan/2021** (buffer de 12 meses) para cálculo exato de variações interanuais (`_yoy`) e do PIB acumulado em 12 meses (`pib_12m`) desde **jan/2022**, sem perda de observações.
* **Deflacionamento:** todas as séries de depósitos possuem versões reais a preços constantes de **dez/2025** (`_real`), obtidas via índice encadeado do IPCA (`ipca_indice`, base `dez/2025 = 100`).

---

## 2. Como Executar Localmente

### Instalação do Ambiente
```powershell
uv venv .venv --python 3.12
uv pip install -r requirements.txt --python .venv\Scripts\python.exe
```

### 1) Executar o Pipeline ETL (Bronze → Silver → Gold + Observabilidade)
```powershell
.venv\Scripts\python.exe src\etl_pipeline.py
```

### 2) Exportar os Gráficos em Alta Resolução e Gerar o Relatório PDF
```powershell
.venv\Scripts\python.exe src\export_charts.py
.venv\Scripts\python.exe src\build_report.py
```

### 3) Iniciar o Dashboard Interativo (Streamlit)
```powershell
.venv\Scripts\streamlit.exe run app\streamlit_app.py
```

O painel oferece:
* **Menu `⋮ Saúde dos Dados` (cabeçalho):** badge de integridade do pipeline, horário da última execução em BRT e status individual de atualização/defasagem de calendário por série.
* **Central de Downloads (sidebar):** exportação imediata em **CSV** e **Parquet** (respeitando a base ativa — Oficial `2022–2025` ou Contínua Live até `2026`), além do **Relatório Executivo em PDF**.
* **Cards Executivos & Leitura Rápida:** síntese interpretativa logo abaixo de cada visualização principal.

---

## 3. Fluxo Contínuo Automatizado (GitHub Actions)

O workflow [`.github/workflows/update_data.yml`](.github/workflows/update_data.yml) mantém a base atualizada sem intervenção manual:

1. **Agendamento Semanal e Execução Manual:** roda toda segunda-feira às **08h00 BRT** (`cron: '0 11 * * 1'`) ou sob demanda via `workflow_dispatch`.
2. **Resiliência e Reprocessamento Integral:** consulta o SGS com `Retry` exponencial, reprocessa toda a janela histórica (capturando eventuais revisões retroativas do BCB/IBGE) e registra o diagnóstico de saúde em `data/gold/metadata_atualizacao.json`.
3. **Commit Condicional (`[skip ci]`):** verifica `git diff --staged --quiet data/gold/` e só realiza `git commit` e `git push` quando há novos dados ou revisões, acionando a atualização automática no Streamlit Community Cloud.
