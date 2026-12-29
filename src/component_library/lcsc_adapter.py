from __future__ import annotations

"""LCSC Product API adapter using the current documented SHA-256 signature.

The adapter is deliberately disabled by default. It only calls the official
keyword-search endpoint; it does not scrape LCSC, bulk-download catalogue data,
or retrieve/copy datasheets, images, or CAD assets.
"""

import hashlib
import json
import os
import secrets
import string
import time
from collections import OrderedDict
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote_plus, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

DEFAULT_SANDBOX_BASE_URL = "https://sandbox-api.lcsc.com"
KEYWORD_SEARCH_PATH = "/rest/api/agent/product/v1/keywordsearch"
MAX_PAGE_SIZE = 30
DEFAULT_TIMEOUT = 15.0


class _RejectRedirects(HTTPRedirectHandler):
    """Do not forward signed API headers to a redirect target."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _urlopen_no_redirect(req: Request, timeout: float):
    return build_opener(_RejectRedirects).open(req, timeout=timeout)


class LCSCAPIError(RuntimeError):
    def __init__(self, message: str, status: int = 502, code: int | None = None):
        super().__init__(message)
        self.status = int(status)
        self.code = code


def _enabled(name: str) -> bool:
    return os.getenv(name, "false").strip().lower() in {"1", "true", "yes", "on"}


def _setting(primary: str, alias: str = "") -> str:
    return (os.getenv(primary, "") or (os.getenv(alias, "") if alias else "")).strip()


def lcsc_base_url() -> str:
    # Public LCSC authentication documentation's example uses sandbox. Do not
    # infer a production hostname; operators must set the URL supplied by LCSC.
    return (os.getenv("LCSC_API_BASE_URL", "") or DEFAULT_SANDBOX_BASE_URL).strip().rstrip("/")


def _valid_base_url(value: str) -> bool:
    parsed = urlsplit(value)
    return bool(
        parsed.scheme == "https" and parsed.netloc and parsed.path in {"", "/"}
        and not parsed.username and not parsed.password and not parsed.query and not parsed.fragment
    )


def convert_recursive(obj: Any) -> str:
    """Match LCSC's documented recursive business-parameter conversion."""
    if obj is None:
        return ""
    if isinstance(obj, dict):
        normalized = OrderedDict()
        for key in sorted(obj.keys()):
            normalized[str(key)] = convert_recursive(obj[key])
        return json.dumps(normalized, separators=(",", ":"), ensure_ascii=False)
    if isinstance(obj, list):
        return json.dumps([convert_recursive(item) for item in obj], separators=(",", ":"), ensure_ascii=False)
    if isinstance(obj, bool):
        # The official sample calls str(value); keep the API sample's "True" /
        # "False" behavior rather than silently changing the signed payload.
        return str(obj)
    return str(obj)


def build_auth_headers(
    payload: dict[str, Any],
    app_key: str,
    secret: str,
    *,
    nonce: str | None = None,
    timestamp: int | str | None = None,
) -> dict[str, str]:
    """Build LCSC key/nonce/timestamp/signature headers using SHA-256."""
    if not app_key or not secret:
        raise ValueError("LCSC API key and secret are required")
    nonce_value = nonce or "".join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(16))
    if len(nonce_value) != 16 or any(ch not in string.ascii_lowercase + string.digits for ch in nonce_value):
        raise ValueError("LCSC nonce must contain exactly 16 lowercase letters or digits")
    timestamp_value = str(int(time.time()) if timestamp is None else timestamp)
    if not timestamp_value.isdigit():
        raise ValueError("LCSC timestamp must be Unix seconds")

    sign_param = f"key={app_key}&nonce={nonce_value}&secret={secret}&timestamp={timestamp_value}"
    param_map = OrderedDict(sorted(
        {str(k): convert_recursive(v) for k, v in payload.items() if v is not None}.items()
    ))
    if param_map:
        query = "&".join(
            f"{quote_plus(key)}={quote_plus(value)}" for key, value in param_map.items()
        )
        sign_param = f"{sign_param}&{query}"

    signature = hashlib.sha256(sign_param.encode("utf-8")).hexdigest()
    return {
        "key": app_key,
        "nonce": nonce_value,
        "timestamp": timestamp_value,
        "signature": signature,
    }


def get_lcsc_adapter_status() -> dict[str, Any]:
    api_key = _setting("LCSC_API_KEY", "LCSC_APP_KEY")
    api_secret = _setting("LCSC_API_SECRET", "LCSC_APP_SECRET")
    enabled = _enabled("LCSC_ENABLED")
    terms_accepted = _enabled("LCSC_API_TERMS_ACCEPTED")
    internal_access_confirmed = _enabled("LCSC_INTERNAL_ACCESS_CONFIRMED")
    base_url = lcsc_base_url()
    has_credentials = bool(api_key and api_secret)
    valid_base = _valid_base_url(base_url)
    hostname = urlsplit(base_url).hostname or ""
    environment = "sandbox" if hostname == "sandbox-api.lcsc.com" else ("custom" if valid_base else "invalid")
    ready = enabled and has_credentials and terms_accepted and internal_access_confirmed and valid_base

    if not has_credentials:
        state = "credentials_pending"
        detail = "LCSC API credentials have not been configured. Enter the issued App Key and App Secret in the protected server environment."
    elif not valid_base:
        state = "invalid_base_url"
        detail = "LCSC API base URL must be an HTTPS origin without embedded credentials, query, or fragment."
    elif not terms_accepted:
        state = "terms_review_required"
        detail = "Review the LCSC API agreement and confirm the approved use with LCSC_API_TERMS_ACCEPTED=true before enabling supplier queries."
    elif not internal_access_confirmed:
        state = "internal_access_review_required"
        detail = "Confirm that only authorized internal users can access LCSC-derived results, then set LCSC_INTERNAL_ACCESS_CONFIRMED=true. This flag is an operator acknowledgement, not an access-control mechanism."
    elif not enabled:
        state = "adapter_disabled"
        detail = "Credentials are configured; set LCSC_ENABLED=true only after whitelist, API terms, and deployment access controls are verified."
    else:
        state = "adapter_ready"
        detail = f"LCSC SHA-256 keyword-search adapter enabled ({environment}: {base_url})."

    return {
        "supplier": "LCSC",
        "state": state,
        "detail": detail,
        "provider_status": {
            "lcsc_enabled": enabled,
            "api_ready": ready,
            "has_credentials": has_credentials,
            "terms_accepted": terms_accepted,
            "internal_access_confirmed": internal_access_confirmed,
            "base_url": base_url,
            "environment": environment,
            "authentication": "sha256",
            "keyword_search": ready,
            "product_details": False,
            "cad_download": False,
        },
    }


def _api_request(path: str, payload: dict[str, Any]) -> dict[str, Any]:
    status = get_lcsc_adapter_status()
    provider = status["provider_status"]
    if not provider["api_ready"]:
        raise LCSCAPIError(status["detail"], 503)

    base_url = provider["base_url"]
    url = f"{base_url}{path}?{urlencode(payload, doseq=True)}"
    headers = build_auth_headers(
        payload,
        _setting("LCSC_API_KEY", "LCSC_APP_KEY"),
        _setting("LCSC_API_SECRET", "LCSC_APP_SECRET"),
    )
    headers.update({"Accept": "application/json", "User-Agent": "GeoParametric3D-ComponentLibrary/1.0"})
    req = Request(url, headers=headers, method="GET")

    try:
        with _urlopen_no_redirect(req, timeout=DEFAULT_TIMEOUT) as response:
            raw = response.read(4 * 1024 * 1024 + 1)
            if len(raw) > 4 * 1024 * 1024:
                raise LCSCAPIError("LCSC response exceeded the 4 MiB safety limit", 502)
            data = json.loads(raw.decode("utf-8", errors="strict") or "{}")
    except HTTPError as exc:
        body = exc.read(8192).decode("utf-8", errors="replace")
        if exc.code == 403:
            detail = "LCSC rejected the source IP or API permission (HTTP 403). Verify the GeoParametric3D VM's outbound IP whitelist and account entitlement."
        elif exc.code == 429:
            detail = "LCSC per-minute rate limit reached (HTTP 429). Reduce query frequency and respect the account quota."
        elif exc.code == 430:
            detail = "LCSC daily request quota reached (HTTP 430). Wait for quota reset or ask the account manager about limits."
        else:
            detail = f"LCSC HTTP {exc.code}: {body[:1200] or exc.reason}"
        raise LCSCAPIError(detail, exc.code) from exc
    except (URLError, TimeoutError) as exc:
        raise LCSCAPIError(f"LCSC connection failed: {exc}", 502) from exc
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise LCSCAPIError("LCSC returned a non-JSON or invalid UTF-8 response", 502) from exc

    if not isinstance(data, dict):
        raise LCSCAPIError("LCSC response root is not a JSON object", 502)
    code = data.get("code")
    success = data.get("success")
    if success is False or (code is not None and str(code) != "200"):
        detail = str(data.get("message") or f"LCSC business error code {code}")
        if str(code) in {"5002", "403"}:
            detail = "LCSC reports that this server IP is not authorized. Check the VM's public outbound IPv4 whitelist."
        elif str(code) == "5003":
            detail = "LCSC reports that API access is not enabled for this credential set."
        elif str(code) == "4005":
            detail = "LCSC rejected the SHA-256 signature. Check the App Key/Secret, system clock, and exact signed query parameters."
        raise LCSCAPIError(detail, 502, int(code) if str(code).isdigit() else None)
    return data


def _find_product_rows(result: Any) -> list[dict[str, Any]]:
    if isinstance(result, list):
        return [item for item in result if isinstance(item, dict)]
    if not isinstance(result, dict):
        return []
    for key in ("products", "productList", "items", "records", "rows", "list", "data"):
        value = result.get(key)
        rows = _find_product_rows(value)
        if rows:
            return rows
    # Some API revisions return a single product object directly.
    part_keys = {"productNumber", "productNo", "partNumber", "lcscPartNumber", "sku", "mpn"}
    if any(key in result for key in part_keys):
        return [result]
    return []


def _first(item: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        value = item.get(key)
        if value not in (None, ""):
            return value
    return None


def _normalize_product(item: dict[str, Any], index: int) -> dict[str, Any]:
    lcsc_pn = str(_first(item, "productNumber", "productNo", "partNumber", "lcscPartNumber", "LCSCPartNumber", "sku", "product_number") or "").strip()
    mpn = str(_first(item, "mpn", "manufacturerPartNumber", "manufacturerPartNo", "model", "partModel", "manufacturer_part_number") or "").strip()
    manufacturer = str(_first(item, "manufacturer", "brand", "brandName", "manufacturerName", "vendorName") or "").strip()
    description = str(_first(item, "description", "productName", "name", "productTitle", "title") or mpn or lcsc_pn or "LCSC component").strip()
    category = str(_first(item, "category", "categoryName", "catalogName") or "").strip()
    price = _first(item, "price", "unitPrice", "usdPrice", "referencePrice")
    stock = _first(item, "stock", "inventory", "stockQty", "quantity", "availableQuantity")
    currency = str(_first(item, "currency", "priceCurrency") or "USD").strip()
    datasheet = _first(item, "datasheetUrl", "datasheetURL", "datasheet", "pdfUrl")
    image = _first(item, "imageUrl", "imageURL", "productImage")
    identity = lcsc_pn or mpn or f"result-{index + 1}"
    return {
        "id": f"lcsc:{identity}",
        "name": mpn or lcsc_pn or description,
        "manufacturer": manufacturer or "Not specified",
        "manufacturer_part_number": mpn,
        "lcsc_part_number": lcsc_pn,
        "description": description,
        "category": category,
        "supplier": "LCSC",
        "source": "lcsc_keywordsearch",
        "availability": "live_catalog",
        "price": price,
        "currency": currency,
        "stock": stock,
        "datasheet_url": str(datasheet) if datasheet else None,
        "image_url": str(image) if image else None,
        "source_attribution": "LCSC",
    }


def search_lcsc(query: str, limit: int = 20) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    keyword = str(query or "").strip()[:160]
    if not keyword:
        return [], None
    state = get_lcsc_adapter_status()
    if not state["provider_status"].get("api_ready"):
        return [], None

    page_size = max(1, min(int(limit or 20), MAX_PAGE_SIZE))
    payload = {
        "keyword": keyword,
        "offset": "1",
        "limit": str(page_size),
        "returnInformation": "All",
        "currency": "USD",
        "inStockOnly": "false",
    }
    try:
        response = _api_request(KEYWORD_SEARCH_PATH, payload)
    except LCSCAPIError as exc:
        error = {"status": exc.status, "detail": str(exc)}
        if exc.code is not None:
            error["code"] = exc.code
        return [], error

    result = response.get("result")
    rows = _find_product_rows(result)
    normalized = [_normalize_product(row, i) for i, row in enumerate(rows)]
    return normalized[:page_size], None
