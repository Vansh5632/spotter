"""Test error mapping and the retry budget without contacting a provider."""

from unittest.mock import patch

import httpx
import pytest

import provider_http
from provider_http import ProviderError, get_json


@pytest.mark.parametrize(("status", "expected", "calls"), [(401, 503, 1), (429, 429, 1), (503, 503, 2), (400, 502, 1)])
def test_failures(status: int, expected: int, calls: int) -> None:
    """Transient errors get one retry. Provider content stays private."""
    with patch("httpx.Client.get", return_value=httpx.Response(status, json={"message": "secret"})) as get:
        with pytest.raises(ProviderError) as error:
            get_json("https://example.test", [("key", "secret")], provider="TomTom")
        assert get.call_count == calls
    assert error.value.status == expected
    assert "secret" not in str(error.value)


def test_optional_post_is_bounded() -> None:
    """The optional detour has its own single-attempt budget."""
    with (
        patch("httpx.Client.post", side_effect=httpx.ReadTimeout("timeout")) as post,
        pytest.raises(ProviderError) as error,
    ):
        get_json("https://example.test", [], provider="TomTom", body={"avoidAreas": {}})
    post.assert_called_once_with("https://example.test", params=(), json={"avoidAreas": {}})
    assert error.value.status == 503


def test_timeout_recovery() -> None:
    """A transient timeout may recover within the retry budget."""
    with patch("httpx.Client.get", side_effect=[httpx.ReadTimeout("timeout"), httpx.Response(200, json=[])]) as get:
        assert get_json("https://example.test", [], provider="Open-Meteo") == []
        assert get.call_count == 2


@pytest.mark.parametrize(
    ("failure", "status", "calls"), [(httpx.RemoteProtocolError, 503, 2), (httpx.DecodingError, 502, 1)]
)
def test_transport_errors(failure: type[httpx.HTTPError], status: int, calls: int) -> None:
    """A broken response never leaks its upstream error text."""
    with patch("httpx.Client.get", side_effect=failure("secret")) as get, pytest.raises(ProviderError) as error:
        get_json("https://example.test", [], provider="TomTom")
    assert get.call_count == calls
    assert error.value.status == status
    assert "secret" not in str(error.value)


def test_invalid_json() -> None:
    """An upstream HTML error page cannot masquerade as a forecast."""
    with (
        patch("httpx.Client.get", return_value=httpx.Response(200, text="<html>")),
        pytest.raises(ProviderError) as error,
    ):
        get_json("https://example.test", [], provider="Open-Meteo")
    assert error.value.status == 502


def test_reuses_one_client() -> None:
    """Keep a single pooled client instead of opening a new connection per call."""
    with patch.object(provider_http._CLIENT, "get", return_value=httpx.Response(200, json={"ok": True})) as get:
        assert get_json("https://example.test", [], provider="Open-Meteo") == {"ok": True}
        assert get_json("https://example.test", [], provider="Open-Meteo") == {"ok": True}
        assert get.call_count == 2
