from __future__ import annotations

from typing import Any

from src.catalog_service import CatalogService


def _normalize_result(item: dict[str, Any], idx: int) -> dict[str, Any]:
    mpn = str(item.get("manufacturer_part_number") or item.get("mpn") or "").strip()
    dkpn = str(item.get("digikey_part_number") or item.get("dkpn") or "").strip()
    desc = str(item.get("description") or mpn or dkpn or "DigiKey component").strip()
    source = str(item.get("source") or "digikey_v4").strip()
    cid = dkpn or mpn or f"dk-{idx}"
    return {
        "id": f"digikey:{cid}",
        "name": mpn or dkpn or desc,
        "manufacturer": str(item.get("manufacturer") or "DigiKey"),
        "manufacturer_part_number": mpn,
        "digikey_part_number": dkpn,
        "description": desc,
        "supplier": "DigiKey",
        "source": source,
        "availability": "stub_fallback" if source == "stub" else "live_catalog",
    }


def get_digikey_adapter_status() -> dict[str, Any]:
    svc = CatalogService()
    st = svc.status()
    enabled = bool(st.get("digikey_enabled"))
    has_creds = bool(st.get("has_credentials"))
    if enabled and has_creds:
        state = "adapter_ready"
        detail = f"DigiKey V4 adapter active ({st.get('base_url')}); sandbox auth pending portal entitlement if 403."
    elif has_creds:
        state = "adapter_disabled"
        detail = "Credentials configured; set DIGIKEY_ENABLED=true to activate."
    else:
        state = "not_configured"
        detail = "DigiKey credentials not configured."
    return {
        "supplier": "DigiKey",
        "state": state,
        "detail": detail,
        "provider_status": st,
    }


def search_digikey(query: str, limit: int = 20) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    q = (query or "").strip()
    if not q:
        return [], None
    svc = CatalogService()
    if not svc.enabled:
        return [], None
    payload = svc.search(q, limit=max(1, min(int(limit or 20), 50)))
    raw_results = payload.get("results") or []
    normalized = [_normalize_result(r, i) for i, r in enumerate(raw_results) if isinstance(r, dict)]
    err = payload.get("error")
    return normalized, err if isinstance(err, dict) else None
