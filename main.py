"""
Aethelwulf Quantitative Capital - Autonomous AI Hedge Fund System
Main Application: FastAPI Control Server, Real-Time Web Terminal & Autonomous Autonomous Trading Loop
"""

import asyncio
import base64
import binascii
import hmac
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List, Optional

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
import uvicorn

import config
from data_engine import (
    initialize_mt5,
    fetch_multi_timeframe_data,
    fetch_correlated_asset_prices
)
from ai_brain import get_ai_decision
from execution import (
    get_open_positions,
    close_position,
    execute_trade
)
from memory_store import (
    append_trade_memory,
    load_trade_memory,
    reconcile_closed_trades
)
from auditor import (
    run_audit,
    load_rules_document
)
from account_manager import (
    load_accounts_registry,
    get_safe_accounts_list,
    switch_account,
    add_account,
    delete_account,
    get_active_account
)

# Logging configuration
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger("AethelwulfMain")

# Global Institutional Engine State
bot_state: Dict[str, Any] = {
    "is_running": False,
    "interval": config.SCAN_INTERVAL_SECONDS,
    "risk_percent": config.DEFAULT_RISK_PERCENT,
    "confidence_threshold": config.CONFIDENCE_THRESHOLD,
    "equity": 100000.0 if config.TRADING_ENABLED else 0.0,
    "balance": 100000.0 if config.TRADING_ENABLED else 0.0,
    "last_logic": (
        "Engine initialized and standing by in institutional surveillance mode."
        if config.TRADING_ENABLED else "Read-only deployment; MT5 trading is disabled."
    ),
    "last_confidence": 0,
    "last_signal": "HOLD",
    "last_symbol": "N/A",
    "last_entry_price": None,
    "last_stop_loss": None,
    "last_take_profit": None,
    "last_scan_time": None,
    "trade_history": [],
    "open_positions": [],
    "learned_rules": [],
    "last_audit_at": None,
    "active_symbols": config.SYMBOLS,
    "model_name": config.NVIDIA_MODEL,
    "trading_enabled": config.TRADING_ENABLED,
    "active_account_id": "default" if config.TRADING_ENABLED else None,
    "active_account_label": (
        "MetaQuotes Demo (Sidhhique Jz)"
        if config.TRADING_ENABLED else "MT5 unavailable on Render"
    ),
    "active_login": config.MT5_LOGIN if config.TRADING_ENABLED else None,
    "active_server": config.MT5_SERVER if config.TRADING_ENABLED else "Unavailable"
}

# Request Schemas
class ControlRequest(BaseModel):
    action: Optional[str] = None  # "start" or "stop"
    interval: Optional[int] = None
    risk_percent: Optional[float] = None
    confidence_threshold: Optional[int] = None  # New field for UI confidence selection

class ClosePositionRequest(BaseModel):
    ticket: int

class AuditRequest(BaseModel):
    force: bool = False

class SwitchAccountRequest(BaseModel):
    account_id: str

class AddAccountRequest(BaseModel):
    label: str
    login: int
    password: str
    server: str
    path: Optional[str] = None
    switch_now: bool = True


async def autonomous_trading_loop():
    """
    Continuous 24/7 autonomous institutional hedge fund engine:
      1. Evaluates all configured symbols across H1 and Daily timeframes.
      2. Ingests real-time ticks, spreads, and multi-asset correlation matrices.
      3. Passes feature states to NVIDIA AI with injected risk penalty rules.
      4. Executes fills with dynamic ATR sizing, strict duplicate & reversal guards.
      5. Automatically reconciles closed deals and triggers self-learning audits.
    """
    logger.info("[SYSTEM] Autonomous AI Trading Engine loop activated.")
    
    while True:
        try:
            if bot_state["is_running"] and config.TRADING_ENABLED:
                logger.info(f"[SYSTEM] Initiating multi-asset quantitative scan across {len(config.SYMBOLS)} assets...")
                bot_state["last_scan_time"] = datetime.now(timezone.utc).isoformat()
                
                for symbol in config.SYMBOLS:
                    if not bot_state["is_running"]:
                        logger.info("[SYSTEM] Autonomous engine stopped mid-scan by operator.")
                        break

                    try:
                        # 1. Ingest multi-timeframe feature data
                        market_data = fetch_multi_timeframe_data(symbol)
                        if not market_data:
                            logger.warning(f"[SYSTEM] Incomplete market data stream for {symbol}. Skipping.")
                            continue

                        # 2. Update equity and balance
                        bot_state["equity"] = market_data.get("equity", bot_state["equity"])
                        bot_state["balance"] = market_data.get("balance", bot_state["balance"])

                        # 3. Ingest multi-asset correlation vector
                        corr_prices = fetch_correlated_asset_prices(symbol, config.SYMBOLS)
                        market_data["correlated_prices"] = corr_prices

                        # 4. Generate NVIDIA AI Institutional Trade Decision
                        current_thresh = bot_state.get("confidence_threshold", config.CONFIDENCE_THRESHOLD)
                        decision = get_ai_decision(market_data, symbol, confidence_threshold=current_thresh)
                        signal = decision.get("signal", "HOLD")
                        confidence = decision.get("confidence_score", 0)
                        stop_loss = decision.get("stop_loss", 0.0)
                        take_profit = decision.get("take_profit", 0.0)
                        logic = decision.get("logic", "")

                        # Update live UI telemetry
                        bot_state["last_symbol"] = symbol
                        bot_state["last_signal"] = signal
                        bot_state["last_confidence"] = confidence
                        bot_state["last_stop_loss"] = stop_loss
                        bot_state["last_take_profit"] = take_profit
                        bot_state["last_logic"] = logic
                        ref_price = market_data["ask"] if signal == "BUY" else market_data["bid"]
                        bot_state["last_entry_price"] = ref_price

                        # 5. Order Management and Guardrails
                        if signal in ("BUY", "SELL"):
                            open_pos = get_open_positions(symbol)
                            has_same_direction = False
                            opposite_pos = []

                            for p in open_pos:
                                if p["type"] == signal:
                                    has_same_direction = True
                                else:
                                    opposite_pos.append(p)

                            # Guardrail 1: Duplicate Position Prevention
                            if has_same_direction:
                                logger.info(f"[DUPLICATE PREVENTED] Active {signal} position already open for {symbol}. Skipping redundant fill.")
                                continue

                            # Guardrail 2: Position Reversal Management
                            if opposite_pos:
                                for opp in opposite_pos:
                                    opp_ticket = opp["ticket"]
                                    logger.info(
                                        f"[REVERSAL] Opposite {opp['type']} position detected on {symbol} (Ticket #{opp_ticket}). "
                                        f"Liquidating prior to executing {signal} reversal..."
                                    )
                                    close_res = close_position(opp_ticket)
                                    logger.info(f"[REVERSAL] Liquidation result for #{opp_ticket}: {close_res.get('status')}")
                                await asyncio.sleep(1)

                            # 6. Execute Valid Institutional Trade
                            trade_fill = execute_trade(
                                symbol=symbol,
                                signal=signal,
                                stop_loss=stop_loss,
                                take_profit=take_profit,
                                risk_percent=bot_state["risk_percent"]
                            )

                            # 7. Record Execution Memory Snapshot
                            memory_record = {
                                "ticket": trade_fill.get("ticket"),
                                "deal": trade_fill.get("deal"),
                                "order": trade_fill.get("order"),
                                "symbol": symbol,
                                "signal": signal,
                                "price": trade_fill.get("price"),
                                "entry_price": trade_fill.get("price"),
                                "volume": trade_fill.get("volume"),
                                "stop_loss": stop_loss,
                                "take_profit": take_profit,
                                "risk_percent": bot_state["risk_percent"],
                                "confidence_score": confidence,
                                "logic": logic,
                                "status": "CONFIRMED",
                                "market_context": {
                                    "h1_data": market_data.get("h1_data"),
                                    "daily_data": market_data.get("daily_data"),
                                    "spread_points": market_data.get("spread_points"),
                                    "correlated_prices": corr_prices
                                }
                            }
                            append_trade_memory(memory_record)

                    except Exception as sym_err:
                        logger.error(f"[SYSTEM] Error during symbol analysis for {symbol}: {sym_err}", exc_info=True)

                    # Inter-symbol rate pacing
                    await asyncio.sleep(1.0)

                # Post-cycle: Reconcile closed deals from MT5 history
                newly_reconciled = reconcile_closed_trades()
                if newly_reconciled > 0:
                    logger.info(f"[AUDITOR] {newly_reconciled} closed trade(s) newly reconciled. Checking audit threshold...")
                    all_closed = [t for t in load_trade_memory() if t.get("status") == "CLOSED"]
                    if len(all_closed) >= config.AUDIT_TRADE_THRESHOLD:
                        logger.info(f"[AUDITOR] Threshold reached ({len(all_closed)} >= {config.AUDIT_TRADE_THRESHOLD}). Triggering quantitative audit...")
                        audit_result = run_audit(force=False)
                        logger.info(f"[AUDITOR] Automated audit outcome: {audit_result.get('message')}")

                # Reload learned rules into active memory
                rules_doc = load_rules_document()
                bot_state["learned_rules"] = rules_doc.get("rules", [])
                bot_state["last_audit_at"] = rules_doc.get("last_audit_at")

            # Responsive wait loop
            wait_time = bot_state["interval"]
            for _ in range(max(1, wait_time)):
                await asyncio.sleep(1)
                # Allow immediate wakeup if status changes

        except Exception as loop_err:
            logger.error(f"[SYSTEM] Unhandled exception in trading loop: {loop_err}", exc_info=True)
            await asyncio.sleep(5)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application startup and shutdown orchestration.
    """
    logger.info("[SYSTEM] Initializing Aethelwulf Autonomous AI Hedge Fund Server...")
    
    if config.TRADING_ENABLED:
        # 0. Load active account from registry
        try:
            active_acc = get_active_account()
            if active_acc:
                bot_state["active_account_id"] = active_acc.get("id", "default")
                bot_state["active_account_label"] = active_acc.get("label", "Default Account")
                bot_state["active_login"] = active_acc.get("login")
                bot_state["active_server"] = active_acc.get("server")
        except Exception as e:
            logger.error(f"[SYSTEM] Error reading active account on startup: {e}")

        # 1. Connect MT5 asynchronously
        try:
            mt5_ready = await asyncio.to_thread(initialize_mt5)
            if not mt5_ready:
                logger.warning("[SYSTEM] MT5 initialization returned False. System operating in resilient mode.")
            else:
                try:
                    import MetaTrader5 as mt5_mod
                    acc = mt5_mod.account_info()
                    if acc:
                        bot_state["equity"] = float(acc.equity)
                        bot_state["balance"] = float(acc.balance)
                except Exception:
                    pass
        except Exception as e:
            logger.error(f"[SYSTEM] Exception during MT5 init: {e}")

        # 2. Reconcile existing records
        try:
            reconcile_closed_trades()
        except Exception as e:
            logger.error(f"[SYSTEM] Error reconciling trades on startup: {e}")
    else:
        logger.info("[SYSTEM] Read-only deployment; skipping MT5 initialization and trade reconciliation.")

    # 3. Load learned rules
    try:
        rules_doc = load_rules_document()
        bot_state["learned_rules"] = rules_doc.get("rules", [])
        bot_state["last_audit_at"] = rules_doc.get("last_audit_at")
    except Exception as e:
        logger.error(f"[SYSTEM] Error loading rules on startup: {e}")

    # 4. Launch Autonomous Trading Background Loop
    trading_task = asyncio.create_task(autonomous_trading_loop())
    logger.info("[SYSTEM] Background trading loop successfully spawned.")

    yield

    # Shutdown
    logger.info("[SYSTEM] Shutting down Aethelwulf Autonomous Engine...")
    bot_state["is_running"] = False
    trading_task.cancel()
    try:
        await trading_task
    except asyncio.CancelledError:
        pass


# FastAPI Application
app = FastAPI(
    title="Aethelwulf Quantitative Capital - Autonomous AI Hedge Fund",
    version="2.5.0",
    lifespan=lifespan
)


@app.middleware("http")
async def protect_dashboard(request: Request, call_next):
    if request.url.path == "/healthz":
        return await call_next(request)

    auth_configured = bool(config.APP_USERNAME and config.APP_PASSWORD)
    auth_required = config.REQUIRE_AUTH or bool(config.APP_USERNAME or config.APP_PASSWORD)
    if not auth_required:
        return await call_next(request)
    if not auth_configured:
        return JSONResponse(
            {"detail": "Dashboard authentication is not configured."},
            status_code=503
        )

    authorization = request.headers.get("authorization", "")
    scheme, _, encoded_credentials = authorization.partition(" ")
    if scheme.lower() != "basic" or not encoded_credentials:
        return JSONResponse(
            {"detail": "Authentication required."},
            status_code=401,
            headers={"WWW-Authenticate": 'Basic realm="Aethelwulf Dashboard"'}
        )

    try:
        credentials = base64.b64decode(encoded_credentials, validate=True).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError, ValueError):
        credentials = ""

    username, separator, password = credentials.partition(":")
    if (
        not separator
        or not hmac.compare_digest(username.encode("utf-8"), config.APP_USERNAME.encode("utf-8"))
        or not hmac.compare_digest(password.encode("utf-8"), config.APP_PASSWORD.encode("utf-8"))
    ):
        return JSONResponse(
            {"detail": "Invalid authentication credentials."},
            status_code=401,
            headers={"WWW-Authenticate": 'Basic realm="Aethelwulf Dashboard"'}
        )

    return await call_next(request)


def trading_disabled_response() -> JSONResponse:
    return JSONResponse(
        {"status": "disabled", "message": "Trading is disabled in this deployment."},
        status_code=403
    )


@app.get("/healthz", include_in_schema=False)
async def health_check():
    return {"status": "ok"}


# Template Engine
templates = Jinja2Templates(directory=str(config.BASE_DIR / "templates"))





@app.post("/api/control")
async def update_engine_control(payload: ControlRequest):
    """
    Starts, stops, or updates the autonomous scanner interval and risk percent.
    """
    if not config.TRADING_ENABLED:
        return trading_disabled_response()

    if payload.action:
        act = payload.action.lower().strip()
        if act == "start":
            bot_state["is_running"] = True
            logger.info("[SYSTEM] Operator started Autonomous AI Trading Engine.")
        elif act == "stop":
            bot_state["is_running"] = False
            logger.info("[SYSTEM] Operator stopped Autonomous AI Trading Engine.")

    if payload.interval and payload.interval >= 5:
        bot_state["interval"] = payload.interval
        logger.info(f"[SYSTEM] Scan interval adjusted to {payload.interval} seconds.")

    if payload.risk_percent and 0.05 <= payload.risk_percent <= 10.0:
        bot_state["risk_percent"] = round(payload.risk_percent, 2)
        logger.info(f"[SYSTEM] Risk per trade adjusted to {payload.risk_percent}%.")

    if payload.confidence_threshold and 5 <= payload.confidence_threshold <= 99:
        bot_state["confidence_threshold"] = payload.confidence_threshold
        config.CONFIDENCE_THRESHOLD = payload.confidence_threshold
        logger.info(f"[SYSTEM] Signal confidence threshold adjusted to {payload.confidence_threshold}%.")

    return JSONResponse({
        "status": "success",
        "is_running": bot_state["is_running"],
        "interval": bot_state["interval"],
        "risk_percent": bot_state["risk_percent"],
        "confidence_threshold": bot_state.get("confidence_threshold", config.CONFIDENCE_THRESHOLD)
    })


@app.post("/api/close")
async def close_position_endpoint(payload: ClosePositionRequest):
    """
    Manually closes an individual position directly from the terminal exposure table.
    """
    if not config.TRADING_ENABLED:
        return trading_disabled_response()

    logger.info(f"[TRADE] Manual liquidation requested for position #{payload.ticket}")
    res = close_position(payload.ticket)
    # Reconcile immediately
    reconcile_closed_trades()
    return JSONResponse(res)


@app.post("/api/audit")
async def trigger_audit_endpoint(payload: AuditRequest):
    """
    Manually triggers the Chief Risk Officer / Quantitative Auditor loop (force=True/False).
    """
    if not config.TRADING_ENABLED:
        return trading_disabled_response()

    logger.info(f"[AUDITOR] Manual audit requested (force={payload.force})...")
    result = run_audit(force=payload.force)
    # Refresh in-memory rules
    rules_doc = load_rules_document()
    bot_state["learned_rules"] = rules_doc.get("rules", [])
    bot_state["last_audit_at"] = rules_doc.get("last_audit_at")
    return JSONResponse(result)


@app.get("/api/rules")
async def get_learned_rules():
    """
    Returns the comprehensive learned risk rules document (new_rules.json).
    """
    return JSONResponse(load_rules_document())


@app.get("/api/accounts")
async def get_accounts_endpoint():
    """
    Returns sanitized registry of all available broker accounts and active status.
    """
    if not config.TRADING_ENABLED:
        return JSONResponse({"active_account_id": None, "accounts": []})
    return JSONResponse(get_safe_accounts_list())


@app.post("/api/accounts/switch")
async def switch_account_endpoint(payload: SwitchAccountRequest):
    """
    Dynamically switches active MT5 trading account and server.
    """
    if not config.TRADING_ENABLED:
        return trading_disabled_response()

    res = await asyncio.to_thread(switch_account, payload.account_id)
    if res.get("status") == "success":
        bot_state["active_account_id"] = payload.account_id
        bot_state["active_login"] = res.get("login")
        bot_state["active_server"] = res.get("server")
        bot_state["active_account_label"] = res.get("name") or res.get("server")
        bot_state["equity"] = res.get("equity", bot_state["equity"])
        bot_state["balance"] = res.get("balance", bot_state["balance"])
        bot_state["open_positions"] = get_open_positions()
    return JSONResponse(res)


@app.post("/api/accounts/add")
async def add_account_endpoint(payload: AddAccountRequest):
    """
    Registers a new broker account into the system and optionally switches immediately.
    """
    if not config.TRADING_ENABLED:
        return trading_disabled_response()

    res = await asyncio.to_thread(
        add_account,
        label=payload.label,
        login=payload.login,
        password=payload.password,
        server=payload.server,
        path=payload.path,
        switch_now=payload.switch_now
    )
    if payload.switch_now and res.get("status") == "success":
        bot_state["active_account_id"] = res.get("account_id")
        bot_state["active_login"] = res.get("login")
        bot_state["active_server"] = res.get("server")
        bot_state["equity"] = res.get("equity", bot_state["equity"])
        bot_state["balance"] = res.get("balance", bot_state["balance"])
        bot_state["open_positions"] = get_open_positions()
    return JSONResponse(res)


@app.delete("/api/accounts/{account_id}")
async def delete_account_endpoint(account_id: str):
    """
    Removes an account from registry.
    """
    if not config.TRADING_ENABLED:
        return trading_disabled_response()

    res = delete_account(account_id)
    return JSONResponse(res)


@app.get("/", response_class=HTMLResponse)
async def serve_dashboard(request: Request):
    """
    Renders the Bloomberg/Terminal-inspired real-time trading dashboard.
    """
    return templates.TemplateResponse(request=request, name="index.html", context={"state": bot_state})


@app.get("/api/status")
async def get_system_status():
    """
    Live telemetry endpoint polled by the UI every 3 seconds.
    Updates live equity, open positions, memory ledger, and auditor rule states.
    """
    # Refresh live open positions from MT5
    try:
        open_pos = get_open_positions()
        bot_state["open_positions"] = open_pos
    except Exception as e:
        logger.error(f"[SYSTEM] Error fetching open positions: {e}")

    # Refresh trade history
    try:
        trades = load_trade_memory()
        bot_state["trade_history"] = trades[-100:]  # Recent 100
    except Exception as e:
        logger.error(f"[SYSTEM] Error fetching trade memory: {e}")

    # Refresh rules
    try:
        rules_doc = load_rules_document()
        bot_state["learned_rules"] = rules_doc.get("rules", [])
        bot_state["last_audit_at"] = rules_doc.get("last_audit_at")
    except Exception as e:
        logger.error(f"[SYSTEM] Error fetching rules document: {e}")

    return JSONResponse(bot_state)


    return JSONResponse(bot_state)


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=False)
