"""Exercise session ownership, provider failures and cache freshness against PostgreSQL."""

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.db import IntegrityError
from django.test import Client, override_settings

from evaluation import Candidate, Weather
from journey_inputs import parse_journey
from journeys.models import Journey, Route, RouteSample, WeatherSample
from journeys.route_cache import cached_routes
from journeys.weather_cache import cached_forecast
from provider_http import ProviderError
from routing import MM_PER_MILE, Checkpoint, Progress, RoutePath

pytestmark = pytest.mark.django_db
NOW = datetime(2027, 1, 1, 12, tzinfo=UTC)
REQUEST = {
    "origin": {"name": "Chicago", "longitude": -87.6298, "latitude": 41.8781, "timezone": "America/Chicago"},
    "destination": {"name": "Detroit", "longitude": -83.0458, "latitude": 42.3314, "timezone": "America/Detroit"},
    "departure_time": "2027-01-01T14:00:00Z",
    "load_weight_lbs": 45000,
}
URL = "/api/v1/journeys/"
PATH = RoutePath(
    ((-87.6298, 41.8781), (-83.0458, 42.3314)),
    300 * MM_PER_MILE,
    18000,
    (Progress(0, 0, 0), Progress(1, 300 * MM_PER_MILE, 18000)),
)
SAMPLE = Weather(20, 0, 0, NOW, NOW, "synthetic")


@pytest.fixture(autouse=True)
def reset_throttles() -> None:
    """Reset rate counters between tests."""
    cache.clear()


@pytest.mark.parametrize("retain", [True, False])
def test_session_snapshot(client: Client, retain: bool) -> None:
    """A different browser cannot retrieve the same evaluation by guessing its ID."""
    with (
        override_settings(RETAIN_ROUTE_GEOMETRY=retain, TOMTOM_API_KEY="test"),
        patch("django.utils.timezone.now", return_value=NOW),
        patch(
            "tomtom.truck_routes",
            return_value=[
                Candidate("A", PATH, ("Truck travel unavailable.",), (PATH.geometry,)),
                Candidate("B", PATH, detour=True),
            ],
        ),
        patch("open_meteo.forecast", side_effect=lambda points: dict.fromkeys(points, SAMPLE)) as weather,
    ):
        response = client.post(URL, REQUEST, content_type="application/json")
        assert response.status_code == 201
        result = response.json()
        assert result["snapshot_available"] == retain
        assert result["recommendation"]["recommended_route_ids"] == ["B"]
        assert result["routes"][0]["summary"]["restricted_sections"]
        assert result["routes"][1]["summary"]["detour"]
        path = URL + result["journey_id"] + "/"
        assert Client().get(path).status_code == 404
        saved = client.get(path)
        if retain:
            assert saved.json() == result
        else:
            assert saved.status_code == 404
            assert not Route.objects.exclude(geometry=None).exists()
            assert "restricted_sections" not in Route.objects.get(route_id="A").summary
            assert "origin" not in Journey.objects.get().metadata
        weather.assert_called_once()
        with patch("django.utils.timezone.now", return_value=NOW + timedelta(minutes=15)):
            assert client.get(path).status_code == 404


@override_settings(TOMTOM_API_KEY="test")
def test_partial_no_travel_weather(client: Client) -> None:
    """A known travel ban still applies when another measurement is missing."""
    partial = Weather(55, None, 0, NOW, NOW, "synthetic")
    with (
        patch("django.utils.timezone.now", return_value=NOW),
        patch("tomtom.truck_routes", return_value=[Candidate("A", PATH)]),
        patch("open_meteo.forecast", side_effect=lambda points: {**dict.fromkeys(points, SAMPLE), points[0]: partial}),
    ):
        data = client.post(URL, REQUEST, content_type="application/json").json()
    summary = data["routes"][0]["summary"]
    assert summary["eligibility_status"] == "NO_TRAVEL"
    assert summary["no_travel_miles"] == 25
    assert not summary["weather_complete"]
    assert summary["average_risk"] is None
    assert len(summary["eligibility_reasons"]) == 2
    assert "Some checkpoints have unavailable weather." in data["warnings"]


def test_csrf() -> None:
    """An anonymous browser must still submit a valid CSRF token."""
    client = Client(enforce_csrf_checks=True)
    assert client.post(URL, REQUEST, content_type="application/json").status_code == 403
    assert "csrftoken" in client.get("/api/v1/health/").cookies


def test_oversized_body_rejected_before_routing(client: Client) -> None:
    """A streaming parser must respect the same limit as Django's body reader."""
    with patch("tomtom.truck_routes") as routes:
        response = client.post(URL, {**REQUEST, "origin": {"name": "X" * 70_000}}, content_type="application/json")
    assert response.status_code == 413
    routes.assert_not_called()


@override_settings(RETAIN_ROUTE_GEOMETRY=False, TOMTOM_API_KEY="test")
def test_forecast_is_session_scoped_and_independent(client: Client) -> None:
    """Only the original browser can load the grid, even without a retained route."""
    with (
        patch("django.utils.timezone.now", return_value=NOW + timedelta(minutes=23)) as clock,
        patch(
            "rest_framework.throttling.ScopedRateThrottle.timer",
            new=staticmethod(lambda: clock.return_value.timestamp()),
        ),
        patch("tomtom.truck_routes", return_value=[Candidate("A", PATH)]),
        patch("open_meteo.forecast", return_value={}),
        patch("open_meteo.hourly_series") as series,
    ):
        result = client.post(URL, REQUEST, content_type="application/json").json()
        path = URL + result["journey_id"] + "/heatmap/"
        series.assert_not_called()
        assert Client().get(path, REMOTE_ADDR="192.0.2.1").status_code == 404
        series.assert_not_called()
        series.side_effect = ProviderError(503, "UNAVAILABLE", "Forecast unavailable.")
        assert client.get(path).status_code == 503
        series.side_effect = None
        series.return_value = {}
        partial = client.get(path).json()
        assert all(value is None for value in partial["frames"][0]["wind"])
        series.side_effect = lambda points, start, end: dict.fromkeys(
            points, {start + timedelta(hours=i): SAMPLE for i in range(49)}
        )
        full = client.get(path).json()
        assert full["reference_time"] == "2027-01-01T12:00:00Z"
        assert len(full["frames"]) == 49
        assert client.get(path).json() == full
        assert series.call_count == 3
        assert Journey.objects.get().recommendation == result["recommendation"]
        clock.return_value += timedelta(minutes=15)
        assert client.get(path).status_code == 404


@override_settings(TOMTOM_API_KEY="test")
def test_provider_failure_and_rollback(client: Client) -> None:
    """Provider errors and partial writes must not leave a completed journey."""
    with patch("django.utils.timezone.now", return_value=NOW), patch("tomtom.truck_routes") as routes:
        routes.side_effect = ProviderError(503, "UNAVAILABLE", "Routing unavailable.")
        assert client.post(URL, REQUEST, content_type="application/json").status_code == 503
        routes.side_effect = None
        routes.return_value = [Candidate("A", PATH), Candidate("A", PATH)]
        with patch("open_meteo.forecast", return_value={}), pytest.raises(IntegrityError):
            client.post(URL, REQUEST, content_type="application/json")
    assert not Journey.objects.exists()


@override_settings(TOMTOM_API_KEY="test")
def test_route_cache_reuses_normalized_candidates(client: Client) -> None:
    """Repeat routing inputs skip TomTom until the short TTL expires."""
    journey = parse_journey(REQUEST, now=NOW)
    candidates = [Candidate("A", PATH), Candidate("B", PATH, detour=True)]
    with (
        patch("django.utils.timezone.now", return_value=NOW),
        patch("tomtom.truck_routes", return_value=candidates) as routes,
        patch("open_meteo.forecast", side_effect=lambda points: dict.fromkeys(points, SAMPLE)),
    ):
        first = client.post(URL, REQUEST, content_type="application/json")
        assert first.status_code == 201
        routes.assert_called_once()
        second = client.post(URL, {**REQUEST, "load_weight_lbs": 1000}, content_type="application/json")
        assert second.status_code == 201
        routes.assert_called_once()
        assert cached_routes(journey, "test") == candidates
        with patch("django.utils.timezone.now", return_value=NOW + timedelta(minutes=10)):
            third = client.post(URL, REQUEST, content_type="application/json")
        assert third.status_code == 201
        assert routes.call_count == 2
        later = {**REQUEST, "departure_time": "2027-01-01T15:00:00Z"}
        assert client.post(URL, later, content_type="application/json").status_code == 201
        assert routes.call_count == 3
    assert RouteSample.objects.count() == 2


def test_cache_expiry() -> None:
    """Reuse a complete sample before expiry and fail closed at the exact boundary."""
    point = Checkpoint((0, 0), 0, 0, NOW)
    with patch("open_meteo.forecast", return_value={point: SAMPLE}) as fetch:
        with patch("django.utils.timezone.now", return_value=NOW):
            assert cached_forecast([point, point])[point] == SAMPLE
        with patch("django.utils.timezone.now", return_value=NOW + timedelta(seconds=899)):
            assert cached_forecast([point])[point] == SAMPLE
            fetch.assert_called_once()
        fetch.side_effect = ProviderError(503, "UNAVAILABLE", "Forecast unavailable.")
        with patch("django.utils.timezone.now", return_value=NOW + timedelta(seconds=899)):
            other = Checkpoint((1, 1), 0, 0, NOW)
            assert cached_forecast([point, other]) == {point: SAMPLE}
        with patch("django.utils.timezone.now", return_value=NOW + timedelta(minutes=15)), pytest.raises(ProviderError):
            cached_forecast([point])
        assert fetch.call_count == 3
    assert WeatherSample.objects.count() == 1
