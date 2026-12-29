"""Journey input validation and local time conversion using a fixed clock."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from journey_inputs import local_departure, parse_journey, timezone_for

NOW = datetime(2027, 1, 1, 12, tzinfo=UTC)
ORIGIN = {"name": "Chicago", "longitude": -87.6298, "latitude": 41.8781, "timezone": "America/Chicago"}
DESTINATION = {"name": "Detroit", "longitude": -83.0458, "latitude": 42.3314, "timezone": "America/Detroit"}
TRIP = {
    "origin": ORIGIN,
    "destination": DESTINATION,
    "departure_time": "2027-01-01T08:00:00-06:00",
    "load_weight_lbs": 45000,
}


@pytest.mark.parametrize("interval", [10, 25, 50])
def test_valid_trip(interval: int) -> None:
    """Normalize the departure to UTC without changing the selected places."""
    trip = parse_journey({**TRIP, "checkpoint_interval_miles": interval}, now=NOW)
    assert trip.departure_time == datetime(2027, 1, 1, 14, tzinfo=UTC)
    assert trip.departure_time.tzinfo is UTC
    assert trip.checkpoint_interval_miles == interval
    assert trip.origin.longitude == -87.6298
    assert trip.destination.timezone == "America/Detroit"
    assert trip.load_weight_lbs == 45000


def test_defaults_and_unknown_destination_zone() -> None:
    """Zero cargo is valid and an unknown destination zone permits UTC display."""
    trip = parse_journey({**TRIP, "load_weight_lbs": 0, "destination": {**DESTINATION, "timezone": None}}, now=NOW)
    assert trip.load_weight_lbs == 0
    assert trip.destination.timezone is None
    assert trip.checkpoint_interval_miles == 25


@pytest.mark.parametrize("data", [None, [], {}, "journey", {**TRIP, "risk_score": 1}, {**TRIP, "destination": ORIGIN}])
def test_reject_invalid_requests(data: object) -> None:
    """Reject malformed input, precomputed scores and identical locations."""
    with pytest.raises(ValueError):
        parse_journey(data, now=NOW)


@pytest.mark.parametrize(
    "fields",
    [
        {"name": " "},
        {"latitude": 90.01},
        {"longitude": -181},
        {"latitude": float("nan")},
        {"longitude": float("inf")},
        {"longitude": False},
        {"latitude": "41"},
        {"timezone": "Invalid/Zone"},
        {"timezone": None},
        {"timezone": "/etc/localtime"},
        {"timezone": "localtime"},
        {"place_id": ""},
        {"risk": "LOW"},
        {"name": "Another name", "longitude": DESTINATION["longitude"], "latitude": DESTINATION["latitude"]},
    ],
)
def test_reject_invalid_origin(fields: dict[str, object]) -> None:
    """Validate all place metadata, irrespective of the submitted name."""
    with pytest.raises(ValueError):
        parse_journey({**TRIP, "origin": {**ORIGIN, **fields}}, now=NOW)


@pytest.mark.parametrize("cargo", [-1, None, True, "20", float("nan"), float("inf"), 10**400])
def test_invalid_load(cargo: object) -> None:
    """Require a finite nonnegative JSON number."""
    with pytest.raises(ValueError):
        parse_journey({**TRIP, "load_weight_lbs": cargo}, now=NOW)


@pytest.mark.parametrize("value", [0, 12, True, "25", None, 25.1])
def test_invalid_checkpoint_spacing(value: object) -> None:
    """Reject unsupported intervals and invalid JSON types."""
    with pytest.raises(ValueError):
        parse_journey({**TRIP, "checkpoint_interval_miles": value}, now=NOW)


@pytest.mark.parametrize(
    "departure",
    [
        None,
        "2027-01-01",
        "2027-01-01T14:00:00",
        "2027-01-01T11:59:59Z",
        "2027-02-30T12:00:00Z",
        "2027-01-01T14:00:00+04:60",
    ],
)
def test_invalid_departure(departure: object) -> None:
    """A departure needs an explicit offset, a valid date and a nonpast instant."""
    with pytest.raises(ValueError):
        parse_journey({**TRIP, "departure_time": departure}, now=NOW)


def test_coverage_boundary() -> None:
    """Accept the final covered instant and reject later departures."""
    end = NOW + timedelta(hours=2)
    assert parse_journey(TRIP, now=NOW, coverage_end=end).departure_time == end
    with pytest.raises(ValueError, match="coverage"):
        parse_journey(TRIP, now=NOW, coverage_end=end - timedelta(seconds=1))


def test_invalid_clock() -> None:
    """The supplied forecast clock must never depend on the host timezone."""
    with pytest.raises(ValueError, match="timezone"):
        parse_journey(TRIP, now=NOW.replace(tzinfo=None))


def test_identical_endpoints_at_antimeridian() -> None:
    """The east and west representations of the antimeridian denote one point."""
    origin = {**ORIGIN, "longitude": -180}
    destination = {**origin, "longitude": 180}
    with pytest.raises(ValueError, match="different"):
        parse_journey({**TRIP, "origin": origin, "destination": destination}, now=NOW)


def test_local_departure_and_arrival_across_zones() -> None:
    """The TomTom smoke trip crosses from Chicago to Detroit."""
    departure = local_departure(datetime(2026, 12, 29, 8, 46, 17), "America/Chicago")
    assert departure == datetime(2026, 12, 29, 14, 46, 17, tzinfo=UTC)
    arrival = (departure + timedelta(seconds=15450)).astimezone(ZoneInfo("America/Detroit"))
    assert arrival.isoformat() == "2026-12-29T14:03:47-05:00"


def test_repeated_local_time_requires_choice() -> None:
    """The two 01:30 departures are one hour apart."""
    local = datetime(2026, 11, 1, 1, 30)
    with pytest.raises(ValueError, match="twice"):
        local_departure(local, "America/Chicago")
    assert local_departure(local, "America/Chicago", 0) == datetime(2026, 11, 1, 6, 30, tzinfo=UTC)
    assert local_departure(local, "America/Chicago", 1) == datetime(2026, 11, 1, 7, 30, tzinfo=UTC)


@pytest.mark.parametrize("fold", [None, 0, 1])
def test_skipped_time_is_invalid(fold: int | None) -> None:
    """Neither fold makes the spring-forward gap a valid departure."""
    with pytest.raises(ValueError, match="does not exist"):
        local_departure(datetime(2026, 3, 8, 2, 30), "America/Chicago", fold)


def test_invalid_local_time() -> None:
    """Reject a timestamp that cannot be represented in UTC."""
    with pytest.raises(ValueError):
        local_departure(datetime.max, "America/Chicago")


@pytest.mark.parametrize(
    ("longitude", "latitude", "zone"),
    [
        (-87.632398, 41.883229, "America/Chicago"),
        (-87.635488, 41.878909, "America/Chicago"),
        (-87.635902, 41.878563, "America/Chicago"),
        (-83.0458, 42.3314, "America/Detroit"),
        (-85.5872, 42.2917, "America/Detroit"),
    ],
)
def test_zone_for_city_address_landmark_and_checkpoint(longitude: float, latitude: float, zone: str) -> None:
    """Resolve the selected coordinates even when search omitted the timezone."""
    assert timezone_for(longitude, latitude) == zone


def test_unavailable_zone() -> None:
    """A point without a land zone permits an explicitly labeled UTC fallback."""
    assert timezone_for(0, 0) is None
    with pytest.raises(ValueError):
        timezone_for(181, 0)
