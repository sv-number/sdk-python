"""Thin client over the SV Number handler API (sms-activate compatible)."""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import httpx

from .errors import (
    ActivationCancelled,
    ApiError,
    ConfigError,
    NetworkError,
    WaitTimeout,
    api_error,
)

DEFAULT_BASE = "https://sms-verification-number.com/stubs/handler_api"
HOST = "sms-verification-number.com"
DEFAULT_POLL = 4
MAX_WAIT = 20 * 60  # an unused activation expires after about 20 minutes


@dataclass(frozen=True)
class Activation:
    """An ordered number. ``phone`` has no leading plus."""

    id: str
    phone: str


@dataclass(frozen=True)
class Status:
    """``state`` is one of wait_code, wait_resend, wait_retry, ok, cancelled."""

    state: str
    code: str | None = None


_STATES = {
    "STATUS_WAIT_CODE": "wait_code",
    "STATUS_WAIT_RESEND": "wait_resend",
    "STATUS_WAIT_RETRY": "wait_retry",
    "STATUS_OK": "ok",
    "STATUS_CANCEL": "cancelled",
}


def _check_base(base: str) -> str:
    """The key travels in the query string, so the base URL is a security boundary."""
    try:
        parts = urlsplit(base)
        host = parts.hostname or ""
        _ = parts.port
    except ValueError:
        raise ConfigError("base_url is not a valid URL.") from None
    if (
        parts.scheme != "https"
        or parts.username is not None
        or parts.password is not None
        or not (host == HOST or host.endswith("." + HOST))
    ):
        raise ConfigError(
            f"base_url must be an https URL on {HOST} (subdomains allowed). "
            "The API key travels in every request URL."
        )
    return base


def _poll(value: float | None) -> int:
    """Polling faster than every 2 s risks REQUEST_LIMIT; odd values fall back to the default."""
    try:
        number = (
            float(value)
            if value is not None
            else float(os.environ.get("SVN_POLL_SECONDS", DEFAULT_POLL))
        )
    except ValueError:
        return DEFAULT_POLL
    return int(number) if 2 <= number <= 60 else DEFAULT_POLL


class Client:
    """Synchronous API client.

    The key comes from the ``api_key`` argument or the ``SVN_API_KEY`` environment variable.
    """

    def __init__(
        self,
        api_key: str | None = None,
        *,
        base_url: str | None = None,
        lang: str | None = None,
        timeout: float = 30.0,
        poll_seconds: float | None = None,
    ) -> None:
        key = api_key or os.environ.get("SVN_API_KEY")
        if not key:
            raise ConfigError("No API key: pass api_key=... or set SVN_API_KEY.")
        self._key = key
        self._base = _check_base(base_url or os.environ.get("SVN_API_BASE") or DEFAULT_BASE)
        self.lang = lang or os.environ.get("SVN_LANG") or "en"
        self.poll_seconds = _poll(poll_seconds)
        self._http = httpx.Client(timeout=timeout, follow_redirects=False)

    def __repr__(self) -> str:
        return f"Client(base_url={self._base!r}, lang={self.lang!r})"

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> Client:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _call(self, action: str, **params: Any) -> str:
        query: dict[str, Any] = {"api_key": self._key, "action": action, "lang": self.lang}
        query.update({k: v for k, v in params.items() if v is not None})
        try:
            response = self._http.get(self._base, params=query)
        except (httpx.HTTPError, httpx.InvalidURL):
            # never chain: httpx messages may quote the URL, which carries the key
            raise NetworkError("Network error reaching the SV Number API.") from None
        if response.status_code == 429:
            raise api_error("REQUEST_LIMIT")
        if response.status_code != 200:
            raise ApiError(
                f"HTTP_{response.status_code}", f"HTTP {response.status_code} from the API."
            )
        return response.text.strip()

    def _expect(self, marker: str, action: str, **params: Any) -> str:
        reply = self._call(action, **params)
        if not reply.startswith(marker):
            raise api_error(reply)
        return reply

    def _json(self, action: str, **params: Any) -> Any:
        reply = self._call(action, **params)
        try:
            return json.loads(reply)
        except ValueError:
            raise api_error(reply) from None

    def get_balance(self) -> float:
        """Balance in the currency of ``lang`` (``en`` dollars, ``ru`` rubles)."""
        reply = self._call("getBalance")
        try:
            return float(reply)
        except ValueError:
            raise api_error(reply) from None

    def get_countries(self) -> list[dict[str, Any]]:
        """Every country with its id and operators (from the API, never hardcoded)."""
        return self._json("getCountryAndOperators")  # type: ignore[no-any-return]

    def get_services(self, country: int | str) -> list[dict[str, Any]]:
        """Services available in a country, with price, quantity and deliverability."""
        return self._json(  # type: ignore[no-any-return]
            "getServicesAndCostWithStatistics", country=country
        )

    def get_services_and_cost(self, country: int | str) -> Any:
        """Service prices for a country, in the currency of ``lang`` (rubles with ``ru``)."""
        return self._json("getServicesAndCost", country=country)

    def get_number(
        self,
        service: str,
        country: int | str,
        operator: str = "any",
        max_price: float | None = None,
    ) -> Activation:
        """Order a number. The service code must belong to the site you sign up on."""
        reply = self._expect(
            "ACCESS_NUMBER",
            "getNumber",
            service=service,
            country=country,
            operator=operator,
            maxPrice=max_price,
        )
        parts = reply.split(":")
        if len(parts) != 3:
            raise api_error(reply)
        return Activation(id=parts[1], phone=parts[2])

    def get_number_v2(
        self,
        service: str,
        country: int | str,
        operator: str = "any",
        max_price: float | None = None,
    ) -> dict[str, Any]:
        """Order a number and get the full activation record as a dict."""
        result = self._json(
            "getNumberV2",
            service=service,
            country=country,
            operator=operator,
            maxPrice=max_price,
        )
        if not isinstance(result, dict):
            raise api_error(str(result))
        return result

    def get_current_activations(
        self,
        status: str | int | None = None,
        limit: int | None = None,
        order: str | None = None,
        order_by: str | None = None,
    ) -> Any:
        """Active activations of the account. Only the parameters you pass are sent."""
        return self._json(
            "getCurrentActivationsList",
            status=status,
            limit=limit,
            order=order,
            orderBy=order_by,
        )

    def get_status(self, activation_id: str | int) -> Status:
        reply = self._call("getStatus", id=activation_id)
        head, _, rest = reply.partition(":")
        state = _STATES.get(head)
        if state is None:
            raise api_error(reply)
        return Status(state=state, code=rest or None)

    def _set_status(self, activation_id: str | int, status: int, marker: str) -> None:
        self._expect(marker, "setStatus", id=activation_id, status=status)

    def finish(self, activation_id: str | int) -> None:
        """Close an activation after the code was used."""
        self._set_status(activation_id, 6, "ACCESS_ACTIVATION")

    def cancel(self, activation_id: str | int) -> None:
        """Cancel an activation; the money returns to the balance."""
        self._set_status(activation_id, 8, "ACCESS_CANCEL")

    def request_another_sms(self, activation_id: str | int) -> None:
        """Ask for one more code. Works only after the first code has arrived."""
        self._set_status(activation_id, 3, "ACCESS_RETRY_GET")

    def wait_for_code(
        self,
        activation_id: str | int,
        timeout: float = 300,
        poll_seconds: float | None = None,
        *,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> str:
        """Poll until a code arrives. Never polls faster than every 2 seconds."""
        if not timeout >= 0:  # also catches NaN, which would make the loop endless
            raise ConfigError("timeout must be a number of seconds, 0 or more.")
        pause = _poll(poll_seconds) if poll_seconds is not None else self.poll_seconds
        deadline = clock() + min(timeout, MAX_WAIT)
        while True:
            status = self.get_status(activation_id)
            if status.state == "ok" and status.code:
                return status.code
            if status.state == "cancelled":
                raise ActivationCancelled(
                    "The activation is over and the money is back on the balance."
                )
            if clock() >= deadline:
                raise WaitTimeout("No code arrived in time. Call cancel() to get the money back.")
            sleep(pause)
