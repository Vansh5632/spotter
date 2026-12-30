"""Exercise production configuration without external calls or real credentials."""

import runpy
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.test import Client, override_settings

HOST = "spotter.test"
HEALTH = "/api/v1/health/"


@pytest.fixture
def production_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key, value in {
        "DJANGO_PRODUCTION": "1",
        "DJANGO_DEBUG": "1",
        "DJANGO_ALLOWED_HOSTS": HOST,
        "CSRF_TRUSTED_ORIGINS": f"https://{HOST}",
        "DJANGO_SECRET_KEY": "test-only" * 6,
        "POSTGRES_PASSWORD": "test-only",
    }.items():
        monkeypatch.setenv(key, value)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("DJANGO_ALLOWED_HOSTS", "*"),
        ("DJANGO_ALLOWED_HOSTS", "a.test,b.test"),
        ("DJANGO_ALLOWED_HOSTS", "192.0.2.999"),
        ("CSRF_TRUSTED_ORIGINS", "http://spotter.test"),
        ("DJANGO_SECRET_KEY", "short"),
        ("POSTGRES_PASSWORD", ""),
    ],
)
def test_invalid_configuration(production_env: None, monkeypatch: pytest.MonkeyPatch, key: str, value: str) -> None:
    monkeypatch.setenv(key, value)
    with pytest.raises(ImproperlyConfigured):
        runpy.run_path(str(Path(__file__).parents[1] / "config/settings.py"))


@pytest.mark.parametrize("host", [HOST, "192.0.2.1"])
def test_secure_proxy_and_cookies(production_env: None, monkeypatch: pytest.MonkeyPatch, host: str) -> None:
    """Require HTTPS and restrict sessions to the configured origin."""
    monkeypatch.setenv("DJANGO_ALLOWED_HOSTS", host)
    monkeypatch.setenv("CSRF_TRUSTED_ORIGINS", f"https://{host}")
    production: dict[str, Any] = runpy.run_path(str(Path(__file__).parents[1] / "config/settings.py"))
    assert not production["DEBUG"]
    assert production["CACHES"]["default"]["BACKEND"] == "django.core.cache.backends.db.DatabaseCache"
    assert production["REST_FRAMEWORK"]["NUM_PROXIES"] == 1
    assert production["SESSION_COOKIE_SECURE"]
    keys = (
        "ALLOWED_HOSTS",
        "CSRF_TRUSTED_ORIGINS",
        "MIDDLEWARE",
        "SECURE_PROXY_SSL_HEADER",
        "SECURE_SSL_REDIRECT",
        "SECURE_HSTS_SECONDS",
        "SESSION_COOKIE_SECURE",
        "CSRF_COOKIE_SECURE",
    )
    with override_settings(**{key: production[key] for key in keys}), patch("health.connection.cursor"):
        client = Client(enforce_csrf_checks=True, HTTP_HOST=host)
        assert client.get(HEALTH).status_code == 301
        response = client.get(HEALTH, HTTP_X_FORWARDED_PROTO="https")
        assert response.status_code == 200
        assert response.headers["Strict-Transport-Security"] == "max-age=31536000"
        assert response.headers["X-Frame-Options"] == "DENY"
        assert response.cookies["csrftoken"]["secure"]
        assert client.get(HEALTH, HTTP_HOST="wrong.test", HTTP_X_FORWARDED_PROTO="https").status_code == 400
