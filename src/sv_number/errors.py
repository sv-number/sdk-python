"""Exceptions. Messages never contain the API key or the request URL."""

from __future__ import annotations

# What each marker means, in words a developer can act on.
MESSAGES: dict[str, str] = {
    "BAD_KEY": "The API key is not accepted. Check SVN_API_KEY.",
    "ERROR_API": (
        "Either the parameters are wrong (unknown service, country or activation id) "
        "or the server failed. Check the values against get_countries() and get_services() "
        "before retrying: retrying a wrong parameter never succeeds."
    ),
    "WRONG_SERVICE": "Unknown service code. Look it up with get_services(country).",
    "ERROR_SQL": "Server-side error. Retry with a backoff.",
    "BAD_ACTION": "Malformed parameters, for example an activation id that is not a number.",
    "NO_METHOD": "Unknown action.",
    "BAD_STATUS": (
        "The activation is not in a state where that call applies: it may be cancelled, "
        "finished, expired, or still waiting for its first code."
    ),
    "NO_BALANCE": "The account balance is too low. Top it up before ordering.",
    "NO_NUMBERS": "No numbers for this country and service right now.",
    "NO_ACTIVATION": "Unknown activation id, or the activation already expired.",
    "REQUEST_LIMIT": "Over the rate limit. Slow the polling down.",
    "WRONG_MAX_PRICE": "The max price is below the current minimum for this service.",
    "BANNED": "The account is blocked.",
}


class SVNError(Exception):
    """Base class of every error this package raises."""


class ConfigError(SVNError):
    """Missing key or unsafe base URL. Raised before any request is made."""


class NetworkError(SVNError):
    """The request did not reach the API (connection, TLS, timeout)."""


class ApiError(SVNError):
    """The API answered with an error marker (or an unexpected HTTP status)."""

    def __init__(self, marker: str, message: str | None = None) -> None:
        self.marker = marker
        super().__init__(message or MESSAGES.get(marker, f"The API answered: {marker[:200]}"))


class AuthError(ApiError):
    """BAD_KEY."""


class NoBalanceError(ApiError):
    """NO_BALANCE."""


class NoNumbersError(ApiError):
    """NO_NUMBERS."""


class RateLimitError(ApiError):
    """REQUEST_LIMIT."""


class BannedError(ApiError):
    """BANNED."""


class WrongMaxPriceError(ApiError):
    """WRONG_MAX_PRICE."""


class NoActivationError(ApiError):
    """NO_ACTIVATION."""


class BadStatusError(ApiError):
    """BAD_STATUS."""


class ActivationCancelled(SVNError):
    """The activation was cancelled or expired while waiting for a code."""


class WaitTimeout(SVNError):
    """No code arrived within the timeout. Call cancel() to get the money back."""


MARKER_CLASSES: dict[str, type[ApiError]] = {
    "BAD_KEY": AuthError,
    "NO_BALANCE": NoBalanceError,
    "NO_NUMBERS": NoNumbersError,
    "REQUEST_LIMIT": RateLimitError,
    "BANNED": BannedError,
    "WRONG_MAX_PRICE": WrongMaxPriceError,
    "NO_ACTIVATION": NoActivationError,
    "BAD_STATUS": BadStatusError,
}


def api_error(reply: str) -> ApiError:
    marker = reply.split(":", 1)[0].strip()[:60] or "EMPTY_REPLY"
    return MARKER_CLASSES.get(marker, ApiError)(marker)
