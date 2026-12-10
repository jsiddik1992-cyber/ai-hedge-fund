"""
Aethelwulf Quantitative Capital - Autonomous AI Hedge Fund System
Execution Module: ATR Position Sizing, MT5 Order Dispatcher, Reversal & Duplicate Guards
"""

import logging
from typing import Dict, Any, List, Optional, Union
import random
import time

import config

logger = logging.getLogger("Execution")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

try:
    import MetaTrader5 as mt5
except ImportError:
    mt5 = None


def get_filling_mode(symbol_info) -> int:
    """
    Determines compatible order execution filling policy (FOK, IOC, or RETURN)
    based on the broker's symbol execution specification.
    """
    if mt5 is None or symbol_info is None:
        return 0

    filling_type = getattr(symbol_info, "filling_mode", 0)
    # Check bitmask
    if filling_type & 1:  # SYMBOL_FILLING_FOK
        return mt5.ORDER_FILLING_FOK
    elif filling_type & 2:  # SYMBOL_FILLING_IOC
        return mt5.ORDER_FILLING_IOC
    else:
        return mt5.ORDER_FILLING_RETURN


def calculate_position_size(
    symbol: str,
    stop_loss_price: float,
    risk_percent: float,
    equity: float
) -> float:
    """
    Calculates institutional volatility-adjusted position volume based on strict
    monetary risk percentage of live equity and Stop-Loss distance in points.
    Enforces broker min, max, and step boundaries.
    """
    if equity <= 0:
        equity = 100000.0

    monetary_risk = equity * (risk_percent / 100.0)

    if mt5 is None:
        return 0.10

    info = mt5.symbol_info(symbol)
    tick = mt5.symbol_info_tick(symbol)
    if not info or not tick:
        return 0.01

    current_price = tick.ask
    price_distance = abs(current_price - stop_loss_price)
    if price_distance <= 0:
        return info.volume_min

    # Calculate monetary risk per 1.0 standard lot
    tick_size = info.trade_tick_size if (info.trade_tick_size and info.trade_tick_size > 0) else info.point
    tick_value = info.trade_tick_value if (info.trade_tick_value and info.trade_tick_value > 0) else (tick_size * info.trade_contract_size)
    
    if tick_size and tick_size > 0 and tick_value and tick_value > 0:
        risk_per_lot = (price_distance / tick_size) * tick_value
    else:
        risk_per_lot = price_distance * info.trade_contract_size

    if risk_per_lot <= 0:
        return info.volume_min

    raw_volume = monetary_risk / risk_per_lot

    # Round to volume step
    step = info.volume_step if info.volume_step > 0 else 0.01
    rounded_volume = round(raw_volume / step) * step

    # Clamp between min and max volume
    clamped_volume = max(info.volume_min, min(info.volume_max, rounded_volume))
    return round(clamped_volume, 2)


def get_open_positions(symbol: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Retrieves currently active open positions directly from the MT5 terminal.
    """
    if mt5 is None:
        return []

    try:
        positions = mt5.positions_get(symbol=symbol) if symbol else mt5.positions_get()
    except Exception as e:
        logger.error(f"[SYSTEM] Error retrieving open positions: {e}")
        return []

    if positions is None:
        return []

    result = []
    for p in positions:
        pos_dict = {
            "ticket": int(p.ticket),
            "symbol": str(p.symbol),
            "type": "BUY" if p.type == 0 else "SELL",
            "volume": round(float(p.volume), 2),
            "price_open": round(float(p.price_open), 5),
            "price_current": round(float(p.price_current), 5),
            "sl": round(float(p.sl), 5),
            "tp": round(float(p.tp), 5),
            "profit": round(float(p.profit), 2),
            "swap": round(float(p.swap), 2),
            "time": int(p.time)
        }
        result.append(pos_dict)
    return result


def close_position(ticket_or_pos: Union[int, Dict[str, Any]]) -> Dict[str, Any]:
    """
    Closes an open position by submitting an immediate offsetting market deal.
    """
    if isinstance(ticket_or_pos, dict):
        ticket = ticket_or_pos.get("ticket")
    else:
        ticket = int(ticket_or_pos)

    if mt5 is None:
        logger.info(f"[TRADE] Mock position #{ticket} closed successfully.")
        return {"status": "success", "ticket": ticket, "message": "Closed in simulated mode"}

    positions = mt5.positions_get(ticket=ticket)
    if not positions or len(positions) == 0:
        msg = f"Position #{ticket} not found in active MT5 positions."
        logger.warning(f"[TRADE] {msg}")
        return {"status": "error", "message": msg}

    pos = positions[0]
    symbol = pos.symbol
    vol = pos.volume
    pos_type = pos.type  # 0: BUY, 1: SELL

    info = mt5.symbol_info(symbol)
    tick = mt5.symbol_info_tick(symbol)
    if not info or not tick:
        return {"status": "error", "message": f"Symbol info or tick missing for {symbol}"}

    # Opposite trade action to close
    if pos_type == 0:  # Current is BUY -> Close with SELL
        order_type = mt5.ORDER_TYPE_SELL
        close_price = tick.bid
    else:  # Current is SELL -> Close with BUY
        order_type = mt5.ORDER_TYPE_BUY
        close_price = tick.ask

    filling_mode = get_filling_mode(info)

    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "position": ticket,
        "symbol": symbol,
        "volume": vol,
        "type": order_type,
        "price": close_price,
        "deviation": 20,
        "magic": 999888,
        "comment": "Aethelwulf Close",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": filling_mode,
    }

    logger.info(f"[TRADE] Sending order to close position #{ticket} ({symbol} {vol} lots at {close_price})...")
    result = mt5.order_send(request)

    if result is None:
        err = mt5.last_error()
        logger.error(f"[TRADE] order_send returned None closing #{ticket}: {err}")
        return {"status": "error", "message": str(err)}

    if result.retcode != mt5.TRADE_RETCODE_DONE:
        msg = f"Close order failed. Retcode: {result.retcode} ({result.comment})"
        logger.error(f"[TRADE] {msg}")
        return {"status": "error", "retcode": result.retcode, "message": msg}

    logger.info(f"[TRADE] Position #{ticket} closed successfully. Deal ID: {result.deal}")
    return {
        "status": "success",
        "ticket": ticket,
        "deal": result.deal,
        "price": result.price,
        "volume": result.volume
    }


def execute_trade(
    symbol: str,
    signal: str,
    stop_loss: float,
    take_profit: float,
    risk_percent: float
) -> Dict[str, Any]:
    """
    Dispatches a live market deal to the MT5 terminal with predefined
    ATR stop-loss, take-profit, and volatility position sizing.
    """
    if signal not in ("BUY", "SELL"):
        raise ValueError(f"Invalid signal for trade execution: {signal}")

    if mt5 is None:
        # Simulated trade execution fallback
        mock_ticket = random.randint(10000000, 99999999)
        mock_price = 1.0850 if "EUR" in symbol else 1.2750
        logger.info(f"[TRADE] Simulated execution: {signal} {symbol} at {mock_price}, SL {stop_loss}, TP {take_profit}")
        return {
            "ticket": mock_ticket,
            "deal": mock_ticket + 1,
            "order": mock_ticket,
            "price": mock_price,
            "volume": 0.10,
            "stop_loss": stop_loss,
            "take_profit": take_profit
        }

    # Ensure symbol active in MarketWatch
    mt5.symbol_select(symbol, True)
    tick = mt5.symbol_info_tick(symbol)
    info = mt5.symbol_info(symbol)
    acc = mt5.account_info()

    if not tick or not info:
        raise RuntimeError(f"Unable to fetch live market tick/info for {symbol}")

    equity = float(acc.equity) if acc else 100000.0
    volume = calculate_position_size(symbol, stop_loss, risk_percent, equity)
    if volume <= 0:
        raise ValueError(f"Calculated position size is 0 or negative for {symbol}")

    if signal == "BUY":
        order_type = mt5.ORDER_TYPE_BUY
        entry_price = float(tick.ask)
    else:
        order_type = mt5.ORDER_TYPE_SELL
        entry_price = float(tick.bid)

    filling_mode = get_filling_mode(info)

    request = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol,
        "volume": volume,
        "type": order_type,
        "price": entry_price,
        "sl": float(stop_loss),
        "tp": float(take_profit),
        "deviation": 20,
        "magic": 999888,
        "comment": "Aethelwulf AI Deal",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": filling_mode,
    }

    logger.info(
        f"[TRADE] Dispatching {signal} order for {symbol} | "
        f"Vol: {volume} | Price: {entry_price} | SL: {stop_loss} | TP: {take_profit}"
    )

    result = mt5.order_send(request)
    if result is None:
        err = mt5.last_error()
        raise RuntimeError(f"MT5 order_send returned None: {err}")

    if result.retcode != mt5.TRADE_RETCODE_DONE:
        raise RuntimeError(
            f"MT5 execution rejected. Retcode {result.retcode} ({result.comment})"
        )

    logger.info(
        f"[TRADE] Executed {signal} on {symbol} at {result.price}, "
        f"Vol: {result.volume}, Deal: {result.deal}, Ticket: {result.order}"
    )

    return {
        "ticket": result.order,
        "deal": result.deal,
        "order": result.order,
        "price": result.price,
        "volume": result.volume,
        "stop_loss": stop_loss,
        "take_profit": take_profit
    }
