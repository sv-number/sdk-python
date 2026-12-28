import json

import pytest

from sv_number import (
    ActivationCancelled,
    BadStatusError,
    NoNumbersError,
    WaitTimeout,
)

from .conftest import BASE


def params(route):
    return dict(route.calls.last.request.url.params)


def test_get_countries_parses_json(client, respx_mock):
    payload = [{"id": 1, "name": "X", "operators": {"any": "any"}}]
    route = respx_mock.get(BASE).respond(text=json.dumps(payload))
    assert client.get_countries() == payload
    assert params(route)["action"] == "getCountryAndOperators"


def test_get_services_sends_country(client, respx_mock):
    route = respx_mock.get(BASE).respond(text="[]")
    assert client.get_services(country=6) == []
    p = params(route)
    assert p["action"] == "getServicesAndCostWithStatistics"
    assert p["country"] == "6"


def test_get_services_and_cost_action(client, respx_mock):
    route = respx_mock.get(BASE).respond(text='{"a": 1}')
    assert client.get_services_and_cost(country=6) == {"a": 1}
    p = params(route)
    assert p["action"] == "getServicesAndCost"
    assert p["country"] == "6"  # the live API answers BAD_ACTION without a country


def test_get_number_parses_marker(client, respx_mock):
    route = respx_mock.get(BASE).respond(text="ACCESS_NUMBER:123:79001112233")
    activation = client.get_number("svc", 6)
    assert activation.id == "123"
    assert activation.phone == "79001112233"
    p = params(route)
    assert p["action"] == "getNumber"
    assert p["service"] == "svc"
    assert p["country"] == "6"
    assert p["operator"] == "any"
    assert "maxPrice" not in p


def test_get_number_passes_operator_and_max_price(client, respx_mock):
    route = respx_mock.get(BASE).respond(text="ACCESS_NUMBER:1:2")
    client.get_number("svc", 6, operator="op", max_price=0.5)
    p = params(route)
    assert p["operator"] == "op"
    assert p["maxPrice"] == "0.5"


def test_get_number_error(client, respx_mock):
    respx_mock.get(BASE).respond(text="NO_NUMBERS")
    with pytest.raises(NoNumbersError):
        client.get_number("svc", 6)


def test_get_number_v2_returns_dict(client, respx_mock):
    payload = {"activationId": 5, "phoneNumber": "123"}
    route = respx_mock.get(BASE).respond(text=json.dumps(payload))
    assert client.get_number_v2("svc", 6) == payload
    assert params(route)["action"] == "getNumberV2"


def test_get_number_v2_error_marker(client, respx_mock):
    respx_mock.get(BASE).respond(text="NO_NUMBERS")
    with pytest.raises(NoNumbersError):
        client.get_number_v2("svc", 6)


def test_current_activations_optional_params(client, respx_mock):
    route = respx_mock.get(BASE).respond(text="[]")
    client.get_current_activations()
    p = params(route)
    assert p["action"] == "getCurrentActivationsList"
    assert set(p) == {"api_key", "action", "lang"}
    client.get_current_activations(status="1", limit=5, order="desc", order_by="id")
    p = params(route)
    assert (p["status"], p["limit"], p["order"], p["orderBy"]) == ("1", "5", "desc", "id")


@pytest.mark.parametrize(
    "reply,state,code",
    [
        ("STATUS_WAIT_CODE", "wait_code", None),
        ("STATUS_WAIT_RESEND", "wait_resend", None),
        ("STATUS_WAIT_RETRY:1234", "wait_retry", "1234"),
        ("STATUS_OK:5678", "ok", "5678"),
        ("STATUS_CANCEL", "cancelled", None),
    ],
)
def test_get_status(client, respx_mock, reply, state, code):
    route = respx_mock.get(BASE).respond(text=reply)
    status = client.get_status("9")
    assert (status.state, status.code) == (state, code)
    assert params(route)["id"] == "9"


def test_get_status_code_may_contain_colon(client, respx_mock):
    respx_mock.get(BASE).respond(text="STATUS_OK:12:34")
    assert client.get_status("9").code == "12:34"


def test_get_status_unknown_marker_is_error(client, respx_mock):
    respx_mock.get(BASE).respond(text="ERROR_API")
    from sv_number import ApiError

    with pytest.raises(ApiError) as exc:
        client.get_status("9")
    assert exc.value.marker == "ERROR_API"


@pytest.mark.parametrize(
    "method,status,marker",
    [
        ("finish", "6", "ACCESS_ACTIVATION"),
        ("cancel", "8", "ACCESS_CANCEL"),
        ("request_another_sms", "3", "ACCESS_RETRY_GET"),
    ],
)
def test_set_status_methods(client, respx_mock, method, status, marker):
    route = respx_mock.get(BASE).respond(text=marker)
    getattr(client, method)("9")
    p = params(route)
    assert (p["action"], p["id"], p["status"]) == ("setStatus", "9", status)


def test_set_status_bad_status_raises(client, respx_mock):
    respx_mock.get(BASE).respond(text="BAD_STATUS")
    with pytest.raises(BadStatusError):
        client.request_another_sms("9")


class FakeTime:
    def __init__(self):
        self.now = 0.0
        self.sleeps = []

    def clock(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


def test_wait_for_code_polls_until_code(client, respx_mock):
    respx_mock.get(BASE).mock(
        side_effect=[
            __import__("httpx").Response(200, text="STATUS_WAIT_CODE"),
            __import__("httpx").Response(200, text="STATUS_WAIT_CODE"),
            __import__("httpx").Response(200, text="STATUS_OK:4321"),
        ]
    )
    t = FakeTime()
    assert client.wait_for_code("9", timeout=300, sleep=t.sleep, clock=t.clock) == "4321"
    assert t.sleeps == [client.poll_seconds, client.poll_seconds]


def test_wait_for_code_poll_never_below_two_seconds(respx_mock):
    from sv_number import Client

    c = Client(api_key="k", poll_seconds=0)
    respx_mock.get(BASE).respond(text="STATUS_WAIT_CODE")
    t = FakeTime()
    with pytest.raises(WaitTimeout):
        c.wait_for_code("9", timeout=10, sleep=t.sleep, clock=t.clock)
    assert t.sleeps and min(t.sleeps) >= 2


def test_wait_for_code_poll_argument_is_clamped(client, respx_mock):
    respx_mock.get(BASE).respond(text="STATUS_WAIT_CODE")
    t = FakeTime()
    with pytest.raises(WaitTimeout):
        client.wait_for_code("9", timeout=10, poll_seconds=0.01, sleep=t.sleep, clock=t.clock)
    assert min(t.sleeps) >= 2


def test_wait_for_code_times_out(client, respx_mock):
    respx_mock.get(BASE).respond(text="STATUS_WAIT_CODE")
    t = FakeTime()
    with pytest.raises(WaitTimeout):
        client.wait_for_code("9", timeout=10, sleep=t.sleep, clock=t.clock)
    assert t.now >= 10


def test_wait_for_code_timeout_capped_at_20_minutes(client, respx_mock):
    respx_mock.get(BASE).respond(text="STATUS_WAIT_CODE")
    t = FakeTime()
    with pytest.raises(WaitTimeout):
        client.wait_for_code("9", timeout=10**6, sleep=t.sleep, clock=t.clock)
    assert t.now <= 20 * 60 + client.poll_seconds


def test_wait_for_code_cancelled(client, respx_mock):
    respx_mock.get(BASE).respond(text="STATUS_CANCEL")
    t = FakeTime()
    with pytest.raises(ActivationCancelled):
        client.wait_for_code("9", sleep=t.sleep, clock=t.clock)


def test_wait_for_code_ignores_old_code_while_waiting_retry(client, respx_mock):
    import httpx

    respx_mock.get(BASE).mock(
        side_effect=[
            httpx.Response(200, text="STATUS_WAIT_RETRY:1111"),
            httpx.Response(200, text="STATUS_OK:2222"),
        ]
    )
    t = FakeTime()
    assert client.wait_for_code("9", sleep=t.sleep, clock=t.clock) == "2222"


def test_wait_for_code_error_marker_propagates(client, respx_mock):
    respx_mock.get(BASE).respond(text="REQUEST_LIMIT")
    from sv_number import RateLimitError

    t = FakeTime()
    with pytest.raises(RateLimitError):
        client.wait_for_code("9", sleep=t.sleep, clock=t.clock)


@pytest.mark.parametrize("bad", [float("nan"), -5])
def test_wait_for_code_rejects_unusable_timeout(client, respx_mock, bad):
    from sv_number import ConfigError

    route = respx_mock.get(BASE).respond(text="STATUS_WAIT_CODE")
    with pytest.raises(ConfigError):
        client.wait_for_code("9", timeout=bad)
    assert not route.called
