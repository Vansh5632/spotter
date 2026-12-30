"""Test error mapping and the retry budget without contacting a provider."""

from unittest.mock import patch

import httpx
import pytest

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


def test_timeout_recovery() -> None:
    """A transient timeout may recover within the retry budget."""
    with patch("httpx.Client.get", side_effect=[httpx.ReadTimeout("timeout"), httpx.Response(200, json=[])]) as get:
        assert get_json("https://example.test", [], provider="Open-Meteo") == []
        assert get.call_count == 2


def test_invalid_json() -> None:
    """An upstream HTML error page cannot masquerade as a forecast."""
    with (
        patch("httpx.Client.get", return_value=httpx.Response(200, text="<html>")),
        pytest.raises(ProviderError) as error,
    ):
        get_json("https://example.test", [], provider="Open-Meteo")
    assert error.value.status == 502
