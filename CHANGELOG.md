# Changelog

## 0.1.0

- First release: balance, countries, services, number ordering (`getNumber`, `getNumberV2`), activations list, status, finish, cancel, another SMS, `wait_for_code`.
- Review fixes: `httpx.InvalidURL` is wrapped in `NetworkError` (it is not an `httpx.HTTPError` and may quote the URL with the key); HTTP 429 raises `RateLimitError`; `wait_for_code` rejects a NaN or negative `timeout` (NaN made the loop endless).
