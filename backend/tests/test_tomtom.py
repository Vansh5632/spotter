"""Synthetic TomTom v1 responses with no provider or database access."""

from datetime import UTC, datetime
from unittest.mock import patch

import pytest

from evaluation import evaluate
from journey_inputs import JourneyInput, Location
from provider_http import ProviderError
from routing import Progress
from tomtom import search_locations, truck_routes

TRIP = JourneyInput(
    Location("Chicago", -87.6298, 41.8781, "America/Chicago"),
    Location("Detroit", -83.0458, 42.3314, "America/Detroit"),
    datetime(2027, 1, 1, 14, tzinfo=UTC),
    45_000,
    25,
)
PATH = [(-88.0, 42.0), (-86.0, 42.0), (-84.0, 42.0)]


def _route(vertices: list[tuple[float, float]] = PATH, /, **overrides: object) -> dict[str, object]:
    return {
        "summary": {"lengthInMeters": 320_000, "travelTimeInSeconds": 12_000},
        "legs": [{"points": [{"latitude": lat, "longitude": lon} for lon, lat in vertices]}],
        "progress": [
            {"pointIndex": 0, "distanceInMeters": 0, "travelTimeInSeconds": 0},
            {"pointIndex": len(vertices) - 1, "distanceInMeters": 320_000, "travelTimeInSeconds": 12_000},
        ],
        **overrides,
    }


def test_search_encodes_query_and_resolves_local_zones() -> None:
    """Keep place names distinct and derive the timezone from coordinates."""
    result = {"position": {"lat": 41.8781, "lon": -87.6298}, "address": {"freeformAddress": "Chicago, IL"}}
    payload = {
        "results": [
            {**result, "id": "city"},
            {**result, "poi": {"name": "Station", "timeZone": {"ianaId": "UTC"}}},
        ]
    }
    with patch("tomtom.get_json", return_value=payload) as get:
        places = search_locations("  Chicago / West  ", "test-key")
    url, params = get.call_args.args
    assert url == "https://api.tomtom.com/search/2/search/Chicago%20%2F%20West.json"
    assert dict(params)["typeahead"] == "true"
    assert dict(params)["timeZone"] == "iana"
    assert dict(params)["key"] == "test-key"
    assert places == [
        Location("Chicago, IL", -87.6298, 41.8781, "America/Chicago", "city"),
        Location("Station, Chicago, IL", -87.6298, 41.8781, "America/Chicago"),
    ]


@pytest.mark.parametrize(
    "result",
    [
        None,
        {"position": {"lat": 91, "lon": 0}, "address": {"freeformAddress": "Place"}},
        {"position": {"lat": 0, "lon": True}, "address": {"freeformAddress": "Place"}},
        {"position": {"lat": 0, "lon": 0}, "address": {"freeformAddress": " "}},
        {"position": {"lat": 0, "lon": 0}, "address": {"freeformAddress": "Place"}, "id": ""},
        {"position": {"lat": 0, "lon": 0}, "address": {"freeformAddress": "Place"}, "id": 1},
    ],
)
def test_unusable_search_result_is_a_provider_error(result: object) -> None:
    with patch("tomtom.get_json", return_value={"results": [result]}), pytest.raises(ProviderError) as error:
        search_locations("Place", "test-key")
    assert error.value.status == 502


def test_truck_request_keeps_repeated_parameters_and_progress() -> None:
    """Request truck alternatives and convert cumulative meters to integer millimeters."""
    progress = [
        {"pointIndex": 0, "distanceInMeters": 0, "travelTimeInSeconds": 0},
        {"pointIndex": 1, "distanceInMeters": 120_000, "travelTimeInSeconds": 3500},
        {"pointIndex": 2, "distanceInMeters": 320_000, "travelTimeInSeconds": 12_000},
    ]
    with patch("tomtom.get_json", return_value={"routes": [_route(progress=progress)]}) as get:
        routes = truck_routes(TRIP, "test-key")
    url, params = get.call_args.args
    assert url == "https://api.tomtom.com/routing/1/calculateRoute/41.8781,-87.6298:42.3314,-83.0458/json"
    assert dict(params)["travelMode"] == "truck"
    assert dict(params)["maxAlternatives"] == "2"
    assert dict(params)["traffic"] == "true"
    assert dict(params)["departAt"] == "2027-01-01T14:00:00Z"
    assert "vehicleWeight" not in dict(params)
    assert [v for k, v in params if k == "extendedRouteRepresentation"] == ["distance", "travelTime"]
    assert {v for k, v in params if k == "sectionType"} == {"travelMode", "traffic", "ferry", "carTrain"}
    assert len(routes) == 1
    assert routes[0].route_id == "A"
    assert routes[0].path.geometry == tuple(PATH)
    assert routes[0].path.progress == (
        Progress(0, 0, 0),
        Progress(1, 120_000_000, 3500),
        Progress(2, 320_000_000, 12_000),
    )


def test_empty_and_no_route_response() -> None:
    with patch("tomtom.get_json", return_value={"routes": []}):
        assert truck_routes(TRIP, "test-key") == []
    with patch("tomtom.get_json", side_effect=ProviderError(400, "NO_ROUTE_FOUND", "No route")):
        assert truck_routes(TRIP, "test-key") == []


@pytest.mark.parametrize("status", [429, 502, 503])
def test_transport_failures_propagate(status: int) -> None:
    failure = ProviderError(status, "PROVIDER_ERROR", "Failed")
    with patch("tomtom.get_json", side_effect=failure) as get, pytest.raises(ProviderError) as exc:
        truck_routes(TRIP, "test-key")
    assert exc.value is failure
    get.assert_called_once()


def test_duplicate_paths_preserve_geometry_and_restriction_reasons() -> None:
    """Only geometry comparison removes repeated and redundant vertices."""
    duplicate = [PATH[0], PATH[0], (-87.75, 42.0), (-87.0, 42.0), PATH[-1]]
    first = _route(sections=[{"sectionType": "TRAVEL_MODE", "travelMode": "other"}])
    second = _route(duplicate, sections=[{"sectionType": "TRAFFIC", "simpleCategory": "ROAD_CLOSURE"}])
    with patch("tomtom.get_json", return_value={"routes": [first, second, _route()]}):
        routes = truck_routes(TRIP, "test-key")
    assert len(routes) == 1
    assert routes[0].path.geometry == tuple(PATH)
    assert len(routes[0].restrictions) == 2
    assert any("closure" in reason.lower() for reason in routes[0].restrictions)
    assert any("truck" in reason.lower() for reason in routes[0].restrictions)


@pytest.mark.parametrize(
    "other",
    [
        [PATH[0], (-86.0, 42.00000001), PATH[-1]],
        [PATH[0], (-86.0, 42.5), PATH[-1]],
        [PATH[0], (-85.0, 42.0), (-86.0, 42.0), PATH[-1]],
        list(reversed(PATH)),
    ],
)
def test_keep_distinct_alternatives(other: list[tuple[float, float]]) -> None:
    with patch("tomtom.get_json", return_value={"routes": [_route(), _route(other)]}):
        routes = truck_routes(TRIP, "test-key")
    assert [r.route_id for r in routes] == ["A", "B"]


def test_decimal_straight_line_and_duplicate_keep_distinct_alternatives() -> None:
    first = _route([(0.1, 0.2), (0.3, 0.6)])
    second = _route([(0.1, 0.2), (0.2, 0.4), (0.3, 0.6)])
    third = _route(
        sections=[
            {"sectionType": "TRAVEL_MODE", "travelMode": "truck"},
            {"sectionType": "TRAFFIC", "simpleCategory": "JAM"},
        ]
    )
    fourth = _route([PATH[0], (-86.0, 43.0), PATH[-1]])
    with patch("tomtom.get_json", return_value={"routes": [first, second, third, fourth]}):
        routes = truck_routes(TRIP, "test-key")
    assert [r.route_id for r in routes] == ["A", "B", "C"]
    assert routes[1].restrictions == ()


@pytest.mark.parametrize(
    "overrides",
    [
        {"progress": None},
        {"progress": [{"pointIndex": 0, "distanceInMeters": 0}]},
        {"progress": [{"pointIndex": -1, "distanceInMeters": 0, "travelTimeInSeconds": 0}]},
        {
            "progress": [
                {"pointIndex": 0, "distanceInMeters": 0, "travelTimeInSeconds": 0},
                {"pointIndex": 1, "distanceInMeters": 160_000, "travelTimeInSeconds": 13_000},
                {"pointIndex": 2, "distanceInMeters": 320_000, "travelTimeInSeconds": 12_000},
            ]
        },
        {"summary": {"lengthInMeters": 320_000}},
        {"summary": {"lengthInMeters": 320_000, "travelTimeInSeconds": False}},
        {
            "summary": {"lengthInMeters": 320_000, "travelTimeInSeconds": 10**20},
            "progress": [
                {"pointIndex": 0, "distanceInMeters": 0, "travelTimeInSeconds": 0},
                {"pointIndex": 2, "distanceInMeters": 320_000, "travelTimeInSeconds": 10**20},
            ],
        },
    ],
)
def test_missing_or_bad_timing_cannot_be_recommended(overrides: dict[str, object]) -> None:
    with patch("tomtom.get_json", return_value={"routes": [_route(**overrides)]}):
        routes = truck_routes(TRIP, "test-key")
    result = evaluate(TRIP, routes, lambda _: {}, "example", TRIP.departure_time)
    assert result["recommendation"] == {
        "recommended_route_ids": [],
        "ranked_route_ids": [],
        "status": "NO_ELIGIBLE_ROUTE",
        "explanation": "No eligible routes are available.",
        "excluded_routes": [
            {
                "route_id": "A",
                "reasons": (
                    "Route timing is unavailable or invalid.",
                    "At least one checkpoint has unknown weather risk.",
                ),
            }
        ],
    }


@pytest.mark.parametrize(
    "payload",
    [
        None,
        {},
        {"routes": "invalid"},
        {"routes": [None]},
        {"routes": [_route(legs=[])]},
        {"routes": [_route([PATH[0], PATH[0]])]},
        {"routes": [_route([(-180, 1), (180, 1)])]},
        {"routes": [_route([(float("nan"), 42), PATH[1]])]},
        {"routes": [_route([(0, 91), PATH[1]])]},
        {"routes": [_route(summary={"lengthInMeters": 0})]},
        {"routes": [_route(sections=["invalid"])]},
    ],
)
def test_malformed_payload_fails_safely(payload: object) -> None:
    with patch("tomtom.get_json", return_value=payload), pytest.raises(ProviderError) as exc:
        truck_routes(TRIP, "test-key")
    assert exc.value.status == 502
    assert "test-key" not in exc.value.message
