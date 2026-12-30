#!/usr/bin/env python3
"""Run one low-volume LCSC keyword-search smoke test using protected env vars."""
from __future__ import annotations

import argparse
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src.component_library.lcsc_adapter import get_lcsc_adapter_status, search_lcsc  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("keyword", nargs="?", default="C21190", help="LCSC part number or MPN to search")
    parser.add_argument("--limit", type=int, default=5, choices=range(1, 11), help="Results to request (1-10)")
    args = parser.parse_args()

    status = get_lcsc_adapter_status()
    provider = status["provider_status"]
    print(json.dumps({
        "supplier": status["supplier"],
        "state": status["state"],
        "detail": status["detail"],
        "base_url": provider["base_url"],
        "environment": provider["environment"],
        "has_credentials": provider["has_credentials"],
        "terms_accepted": provider["terms_accepted"],
        "internal_access_confirmed": provider["internal_access_confirmed"],
    }, indent=2))
    if not provider["api_ready"]:
        return 2

    results, error = search_lcsc(args.keyword, limit=args.limit)
    if error:
        print(json.dumps({"status": "error", "error": error}, indent=2), file=sys.stderr)
        return 1

    print(json.dumps({
        "status": "success",
        "query": args.keyword,
        "count": len(results),
        "results": [{
            "lcsc_part_number": row.get("lcsc_part_number"),
            "manufacturer_part_number": row.get("manufacturer_part_number"),
            "manufacturer": row.get("manufacturer"),
            "description": row.get("description"),
            "price": row.get("price"),
            "currency": row.get("currency"),
            "stock": row.get("stock"),
            "source_attribution": row.get("source_attribution"),
        } for row in results],
    }, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
