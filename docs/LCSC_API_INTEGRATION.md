# LCSC Product API integration

## Scope of this build

This adapter implements LCSC's documented SHA-256 request signing and the
`GET /rest/api/agent/product/v1/keywordsearch` endpoint. It is a server-side
catalogue search integration only. It does not scrape LCSC, bulk-capture the
catalogue, automatically cache supplier datasets, fetch product images or
PDFs, retrieve CAD/STEP files, or place orders.

The current public LCSC authentication example uses:

- Sandbox origin: `https://sandbox-api.lcsc.com`
- Search path: `/rest/api/agent/product/v1/keywordsearch`
- Authentication headers: `key`, `nonce`, `timestamp`, `signature`
- A 16-character lowercase-alphanumeric nonce
- A Unix timestamp in seconds
- SHA-256 over the base string and sorted, URL-encoded business parameters

The sample's request payload uses `keyword`, `offset`, `limit`,
`returnInformation`, `currency`, and `inStockOnly`. The adapter follows that
sample, including recursive minified JSON conversion for nested values and
`quote_plus` encoding for signed parameter values.

## Production URL

The public example identifies the sandbox host. It does not establish a
production hostname for this approved account. Keep the sandbox origin until
LCSC provides or confirms the production API origin in the account portal or
in writing. Set `LCSC_API_BASE_URL` to that exact HTTPS origin; never guess it.

## Server configuration

Copy `.env.lcsc.example` into the protected environment used by
`geoparametric3d.service` (or translate the variables into the service's
protected environment/credential mechanism). Do not commit the real secret or
place it in browser JavaScript.

Required variables:

```ini
LCSC_ENABLED=false
LCSC_API_KEY=
LCSC_API_SECRET=
LCSC_API_BASE_URL=https://sandbox-api.lcsc.com
LCSC_API_TERMS_ACCEPTED=false
LCSC_INTERNAL_ACCESS_CONFIRMED=false
```

The adapter remains disabled unless credentials are present, the feature flag
is enabled, the LCSC terms acknowledgement is set, and the operator confirms
that the deployment is restricted to authorized internal users. The two
confirmation variables are operator gates only; they do not enforce user
authentication. Do not set `LCSC_ENABLED=true` on a publicly accessible
unauthenticated deployment. LCSC's API terms prohibit providing retrieved
materials to third parties and restrict public-facing aggregation; check the
terms for the approved account before enabling the adapter.

Optional aliases `LCSC_APP_KEY` and `LCSC_APP_SECRET` are accepted for
compatibility with LCSC's example naming.

## GeoParametric3D endpoints

- `GET /api/component-library/status` reports adapter state without exposing
  credentials.
- `GET /api/component-library/search?q=<keyword>&supplier=LCSC` performs a
  live keyword search when the adapter is enabled and configured.
- `GET /api/component-library/search?q=<keyword>&supplier=All%20suppliers`
  includes LCSC as one of the supplier search sources when enabled.

LCSC results are transient normalized search records. The adapter does not
persist raw API responses. Each result includes `source_attribution: LCSC`.

## Operational diagnostics

- HTTP 403 / API code 5002: verify the VM's public outbound IPv4 is whitelisted.
- API code 5003: verify API entitlement for the issued key.
- API code 4005: verify key/secret, system clock, nonce, and the exact signed
  request parameters.
- HTTP 429: reduce request frequency; check the limits shown in the account
  portal.
- `LCSC_API_BASE_URL` defaults to sandbox. Do not use that as a production
  base URL unless LCSC has confirmed it is appropriate for the account.

After credentials and server configuration are in place, open a shell with
the protected LCSC environment loaded (do not paste secrets into shell history)
and run one low-volume smoke test from the VM:

```bash
cd ~/GeoParametric3D
~/Jay/bin/python scripts/test_lcsc_api.py C21190 --limit 5
```

The diagnostic prints status and a small normalized result summary; it never
prints the API secret or raw response body.

## Next stages

After the first approved sandbox/live query succeeds, inspect the returned
product schema and implement a separate product-details call if needed. Resolve
EasyEDA library/model identifiers as a separate adapter. Do not infer that
LCSC's product API provides STEP downloads: this adapter reports no CAD
-download capability. Real component geometry remains subject to the asset
-provider's license and a verified model source.
