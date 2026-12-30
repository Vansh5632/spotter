"""Run with python -m tests.benchmark in the development backend container.

Measures serial Django test-client requests, including SQL capture and rendering.
Only provider HTTP responses are mocked. Each run creates its own temporary database.
"""

import json
import os
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from functools import partial
from math import ceil, pi, sin
from statistics import median
from time import perf_counter
from typing import Any, Protocol
from unittest.mock import patch
from uuid import uuid4

import django
from django.db import connection
from django.test import Client, override_settings
from django.test.utils import CaptureQueriesContext, setup_databases, teardown_databases

from journey_inputs import timezone_for
from routing import MM_PER_MILE

NOW = datetime(2027, 1, 1, 8, tzinfo=UTC)
URL = "/api/v1/journeys/"
RUNS = 20


class Response(Protocol):
    status_code: int

    @property
    def content(self) -> bytes: ...


def _trip(miles: int, spacing: int) -> tuple[dict[str, Any], dict[str, Any]]:
    def place(name: str, longitude: float) -> dict[str, Any]:
        return {"name": name, "longitude": longitude, "latitude": 38, "timezone": timezone_for(longitude, 38)}

    start, end = -122.0, -122.0 + miles / 58
    request = {
        "origin": place("West", start),
        "destination": place("East", end),
        "departure_time": (NOW + timedelta(hours=1)).isoformat(),
        "load_weight_lbs": 45000,
        "checkpoint_interval_miles": spacing,
    }
    routes = []
    # Synthetic alternatives with five-mile vertices and nonuniform cumulative timing.
    count = miles // 5
    for bend in (-1, 0, 1):
        points = [
            {"latitude": 38 + bend * miles / 500 * sin(pi * i / count), "longitude": start + (end - start) * i / count}
            for i in range(count + 1)
        ]
        progress = [
            {
                "pointIndex": i,
                "distanceInMeters": i * 5 * MM_PER_MILE // 1000,
                "travelTimeInSeconds": i * 300 + min(i, count // 2) * 60,
            }
            for i in range(count + 1)
        ]
        routes.append(
            {
                "legs": [{"points": points}],
                "progress": progress,
                "summary": {
                    "lengthInMeters": progress[-1]["distanceInMeters"],
                    "travelTimeInSeconds": progress[-1]["travelTimeInSeconds"],
                },
            }
        )
    return request, {"routes": routes}


def _weather(url: str, params: list[tuple[str, str]], *, provider: str) -> object:
    query = dict(params)
    start = datetime.fromisoformat(query["start_hour"])
    end = datetime.fromisoformat(query["end_hour"])
    hours = int((end - start).total_seconds() / 3600) + 1
    payload = {
        "utc_offset_seconds": 0,
        "hourly_units": {"wind_speed_10m": "km/h", "rain": "mm", "showers": "mm", "snowfall": "cm"},
        "hourly": {
            "time": [(start + timedelta(hours=i)).isoformat(timespec="minutes") for i in range(hours)],
            "wind_speed_10m": [20 + i % 24 for i in range(hours)],
            "rain": [0.1] * hours,
            "showers": [0] * hours,
            "snowfall": [0] * hours,
        },
    }
    locations = len(query["latitude"].split(","))
    return payload if locations == 1 else [payload] * locations


def _measure(
    samples: dict[str, list[tuple[float, int, int]]], name: str, call: Callable[[], Response], status: int
) -> Any:
    with CaptureQueriesContext(connection) as queries:
        started = perf_counter()
        response = call()
        elapsed = (perf_counter() - started) * 1000
    assert response.status_code == status, (name, response.status_code)
    samples.setdefault(name, []).append((elapsed, len(queries), len(response.content)))
    return json.loads(response.content)


def _benchmark(miles: int, spacing: int) -> None:
    from journeys.models import RouteSample, WeatherSample

    request, routes = _trip(miles, spacing)
    samples: dict[str, list[tuple[float, int, int]]] = {}
    with patch("tomtom.get_json", return_value=routes), patch("open_meteo.get_json", side_effect=_weather) as weather:
        client = Client(enforce_csrf_checks=True, HTTP_HOST="localhost")
        client.get("/api/v1/health/")
        token = client.cookies["csrftoken"].value

        def evaluate() -> Response:
            return client.post(URL, request, content_type="application/json", HTTP_X_CSRFTOKEN=token)

        for index in range(RUNS):
            WeatherSample.objects.all().delete()
            RouteSample.objects.all().delete()
            weather.reset_mock()
            cold = _measure(samples, "evaluate_cold", evaluate, 201)
            calls = weather.call_count
            assert calls > 0
            warm = _measure(samples, "evaluate_warm", evaluate, 201)
            assert weather.call_count == calls
            assert len(warm["routes"]) == 3
            assert all(len(route["checkpoints"]) == miles // spacing + 1 for route in warm["routes"])
            assert cold["routes"] == warm["routes"]
            path = URL + warm["journey_id"] + "/"
            assert _measure(samples, "snapshot", partial(client.get, path), 200) == warm
            overlay = _measure(samples, "heatmap_cold", partial(client.get, path + "heatmap/"), 200)
            frame_calls = weather.call_count - calls
            assert frame_calls > 0
            assert _measure(samples, "heatmap_warm", partial(client.get, path + "heatmap/"), 200) == overlay
            assert weather.call_count == calls + frame_calls
            if index == 0:
                print(
                    f"{miles} mi / {spacing} mi, {miles // spacing + 1} checkpoints per route, "
                    f"{sum(overlay['corridor_mask'])} active cells, cold weather batches {calls}/{frame_calls}, "
                    f"warm weather batches 0/0"
                )
    for name, rows in samples.items():
        times, queries, sizes = zip(*rows, strict=True)
        p95 = sorted(times)[ceil(0.95 * len(times)) - 1]
        print(f"  {name:15} p50={median(times):7.2f} ms p95={p95:7.2f} ms queries={max(queries)} bytes={max(sizes)}")


def main() -> None:
    """Benchmark only against a newly created Django test database."""
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    django.setup()
    database = f"test_spotter_bench_{uuid4().hex}"
    connection.settings_dict["TEST"]["NAME"] = database
    original = setup_databases(verbosity=0, interactive=True, serialized_aliases=set())
    try:
        if connection.settings_dict["NAME"] != database:
            raise RuntimeError("Benchmark requires a dedicated test database.")
        with (
            override_settings(RETAIN_ROUTE_GEOMETRY=True, TOMTOM_API_KEY="synthetic"),
            patch("django.utils.timezone.now", return_value=NOW),
            patch("open_meteo._now", return_value=NOW),
            patch("rest_framework.throttling.ScopedRateThrottle.allow_request", return_value=True),
            patch("journeys.weather_cache.logger.info"),
        ):
            print(f"{RUNS} repetitions; median and nearest-rank p95; maximum queries and uncompressed bytes.")
            for miles, spacing in ((100, 25), (500, 25), (1500, 25), (3000, 10)):
                _benchmark(miles, spacing)
    finally:
        teardown_databases(original, verbosity=0)


if __name__ == "__main__":
    main()
