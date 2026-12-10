"""
Aethelwulf Quantitative Capital - Autonomous AI Hedge Fund System
Data Engine Module: Market Watch, MT5 Ingestion, Multi-Timeframe Feature Pipeline
"""

import logging
from typing import Dict, Any, List, Optional
import numpy as np
import pandas as pd

import config

logger = logging.getLogger("DataEngine")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

try:
    import MetaTrader5 as mt5
except ImportError:
    mt5 = None
    logger.warning("[SYSTEM] MetaTrader5 package is not available in this environment.")


def initialize_mt5() -> bool:
    """
    Initializes connection to the MetaTrader 5 terminal and authenticates
    with institutional broker credentials.
    """
    if mt5 is None:
        logger.error("[SYSTEM] MetaTrader5 library is not installed.")
        return False

    terminal_path = config.MT5_PATH
    if not terminal_path:
        default_paths = [
            r"C:\Program Files\MetaTrader 5\terminal64.exe",
            r"C:\Program Files (x86)\MetaTrader 5\terminal64.exe"
        ]
        for p in default_paths:
            import os
            if os.path.exists(p):
                terminal_path = p
                break

    init_params = {"timeout": 15000}
    if terminal_path:
        init_params["path"] = terminal_path

    # Pass broker credentials directly to initialize for instantaneous session binding
    if config.MT5_LOGIN and config.MT5_PASSWORD and config.MT5_SERVER:
        init_params["login"] = int(config.MT5_LOGIN)
        init_params["password"] = config.MT5_PASSWORD
        init_params["server"] = config.MT5_SERVER

    logger.info(f"[SYSTEM] Initializing MetaTrader 5 terminal (path: {terminal_path or 'auto'})...")
    connected = mt5.initialize(**init_params)
    
    if not connected:
        # Fallback to plain initialize without credentials then separate login
        err = mt5.last_error()
        logger.warning(f"[SYSTEM] Direct credential init returned {err}. Attempting fallback initialize...")
        connected = mt5.initialize(path=terminal_path, timeout=15000) if terminal_path else mt5.initialize(timeout=15000)
        if not connected:
            logger.error(f"[SYSTEM] MT5 initialization failed: {mt5.last_error()}")
            return False

        if config.MT5_LOGIN and config.MT5_PASSWORD and config.MT5_SERVER:
            logger.info(f"[SYSTEM] Authenticating account {config.MT5_LOGIN} on server '{config.MT5_SERVER}'...")
            authorized = mt5.login(
                login=int(config.MT5_LOGIN),
                password=config.MT5_PASSWORD,
                server=config.MT5_SERVER
            )
            if not authorized:
                err = mt5.last_error()
                logger.error(f"[SYSTEM] MT5 Broker Login Failed: {err}")
                return False

    terminal_info = mt5.terminal_info()
    if terminal_info:
        logger.info(
            f"[SYSTEM] MT5 Terminal Connected: {terminal_info.name} "
            f"Build {terminal_info.build} (Path: {terminal_info.path})"
        )

    acc_info = mt5.account_info()
    if acc_info:
        logger.info(
            f"[SYSTEM] Authenticated: Account #{acc_info.login} ({acc_info.name}) | "
            f"Server: {acc_info.server} | Balance: ${acc_info.balance:,.2f} | Equity: ${acc_info.equity:,.2f}"
        )
    return True

    acc_info = mt5.account_info()
    if acc_info:
        logger.info(
            f"[SYSTEM] Account #{acc_info.login} ({acc_info.name}) | "
            f"Currency: {acc_info.currency} | Leverage: 1:{acc_info.leverage} | "
            f"Balance: ${acc_info.balance:,.2f} | Equity: ${acc_info.equity:,.2f}"
        )
    return True


def calculate_indicators(df: pd.DataFrame) -> Dict[str, Any]:
    """
    Calculates technical indicators for quantitative feature extraction:
      - 200 EMA (Exponential Moving Average on Close)
      - 14 RSI (Relative Strength Index with Wilder's Smoothing)
      - 14 ATR (Average True Range)
      - Relative Volume (Current Tick Volume / 20-period Moving Average)
      - Recent 10-bar price trend and structural swing points
    """
    if df.empty or len(df) < 20:
        return {
            "ema_200": None,
            "rsi_14": 50.0,
            "atr_14": 0.0010,
            "relative_volume": 1.0,
            "close": 0.0,
            "structure": {}
        }

    df = df.copy()

    # 1. EMA 200 (if insufficient bars, use available length)
    span_ema = min(config.EMA_PERIOD, len(df))
    df["ema_200"] = df["close"].ewm(span=span_ema, adjust=False).mean()

    # 2. RSI 14 (Wilder's exponential smoothing)
    delta = df["close"].diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    
    alpha_rsi = 1.0 / config.RSI_PERIOD
    avg_gain = gain.ewm(alpha=alpha_rsi, adjust=False).mean()
    avg_loss = loss.ewm(alpha=alpha_rsi, adjust=False).mean()

    # Avoid zero division
    rs = np.where(avg_loss == 0, 100.0, avg_gain / (avg_loss + 1e-10))
    df["rsi_14"] = 100.0 - (100.0 / (1.0 + rs))

    # 3. ATR 14 (True Range max(H-L, |H-prevC|, |L-prevC|))
    prev_close = df["close"].shift(1)
    tr1 = df["high"] - df["low"]
    tr2 = (df["high"] - prev_close).abs()
    tr3 = (df["low"] - prev_close).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

    alpha_atr = 1.0 / config.ATR_PERIOD
    df["atr_14"] = tr.ewm(alpha=alpha_atr, adjust=False).mean()

    # 4. Relative Volume (Tick Volume / 20-period MA)
    vol_col = "tick_volume" if "tick_volume" in df.columns else "real_volume"
    vol_ma = df[vol_col].rolling(window=config.VOL_MA_PERIOD, min_periods=1).mean()
    df["relative_volume"] = np.where(vol_ma > 0, df[vol_col] / vol_ma, 1.0)

    latest = df.iloc[-1]
    recent_10 = df.tail(10)

    structure = {
        "recent_closes": [round(float(c), 5) for c in recent_10["close"].tolist()],
        "swing_high": round(float(recent_10["high"].max()), 5),
        "swing_low": round(float(recent_10["low"].min()), 5),
        "trend_10bar": "BULLISH" if recent_10["close"].iloc[-1] >= recent_10["close"].iloc[0] else "BEARISH",
        "distance_to_ema": round(float(latest["close"] - latest["ema_200"]), 5)
    }

    return {
        "close": round(float(latest["close"]), 5),
        "ema_200": round(float(latest["ema_200"]), 5),
        "rsi_14": round(float(latest["rsi_14"]), 2),
        "atr_14": round(float(latest["atr_14"]), 5),
        "relative_volume": round(float(latest["relative_volume"]), 2),
        "structure": structure
    }


def resolve_broker_symbol(symbol: str) -> Optional[str]:
    """
    Intelligently resolves broker symbol naming conventions:
    Detects if the broker uses standard (EURUSD), suffix (EURUSDm, EURUSD.r),
    or prefix formatting.
    """
    if mt5 is None:
        return symbol

    # Test direct symbol
    if mt5.symbol_info(symbol) is not None:
        return symbol

    # Common variations
    candidates = []
    if symbol.endswith("m"):
        candidates.append(symbol[:-1])
    else:
        candidates.append(symbol + "m")
    
    candidates.extend([
        symbol + ".r", symbol + ".raw", symbol + ".pro",
        symbol.replace("m", ""), symbol.upper()
    ])

    for cand in candidates:
        if mt5.symbol_info(cand) is not None:
            logger.info(f"[SYSTEM] Auto-resolved symbol '{symbol}' -> Broker Symbol '{cand}'")
            return cand

    return None


def fetch_multi_timeframe_data(symbol: str) -> Optional[Dict[str, Any]]:
    """
    Ensures symbol is active in MarketWatch, retrieves current bid/ask/spread,
    fetches 250 H1 bars and 250 Daily bars, computes indicator pipelines,
    and returns comprehensive institutional feature state.
    """
    if mt5 is None:
        return _get_mock_market_data(symbol)

    resolved_symbol = resolve_broker_symbol(symbol)
    if not resolved_symbol:
        logger.error(f"[SYSTEM] Symbol '{symbol}' not recognized by broker.")
        return None

    symbol = resolved_symbol

    # 1. Enable symbol in Market Watch
    if not mt5.symbol_select(symbol, True):
        logger.warning(f"[SYSTEM] Could not select symbol '{symbol}' in Market Watch.")
        sym_info = mt5.symbol_info(symbol)
        if sym_info is None:
            logger.error(f"[SYSTEM] Symbol '{symbol}' not recognized by broker.")
            return None
            logger.error(f"[SYSTEM] Symbol '{symbol}' not recognized by broker.")
            return None

    # 2. Live Tick & Symbol Specifications
    tick = mt5.symbol_info_tick(symbol)
    info = mt5.symbol_info(symbol)
    if not tick or not info:
        logger.warning(f"[SYSTEM] Failed to acquire tick/spec for {symbol}.")
        return None

    bid = float(tick.bid)
    ask = float(tick.ask)
    point = float(info.point) if info.point else 0.00001
    spread_points = round((ask - bid) / point, 1)

    # 3. Fetch 250 H1 Rates
    h1_rates = mt5.copy_rates_from_pos(symbol, config.TIMEFRAMES["H1"], 0, 250)
    if h1_rates is None or len(h1_rates) == 0:
        logger.warning(f"[SYSTEM] No H1 rate data returned for {symbol}.")
        return None
    df_h1 = pd.DataFrame(h1_rates)
    h1_metrics = calculate_indicators(df_h1)

    # 4. Fetch 250 Daily Rates
    daily_rates = mt5.copy_rates_from_pos(symbol, config.TIMEFRAMES["D1"], 0, 250)
    if daily_rates is None or len(daily_rates) == 0:
        logger.warning(f"[SYSTEM] No Daily rate data returned for {symbol}.")
        return None
    df_daily = pd.DataFrame(daily_rates)
    daily_metrics = calculate_indicators(df_daily)

    # 5. Live Account Equity and Balance
    acc_info = mt5.account_info()
    equity = float(acc_info.equity) if acc_info else 100000.0
    balance = float(acc_info.balance) if acc_info else 100000.0

    return {
        "symbol": symbol,
        "bid": bid,
        "ask": ask,
        "spread_points": spread_points,
        "point": point,
        "digits": info.digits,
        "contract_size": info.trade_contract_size,
        "volume_min": info.volume_min,
        "volume_max": info.volume_max,
        "volume_step": info.volume_step,
        "equity": equity,
        "balance": balance,
        "h1_data": h1_metrics,
        "daily_data": daily_metrics
    }


def fetch_correlated_asset_prices(current_symbol: str, all_symbols: List[str]) -> Dict[str, Dict[str, float]]:
    """
    Fetches real-time bid and ask prices across the entire monitored asset universe
    to provide multi-asset correlation context to the AI decision core.
    """
    correlated_prices: Dict[str, Dict[str, float]] = {}
    if mt5 is None:
        for s in all_symbols:
            if s != current_symbol:
                correlated_prices[s] = {"bid": 1.0500, "ask": 1.0502}
        return correlated_prices

    for sym in all_symbols:
        if sym == current_symbol:
            continue
        tick = mt5.symbol_info_tick(sym)
        if tick:
            correlated_prices[sym] = {
                "bid": round(float(tick.bid), 5),
                "ask": round(float(tick.ask), 5)
            }
        else:
            # Try to select symbol in market watch
            mt5.symbol_select(sym, True)
            t = mt5.symbol_info_tick(sym)
            if t:
                correlated_prices[sym] = {
                    "bid": round(float(t.bid), 5),
                    "ask": round(float(t.ask), 5)
                }

    return correlated_prices


def _get_mock_market_data(symbol: str) -> Dict[str, Any]:
    """
    Fallback deterministic market data generator for environments where
    MT5 is not running or during dry-run architectural validation.
    """
    base_price = 1.0850 if "EUR" in symbol else 1.2750 if "GBP" in symbol else 152.50 if "JPY" in symbol else 2650.0 if "XAU" in symbol else 91000.0 if "BTC" in symbol else 1.0000
    atr_val = base_price * 0.006

    mock_h1 = {
        "close": base_price,
        "ema_200": round(base_price * 0.995, 5),
        "rsi_14": 56.4,
        "atr_14": round(atr_val, 5),
        "relative_volume": 1.25,
        "structure": {
            "recent_closes": [round(base_price * (1 + i * 0.0005), 5) for i in range(10)],
            "swing_high": round(base_price * 1.005, 5),
            "swing_low": round(base_price * 0.995, 5),
            "trend_10bar": "BULLISH",
            "distance_to_ema": round(base_price * 0.005, 5)
        }
    }

    mock_daily = {
        "close": base_price,
        "ema_200": round(base_price * 0.980, 5),
        "rsi_14": 58.1,
        "atr_14": round(atr_val * 2.2, 5),
        "relative_volume": 1.12,
        "structure": {
            "recent_closes": [round(base_price * (1 + i * 0.001), 5) for i in range(10)],
            "swing_high": round(base_price * 1.02, 5),
            "swing_low": round(base_price * 0.98, 5),
            "trend_10bar": "BULLISH",
            "distance_to_ema": round(base_price * 0.02, 5)
        }
    }

    return {
        "symbol": symbol,
        "bid": round(base_price, 5),
        "ask": round(base_price + (0.00015 if base_price < 10 else 0.5), 5),
        "spread_points": 1.5,
        "point": 0.00001 if base_price < 10 else 0.01,
        "digits": 5 if base_price < 10 else 2,
        "contract_size": 100000.0 if base_price < 10 else 1.0,
        "volume_min": 0.01,
        "volume_max": 100.0,
        "volume_step": 0.01,
        "equity": 100000.0,
        "balance": 100000.0,
        "h1_data": mock_h1,
        "daily_data": mock_daily
    }
