import hashlib
import json
import os
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, quote_plus, urlsplit

from src.component_library.lcsc_adapter import (
    DEFAULT_SANDBOX_BASE_URL,
    KEYWORD_SEARCH_PATH,
    LCSCAPIError,
    _api_request,
    build_auth_headers,
    convert_recursive,
    get_lcsc_adapter_status,
    search_lcsc,
)


class _FakeResponse:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, _size=-1):
        return self.payload


class LCSCSigningTests(unittest.TestCase):
    def test_recursive_conversion_matches_documented_minified_shape(self):
        value = {"z": 2, "a": {"b": None, "a": True}, "items": [1, None]}
        self.assertEqual(
            convert_recursive(value),
            '{"a":"{\\"a\\":\\"True\\",\\"b\\":\\"\\"}","items":"[\\"1\\",\\"\\"]","z":"2"}',
        )

    def test_signature_is_sha256_of_sorted_url_encoded_business_parameters(self):
        payload = {"keyword": "10k resistor", "offset": "1", "limit": "10"}
        headers = build_auth_headers(payload, "app-key", "app-secret", nonce="0123456789abcdef", timestamp=1700000000)
        base = "key=app-key&nonce=0123456789abcdef&secret=app-secret&timestamp=1700000000"
        base += "&" + "&".join(
            f"{quote_plus(k)}={quote_plus(str(v))}" for k, v in sorted(payload.items())
        )
        expected = hashlib.sha256(base.encode("utf-8")).hexdigest()
        self.assertEqual(headers["signature"], expected)
        self.assertEqual(headers["key"], "app-key")
        self.assertEqual(headers["nonce"], "0123456789abcdef")
        self.assertEqual(headers["timestamp"], "1700000000")
        self.assertEqual(len(headers["signature"]), 64)

    def test_rejects_invalid_nonce(self):
        with self.assertRaises(ValueError):
            build_auth_headers({}, "key", "secret", nonce="bad", timestamp=1700000000)


class LCSCAdapterTests(unittest.TestCase):
    def setUp(self):
        self.env = {
            "LCSC_ENABLED": "true",
            "LCSC_API_KEY": "test-key",
            "LCSC_API_SECRET": "test-secret",
            "LCSC_API_BASE_URL": DEFAULT_SANDBOX_BASE_URL,
            "LCSC_API_TERMS_ACCEPTED": "true",
            "LCSC_INTERNAL_ACCESS_CONFIRMED": "true",
        }
        self.patch_env = patch.dict(os.environ, self.env, clear=False)
        self.patch_env.start()
        self.addCleanup(self.patch_env.stop)

    def test_status_is_ready_when_configured(self):
        status = get_lcsc_adapter_status()
        self.assertEqual(status["state"], "adapter_ready")
        self.assertTrue(status["provider_status"]["api_ready"])
        self.assertEqual(status["provider_status"]["environment"], "sandbox")
        self.assertFalse(status["provider_status"]["cad_download"])

    def test_missing_credentials_reports_pending(self):
        with patch.dict(os.environ, {"LCSC_API_KEY": "", "LCSC_API_SECRET": ""}):
            status = get_lcsc_adapter_status()
        self.assertEqual(status["state"], "credentials_pending")
        self.assertFalse(status["provider_status"]["api_ready"])

    def test_terms_gate_keeps_adapter_disabled(self):
        with patch.dict(os.environ, {"LCSC_API_TERMS_ACCEPTED": "false"}):
            status = get_lcsc_adapter_status()
        self.assertEqual(status["state"], "terms_review_required")
        self.assertFalse(status["provider_status"]["api_ready"])

    def test_internal_access_confirmation_is_required(self):
        with patch.dict(os.environ, {"LCSC_INTERNAL_ACCESS_CONFIRMED": "false"}):
            status = get_lcsc_adapter_status()
        self.assertEqual(status["state"], "internal_access_review_required")
        self.assertFalse(status["provider_status"]["api_ready"])

    def test_production_or_custom_host_is_not_guessed(self):
        with patch.dict(os.environ, {"LCSC_API_BASE_URL": "https://api.example.invalid"}):
            status = get_lcsc_adapter_status()
        self.assertEqual(status["provider_status"]["base_url"], "https://api.example.invalid")
        self.assertEqual(status["provider_status"]["environment"], "custom")

    def test_search_normalizes_lcsc_product_response_and_signs_query(self):
        response = {
            "code": 200,
            "message": "ok",
            "success": True,
            "result": {
                "products": [{
                    "productNumber": "C21190",
                    "mpn": "IMT65R026M2H",
                    "manufacturer": "Infineon Technologies",
                    "description": "CoolSiC MOSFET",
                    "price": "2.35",
                    "currency": "USD",
                    "stock": 125,
                }]
            },
        }
        captured = {}

        def fake_urlopen(req, timeout):
            captured["url"] = req.full_url
            captured["headers"] = {k.lower(): v for k, v in req.header_items()}
            captured["timeout"] = timeout
            return _FakeResponse(response)

        with patch("src.component_library.lcsc_adapter._urlopen_no_redirect", side_effect=fake_urlopen):
            rows, error = search_lcsc("IMT65R026M2H", limit=10)

        self.assertIsNone(error)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["lcsc_part_number"], "C21190")
        self.assertEqual(row["manufacturer_part_number"], "IMT65R026M2H")
        self.assertEqual(row["supplier"], "LCSC")
        self.assertEqual(row["source_attribution"], "LCSC")
        parsed = urlsplit(captured["url"])
        self.assertEqual(parsed.path, KEYWORD_SEARCH_PATH)
        query = parse_qs(parsed.query)
        self.assertEqual(query["keyword"], ["IMT65R026M2H"])
        self.assertEqual(captured["headers"]["key"], "test-key")
        self.assertEqual(len(captured["headers"]["nonce"]), 16)
        self.assertEqual(len(captured["headers"]["signature"]), 64)

    def test_api_code_5002_is_clear_whitelist_error(self):
        response = {"code": 5002, "message": "not authorized", "success": False, "result": None}
        with patch("src.component_library.lcsc_adapter._urlopen_no_redirect", return_value=_FakeResponse(response)):
            rows, error = search_lcsc("C21190", limit=5)
        self.assertEqual(rows, [])
        self.assertIn("outbound IPv4 whitelist", error["detail"])
        self.assertEqual(error["code"], 5002)

    def test_http_403_is_clear_whitelist_error(self):
        def fail(_req, timeout):
            raise HTTPError("https://sandbox-api.lcsc.com", 403, "Forbidden", {}, None)
        with patch("src.component_library.lcsc_adapter._urlopen_no_redirect", side_effect=fail):
            with self.assertRaises(LCSCAPIError) as caught:
                _api_request(KEYWORD_SEARCH_PATH, {"keyword": "C21190"})
        self.assertIn("whitelist", str(caught.exception))
        self.assertEqual(caught.exception.status, 403)

    def test_disabled_adapter_does_not_make_network_request(self):
        with patch.dict(os.environ, {"LCSC_ENABLED": "false"}):
            with patch("src.component_library.lcsc_adapter._urlopen_no_redirect") as mocked:
                rows, error = search_lcsc("C21190")
        self.assertEqual(rows, [])
        self.assertIsNone(error)
        mocked.assert_not_called()


if __name__ == "__main__":
    unittest.main()
