from __future__ import annotations

import json
import os
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


_NA_TOKENS = {"", "n/a", "na", "none", "null", "-"}


def _clean_part_number(value: Any) -> str:
    text = str(value or "").strip()
    return "" if text.lower() in _NA_TOKENS else text


def _normalize_result(item: dict[str, Any], idx: int) -> dict[str, Any]:
    mpn = _clean_part_number(item.get("ManufacturerPartNumber") or item.get("manufacturer_part_number"))
    mouser_pn = _clean_part_number(item.get("MouserPartNumber") or item.get("mouser_part_number"))
    desc = _clean_part_number(item.get("Description") or item.get("description")) or mpn or mouser_pn or "Mouser part"
    cid = mouser_pn or (f"{mpn}-{idx}" if mpn else f"ms-{idx}")
    return {
        "id": f"mouser:{cid}",
        "name": mpn or mouser_pn or desc,
        "manufacturer": _clean_part_number(item.get("Manufacturer") or item.get("manufacturer")) or "Mouser",
        "manufacturer_part_number": mpn,
        "mouser_part_number": mouser_pn,
        "description": desc,
        "supplier": "Mouser",
        "source": "mouser_v1",
        "availability": "live_catalog",
    }


def get_mouser_adapter_status() -> dict[str, Any]:
    enabled = os.getenv("MOUSER_ENABLED", "false").strip().lower() in {"1", "true", "yes", "on"}
    base_url = (os.getenv("MOUSER_BASE_URL", "https://api.mouser.com") or "https://api.mouser.com").rstrip("/")
    has_key = bool(os.getenv("MOUSER_SEARCH_API_KEY", "").strip())
    if enabled and has_key:
        state = "adapter_ready"
        detail = f"Mouser Search API adapter active ({base_url})."
    elif has_key:
        state = "adapter_disabled"
        detail = "Search API key configured; set MOUSER_ENABLED=true to activate."
    else:
        state = "not_configured"
        detail = "Request a Mouser Search API key (separate from Order/Cart keys) to enable live search."
    return {
        "supplier": "Mouser",
        "state": state,
        "detail": detail,
        "provider_status": {
            "mouser_enabled": enabled,
            "base_url": base_url,
            "has_credentials": has_key,
        },
    }


def search_mouser(query: str, limit: int = 20) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    q = (query or "").strip()
    if not q:
        return [], None
    st = get_mouser_adapter_status()
    ps = st["provider_status"]
    api_key = os.getenv("MOUSER_SEARCH_API_KEY", "").strip()
    if not ps["mouser_enabled"] or not api_key:
        return [], None

    records = max(1, min(int(limit or 20), 50))
    url = f"{ps['base_url']}/api/v1/search/keyword?{urlencode({'apiKey': api_key})}"
    payload = {
        "SearchByKeywordRequest": {
            "keyword": q,
            "records": records,
            "startingRecord": 0,
            "searchOptions": "None",
        }
    }
    req = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json"},
    )
    try:
        with urlopen(req, timeout=15.0) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace") or "{}")
    except HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        return [], {"status": exc.code, "detail": body or exc.reason}
    except (URLError, TimeoutError, ValueError) as exc:
        return [], {"status": 502, "detail": str(exc)}

    errors = data.get("Errors") or []
    parts = ((data.get("SearchResults") or {}).get("Parts")) or []
    normalized = [_normalize_result(p, i) for i, p in enumerate(parts) if isinstance(p, dict)]
    err = {"status": 400, "detail": errors} if errors and not normalized else None
    return normalized, err
