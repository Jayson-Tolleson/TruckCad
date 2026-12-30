from __future__ import annotations

from src.component_library.mcmaster_adapter import (
    _validate_part_number, extract_step_options, get_mcmaster_adapter_status, McMasterAPIError,
)


def test_adapter_is_fail_closed_without_credentials(monkeypatch):
    for key in (
        "MCMASTER_ENABLED", "MCMASTER_API_USERNAME", "MCMASTER_API_PASSWORD",
        "MCMASTER_PFX_PATH", "MCMASTER_PFX_PASSWORD",
        "MCMASTER_API_INTERNAL_USE_AUTHORIZED", "MCMASTER_API_PRODUCT_INTEGRATION_AUTHORIZED",
        "MCMASTER_CAD_DISPLAY_AUTHORIZED",
    ):
        monkeypatch.delenv(key, raising=False)
    status = get_mcmaster_adapter_status()
    assert status["state"] == "not_configured"
    assert status["provider_status"]["remote_cad_download"] is False


def test_part_number_requires_exact_lookup():
    assert _validate_part_number("4936K451") == "4936K451"
    try:
        _validate_part_number("1/2 inch threaded bolt")
    except McMasterAPIError as exc:
        assert exc.status == 400
    else:
        raise AssertionError("description search must not be sent as a part number")


def test_step_option_parser_only_returns_api_provided_step_paths():
    product = {"Links": [
        {"Key": "Price", "Value": "/v1/products/4936K451/price"},
        {"Key": "3-D STEP", "Value": "/v1/cad/library/20261229/4936K451.STEP"},
        {"Key": "2-D DWG", "Value": "/v1/cad/library/20261229/4936K451.DWG"},
        {"Key": "Remote STEP", "Value": "https://evil.example/file.step"},
        {"Key": "STEP traversal", "Value": "/v1/cad/%2e%2e/private.step"},
    ]}
    options = extract_step_options(product)
    assert len(options) == 1
    assert options[0]["label"] == "3-D STEP"
    assert options[0]["_api_path"].startswith("/v1/cad/")
