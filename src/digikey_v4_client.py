from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import requests


class DigiKeyAPIError(RuntimeError):
    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class DigiKeyV4Client:
    """DigiKey Product Information V4 client, explicitly restricted to Sandbox."""

    BASE_URL = "https://sandbox-api.digikey.com"
    TOKEN_URL = BASE_URL + "/v1/oauth2/token"
    SEARCH_URL = BASE_URL + "/products/v4/search/keyword"

    def __init__(self) -> None:
        self.client_id = os.getenv("DIGIKEY_CLIENT_ID", "").strip()
        self.client_secret = os.getenv("DIGIKEY_CLIENT_SECRET", "").strip()
        self.locale_site = os.getenv("DIGIKEY_LOCALE_SITE", "US").strip()
        self.locale_language = os.getenv("DIGIKEY_LOCALE_LANG", "en").strip()
        self.locale_currency = os.getenv("DIGIKEY_LOCALE_CURRENCY", "USD").strip()
        self.token_file = Path(os.getenv(
            "DIGIKEY_TOKEN_FILE",
            "/var/lib/geoparametric3d/digikey_tokens.json"
        ))
        self.timeout = (5, 25)
        self.session = requests.Session()

    @property
    def has_credentials(self) -> bool:
        return bool(self.client_id and self.client_secret)

    def _read_token(self) -> tuple[str, float]:
        try:
            data = json.loads(self.token_file.read_text(encoding="utf-8"))
            # Never reuse a token issued for a different API environment.
            if data.get("environment") != "sandbox":
                return "", 0
            token = str(data.get("access_token") or "")
            expiry = float(data.get("expires_at") or 0)
            if token and expiry > time.time() + 45:
                return token, expiry
        except (OSError, ValueError, TypeError):
            pass
        return "", 0

    def _write_token(self, token: str, expires_in: int) -> None:
        self.token_file.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "environment": "sandbox",
            "access_token": token,
            "expires_at": time.time() + max(60, int(expires_in)),
        }
        temp = self.token_file.with_suffix(self.token_file.suffix + ".tmp")
        temp.write_text(json.dumps(payload), encoding="utf-8")
        os.chmod(temp, 0o600)
        os.replace(temp, self.token_file)
        os.chmod(self.token_file, 0o600)

    def access_token(self) -> str:
        token, _ = self._read_token()
        if token:
            return token

        if not self.has_credentials:
            raise DigiKeyAPIError("DigiKey Sandbox client credentials are not configured.")

        try:
            response = self.session.post(
                self.TOKEN_URL,
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "grant_type": "client_credentials",
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise DigiKeyAPIError(f"DigiKey Sandbox token request failed: {exc}") from exc

        if not response.ok:
            raise DigiKeyAPIError(
                f"DigiKey Sandbox OAuth returned HTTP {response.status_code}. "
                "Check Sandbox credentials and API subscription.",
                response.status_code,
            )

        try:
            data = response.json()
            token = str(data["access_token"])
            expires_in = int(data.get("expires_in", 540))
        except (ValueError, KeyError, TypeError) as exc:
            raise DigiKeyAPIError("DigiKey Sandbox returned an invalid OAuth response.") from exc

        self._write_token(token, expires_in)
        return token

    def search_keyword(self, keywords: str, limit: int = 20, offset: int = 0) -> dict[str, Any]:
        query = str(keywords or "").strip()
        if not query:
            return {"Products": [], "source": "digikey_sandbox"}

        token = self.access_token()
        headers = {
            "Authorization": f"Bearer {token}",
            "X-DIGIKEY-Client-Id": self.client_id,
            "X-DIGIKEY-Locale-Site": self.locale_site,
            "X-DIGIKEY-Locale-Language": self.locale_language,
            "X-DIGIKEY-Locale-Currency": self.locale_currency,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        body = {
            "Keywords": query,
            "Limit": max(1, min(int(limit), 50)),
            "Offset": max(0, int(offset)),
        }

        try:
            response = self.session.post(
                self.SEARCH_URL,
                headers=headers,
                json=body,
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise DigiKeyAPIError(f"DigiKey Sandbox search request failed: {exc}") from exc

        if not response.ok:
            raise DigiKeyAPIError(
                f"DigiKey Sandbox product search returned HTTP {response.status_code}.",
                response.status_code,
            )

        try:
            result = response.json()
        except ValueError as exc:
            raise DigiKeyAPIError("DigiKey Sandbox returned invalid JSON.") from exc

        if not isinstance(result, dict):
            raise DigiKeyAPIError("DigiKey Sandbox returned an unexpected response.")
        result["source"] = "digikey_sandbox"
        return result
