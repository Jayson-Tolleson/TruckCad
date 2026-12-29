from __future__ import annotations

import os
from pathlib import Path
from typing import Any


def get_mcmaster_adapter_status() -> dict[str, Any]:
    enabled = os.getenv("MCMASTER_ENABLED", "false").strip().lower() in {"1", "true", "yes", "on"}
    pfx_path = os.getenv("MCMASTER_PFX_PATH", "").strip()
    has_cert = bool(pfx_path and Path(pfx_path).is_file())
    if enabled and has_cert:
        state = "adapter_ready"
        detail = "McMaster-Carr adapter enabled."
    elif has_cert:
        state = "adapter_disabled"
        detail = "Client cert present; set MCMASTER_ENABLED=true to activate."
    else:
        state = "not_configured"
        detail = "Approved McMaster-Carr account + .pfx certificate required."
    return {
        "supplier": "McMaster-Carr",
        "state": state,
        "detail": detail,
        "provider_status": {
            "mcmaster_enabled": enabled,
            "has_client_cert": has_cert,
        },
    }


def search_mcmaster(query: str, limit: int = 20) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    q = (query or "").strip()
    st = get_mcmaster_adapter_status()
    if not q or not st["provider_status"]["mcmaster_enabled"]:
        return [], None
    return [], {"status": 501, "detail": "McMaster-Carr upstream transport not configured."}
