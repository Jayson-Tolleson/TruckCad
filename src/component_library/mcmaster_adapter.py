from __future__ import annotations

"""McMaster-Carr Product Information API adapter.

Important: the adapter is fail-closed. Product/CAD use is disabled until the
operator confirms the approved API account, internal-only use, and written
permission for the intended CAD display workflow. It does not scrape the web,
construct CAD URLs, or cache product/model content.
"""

import hashlib
import json
import os
import re
import ssl
import subprocess
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlsplit
from urllib.request import HTTPSHandler, HTTPRedirectHandler, Request, build_opener

API_BASE = "https://api.mcmaster.com"
_API_HOST = "api.mcmaster.com"
_PART_NUMBER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{2,29}$")
_MAX_CAD_BYTES = 150 * 1024 * 1024


class McMasterAPIError(RuntimeError):
    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = int(status)


def _enabled(name: str) -> bool:
    return os.getenv(name, "false").strip().lower() in {"1", "true", "yes", "on"}


def _credentials_present() -> bool:
    return all((
        os.getenv("MCMASTER_API_USERNAME", "").strip(),
        os.getenv("MCMASTER_API_PASSWORD", ""),
        os.getenv("MCMASTER_PFX_PATH", "").strip(),
        os.getenv("MCMASTER_PFX_PASSWORD", ""),
    )) and Path(os.getenv("MCMASTER_PFX_PATH", "")).is_file()


def _authorization_ready() -> bool:
    """All three switches are deliberate operator acknowledgements, not defaults."""
    return (
        _enabled("MCMASTER_ENABLED")
        and _credentials_present()
        and _enabled("MCMASTER_API_INTERNAL_USE_AUTHORIZED")
        and _enabled("MCMASTER_API_PRODUCT_INTEGRATION_AUTHORIZED")
        and _enabled("MCMASTER_CAD_DISPLAY_AUTHORIZED")
    )


def get_mcmaster_adapter_status() -> dict[str, Any]:
    enabled = _enabled("MCMASTER_ENABLED")
    has_credentials = _credentials_present()
    internal_ok = _enabled("MCMASTER_API_INTERNAL_USE_AUTHORIZED")
    integration_ok = _enabled("MCMASTER_API_PRODUCT_INTEGRATION_AUTHORIZED")
    cad_ok = _enabled("MCMASTER_CAD_DISPLAY_AUTHORIZED")
    ready = enabled and has_credentials and internal_ok and integration_ok and cad_ok

    if ready:
        state = "adapter_ready"
        detail = "Approved API credentials and CAD-display authorization are configured."
    elif not has_credentials:
        state = "not_configured"
        detail = "Approved McMaster API username/password and client PFX are required."
    elif not enabled:
        state = "adapter_disabled"
        detail = "Credentials found; set MCMASTER_ENABLED=true after API onboarding."
    elif not internal_ok:
        state = "internal_use_authorization_required"
        detail = "Do not expose McMaster API information outside the authorized company environment. Confirm written API authorization first."
    elif not integration_ok:
        state = "product_integration_permission_required"
        detail = "McMaster's API terms restrict use in similar or replacement products/services. Written permission for this GeoParametric3D integration is required."
    else:
        state = "cad_display_permission_required"
        detail = "McMaster's published terms restrict CAD-model display and retention. Written permission for this viewport workflow is required before enabling downloads."

    return {
        "supplier": "McMaster-Carr",
        "state": state,
        "detail": detail,
        "provider_status": {
            "mcmaster_enabled": enabled,
            "has_credentials": has_credentials,
            "has_client_cert": bool(os.getenv("MCMASTER_PFX_PATH", "").strip()) and Path(os.getenv("MCMASTER_PFX_PATH", "")).is_file(),
            "internal_use_authorized": internal_ok,
            "product_integration_authorized": integration_ok,
            "cad_display_authorized": cad_ok,
            "api_ready": ready,
            "exact_part_number_lookup": True,
            "remote_cad_download": ready,
            "model_cache": False,
        },
    }


class _SameHostRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        host = urlsplit(newurl).hostname
        if host != _API_HOST:
            raise McMasterAPIError("McMaster API attempted a cross-host redirect; request stopped.", 502)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


@contextmanager
def _client_ssl_context() -> Iterator[ssl.SSLContext]:
    """Load the issued PKCS#12 client certificate without persisting PEM files."""
    pfx_path = Path(os.environ["MCMASTER_PFX_PATH"]).expanduser().resolve()
    pfx_password = os.environ["MCMASTER_PFX_PASSWORD"]
    if not pfx_path.is_file():
        raise McMasterAPIError("Configured McMaster PFX file does not exist.", 503)

    with tempfile.TemporaryDirectory(prefix="gp3d-mcmaster-mtls-") as temp_dir:
        cert_path = Path(temp_dir) / "client-cert.pem"
        key_path = Path(temp_dir) / "client-key.pem"
        env = os.environ.copy()
        env["GP3D_MCMASTER_PFX_PASSWORD"] = pfx_password

        commands = [
            ["openssl", "pkcs12", "-in", str(pfx_path), "-clcerts", "-nokeys", "-out", str(cert_path), "-passin", "env:GP3D_MCMASTER_PFX_PASSWORD"],
            ["openssl", "pkcs12", "-in", str(pfx_path), "-nocerts", "-nodes", "-out", str(key_path), "-passin", "env:GP3D_MCMASTER_PFX_PASSWORD"],
        ]
        for command in commands:
            try:
                proc = subprocess.run(command, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False, timeout=20)
                if proc.returncode != 0:
                    legacy = command[:1] + ["pkcs12", "-legacy"] + command[2:]
                    proc = subprocess.run(legacy, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False, timeout=20)
            except (OSError, subprocess.SubprocessError) as exc:
                raise McMasterAPIError(f"OpenSSL could not process the McMaster client PFX: {exc}", 503) from exc
            if proc.returncode != 0:
                raise McMasterAPIError("Could not load the McMaster client PFX with OpenSSL. Verify the PFX/password and OpenSSL installation.", 503)

        os.chmod(cert_path, 0o600)
        os.chmod(key_path, 0o600)
        context = ssl.create_default_context()
        try:
            context.load_cert_chain(certfile=str(cert_path), keyfile=str(key_path))
        except (OSError, ssl.SSLError) as exc:
            raise McMasterAPIError(f"Could not initialize McMaster client-certificate TLS: {exc}", 503) from exc
        yield context


def _request(context: ssl.SSLContext, method: str, path: str, token: str | None = None, body: dict[str, Any] | None = None, max_bytes: int = 4 * 1024 * 1024) -> tuple[int, bytes]:
    if not path.startswith("/v1/") or "\\" in path or "\x00" in path:
        raise McMasterAPIError("Rejected invalid McMaster API path.", 400)
    headers = {"Accept": "application/json, application/octet-stream", "User-Agent": "GeoParametric3D/ComponentLibrary"}
    data = None
    if body is not None:
        data = json.dumps(body, separators=(",", ":")).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = Request(API_BASE + path, data=data, headers=headers, method=method)
    opener = build_opener(HTTPSHandler(context=context), _SameHostRedirect())
    try:
        with opener.open(req, timeout=35) as response:
            payload = response.read(max_bytes + 1)
            if len(payload) > max_bytes:
                raise McMasterAPIError("McMaster response exceeded the configured transfer limit.", 413)
            return int(response.status), payload
    except HTTPError as exc:
        raw = exc.read(4096).decode("utf-8", errors="replace")
        try:
            detail = json.loads(raw).get("ErrorDescription") or json.loads(raw).get("ErrorMessage") or raw
        except Exception:
            detail = raw or exc.reason
        raise McMasterAPIError(f"McMaster API returned HTTP {exc.code}: {detail}", exc.code) from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise McMasterAPIError(f"McMaster API connection failed: {exc}", 502) from exc


def _login(context: ssl.SSLContext) -> str:
    code, raw = _request(context, "POST", "/v1/login", body={
        "UserName": os.environ["MCMASTER_API_USERNAME"],
        "Password": os.environ["MCMASTER_API_PASSWORD"],
    })
    try:
        token = str(json.loads(raw.decode("utf-8"))["AuthToken"])
    except Exception as exc:
        raise McMasterAPIError("McMaster login response did not contain an authorization token.", 502) from exc
    if code not in (200, 201) or not token:
        raise McMasterAPIError("McMaster login failed.", 401)
    return token


def _validate_part_number(part_number: str) -> str:
    pn = str(part_number or "").strip()
    if not _PART_NUMBER_RE.fullmatch(pn):
        raise McMasterAPIError("McMaster lookup requires an exact catalogue part number (not a description search).", 400)
    return pn


def extract_step_options(product: dict[str, Any]) -> list[dict[str, str]]:
    """Return only STEP links actually published by the API; no guessed URLs."""
    options: list[dict[str, str]] = []
    links = product.get("Links") if isinstance(product, dict) else None
    for link in links if isinstance(links, list) else []:
        if not isinstance(link, dict):
            continue
        label = str(link.get("Key") or "").strip()
        value = str(link.get("Value") or "").strip()
        parsed = urlsplit(value)
        decoded_path = unquote(parsed.path)
        if ("STEP" not in label.upper() or not value.startswith("/v1/cad/")
                or parsed.scheme or parsed.netloc or ".." in decoded_path.split("/")):
            continue
        option_id = hashlib.sha256((label + "\n" + value).encode("utf-8")).hexdigest()[:24]
        options.append({"id": option_id, "label": label, "_api_path": value})
    # Keep the exact ordering supplied by McMaster, but avoid duplicate link rows.
    unique: dict[str, dict[str, str]] = {}
    for option in options:
        unique.setdefault(option["id"], option)
    return list(unique.values())


def _subscribed_product(context: ssl.SSLContext, token: str, part_number: str) -> tuple[dict[str, Any], bool]:
    code, raw = _request(context, "PUT", "/v1/products", token=token,
                         body={"URL": f"https://mcmaster.com/{part_number}"})
    try:
        product = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise McMasterAPIError("McMaster product response was not valid JSON.", 502) from exc
    if code not in (200, 201) or not isinstance(product, dict):
        raise McMasterAPIError("McMaster did not return the requested product.", 502)
    returned_pn = str(product.get("PartNumber") or "").strip()
    if returned_pn and returned_pn.upper() != part_number.upper():
        raise McMasterAPIError("McMaster returned a different part number; refusing to substitute it.", 409)
    return product, code == 201


def _cleanup(context: ssl.SSLContext, token: str, part_number: str, remove_subscription: bool) -> None:
    if remove_subscription:
        try:
            _request(context, "DELETE", "/v1/products", token=token,
                     body={"URL": f"https://mcmaster.com/{part_number}"}, max_bytes=64 * 1024)
        except Exception:
            pass
    try:
        _request(context, "POST", "/v1/logout", token=token, max_bytes=64 * 1024)
    except Exception:
        pass


def search_mcmaster(query: str, limit: int = 20) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    q = (query or "").strip()
    if not q:
        return [], None
    status = get_mcmaster_adapter_status()
    if not status["provider_status"]["api_ready"]:
        if status["state"] in {"not_configured", "adapter_disabled"}:
            return [], None
        return [], {"status": 403, "detail": status["detail"]}
    try:
        pn = _validate_part_number(q)
        with _client_ssl_context() as context:
            token = _login(context)
            product = {}
            remove_subscription = False
            try:
                product, remove_subscription = _subscribed_product(context, token, pn)
            finally:
                _cleanup(context, token, pn, remove_subscription)
        options = extract_step_options(product)
        description = str(product.get("DetailDescription") or product.get("FamilyDescription") or pn)
        return [{
            "id": f"mcmaster:{pn}",
            "name": str(product.get("FamilyDescription") or description or pn),
            "manufacturer": "McMaster-Carr",
            "manufacturer_part_number": "",
            "mcmaster_part_number": pn,
            "description": description,
            "supplier": "McMaster-Carr",
            "source": "mcmaster_product_information_api",
            "availability": "live_catalog",
            "product_status": str(product.get("ProductStatus") or "Unknown"),
            "mcmaster_cad_options": [{"id": o["id"], "label": o["label"]} for o in options],
            "real_cad_available": bool(options),
        }], None
    except McMasterAPIError as exc:
        return [], {"status": exc.status, "detail": str(exc)}


def download_mcmaster_step(part_number: str, option_id: str) -> tuple[bytes, str, str]:
    """Fetch the selected API-provided STEP in memory; never write/cache its bytes."""
    status = get_mcmaster_adapter_status()
    if not status["provider_status"]["api_ready"]:
        raise McMasterAPIError(status["detail"], 403)
    pn = _validate_part_number(part_number)
    if not re.fullmatch(r"[a-f0-9]{24}", str(option_id or "")):
        raise McMasterAPIError("Invalid STEP option identifier.", 400)

    with _client_ssl_context() as context:
        token = _login(context)
        remove_subscription = False
        try:
            product, remove_subscription = _subscribed_product(context, token, pn)
            options = extract_step_options(product)
            selected = next((o for o in options if o["id"] == option_id), None)
            if not selected:
                raise McMasterAPIError("The selected STEP option is not present in McMaster's current product response.", 404)
            path = selected["_api_path"]
            _, content = _request(context, "GET", path, token=token, max_bytes=_MAX_CAD_BYTES)
            if not content or b"ISO-10303-21" not in content[:4096]:
                raise McMasterAPIError("McMaster returned data that does not appear to be a STEP file.", 422)
            filename = f"McMaster_{pn}.step"
            return content, filename, selected["label"]
        finally:
            _cleanup(context, token, pn, remove_subscription)
