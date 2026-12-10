"""
Aethelwulf Quantitative Capital - Autonomous AI Hedge Fund System
Configuration Module
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Base Paths
BASE_DIR = Path(__file__).resolve().parent
ENV_FILE = BASE_DIR / ".env"

# Load environment variables if .env exists
if ENV_FILE.exists():
    load_dotenv(dotenv_path=ENV_FILE)
else:
    load_dotenv()

# MetaTrader 5 Timeframe Constants
try:
    import MetaTrader5 as mt5
    TIMEFRAME_H1 = mt5.TIMEFRAME_H1
    TIMEFRAME_D1 = mt5.TIMEFRAME_D1
except (ImportError, AttributeError):
    mt5 = None
    TIMEFRAME_H1 = 16385
    TIMEFRAME_D1 = 16408

TIMEFRAMES = {
    "H1": TIMEFRAME_H1,
    "D1": TIMEFRAME_D1
}

# AI Engine Configuration (NVIDIA API)
NVIDIA_API_KEY: str = os.getenv("NVIDIA_API_KEY", "").strip()
NVIDIA_MODEL: str = os.getenv(
    "NVIDIA_MODEL",
    "nvidia/llama-3.1-nemotron-70b-instruct"
).strip()
REQUIRE_AUTH: bool = os.getenv("REQUIRE_AUTH", "false").strip().lower() in {
    "1", "true", "yes", "on"
}
APP_USERNAME: str = os.getenv("APP_USERNAME", "").strip()
APP_PASSWORD: str = os.getenv("APP_PASSWORD", "")
TRADING_ENABLED: bool = os.getenv("TRADING_ENABLED", "true").strip().lower() in {
    "1", "true", "yes", "on"
}

# MetaTrader 5 Configuration
import re
_raw_login = os.getenv("MT5_LOGIN", "0").strip()
_digits = re.sub(r"\D", "", _raw_login)
try:
    MT5_LOGIN: int = int(_digits) if _digits else 0
except ValueError:
    MT5_LOGIN = 0

MT5_PASSWORD: str = os.getenv("MT5_PASSWORD", "").strip()
MT5_SERVER: str = os.getenv("MT5_SERVER", "").strip()
MT5_PATH: str | None = os.getenv("MT5_PATH", "").strip() or None

# Risk Framework Parameters
DEFAULT_RISK_PERCENT: float = float(os.getenv("DEFAULT_RISK_PERCENT", "1.0"))
SCAN_INTERVAL_SECONDS: int = int(os.getenv("SCAN_INTERVAL_SECONDS", "30"))
CONFIDENCE_THRESHOLD: int = int(os.getenv("CONFIDENCE_THRESHOLD", "65"))

# Multi-Asset Universe
_raw_symbols = os.getenv(
    "SYMBOLS",
    "EURUSDm,GBPUSDm,USDJPYm,USDCHFm,USDCADm,AUDUSDm,NZDUSDm,BTCUSDm,XAUUSDm"
)
SYMBOLS: list[str] = [s.strip() for s in _raw_symbols.split(",") if s.strip()]

# Quantitative Technical Indicator Settings
EMA_PERIOD: int = 200
RSI_PERIOD: int = 14
ATR_PERIOD: int = 14
VOL_MA_PERIOD: int = 20

# Self-Learning Quantitative Auditor Loop Parameters
AUDIT_TRADE_THRESHOLD: int = int(os.getenv("AUDIT_TRADE_THRESHOLD", "10"))
AUDIT_COOLDOWN_HOURS: int = int(os.getenv("AUDIT_COOLDOWN_HOURS", "12"))

# Persistence File Paths
MEMORY_FILE: Path = BASE_DIR / "memory.json"
RULES_FILE: Path = BASE_DIR / "new_rules.json"
