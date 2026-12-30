"""Synthetic weather payloads for the Open-Meteo adapter."""

from datetime import UTC, datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from open_meteo import coverage_end, forecast, hourly_series
from provider_http import ProviderError
from routing import Checkpoint, Position

LOCATION = (-87.6298, 41.8781)
HOUR = datetime(2027, 1, 1, 9, tzinfo=UTC)
NEXT = HOUR + timedelta(hours=1)
RETRIEVED = HOUR - timedelta(hours=1)


def _payload() -> dict[str, object]:
    return {
        "utc_offset_seconds": 0,
        "generationtime_ms": 4.8,
        "hourly_units": {"wind_speed_10m": "km/h", "rain": "mm", "showers": "mm", "snowfall": "cm"},
        "hourly": {
            "time": ["2027-01-01T09:00", "2027-01-01T10:00", "2027-01-01T11:00"],
            "wind_speed_10m": [32.18688, 64.37376, 80.4672],
            "rain": [0, 2.54, 25.4],
            "showers": [0, 3.81, 0],
            "snowfall": [0, 2.54, 7.62],
            "precipitation": [0, 100, 200],
        },
    }


@pytest.fixture
def upstream(monkeypatch: pytest.MonkeyPatch) -> Mock:
    """Freeze the UTC clock and replace the network at the adapter boundary."""
    monkeypatch.setattr("open_meteo._now", lambda: RETRIEVED)
    client = Mock(return_value=_payload())
    monkeypatch.setattr("open_meteo.get_json", client)
    return client


def test_matching_by_eta_and_location(upstream: Mock) -> None:
    """Use a shared response for repeated coordinates, preserving each ETA."""
    middle = Checkpoint(LOCATION, 0, 0, HOUR + timedelta(minutes=30))
    exact = Checkpoint(LOCATION, 1, 1, NEXT)
    later = Checkpoint(LOCATION, 2, 2, NEXT + timedelta(seconds=1))
    missing = Checkpoint(LOCATION, 3, None, None)
    samples = forecast([middle, exact, later, missing])
    assert missing not in samples
    assert samples[middle].wind_speed_mph == 30
    assert samples[exact].wind_speed_mph == 40
    for point in (middle, exact):
        sample = samples[point]
        assert sample.rain_intensity_in_hr == 0.25
        assert sample.snow_intensity_in_hr == 1.0
        assert sample.precipitation_period_start == HOUR
        assert sample.precipitation_period_end == NEXT
        assert sample.forecast_time == point.eta
        assert sample.retrieved_at == RETRIEVED
        assert sample.forecast_issued_at is None
    assert samples[later].rain_intensity_in_hr == 1.0
    assert samples[later].snow_intensity_in_hr == 3.0
    upstream.assert_called_once()
    params = dict(upstream.call_args.args[1])
    assert params["latitude"] == "41.8781"
    assert params["longitude"] == "-87.6298"
    assert params["timezone"] == "UTC"
    assert params["start_hour"] == "2027-01-01T09:00"
    assert params["end_hour"] == "2027-01-01T11:00"
    assert set(params["hourly"].split(",")) == {"rain", "showers", "snowfall", "wind_speed_10m"}


def test_no_requests_without_timed_points(upstream: Mock) -> None:
    """Untimed points have no valid forecast target."""
    assert forecast([]) == {}
    assert forecast([Checkpoint(LOCATION, 1, None, None)]) == {}
    assert hourly_series([], HOUR, NEXT) == {}
    upstream.assert_not_called()


def test_alternate_units_and_timezone(upstream: Mock) -> None:
    """Read metadata rather than assuming metric units or local time."""
    upstream.return_value["hourly_units"] = {
        "wind_speed_10m": "mph",
        "rain": "inch",
        "showers": "inch",
        "snowfall": "inch",
    }
    upstream.return_value["hourly"]["rain"][1] = 0.1
    upstream.return_value["hourly"]["showers"][1] = 0.2
    eastern = NEXT.astimezone(timezone(timedelta(hours=-5)))
    point = Checkpoint(LOCATION, 0, 0, eastern)
    sample = forecast([point])[point]
    assert sample.forecast_time == NEXT
    assert sample.wind_speed_mph == 64.37376
    assert sample.rain_intensity_in_hr == 0.3
    assert sample.snow_intensity_in_hr == 2.54


def test_interpolation_preserves_threshold(upstream: Mock) -> None:
    """An exact 25 mph midpoint must survive interpolation at the band boundary."""
    upstream.return_value["hourly_units"]["wind_speed_10m"] = "mph"
    upstream.return_value["hourly"]["wind_speed_10m"] = [8.7, 41.3]
    point = Checkpoint(LOCATION, 0, 0, HOUR + timedelta(minutes=30))
    assert forecast([point])[point].wind_speed_mph == 25.0


def test_spatial_batch_keeps_individual_values(upstream: Mock) -> None:
    """Provider grid centers may differ from the requested coordinates."""
    second = _payload()
    second["latitude"] = 42.3
    second["longitude"] = -83.1
    upstream.return_value = [_payload(), second]
    left = Checkpoint(LOCATION, 0, 0, HOUR)
    right = Checkpoint((-83.0458, 42.3314), 1, 1, NEXT)
    samples = forecast([left, right])
    assert samples[left].wind_speed_mph == 20
    assert samples[right].wind_speed_mph == 40
    assert dict(upstream.call_args.args[1])["latitude"] == "41.8781,42.3314"


@pytest.mark.parametrize("bad", [None, -1, "2", True, float("nan"), float("inf")])
def test_missing_wind_bracket_and_invalid_measurements(upstream: Mock, bad: object) -> None:
    """An invalid hourly value never becomes zero or a fabricated interpolation."""
    upstream.return_value["hourly"]["wind_speed_10m"][0] = bad
    upstream.return_value["hourly"]["showers"][1] = bad
    middle = Checkpoint(LOCATION, 0, 0, HOUR + timedelta(minutes=30))
    exact = Checkpoint(LOCATION, 1, 1, NEXT)
    samples = forecast([middle, exact])
    assert samples[middle].wind_speed_mph is None
    assert samples[middle].rain_intensity_in_hr is None
    assert samples[middle].snow_intensity_in_hr == 1
    assert samples[exact].wind_speed_mph == 40


def test_partial_weather_and_unsupported_unit(upstream: Mock) -> None:
    """Keep valid fields even when adjacent arrays are shorter or units are absent."""
    upstream.return_value["hourly"]["showers"] = [0]
    del upstream.return_value["hourly_units"]["snowfall"]
    series = hourly_series([LOCATION], HOUR, NEXT)[LOCATION]
    assert set(series) == {HOUR, NEXT}
    assert series[NEXT].rain_intensity_in_hr is None
    assert series[NEXT].snow_intensity_in_hr is None
    assert series[NEXT].wind_speed_mph == 40


def test_uncovered_times_and_gaps(upstream: Mock) -> None:
    """A gap or an ETA beyond the final hour has no matched forecast."""
    upstream.return_value["hourly"]["time"] = ["2027-01-01T09:00", "2027-01-01T11:00"]
    gap = Checkpoint(LOCATION, 0, 0, NEXT)
    after = Checkpoint(LOCATION, 1, 1, NEXT + timedelta(hours=2))
    samples = forecast([gap, after])
    for point in (gap, after):
        assert samples[point].wind_speed_mph is None
        assert samples[point].rain_intensity_in_hr is None
        assert samples[point].snow_intensity_in_hr is None


def test_forecast_horizon_is_bounded(upstream: Mock) -> None:
    """An extended journey cannot cause an out-of-range provider request."""
    future = Checkpoint(LOCATION, 0, 0, HOUR + timedelta(days=17))
    assert forecast([future])[future].wind_speed_mph is None
    upstream.assert_not_called()
    assert coverage_end(RETRIEVED) == datetime(2027, 1, 16, 23, tzinfo=UTC)
    with pytest.raises(ValueError):
        hourly_series([LOCATION], HOUR, HOUR + timedelta(days=20))
    upstream.assert_not_called()
    hourly_series([LOCATION], HOUR + timedelta(days=15), HOUR + timedelta(days=16))
    assert dict(upstream.call_args.args[1])["end_hour"] == "2027-01-16T23:00"


def test_batched_coordinates_are_ordered_and_deduplicated(upstream: Mock) -> None:
    """Keep location order even when the provider returns different grid centers."""
    positions: list[Position] = [(float(i), 42.0) for i in range(51)]
    payloads = [_payload() for _ in range(50)]
    upstream.side_effect = [payloads, _payload()]
    series = hourly_series([*positions, positions[0]], HOUR, NEXT)
    assert list(series) == positions
    assert upstream.call_count == 2
    assert len(dict(upstream.call_args_list[0].args[1])["latitude"].split(",")) == 50
    assert dict(upstream.call_args_list[1].args[1])["longitude"] == "50.0"


@pytest.mark.parametrize(
    "payload",
    [
        None,
        {},
        {"hourly": {}},
        {"utc_offset_seconds": 3600, "hourly": {"time": []}},
        {"hourly": {"time": ["2027-01-01T09:00", "2027-01-01T09:00"]}},
        {"hourly": {"time": ["2027-01-01T09:00-06:00"]}},
        {"hourly": {"time": ["2027-01-01T09:30"]}},
    ],
)
def test_invalid_response_shape(upstream: Mock, payload: object) -> None:
    """Malformed provider responses are distinct from unavailable measurements."""
    upstream.return_value = payload
    with pytest.raises(ProviderError) as exc:
        hourly_series([LOCATION], HOUR, NEXT)
    assert exc.value.status == 502


def test_incomplete_batch_cannot_shift_coordinates(upstream: Mock) -> None:
    """An unidentifiable location must never receive another location's weather."""
    upstream.return_value = [_payload()]
    with pytest.raises(ProviderError) as exc:
        hourly_series([LOCATION, (-83.0458, 42.3314)], HOUR, NEXT)
    assert exc.value.status == 502


def test_later_batch_outage_keeps_valid_samples(upstream: Mock) -> None:
    """Do not discard valid forecasts or fabricate missing readings."""
    points = [Checkpoint((i / 100, 40), i, 0, HOUR) for i in range(51)]
    upstream.side_effect = [[_payload()] * 50, ProviderError(503, "UNAVAILABLE", "Unavailable")]
    samples = forecast(points)
    assert len(samples) == 50
    assert samples[points[0]].wind_speed_mph == 20
    assert points[-1] not in samples


def test_provider_error_propagates_without_retry(upstream: Mock) -> None:
    """The shared HTTP client owns retry limits and rate-limit handling."""
    upstream.side_effect = ProviderError(429, "RATE_LIMIT", "Forecast limit reached.")
    with pytest.raises(ProviderError) as exc:
        hourly_series([LOCATION], HOUR, NEXT)
    assert exc.value.status == 429
    upstream.assert_called_once()
