"""Shared NVIDIA API client for JSON-based decision and audit requests."""

import json
import logging
from typing import Any, Dict, List, Optional, Union

import requests

import config

logger = logging.getLogger("NVIDIAClient")

CHAT_COMPLETIONS_URL = "https://integrate.api.nvidia.com/v1/chat/completions"


def generate_json(
    system_prompt: str,
    user_prompt: str,
    timeout: int = 45
) -> Optional[Union[Dict[str, Any], List[Any]]]:
    """Request a JSON response from the configured NVIDIA-hosted model."""
    api_key = config.NVIDIA_API_KEY
    if not api_key or api_key == "your_nvidia_api_key_here":
        logger.warning("[NVIDIA] NVIDIA_API_KEY is not configured.")
        return None

    payload = {
        "model": config.NVIDIA_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        "temperature": 0.1
    }

    try:
        response = requests.post(
            CHAT_COMPLETIONS_URL,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Accept": "application/json",
                "Content-Type": "application/json"
            },
            json=payload,
            timeout=timeout
        )
        response.raise_for_status()
    except requests.HTTPError as error:
        status = error.response.status_code if error.response is not None else "unknown"
        logger.error("[NVIDIA] API returned HTTP %s.", status)
        return None
    except requests.RequestException as error:
        logger.error("[NVIDIA] API request failed: %s", error)
        return None

    try:
        content = response.json()["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as error:
        logger.error("[NVIDIA] API response did not contain a chat completion: %s", error)
        return None

    if not isinstance(content, str):
        logger.error("[NVIDIA] API response content was not text.")
        return None

    raw_text = content.strip()
    if raw_text.startswith("```json"):
        raw_text = raw_text[7:]
    elif raw_text.startswith("```"):
        raw_text = raw_text[3:]
    if raw_text.endswith("```"):
        raw_text = raw_text[:-3]

    try:
        result = json.loads(raw_text.strip())
    except json.JSONDecodeError as error:
        logger.error("[NVIDIA] Model response was not valid JSON: %s", error)
        return None
    if isinstance(result, (dict, list)):
        return result
    logger.error("[NVIDIA] Model response was not a JSON object or array.")
    return None
