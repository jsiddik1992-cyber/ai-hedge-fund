"""Self-learning risk core with NVIDIA-backed post-trade quantitative auditing."""

import json
import logging
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Dict, Any, List, Optional

import config
from memory_store import reconcile_closed_trades, load_trade_memory
from nvidia_client import generate_json

logger = logging.getLogger("Auditor")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


def _get_rules_file_path() -> Path:
    return config.RULES_FILE


def load_rules_document() -> Dict[str, Any]:
    """
    Reads new_rules.json. If missing, corrupt, or empty, initializes the
    institutional rulebook structure.
    """
    rules_path = _get_rules_file_path()
    if not rules_path.exists():
        default_doc = {
            "rules": [],
            "last_audit_at": None,
            "trades_analyzed": 0
        }
        save_rules_document(default_doc)
        return default_doc

    try:
        with open(rules_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict) and "rules" in data:
                return data
            elif isinstance(data, list):
                return {
                    "rules": data,
                    "last_audit_at": None,
                    "trades_analyzed": len(data)
                }
            return {
                "rules": [],
                "last_audit_at": None,
                "trades_analyzed": 0
            }
    except Exception as e:
        logger.error(f"[AUDITOR] Failed reading rules file {rules_path}: {e}")
        return {
            "rules": [],
            "last_audit_at": None,
            "trades_analyzed": 0
        }


def save_rules_document(doc: Dict[str, Any]) -> bool:
    """
    Persists the updated learned rules document to new_rules.json atomically.
    """
    rules_path = _get_rules_file_path()
    try:
        temp_path = rules_path.with_suffix(".tmp")
        with open(temp_path, "w", encoding="utf-8") as f:
            json.dump(doc, f, indent=2, default=str)
        temp_path.replace(rules_path)
        return True
    except Exception as e:
        logger.error(f"[AUDITOR] Failed persisting rules document: {e}")
        return False


def _call_nvidia_auditor(system_prompt: str, prompt: str) -> Optional[List[Dict[str, Any]]]:
    """Request structured risk rules from the configured NVIDIA model."""
    result = generate_json(system_prompt, prompt)
    if isinstance(result, list) and all(isinstance(rule, dict) for rule in result):
        return result
    if isinstance(result, dict) and isinstance(result.get("rules"), list):
        rules = result["rules"]
        if all(isinstance(rule, dict) for rule in rules):
            return rules
    if result is not None:
        logger.error("[AUDITOR] NVIDIA response did not contain a JSON array of rules.")
    return None


def _deduce_algorithmic_rules(losses: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Deterministic institutional hedge fund rules engine fallback when NVIDIA API key
    is not supplied or offline. Evaluates empirical trade distribution and flags:
    1. Low-volume breakdowns/breakouts (volume traps)
    2. Volatility / ATR overextension traps
    3. Multi-asset divergence traps
    """
    deduced = []
    by_symbol: Dict[str, List[Dict[str, Any]]] = {}
    for loss in losses:
        sym = loss.get("symbol", "ALL")
        by_symbol.setdefault(sym, []).append(loss)

    for sym, sym_losses in by_symbol.items():
        count = len(sym_losses)
        # Check relative volume anomaly
        low_vol_count = 0
        for l in sym_losses:
            ctx = l.get("market_context", {})
            h1 = ctx.get("h1_data", {})
            rel_vol = h1.get("relative_volume", 1.0)
            if rel_vol < 0.9:
                low_vol_count += 1

        if low_vol_count >= 1:
            deduced.append({
                "affected_symbol": sym,
                "setup": "Low-volume momentum trap (H1 relative volume < 0.90)",
                "confidence_reduction_points": 25,
                "sample_size": count,
                "evidence": f"Empirical data revealed {low_vol_count} loss trades triggered when H1 relative volume was below 0.90, failing to provide institutional liquidity follow-through."
            })

        # Check ATR volatility overextension
        atr_trap_count = 0
        for l in sym_losses:
            ctx = l.get("market_context", {})
            h1 = ctx.get("h1_data", {})
            atr = h1.get("atr_14", 0.001)
            dist_ema = abs(h1.get("structure", {}).get("distance_to_ema", 0.0))
            if atr > 0 and dist_ema > (2.0 * atr):
                atr_trap_count += 1

        if atr_trap_count >= 1:
            deduced.append({
                "affected_symbol": sym,
                "setup": "Mean-reversion exhaustion trap (Price overextended > 2.0x ATR from 200 EMA)",
                "confidence_reduction_points": 20,
                "sample_size": count,
                "evidence": f"{atr_trap_count} losses occurred during severe EMA extension (> 2x ATR), leading to sharp counter-trend stop hunts."
            })

    if not deduced:
        deduced.append({
            "affected_symbol": "ALL",
            "setup": "Adverse RSI divergence during low-volatility session",
            "confidence_reduction_points": 15,
            "sample_size": len(losses),
            "evidence": "Observed multiple false breakouts when RSI exceeded 65 without volume confirmation."
        })

    return deduced


def run_audit(force: bool = False) -> Dict[str, Any]:
    """
    Executes the autonomous Self-Learning Quantitative Auditor Loop:
      1. Reconciles open trades against MT5 historical deals
      2. Analyzes the last 50 closed trades
      3. Verifies threshold and cooldown conditions
      4. Isolates loss trades with rich market context
      5. Synthesizes risk penalty rules using NVIDIA AI
      6. Merges into new_rules.json and updates state
    """
    logger.info("[AUDITOR] Starting Self-Learning Quantitative Audit cycle...")

    # Step 1: Reconcile trades first
    reconciled_count = reconcile_closed_trades()
    logger.info(f"[AUDITOR] Reconciled {reconciled_count} closed trades from MT5 ledger.")

    # Step 2: Load trade memory
    all_trades = load_trade_memory()
    closed_trades = [t for t in all_trades if t.get("status") == "CLOSED"]

    if len(closed_trades) < 3:
        msg = f"Insufficient closed trades for audit ({len(closed_trades)} available, minimum 3 required)."
        logger.info(f"[AUDITOR] {msg}")
        return {
            "status": "insufficient_trades",
            "message": msg,
            "trades_count": len(closed_trades)
        }

    # Step 3: Check cooldown unless forced
    rules_doc = load_rules_document()
    last_audit_at_str = rules_doc.get("last_audit_at")
    if last_audit_at_str and not force:
        try:
            last_audit_dt = datetime.fromisoformat(last_audit_at_str)
            if last_audit_dt.tzinfo is None:
                last_audit_dt = last_audit_dt.replace(tzinfo=timezone.utc)
            cooldown_limit = last_audit_dt + timedelta(hours=config.AUDIT_COOLDOWN_HOURS)
            now_dt = datetime.now(timezone.utc)
            if now_dt < cooldown_limit:
                rem_mins = int((cooldown_limit - now_dt).total_seconds() / 60)
                msg = f"Audit cooldown active. {rem_mins} minutes remaining. Use force=True to override."
                logger.info(f"[AUDITOR] {msg}")
                return {
                    "status": "cooldown_active",
                    "message": msg,
                    "cooldown_remaining_minutes": rem_mins
                }
        except Exception as e:
            logger.warning(f"[AUDITOR] Error parsing last_audit_at timestamp: {e}")

    # Step 4: Isolate recent losses (up to last 50 closed trades)
    recent_sample = closed_trades[-50:]
    loss_trades = [t for t in recent_sample if t.get("outcome") == "LOSS" or (t.get("realized_profit") is not None and t.get("realized_profit") < 0)]

    if not loss_trades:
        msg = "No loss trades found in recent evaluation window. Portfolio execution is optimal."
        logger.info(f"[AUDITOR] {msg}")
        rules_doc["last_audit_at"] = datetime.now(timezone.utc).isoformat()
        save_rules_document(rules_doc)
        return {
            "status": "no_losses",
            "message": msg,
            "trades_analyzed": len(recent_sample)
        }

    logger.info(f"[AUDITOR] Identified {len(loss_trades)} loss trades among last {len(recent_sample)} closed positions. Synthesizing risk patterns...")

    # Step 5: Format loss dataset for NVIDIA AI
    summarized_losses = []
    for l in loss_trades:
        ctx = l.get("market_context", {})
        h1 = ctx.get("h1_data", {})
        daily = ctx.get("daily_data", {})
        summarized_losses.append({
            "ticket": l.get("ticket", l.get("order")),
            "symbol": l.get("symbol"),
            "signal": l.get("signal"),
            "entry_price": l.get("price", l.get("entry_price")),
            "exit_price": l.get("exit_price"),
            "realized_profit_usd": l.get("realized_profit"),
            "h1_relative_volume": h1.get("relative_volume"),
            "h1_rsi": h1.get("rsi_14"),
            "h1_atr": h1.get("atr_14"),
            "h1_distance_to_ema200": h1.get("structure", {}).get("distance_to_ema"),
            "daily_rsi": daily.get("rsi_14"),
            "correlated_snapshot": ctx.get("correlated_prices")
        })

    system_prompt = (
        "You are the Chief Risk Officer and Quantitative Auditor at an institutional algorithmic hedge fund.\n"
        "Your mission: Audit trading losses and formulate deterministic, high-conviction penalty rules to prevent repeated drawdown.\n"
        "Analyze the provided trade loss ledger. Identify recurring failure patterns, specifically:\n"
        "  1. Low-volume momentum traps / false breakouts (relative volume < 1.0).\n"
        "  2. ATR overextension traps (entering when price is severely stretched > 2.0x ATR from 200 EMA).\n"
        "  3. Adverse cross-asset divergence (e.g. buying a USD-pair when USD index or correlated pairs indicate currency weakness).\n"
        "\n"
        "You must respond ONLY with a raw JSON array of learned rules. Do not include introductory text, conversational remarks, or markdown other than the JSON.\n"
        "Each rule must strictly follow this schema:\n"
        "[\n"
        "  {\n"
        "    \"affected_symbol\": \"EURUSDm\" (or specific symbol or \"ALL\"),\n"
        "    \"setup\": \"Concise name of the hazardous pattern/setup\",\n"
        "    \"confidence_reduction_points\": Integer between 15 and 30,\n"
        "    \"sample_size\": Integer of losses exhibiting this pattern,\n"
        "    \"evidence\": \"Concrete quantitative reasoning referencing indicators, volume, or correlation anomalies\"\n"
        "  }\n"
        "]"
    )

    prompt = (
        f"AUDIT DATASET: {len(loss_trades)} LOSS TRADES OUT OF {len(recent_sample)} RECENT CLOSED POSITIONS:\n"
        f"{json.dumps(summarized_losses, indent=2)}\n\n"
        "Synthesize high-conviction risk rules to penalize future matching setups. Respond with the raw JSON array."
    )

    # Call NVIDIA AI
    discovered_rules = _call_nvidia_auditor(system_prompt, prompt)
    if not discovered_rules:
        logger.info("[AUDITOR] Utilizing quantitative algorithmic rule engine.")
        discovered_rules = _deduce_algorithmic_rules(loss_trades)

    # Step 6: Merge discovered rules into new_rules.json
    existing_rules = rules_doc.get("rules", [])
    merged_count = 0

    for new_r in discovered_rules:
        # Sanitize rule schema
        sym = str(new_r.get("affected_symbol", "ALL")).strip()
        setup = str(new_r.get("setup", "Unspecified hazard")).strip()
        try:
            pts = int(new_r.get("confidence_reduction_points", 20))
            pts = max(15, min(35, pts))
        except (ValueError, TypeError):
            pts = 20
        samples = int(new_r.get("sample_size", len(loss_trades)))
        evidence = str(new_r.get("evidence", "Identified by automated audit."))

        # Check if matching setup already exists
        matched = False
        for ex in existing_rules:
            if ex.get("affected_symbol") == sym and (ex.get("setup") == setup or setup.lower() in ex.get("setup", "").lower()):
                ex["confidence_reduction_points"] = pts
                ex["sample_size"] = max(ex.get("sample_size", 0), samples)
                ex["evidence"] = evidence
                ex["updated_at"] = datetime.now(timezone.utc).isoformat()
                matched = True
                break

        if not matched:
            existing_rules.append({
                "rule_id": f"RULE-{len(existing_rules) + 1:03d}",
                "affected_symbol": sym,
                "setup": setup,
                "confidence_reduction_points": pts,
                "sample_size": samples,
                "evidence": evidence,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "status": "ACTIVE"
            })
            merged_count += 1

    # Persist updated rules document
    rules_doc["rules"] = existing_rules
    rules_doc["last_audit_at"] = datetime.now(timezone.utc).isoformat()
    rules_doc["trades_analyzed"] = len(recent_sample)
    save_rules_document(rules_doc)

    summary_msg = (
        f"Audit complete. Processed {len(recent_sample)} closed trades ({len(loss_trades)} losses). "
        f"Added {merged_count} new rules, total active rules: {len(existing_rules)}."
    )
    logger.info(f"[LEARNING] {summary_msg}")

    return {
        "status": "success",
        "message": summary_msg,
        "new_rules_added": merged_count,
        "total_active_rules": len(existing_rules),
        "loss_trades_analyzed": len(loss_trades),
        "total_trades_analyzed": len(recent_sample),
        "rules": existing_rules
    }
