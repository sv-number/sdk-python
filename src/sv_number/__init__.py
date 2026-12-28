"""Python client for the SV Number API. See https://sms-verification-number.com/"""

from ._version import __version__
from .client import Activation, Client, Status
from .errors import (
    ActivationCancelled,
    ApiError,
    AuthError,
    BadStatusError,
    BannedError,
    ConfigError,
    NetworkError,
    NoActivationError,
    NoBalanceError,
    NoNumbersError,
    RateLimitError,
    SVNError,
    WaitTimeout,
    WrongMaxPriceError,
)

__all__ = [
    "Activation",
    "ActivationCancelled",
    "ApiError",
    "AuthError",
    "BadStatusError",
    "BannedError",
    "Client",
    "ConfigError",
    "NetworkError",
    "NoActivationError",
    "NoBalanceError",
    "NoNumbersError",
    "RateLimitError",
    "SVNError",
    "Status",
    "WaitTimeout",
    "WrongMaxPriceError",
    "__version__",
]
