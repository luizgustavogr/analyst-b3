"""Who counts as one client for the per-client limit (app/api/limits.py)."""

import pytest

from app.api.limits import client_key


@pytest.mark.parametrize(
    ("host", "key"),
    [
        ("203.0.113.7", "203.0.113.7"),
        # IPv6: the whole /64 is one client, or one home would have billions of "IPs".
        ("2001:db8:1:2:aaaa::1", "2001:db8:1:2::/64"),
        ("2001:db8:1:2:ffff:ffff:ffff:ffff", "2001:db8:1:2::/64"),
        # An IPv4 client seen through an IPv6 socket is still that IPv4 client.
        ("::ffff:203.0.113.7", "203.0.113.7"),
        (None, "unknown"),
        ("testclient", "testclient"),
    ],
)
def test_client_key(host: str | None, key: str) -> None:
    assert client_key(host) == key
