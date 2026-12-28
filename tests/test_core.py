import httpx
import pytest

from sv_number import (
    ApiError,
    Client,
    ConfigError,
    NetworkError,
    NoBalanceError,
)

from .conftest import BASE, KEY


def test_missing_key_raises_before_any_request(respx_mock):
    with pytest.raises(ConfigError, match="SVN_API_KEY"):
        Client()
    assert not respx_mock.calls


def test_key_from_env(monkeypatch, respx_mock):
    monkeypatch.setenv("SVN_API_KEY", KEY)
    route = respx_mock.get(BASE).respond(text="12.5")
    assert Client().get_balance() == 12.5
    assert route.calls.last.request.url.params["api_key"] == KEY


def test_lang_is_always_sent_default_en(client, respx_mock):
    route = respx_mock.get(BASE).respond(text="1")
    client.get_balance()
    params = route.calls.last.request.url.params
    assert params["lang"] == "en"
    assert params["action"] == "getBalance"


def test_lang_from_env_and_argument(monkeypatch, respx_mock):
    route = respx_mock.get(BASE).respond(text="1")
    monkeypatch.setenv("SVN_LANG", "ru")
    Client(api_key=KEY).get_balance()
    assert route.calls.last.request.url.params["lang"] == "ru"
    Client(api_key=KEY, lang="en").get_balance()
    assert route.calls.last.request.url.params["lang"] == "en"


@pytest.mark.parametrize(
    "base",
    [
        "http://sms-verification-number.com/stubs/handler_api",
        "https://evil.example/stubs/handler_api",
        "https://sms-verification-number.com.evil.example/x",
        "https://user:pw@sms-verification-number.com/x",
        "https://evilsms-verification-number.com/x",
    ],
)
def test_base_url_must_be_https_on_our_host(base):
    with pytest.raises(ConfigError):
        Client(api_key=KEY, base_url=base)


def test_base_url_allows_subdomain():
    Client(api_key=KEY, base_url="https://api.sms-verification-number.com/stubs/handler_api")


def test_base_url_from_env_is_validated(monkeypatch):
    monkeypatch.setenv("SVN_API_BASE", "http://evil.example/")
    with pytest.raises(ConfigError):
        Client(api_key=KEY)


def test_redirect_is_not_followed_and_raises_without_key(client, respx_mock):
    respx_mock.get(BASE).respond(302, headers={"Location": "https://evil.example/?api_key=x"})
    redirected = respx_mock.get("https://evil.example/")
    with pytest.raises(ApiError) as exc:
        client.get_balance()
    assert not redirected.called
    assert KEY not in str(exc.value)


def test_network_error_message_has_no_key(client, respx_mock):
    respx_mock.get(BASE).mock(side_effect=httpx.ConnectError(f"boom {BASE}?api_key={KEY}"))
    with pytest.raises(NetworkError) as exc:
        client.get_balance()
    assert KEY not in str(exc.value)
    assert exc.value.__cause__ is None
    assert exc.value.__suppress_context__


def test_http_error_status_message_has_no_key(client, respx_mock):
    respx_mock.get(BASE).respond(502, text=f"bad gateway {KEY}")
    with pytest.raises(ApiError) as exc:
        client.get_balance()
    assert "502" in str(exc.value)
    assert KEY not in str(exc.value)


def test_repr_hides_key(client):
    assert KEY not in repr(client)


@pytest.mark.parametrize(
    "marker,cls_name",
    [
        ("BAD_KEY", "AuthError"),
        ("NO_BALANCE", "NoBalanceError"),
        ("NO_NUMBERS", "NoNumbersError"),
        ("REQUEST_LIMIT", "RateLimitError"),
        ("BANNED", "BannedError"),
        ("WRONG_MAX_PRICE", "WrongMaxPriceError"),
        ("NO_ACTIVATION", "NoActivationError"),
        ("BAD_STATUS", "BadStatusError"),
    ],
)
def test_error_markers_map_to_typed_exceptions(client, respx_mock, marker, cls_name):
    import sv_number

    respx_mock.get(BASE).respond(text=marker)
    with pytest.raises(getattr(sv_number, cls_name)) as exc:
        client.get_countries()
    assert exc.value.marker == marker
    assert isinstance(exc.value, ApiError)


@pytest.mark.parametrize(
    "marker",
    ["ERROR_API", "ERROR_SQL", "BAD_ACTION", "NO_METHOD", "WRONG_SERVICE", "SOMETHING_NEW"],
)
def test_other_markers_are_plain_api_error_with_marker(client, respx_mock, marker):
    respx_mock.get(BASE).respond(text=marker)
    with pytest.raises(ApiError) as exc:
        client.get_countries()
    assert exc.value.marker == marker


def test_error_reply_is_truncated(client, respx_mock):
    respx_mock.get(BASE).respond(text="UNKNOWN" + "x" * 5000)
    with pytest.raises(ApiError) as exc:
        client.get_countries()
    assert len(str(exc.value)) < 600


def test_marker_with_payload_uses_head(client, respx_mock):
    respx_mock.get(BASE).respond(text="NO_BALANCE:0.1")
    with pytest.raises(NoBalanceError):
        client.get_countries()


def test_poll_seconds_clamped(monkeypatch):
    assert Client(api_key=KEY).poll_seconds == 4
    assert Client(api_key=KEY, poll_seconds=0).poll_seconds == 4
    assert Client(api_key=KEY, poll_seconds=1).poll_seconds == 4
    assert Client(api_key=KEY, poll_seconds=2).poll_seconds == 2
    assert Client(api_key=KEY, poll_seconds=61).poll_seconds == 4
    monkeypatch.setenv("SVN_POLL_SECONDS", "nonsense")
    assert Client(api_key=KEY).poll_seconds == 4
    monkeypatch.setenv("SVN_POLL_SECONDS", "7")
    assert Client(api_key=KEY).poll_seconds == 7


def test_invalid_url_error_is_wrapped_without_key(client, respx_mock):
    # httpx.InvalidURL is not an httpx.HTTPError and may quote the URL with the key
    respx_mock.get(BASE).mock(side_effect=httpx.InvalidURL(f"bad {BASE}?api_key={KEY}"))
    with pytest.raises(NetworkError) as exc:
        client.get_balance()
    assert KEY not in str(exc.value)
    assert exc.value.__cause__ is None


def test_http_429_is_rate_limit_error(client, respx_mock):
    from sv_number import RateLimitError

    respx_mock.get(BASE).respond(429, text="slow down")
    with pytest.raises(RateLimitError) as exc:
        client.get_balance()
    assert exc.value.marker == "REQUEST_LIMIT"
