from __future__ import annotations

import os
from typing import Any


def get_grainger_adapter_status() -> dict[str, Any]:
    enabled = os.getenv("GRAINGER_ENABLED", "false").strip().lower() in {"1", "true", "yes", "on"}
    has_key = bool(os.getenv("GRAINGER_API_KEY", "").strip())
    if enabled and has_key:
        state = "adapter_ready"
        detail = "Grainger adapter enabled."
    elif has_key:
        state = "adapter_disabled"
        detail = "API key present; set GRAINGER_ENABLED=true to activate."
    else:
        state = "not_configured"
        detail = "No self-serve Grainger API configured; enterprise/punchout or aggregator key required."
    return {
        "supplier": "Grainger",
        "state": state,
        "detail": detail,
        "provider_status": {
            "grainger_enabled": enabled,
            "has_credentials": has_key,
        },
    }


def search_grainger(query: str, limit: int = 20) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    q = (query or "").strip()
    st = get_grainger_adapter_status()
    if not q or not st["provider_status"]["grainger_enabled"]:
        return [], None
    return [], {"status": 501, "detail": "Grainger upstream transport not configured."}
