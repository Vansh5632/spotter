"""Validate the shared data contract without a network or database."""

import json
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from jsonschema import Draft202012Validator, FormatChecker
from openapi_spec_validator import validate

CONTRACTS = Path(__file__).resolve().parents[2] / "contracts"
SPEC = yaml.safe_load((CONTRACTS / "openapi.yaml").read_text())
EXAMPLE = json.loads((CONTRACTS / "three-route.json").read_text())


def test_openapi_document() -> None:
    """Check the OpenAPI document and its internal references."""
    validate(SPEC)


def test_journey_contract() -> None:
    """Validate both the example response and its corresponding request fields."""
    operation = SPEC["paths"]["/journeys/"]["post"]
    request_schema = operation["requestBody"]["content"]["application/json"]["schema"]
    response_schema = operation["responses"]["201"]["content"]["application/json"]["schema"]
    request = {key: EXAMPLE[key] for key in SPEC["components"]["schemas"]["JourneyRequest"]["properties"]}
    for schema, value in [(request_schema, request), (response_schema, EXAMPLE)]:
        validator = Draft202012Validator({**schema, "components": SPEC["components"]}, format_checker=FormatChecker())
        validator.validate(value)


def test_assignment_example() -> None:
    """Guard the expected results from section 10 against fixture drift."""
    assert EXAMPLE["load_weight_lbs"] == 45_000
    assert EXAMPLE["checkpoint_interval_miles"] == 25
    assert EXAMPLE["departure_time"].endswith("T08:00:00Z")
    recommendation = EXAMPLE["recommendation"]
    assert recommendation["recommended_route_ids"] == ["B"]
    assert recommendation["ranked_route_ids"] == ["B", "A"]
    assert [item["route_id"] for item in recommendation["excluded_routes"]] == ["C"]
    routes = {route["route_id"]: route for route in EXAMPLE["routes"]}
    assert routes.keys() == {"A", "B", "C"}
    assert routes["C"]["summary"]["eligibility_status"] == "NO_TRAVEL"
    assert routes["A"]["checkpoints"][1]["risk"]["load_adjusted_wind_risk"] == "SEVERE"
    assert routes["C"]["checkpoints"][2]["risk"]["load_adjusted_wind_risk"] == "NO_TRAVEL"


@pytest.mark.parametrize(
    ("route_id", "minutes", "miles", "average"),
    [
        ("A", [0, 25, 60, 90, 120], [0, 0, 50, 50, 0, 0], 3.5),
        ("B", [0, 30, 60, 90, 120, 150], [25, 50, 50, 0, 0, 0], 2.2),
        ("C", [0, 30, 60, 90], [25, 0, 0, 0, 50, 0], 11 / 3),
    ],
)
def test_route_example(route_id: str, minutes: list[int], miles: list[int], average: float) -> None:
    """Verify all checkpoint times, segment links and summary totals in the example."""
    route: dict[str, Any] = next(route for route in EXAMPLE["routes"] if route["route_id"] == route_id)
    summary = route["summary"]
    points = route["checkpoints"]
    segments = route["segments"]
    departure = datetime.fromisoformat(EXAMPLE["departure_time"])
    assert [point["distance_from_origin_miles"] for point in points] == list(range(0, sum(miles) + 1, 25))
    assert [(datetime.fromisoformat(point["eta"]) - departure).total_seconds() for point in points] == [
        minute * 60 for minute in minutes
    ]
    assert summary["arrival_time"] == points[-1]["eta"]
    assert summary["total_duration_seconds"] == minutes[-1] * 60
    assert summary["total_distance_miles"] == sum(miles)
    assert summary["average_risk"] == pytest.approx(average)
    assert len(segments) == len(points) - 1
    for segment, start, end in zip(segments, points[:-1], points[1:], strict=True):
        assert segment["start_checkpoint_id"] == start["id"]
        assert segment["end_checkpoint_id"] == end["id"]
        drawn = [
            [start["longitude"], start["latitude"]],
            *route["geometry"]["coordinates"][segment["vertex_start"] : segment["vertex_end"]],
            [end["longitude"], end["latitude"]],
        ]
        assert drawn == [[point["longitude"], point["latitude"]] for point in (start, end)]
    for level, expected in zip(["low", "moderate", "high", "severe", "no_travel", "unknown"], miles, strict=True):
        assert summary[f"{level}_miles"] == expected
        assert sum(s["distance_miles"] for s in segments if s["risk_level"] == level.upper()) == expected
