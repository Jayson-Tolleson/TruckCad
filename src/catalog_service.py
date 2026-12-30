from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any

from src.digikey_v4_client import DigiKeyAPIError, DigiKeyV4Client


def _enabled(name: str) -> bool:
    return os.getenv(name, "false").strip().lower() in {
        "1", "true", "yes", "on"
    }


class CatalogService:
    """DigiKey Sandbox service with a bounded local search-response cache."""

    def __init__(self) -> None:
        self.enabled = _enabled("DIGIKEY_ENABLED")
        self.client = DigiKeyV4Client()
        self.cache_dir = Path(os.getenv(
            "DIGIKEY_CACHE_DIR",
            "/var/cache/geoparametric3d/digikey_v4"
        ))
        self.cache_ttl = max(
            0, int(os.getenv("DIGIKEY_CACHE_TTL_S", "900"))
        )

    def status(self) -> dict[str, Any]:
        return {
            "digikey_enabled": self.enabled,
            "has_credentials": self.client.has_credentials,
            "base_url": self.client.BASE_URL,
            "environment": "sandbox",
            "locale_site": self.client.locale_site,
            "locale_language": self.client.locale_language,
            "locale_currency": self.client.locale_currency,
            "cache_ttl_seconds": self.cache_ttl,
            "authentication": "not_checked",
        }

    def _cache_path(self, query: str, limit: int) -> Path:
        key = hashlib.sha256(
            f"sandbox|{query.casefold()}|{limit}".encode("utf-8")
        ).hexdigest()
        return self.cache_dir / f"{key}.json"

    def search(self, query: str, limit: int = 20) -> dict[str, Any]:
        q = str(query or "").strip()
        limit = max(1, min(int(limit), 50))
        if not q:
            return {"results": [], "source": "digikey_sandbox"}

        cache_path = self._cache_path(q, limit)
        if self.cache_ttl:
            try:
                if time.time() - cache_path.stat().st_mtime < self.cache_ttl:
                    cached = json.loads(cache_path.read_text(encoding="utf-8"))
                    if isinstance(cached, dict):
                        cached["cached"] = True
                        return cached
            except (OSError, ValueError):
                pass

        try:
            payload = self.client.search_keyword(q, limit=limit)
        except DigiKeyAPIError as exc:
            return {
                "results": [],
                "source": "digikey_sandbox",
                "error": {
                    "message": str(exc),
                    "status_code": exc.status_code,
                },
            }

        products = payload.get("Products") or []
        results = []
        for product in products:
            if not isinstance(product, dict):
                continue

            manufacturer = product.get("Manufacturer") or {}
            description = product.get("ProductDescription") or {}
            if isinstance(manufacturer, dict):
                manufacturer = manufacturer.get("Value", "")
            if isinstance(description, dict):
                description = description.get("Description", "")

            results.append({
                "manufacturer": str(manufacturer or ""),
                "manufacturer_part_number": str(
                    product.get("ManufacturerPartNumber") or ""
                ),
                "digikey_part_number": str(
                    product.get("DigiKeyProductNumber") or ""
                ),
                "description": str(description or ""),
                "source": "digikey_sandbox",
                "raw": product,
            })

        result = {
            "results": results,
            "source": "digikey_sandbox",
            "cached": False,
            "sandbox_notice": (
                "Sandbox results are test data and may not match the search term "
                "or represent live inventory or pricing."
            ),
        }

        if self.cache_ttl:
            try:
                self.cache_dir.mkdir(parents=True, exist_ok=True)
                temp = cache_path.with_suffix(".tmp")
                temp.write_text(json.dumps(result), encoding="utf-8")
                os.replace(temp, cache_path)
            except OSError:
                pass

        return result
