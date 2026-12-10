"""
Aethelwulf Quantitative Capital - Autonomous AI Hedge Fund System
Account Manager Module: Dynamic Multi-Account & Multi-Broker Server Switcher
"""

import json
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional
import re

import config

logger = logging.getLogger("AccountManager")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

try:
    import MetaTrader5 as mt5
except ImportError:
    mt5 = None

ACCOUNTS_FILE = config.BASE_DIR / "accounts.json"


def load_accounts_registry() -> Dict[str, Any]:
    """
    Loads all registered trading accounts from accounts.json.
    Initializes from config/.env if file does not exist.
    """
    if not ACCOUNTS_FILE.exists():
        default_acc_id = f"acc_{config.MT5_LOGIN}" if config.MT5_LOGIN else "acc_default"
        default_doc = {
            "active_account_id": default_acc_id,
            "accounts": [
                {
                    "id": default_acc_id,
                    "label": f"Default Account ({config.MT5_SERVER or 'MT5'})",
                    "login": config.MT5_LOGIN or 0,
                    "password": config.MT5_PASSWORD or "",
                    "server": config.MT5_SERVER or "MetaQuotes-Demo",
                    "path": config.MT5_PATH or r"C:\Program Files\MetaTrader 5\terminal64.exe"
                }
            ]
        }
        save_accounts_registry(default_doc)
        return default_doc

    try:
        with open(ACCOUNTS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict) and "accounts" in data:
                return data
            return {"active_account_id": "", "accounts": []}
    except Exception as e:
        logger.error(f"[SYSTEM] Failed loading accounts registry: {e}")
        return {"active_account_id": "", "accounts": []}


def save_accounts_registry(doc: Dict[str, Any]) -> bool:
    """
    Safely writes accounts registry to accounts.json atomically.
    """
    try:
        temp_file = ACCOUNTS_FILE.with_suffix(".tmp")
        with open(temp_file, "w", encoding="utf-8") as f:
            json.dump(doc, f, indent=2)
        temp_file.replace(ACCOUNTS_FILE)
        return True
    except Exception as e:
        logger.error(f"[SYSTEM] Failed saving accounts registry: {e}")
        return False


def get_active_account() -> Optional[Dict[str, Any]]:
    """
    Retrieves the currently selected active broker account configuration.
    """
    doc = load_accounts_registry()
    active_id = doc.get("active_account_id")
    for acc in doc.get("accounts", []):
        if acc.get("id") == active_id:
            return acc
    # Fallback to first
    accounts = doc.get("accounts", [])
    return accounts[0] if accounts else None


def get_safe_accounts_list() -> Dict[str, Any]:
    """
    Returns sanitized account list with masked passwords for the web dashboard.
    """
    doc = load_accounts_registry()
    active_id = doc.get("active_account_id")
    safe_list = []

    for acc in doc.get("accounts", []):
        safe_list.append({
            "id": acc.get("id"),
            "label": acc.get("label", f"Account #{acc.get('login')}"),
            "login": acc.get("login"),
            "server": acc.get("server"),
            "path": acc.get("path"),
            "is_active": acc.get("id") == active_id
        })

    return {
        "active_account_id": active_id,
        "accounts": safe_list
    }


def switch_account(account_id: str) -> Dict[str, Any]:
    """
    Dynamically switches active MT5 broker account:
      1. Finds account credentials in registry
      2. Authenticates directly with MT5 terminal
      3. Verifies connection, equity, and balance
      4. Updates active_account_id and runtime config
    """
    doc = load_accounts_registry()
    target_acc = None
    for acc in doc.get("accounts", []):
        if acc.get("id") == account_id:
            target_acc = acc
            break

    if not target_acc:
        return {
            "status": "error",
            "message": f"Account '{account_id}' not found in registry."
        }

    raw_login = target_acc.get("login", 0)
    digits = re.sub(r"\D", "", str(raw_login))
    login_int = int(digits) if digits else 0
    password = str(target_acc.get("password", "")).strip()
    server = str(target_acc.get("server", "")).strip()
    path = target_acc.get("path") or r"C:\Program Files\MetaTrader 5\terminal64.exe"

    if mt5 is None:
        doc["active_account_id"] = account_id
        save_accounts_registry(doc)
        return {
            "status": "success",
            "message": f"Switched to simulated account '{target_acc.get('label')}' (MT5 package offline)",
            "account": target_acc,
            "equity": 100000.0,
            "balance": 100000.0
        }

    logger.info(f"[SYSTEM] Switching MT5 terminal to Account #{login_int} on Server '{server}'...")

    # Ensure MT5 is initialized
    init_params = {"timeout": 15000}
    if path:
        init_params["path"] = path

    # Attempt direct login with password (and unquoted variant if URL-encoded characters present)
    import urllib.parse
    passwords_to_try = [password]
    unquoted = urllib.parse.unquote(password)
    if unquoted != password and unquoted not in passwords_to_try:
        passwords_to_try.append(unquoted)

    authorized = False
    used_password = password
    for pwd in passwords_to_try:
        authorized = mt5.login(login=login_int, password=pwd, server=server)
        if authorized:
            used_password = pwd
            break

    if not authorized:
        # If terminal was not initialized, initialize and retry
        logger.warning(f"[SYSTEM] Direct login failed. Re-initializing terminal at {path}...")
        mt5.shutdown()
        for pwd in passwords_to_try:
            connected = mt5.initialize(path=path, login=login_int, password=pwd, server=server, timeout=15000)
            if connected and mt5.account_info():
                authorized = True
                used_password = pwd
                break

        if not authorized:
            err = mt5.last_error()
            logger.error(f"[SYSTEM] MT5 account switch failed: {err}")
            return {
                "status": "error",
                "message": f"Login rejected by broker server '{server}': {err}"
            }

    acc_info = mt5.account_info()
    if not acc_info:
        err = mt5.last_error()
        return {
            "status": "error",
            "message": f"Account authenticated but account_info returned None: {err}"
        }

    # Update active account in registry
    doc["active_account_id"] = account_id
    save_accounts_registry(doc)

    # Update runtime config
    config.MT5_LOGIN = login_int
    config.MT5_PASSWORD = password
    config.MT5_SERVER = server
    if path:
        config.MT5_PATH = path

    logger.info(
        f"[SYSTEM] Successfully switched to Account #{acc_info.login} ({acc_info.name}) | "
        f"Server: {acc_info.server} | Equity: ${acc_info.equity:,.2f}"
    )

    return {
        "status": "success",
        "message": f"Successfully connected to {acc_info.name or 'Account'} #{acc_info.login} ({acc_info.server})",
        "account_id": account_id,
        "login": acc_info.login,
        "server": acc_info.server,
        "name": acc_info.name,
        "equity": float(acc_info.equity),
        "balance": float(acc_info.balance),
        "leverage": acc_info.leverage,
        "currency": acc_info.currency
    }


def add_account(
    label: str,
    login: int,
    password: str,
    server: str,
    path: Optional[str] = None,
    switch_now: bool = False
) -> Dict[str, Any]:
    """
    Registers a new broker account into accounts.json and optionally switches immediately.
    """
    doc = load_accounts_registry()
    acc_id = f"acc_{login}"

    # Check if exists, update or append
    existing = False
    new_acc = {
        "id": acc_id,
        "label": label.strip() or f"Account #{login} ({server})",
        "login": int(login),
        "password": password.strip(),
        "server": server.strip(),
        "path": path.strip() if path else r"C:\Program Files\MetaTrader 5\terminal64.exe"
    }

    for i, a in enumerate(doc.get("accounts", [])):
        if a.get("id") == acc_id or a.get("login") == login:
            doc["accounts"][i] = new_acc
            existing = True
            break

    if not existing:
        doc["accounts"].append(new_acc)

    save_accounts_registry(doc)
    logger.info(f"[SYSTEM] Registered broker account #{login} ({server}) into accounts.json")

    if switch_now:
        return switch_account(acc_id)

    return {
        "status": "success",
        "message": f"Account #{login} registered successfully.",
        "account_id": acc_id
    }


def delete_account(account_id: str) -> Dict[str, Any]:
    """
    Deletes an account from the registry (cannot delete the last remaining account).
    """
    doc = load_accounts_registry()
    accounts = doc.get("accounts", [])
    
    if len(accounts) <= 1:
        return {"status": "error", "message": "Cannot delete the only registered account."}

    doc["accounts"] = [a for a in accounts if a.get("id") != account_id]
    
    # If active was deleted, fall back to first
    if doc.get("active_account_id") == account_id:
        doc["active_account_id"] = doc["accounts"][0]["id"]
        switch_account(doc["accounts"][0]["id"])

    save_accounts_registry(doc)
    return {"status": "success", "message": f"Account {account_id} removed."}
