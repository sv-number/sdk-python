"""Optional smoke test against the real API. Free read methods only (no purchase).

SVN_LIVE_TEST=1 SVN_API_KEY=... pytest -m live
"""

import os

import pytest

from sv_number import Client

KEY = os.environ.get("SVN_API_KEY")  # read at import, before the unit-test env cleanup
ENABLED = os.environ.get("SVN_LIVE_TEST") == "1" and bool(KEY)

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(not ENABLED, reason="set SVN_LIVE_TEST=1 and SVN_API_KEY to run"),
]


def test_live_read_methods():
    with Client(api_key=KEY) as client:
        assert isinstance(client.get_balance(), float)
        countries = client.get_countries()
        assert countries and "id" in countries[0]
        assert client.get_services(country=countries[0]["id"])
        assert client.get_services_and_cost(country=countries[0]["id"])
