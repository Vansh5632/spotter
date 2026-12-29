"""Readiness checks for the API and its database."""

from unittest.mock import patch

import pytest
from django.db import OperationalError
from django.test import Client


@pytest.mark.django_db
def test_health(client: Client) -> None:
    """A working PostgreSQL connection yields a successful response."""
    response = client.get("/api/v1/health/")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_database_failure(client: Client) -> None:
    """An unavailable database returns a sanitized failure."""
    with patch("health.connection.cursor", side_effect=OperationalError("database details")):
        response = client.get("/api/v1/health/")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}


def test_health_read_only(client: Client) -> None:
    """Reject writes to the health endpoint."""
    assert client.post("/api/v1/health/").status_code == 405
