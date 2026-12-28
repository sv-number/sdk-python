import pytest

BASE = "https://sms-verification-number.com/stubs/handler_api"
KEY = "test-key-SECRET123"


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ("SVN_API_KEY", "SVN_API_BASE", "SVN_LANG", "SVN_POLL_SECONDS"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def client():
    from sv_number import Client

    return Client(api_key=KEY)
