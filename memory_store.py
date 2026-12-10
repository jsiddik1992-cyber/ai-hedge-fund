"""
Aethelwulf Quantitative Capital - Autonomous AI Hedge Fund System
Memory Store Module: Trade Ledger, Feature Snapshots, and MT5 Deal History Reconciler
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Any, Optional

import config

logger = logging.getLogger("MemoryStore")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

try:
    import MetaTrader5 as mt5
except ImportError:
    mt5 = None


def _get_memory_file_path() -> Path:
    return config.MEMORY_FILE


def load_trade_memory() -> List[Dict[str, Any]]:
    """
    Loads all recorded trade history and feature snapshots from memory.json.
    """
    mem_path = _get_memory_file_path()
    if not mem_path.exists():
        return []
    try:
        with open(mem_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, list):
                return data
            return []
    except Exception as e:
        logger.error(f"[SYSTEM] Error reading trade memory from {mem_path}: {e}")
        return []


def save_trade_memory(records: List[Dict[str, Any]]) -> bool:
    """
    Safely writes trade memory array to memory.json.
    """
    mem_path = _get_memory_file_path()
    try:
        # Atomic write via temp file
        temp_path = mem_path.with_suffix(".tmp")
        with open(temp_path, "w", encoding="utf-8") as f:
            json.dump(records, f, indent=2, default=str)
        temp_path.replace(mem_path)
        return True
    except Exception as e:
        logger.error(f"[SYSTEM] Error saving trade memory: {e}")
        return False


def append_trade_memory(record: Dict[str, Any]) -> bool:
    """
    Appends a new trade execution record with complete execution context,
    multi-timeframe indicators, and cross-asset correlation snapshot.
    """
    records = load_trade_memory()

    # Ensure required fields and timestamp
    if "recorded_at" not in record:
        record["recorded_at"] = datetime.now(timezone.utc).isoformat()
    if "status" not in record:
        record["status"] = "CONFIRMED"

    records.append(record)
    success = save_trade_memory(records)
    if success:
        logger.info(
            f"[SYSTEM] Appended trade #{record.get('ticket', record.get('order', 'N/A'))} "
            f"({record.get('symbol')} {record.get('signal')}) to memory ledger."
        )
    return success


def reconcile_closed_trades() -> int:
    """
    Scans memory for CONFIRMED/OPEN trades that lack exit details.
    Queries MT5 historical deals matching each position ticket to find the
    exit deal (DEAL_ENTRY_OUT == 1). Extracts realized profit, swap, commission,
    and updates status to CLOSED (WIN, LOSS, or BREAKEVEN).
    Returns count of newly reconciled trades.
    """
    records = load_trade_memory()
    if not records:
        return 0

    reconciled_count = 0
    updated = False

    for rec in records:
        # Check if already closed
        if rec.get("status") == "CLOSED" and rec.get("exit_deal") is not None:
            continue

        ticket = rec.get("ticket") or rec.get("order")
        if not ticket:
            continue

        try:
            position_ticket = int(ticket)
        except (ValueError, TypeError):
            continue

        # Inquire MT5 deal history for this position
        if mt5 is not None:
            deals = mt5.history_deals_get(position=position_ticket)
            if deals is not None and len(deals) > 0:
                for deal in deals:
                    # In MT5: DEAL_ENTRY_IN = 0, DEAL_ENTRY_OUT = 1, DEAL_ENTRY_INOUT = 2, DEAL_ENTRY_OUT_BY = 3
                    if getattr(deal, "entry", -1) == 1:  # DEAL_ENTRY_OUT
                        exit_price = float(deal.price)
                        realized_profit = round(float(deal.profit) + float(deal.swap) + float(deal.commission), 2)
                        exit_time = datetime.fromtimestamp(deal.time, tz=timezone.utc).isoformat() if deal.time else datetime.now(timezone.utc).isoformat()
                        
                        outcome = "BREAKEVEN"
                        if realized_profit > 0:
                            outcome = "WIN"
                        elif realized_profit < 0:
                            outcome = "LOSS"

                        rec["exit_deal"] = int(deal.ticket)
                        rec["exit_price"] = exit_price
                        rec["exit_time"] = exit_time
                        rec["realized_profit"] = realized_profit
                        rec["outcome"] = outcome
                        rec["status"] = "CLOSED"
                        
                        reconciled_count += 1
                        updated = True
                        logger.info(
                            f"[SYSTEM] Reconciled trade #{position_ticket} ({rec.get('symbol')}): "
                            f"{outcome} realized ${realized_profit:,.2f} at exit {exit_price}"
                        )
                        break

    if updated:
        save_trade_memory(records)

    return reconciled_count
