"""NVIDIA-backed institutional decisions with dynamic rule penalty injection."""

import logging
from typing import Dict, Any, List, Optional

import config
from auditor import load_rules_document
from nvidia_client import generate_json

logger = logging.getLogger("AIBrain")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")


def load_learned_rules(symbol: str) -> List[Dict[str, Any]]:
    """
    Retrieves all currently active risk penalty rules from the auditor ledger
    that apply to the specified symbol or globally across 'ALL' assets.
    """
    doc = load_rules_document()
    all_rules = doc.get("rules", [])
    active_rules = []
    
    clean_sym = symbol.upper().strip()
    for r in all_rules:
        if r.get("status", "ACTIVE") != "ACTIVE":
            continue
        rule_target = str(r.get("affected_symbol", "ALL")).upper().strip()
        if rule_target in ("ALL", clean_sym) or rule_target in clean_sym or clean_sym in rule_target:
            active_rules.append(r)
            
    return active_rules


def _call_nvidia_brain(system_prompt: str, user_prompt: str) -> Optional[Dict[str, Any]]:
    """Request a structured trading decision from the configured NVIDIA model."""
    result = generate_json(system_prompt, user_prompt, timeout=30)
    if isinstance(result, dict):
        return result
    if result is not None:
        logger.error("[AI] NVIDIA response for a trading decision was not a JSON object.")
    return None


def _algorithmic_fallback_decision(market_data: Dict[str, Any], learned_rules: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Institutional quantitative rule-based fallback decision engine.
    Ensures safe, disciplined trading signals even during network or API outages.
    """
    h1 = market_data.get("h1_data", {})
    daily = market_data.get("daily_data", {})
    
    close = float(h1.get("close", market_data.get("bid", 1.0)))
    ema200 = float(h1.get("ema_200", close))
    rsi = float(h1.get("rsi_14", 50.0))
    rel_vol = float(h1.get("relative_volume", 1.0))
    atr = float(h1.get("atr_14", close * 0.005))
    
    daily_ema200 = float(daily.get("ema_200", close))
    daily_rsi = float(daily.get("rsi_14", 50.0))

    signal = "HOLD"
    confidence = 50
    logic_reasons = []

    # Trend alignment: Daily and H1 above EMA 200 -> Bullish
    if close > ema200 and close > daily_ema200:
        if 48 <= rsi <= 68 and rel_vol >= 1.05 and daily_rsi >= 50:
            signal = "BUY"
            confidence = 78
            logic_reasons.append(f"Bullish alignment: Price ({close}) > H1 EMA200 ({ema200}) & Daily EMA200 ({daily_ema200})")
            logic_reasons.append(f"RSI {rsi} in expansion zone with elevated relative volume {rel_vol}x")
    # Trend alignment: Daily and H1 below EMA 200 -> Bearish
    elif close < ema200 and close < daily_ema200:
        if 32 <= rsi <= 52 and rel_vol >= 1.05 and daily_rsi <= 50:
            signal = "SELL"
            confidence = 78
            logic_reasons.append(f"Bearish alignment: Price ({close}) < H1 EMA200 ({ema200}) & Daily EMA200 ({daily_ema200})")
            logic_reasons.append(f"RSI {rsi} in breakdown zone with elevated relative volume {rel_vol}x")
    else:
        signal = "HOLD"
        confidence = 45
        logic_reasons.append(f"Multi-timeframe divergence: H1 trend conflicts with Daily macro structure")

    # Evaluate learned rules penalties
    for rule in learned_rules:
        penalty = rule.get("confidence_reduction_points", 20)
        setup_desc = rule.get("setup", "")
        # Check volume trap
        if "volume" in setup_desc.lower() and rel_vol < 1.0:
            confidence = max(0, confidence - penalty)
            logic_reasons.append(f"[AUDIT PENALTY -{penalty}pts: {setup_desc}]")
        # Check ATR extension trap
        dist_ema = abs(close - ema200)
        if "atr" in setup_desc.lower() and atr > 0 and (dist_ema > 2.0 * atr):
            confidence = max(0, confidence - penalty)
            logic_reasons.append(f"[AUDIT PENALTY -{penalty}pts: {setup_desc}]")

    digits = market_data.get("digits", 5)
    ask = float(market_data.get("ask", close))
    bid = float(market_data.get("bid", close))

    if signal == "BUY":
        sl = round(ask - (1.5 * atr), digits)
        tp = round(ask + (3.0 * atr), digits)
    elif signal == "SELL":
        sl = round(bid + (1.5 * atr), digits)
        tp = round(bid - (3.0 * atr), digits)
    else:
        sl = 0.0
        tp = 0.0

    return {
        "signal": signal,
        "confidence_score": confidence,
        "stop_loss": sl,
        "take_profit": tp,
        "logic": " | ".join(logic_reasons)
    }


def get_ai_decision(market_data: Dict[str, Any], symbol: str, confidence_threshold: Optional[int] = None) -> Dict[str, Any]:
    """
    Coordinates institutional signal generation:
      1. Loads active learned auditor rules for this asset
      2. Formulates feature payload
      3. Invokes the configured NVIDIA model with the institutional prompt
      4. Validates confidence threshold and enforces geometric ATR guardrails
    """
    active_rules = load_learned_rules(symbol)
    h1 = market_data.get("h1_data", {})
    daily = market_data.get("daily_data", {})
    
    bid = market_data.get("bid", 0.0)
    ask = market_data.get("ask", 0.0)
    spread = market_data.get("spread_points", 0.0)
    digits = market_data.get("digits", 5)
    atr_h1 = float(h1.get("atr_14", 0.001))

    # Build active rules section
    rules_text = "NONE (Clean track record)"
    if active_rules:
        rules_formatted = []
        for r in active_rules:
            rules_formatted.append(
                f"- [RULE #{r.get('rule_id', 'RULE')}] Target: {r.get('affected_symbol')}, "
                f"Setup: '{r.get('setup')}', Penalty: -{r.get('confidence_reduction_points')} confidence points. "
                f"Auditor Evidence: {r.get('evidence')}"
            )
        rules_text = "\n".join(rules_formatted)

    system_prompt = (
        "You are the Lead Quantitative Portfolio Manager and Senior Algorithmic Trader at Aethelwulf Quantitative Capital, "
        "a premier multi-strategy algorithmic hedge fund.\n"
        "Your mandate: Generate high-conviction, risk-managed trade signals (BUY, SELL, or HOLD) based on multi-timeframe "
        "technical confluence, liquidity structure, and strict adherence to historical auditor rules.\n\n"
        "MANDATORY DECISION FRAMEWORK:\n"
        "1. Multi-Timeframe Confluence: Align H1 execution with D1 macro trend (200 EMA).\n"
        "2. Momentum & Volatility: Check RSI (avoid extreme overbought > 75 for BUY or oversold < 25 for SELL) and ATR.\n"
        "3. Volume Confirmation: Fills must be backed by institutional participation (relative volume >= 1.0).\n"
        "4. ACTIVE RISK AUDIT RULES: You MUST cross-reference the active learned auditor rules. If current market conditions "
        "match any penalized setup, deduct the mandated confidence points immediately and cite the rule deduction in your logic.\n\n"
        "OUTPUT REQUIREMENT:\n"
        "Respond ONLY with a valid JSON object. No conversational prelude, no markdown other than raw JSON:\n"
        "{\n"
        "  \"signal\": \"BUY\" | \"SELL\" | \"HOLD\",\n"
        "  \"confidence_score\": <integer 0 to 100>,\n"
        "  \"stop_loss\": <float strictly satisfying geometric stop criteria>,\n"
        "  \"take_profit\": <float strictly satisfying geometric target criteria>,\n"
        "  \"logic\": \"<concise institutional reasoning including indicator values and any learned rule deductions applied>\"\n"
        "}"
    )

    user_prompt = (
        f"ASSET: {symbol}\n"
        f"LIVE QUOTE: Bid: {bid} | Ask: {ask} | Spread: {spread} pts\n\n"
        f"H1 TIMEFRAME INDICATORS:\n"
        f"  - Close: {h1.get('close')}\n"
        f"  - EMA 200: {h1.get('ema_200')}\n"
        f"  - RSI (14): {h1.get('rsi_14')}\n"
        f"  - ATR (14): {h1.get('atr_14')}\n"
        f"  - Relative Volume (vs 20 MA): {h1.get('relative_volume')}x\n"
        f"  - Structural Trend (10-bar): {h1.get('structure', {}).get('trend_10bar')}\n"
        f"  - Distance to EMA 200: {h1.get('structure', {}).get('distance_to_ema')}\n\n"
        f"DAILY TIMEFRAME INDICATORS:\n"
        f"  - Close: {daily.get('close')}\n"
        f"  - EMA 200: {daily.get('ema_200')}\n"
        f"  - RSI (14): {daily.get('rsi_14')}\n"
        f"  - ATR (14): {daily.get('atr_14')}\n"
        f"  - Relative Volume: {daily.get('relative_volume')}x\n\n"
        f"ACTIVE RISK AUDIT RULES (SELF-LEARNING MEMORY):\n"
        f"{rules_text}\n\n"
        "Provide your institutional quantitative evaluation in raw JSON."
    )

    decision = _call_nvidia_brain(system_prompt, user_prompt)
    if not decision:
        logger.info(f"[AI] NVIDIA API unavailable or missing key. Employing algorithmic quantitative model for {symbol}.")
        decision = _algorithmic_fallback_decision(market_data, active_rules)

    # Validate signal
    raw_signal = str(decision.get("signal", "HOLD")).upper().strip()
    if raw_signal not in ("BUY", "SELL", "HOLD"):
        raw_signal = "HOLD"

    try:
        raw_conf = int(decision.get("confidence_score", 0))
    except (ValueError, TypeError):
        raw_conf = 50
    raw_conf = max(0, min(100, raw_conf))

    try:
        sl = float(decision.get("stop_loss", 0.0))
        tp = float(decision.get("take_profit", 0.0))
    except (ValueError, TypeError):
        sl = 0.0
        tp = 0.0

    logic = str(decision.get("logic", "Evaluated quantitative criteria."))

    # Rule 1: Confidence threshold check
    active_thresh = confidence_threshold if confidence_threshold is not None else config.CONFIDENCE_THRESHOLD
    if raw_conf < active_thresh and raw_signal != "HOLD":
        logger.info(
            f"[AI] {symbol} {raw_signal} signal suppressed to HOLD: "
            f"Confidence {raw_conf}% below threshold {active_thresh}%."
        )
        raw_signal = "HOLD"
        logic = f"[CONFIDENCE SUPPRESSED: {raw_conf}% < {active_thresh}%] " + logic

    # Rule 2: Geometric Stop-Loss / Take-Profit validation
    # For BUY: SL < Ask < TP
    # For SELL: TP < Bid < SL
    ref_price = ask if raw_signal == "BUY" else bid

    if raw_signal == "BUY":
        valid_stops = (sl > 0) and (tp > 0) and (sl < ref_price < tp)
        if not valid_stops:
            # Reconstruct with institutional standard 1.5x ATR SL and 3.0x ATR TP
            sl = round(ref_price - (1.5 * atr_h1), digits)
            tp = round(ref_price + (3.0 * atr_h1), digits)
            logger.info(f"[AI] Applied geometric 1.5x/3.0x ATR stops for {symbol} BUY: SL={sl}, TP={tp}")
    elif raw_signal == "SELL":
        valid_stops = (sl > 0) and (tp > 0) and (tp < ref_price < sl)
        if not valid_stops:
            sl = round(ref_price + (1.5 * atr_h1), digits)
            tp = round(ref_price - (3.0 * atr_h1), digits)
            logger.info(f"[AI] Applied geometric 1.5x/3.0x ATR stops for {symbol} SELL: SL={sl}, TP={tp}")
    else:
        sl = 0.0
        tp = 0.0

    final_decision = {
        "symbol": symbol,
        "signal": raw_signal,
        "confidence_score": raw_conf,
        "stop_loss": sl,
        "take_profit": tp,
        "logic": logic
    }

    logger.info(
        f"[AI] {symbol} Decision: {raw_signal} (Confidence: {raw_conf}%) | "
        f"SL: {sl} | TP: {tp} | Reason: {logic[:120]}..."
    )
    return final_decision
