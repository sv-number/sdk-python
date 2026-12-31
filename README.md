# sv-number-sdk

Python client for the [SV Number](https://sms-verification-number.com/) API. Order a temporary
phone number, receive the SMS verification code, finish or cancel the activation.

The API is sms-activate compatible. Full method reference:
[Receive SMS API](https://sms-verification-number.com/en/api-sms-activate/).

## Install

```bash
pip install sv-number-sdk
```

Python 3.9 or newer. The only dependency is `httpx`.

## Quick start

Get an API key in your SV Number account (see the API documentation page above) and put it in
the environment:

```bash
export SVN_API_KEY="your-key"
```

```python
from sv_number import Client

client = Client()  # reads SVN_API_KEY, or pass api_key="..."
print(client.get_balance())

# Countries and service codes come from the API. Do not guess them.
country = client.get_countries()[0]["id"]
services = client.get_services(country)
service = services[0]["id"]  # pick the code of the site you sign up on

activation = client.get_number(service, country)
print(activation.phone)  # no leading "+"

try:
    code = client.wait_for_code(activation.id, timeout=300)
    print(code)
    client.finish(activation.id)
except Exception:
    client.cancel(activation.id)  # the money returns to the balance
    raise
```

## Methods

| SDK method | API action |
|---|---|
| `get_balance()` | `getBalance` |
| `get_countries()` | `getCountryAndOperators` |
| `get_services(country)` | `getServicesAndCostWithStatistics` |
| `get_services_and_cost(country)` | `getServicesAndCost` |
| `get_number(service, country, operator="any", max_price=None)` | `getNumber` |
| `get_number_v2(service, country, operator="any", max_price=None)` | `getNumberV2` |
| `get_current_activations(status, limit, order, order_by)` | `getCurrentActivationsList` |
| `get_status(id)` | `getStatus` |
| `finish(id)`, `cancel(id)`, `request_another_sms(id)` | `setStatus` 6, 8, 3 |
| `wait_for_code(id, timeout=300)` | polls `getStatus` |

Prices, country lists and service lists change over time. They are not part of this package:
read them from `get_countries()` and `get_services()`.

## Currency

The `lang` parameter sets the language and the currency of every answer: `en` for dollars,
`ru` for rubles. The client always sends it (default `en`). Without it the API falls back to
rubles. `get_services_and_cost(country)` returns prices in the currency of `lang`.

## Configuration

| Environment variable | Meaning |
|---|---|
| `SVN_API_KEY` | API key (or pass `api_key=`) |
| `SVN_LANG` | `en` (default) or `ru` |
| `SVN_API_BASE` | Base URL override. Must be https on `sms-verification-number.com` |
| `SVN_POLL_SECONDS` | Polling interval for `wait_for_code`, 2 to 60 seconds (default 4) |

## Errors

The API answers with HTTP 200 and a text marker. The client turns markers into exceptions, all
subclasses of `sv_number.SVNError`:

- `ApiError` (has `.marker`), with subclasses `AuthError`, `NoBalanceError`, `NoNumbersError`,
  `RateLimitError`, `BannedError`, `WrongMaxPriceError`, `NoActivationError`, `BadStatusError`
- `ConfigError`: missing key or unsafe base URL (raised before any request)
- `NetworkError`: the request did not reach the API
- `WaitTimeout`, `ActivationCancelled`: raised by `wait_for_code`

The API key travels in the query string of each request. The client never puts the key or the
request URL in an exception message, does not follow redirects, and refuses any base URL that is
not https on the SV Number domain.

## Development

```bash
pip install -e . pytest respx ruff mypy
pytest                      # unit tests, HTTP is mocked
ruff check . && mypy
SVN_LIVE_TEST=1 SVN_API_KEY=... pytest -m live   # optional, read-only calls
```

## Links

- Website: https://sms-verification-number.com/
- [SMS activation API documentation](https://sms-verification-number.com/en/api-sms-activate/)

## License

MIT
