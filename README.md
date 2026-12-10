# Aethelwulf Quantitative Capital: 24/7 Autonomous AI Hedge Fund & Web Dashboard

An institutional-grade, 24/7 autonomous algorithmic hedge fund trading system and real-time operations dashboard built in Python using **FastAPI**, **MetaTrader 5 (MT5)**, and the **NVIDIA API** for AI-powered trade decisions and a closed-loop **Self-Learning Quantitative Auditor Loop**.

---

## 🏛 System Architecture Overview

```
                          ┌───────────────────────────┐
                          │   MetaTrader 5 Terminal   │
                          │   (Tick, OHLCV, Positions)│
                          └─────────────┬─────────────┘
                                        │
                                        ▼
                          ┌───────────────────────────┐
                          │   Multi-Timeframe Engine  │
                          │   (H1 & D1 EMA, RSI, ATR) │
                          └─────────────┬─────────────┘
                                        │
                                        ▼
   ┌────────────────────┐ ┌───────────────────────────┐
   │  Learned Rulebook  ├─►  NVIDIA AI Decision Core  │
   │  (new_rules.json)  │ │  (Strict Institutional)   │
   └─────────▲──────────┘ └─────────────┬─────────────┘
             │                          │
             │                          ▼
             │            ┌───────────────────────────┐
             │            │ Dynamic ATR Position Size │
             │            │ & Duplicate/Reversal Guard│
             │            └─────────────┬─────────────┘
             │                          │
             │                          ▼
             │            ┌───────────────────────────┐
             │            │ MT5 Deal History Ledger   │
             │            │ (Reconciled Trades Store) │
             │            └─────────────┬─────────────┘
             │                          │
             └──────────────────────────┴─────────────┐
                        Self-Learning Auditor Loop   │
                        (Empirical Loss Pattern AI)   │
```

### Key Modules:
1. **`data_engine.py`**: Multi-timeframe ingestion (H1 & D1), Wilder's RSI, 200 EMA, ATR(14), relative volume calculation, and multi-asset correlation matrices.
2. **`ai_brain.py`**: Institutional quantitative decision core powered by the NVIDIA API. Injects active learned auditor rules and enforces geometric ATR guardrails (1.5x ATR SL, 3.0x ATR TP) and confidence thresholds.
3. **`execution.py`**: Volatility-adjusted lot sizing calculated directly against account equity and price distance to SL. Handles order execution, filling policies (IOC/FOK/RETURN), and emergency liquidation.
4. **`memory_store.py`**: Real-time snapshot ledger recording all trade context, and automated deal history reconciler matching position tickets against closed deals.
5. **`auditor.py`**: Self-learning Chief Risk Officer loop that isolates losing trades, synthesizes empirical failure rules using NVIDIA AI, and persists them into `new_rules.json`.
6. **`main.py`**: FastAPI asynchronous server orchestrating the 24/7 background trading loop and powering the real-time API.
7. **`templates/index.html`**: Bloomberg-inspired dark terminal dashboard with live HTML5 canvas multi-asset neural topology, position tables, rulebook editor, and one-click liquidation.

---

## 🚀 Quick Start Guide

### 1. Prerequisites
- Python 3.10+ (64-bit required for MetaTrader 5 on Windows)
- MetaTrader 5 terminal installed and running

### 2. Environment Setup
Create a virtual environment and install the required dependencies:
```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-win.txt
```

### 3. Configuration
Copy `.env.example` to `.env` and fill in your credentials:
```bash
copy .env.example .env
```
For an existing setup, remove the old `GEMINI_API_KEY` and `GEMINI_MODEL` entries from `.env`, then set `NVIDIA_API_KEY` and `NVIDIA_MODEL` as shown in `.env.example`.
Key configuration parameters:
- `NVIDIA_API_KEY`: Your NVIDIA API key from the [NVIDIA API catalog](https://build.nvidia.com/).
- `NVIDIA_MODEL`: The NVIDIA-hosted model ID, for example `nvidia/llama-3.1-nemotron-70b-instruct`.
- `MT5_LOGIN`: Your MT5 broker account number.
- `MT5_PASSWORD`: Your MT5 password.
- `MT5_SERVER`: Your broker server (e.g., `Exness-MT5Trial7`).
- `DEFAULT_RISK_PERCENT`: Account risk per trade (e.g. `1.0` = 1.0%).
- `SCAN_INTERVAL_SECONDS`: Multi-asset scanner cycle interval (default: `30` seconds).
- `SYMBOLS`: Comma-separated list of symbols (e.g. `EURUSDm,GBPUSDm,USDJPYm,XAUUSDm,BTCUSDm`).

---

## 🖥 24/7 Autonomous Background Management

This system includes production-grade Windows management scripts that decouple the process from the terminal using Windows WMI (`Win32_Process`), ensuring it keeps running even after you log off or close the terminal:

- **Launch 24/7 Detached Process**:
  Double-click `start_background.bat` (or run `powershell -ExecutionPolicy Bypass -File start_background.ps1`).
- **Stop Server**:
  Double-click `stop_background.bat` (or run `powershell -ExecutionPolicy Bypass -File stop_background.ps1`).
- **Direct Foreground Run (Debug Mode)**:
  Run `run_server.bat` or `python main.py`.

---

## 🌐 Web Dashboard Access
Open your browser to:
```
http://localhost:8000
```
- **Live Account Equity & Balance**: Real-time MT5 account metrics.
- **Engine Control**: Start/Stop the autonomous scanner and change risk/interval on the fly.
- **Portfolio Exposure**: View open positions with floating P/L and manual liquidation buttons.
- **Self-Learning Desk**: Inspect active auditor rules and trigger manual on-demand audits.
- **Confirmed Fills Ledger**: Historical trade log with realized profit/loss and entry context.
- **Multi-Asset Neural Topology**: Canvas-rendered real-time asset correlation visualization.

---

## ☁️ Render: Protected Read-Only Dashboard

The included `render.yaml` provisions a paid, always-on Render web service and requires HTTP Basic authentication. Set the prompted `APP_USERNAME` and `APP_PASSWORD` secrets in Render; use a unique password. `/healthz` is the only unauthenticated route.

This deployment intentionally sets `TRADING_ENABLED=false`. The dashboard cannot start the engine, close trades, audit, or change broker accounts. Render's Linux runtime cannot connect to the Windows MetaTrader 5 terminal, so this hosted dashboard will not show live MT5 market/account data.

To deploy:
1. Create a **private** GitHub repository from this project directory (the folder containing this `README.md` and `render.yaml`) and push it. The included `.gitignore` excludes `.env`, broker accounts, trade memory, logs, and the local virtual environment; verify these files are not tracked before pushing.
2. In Render, choose **New → Blueprint**, connect the private repository, and apply `render.yaml`.
3. Supply the `APP_USERNAME` and `APP_PASSWORD` values when prompted. Keep them in Render's environment settings, not in GitHub.
4. Open the Render URL and sign in. Use the paid Starter plan in the Blueprint to avoid free-service spin-down; Render uptime still depends on platform availability.

For live MT5 trading, use a secured Windows VPS with the MT5 terminal rather than this Render service.
