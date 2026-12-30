"""Evaluate the synthetic A/B/C fixture without providers or HTTP."""

import json
from collections.abc import Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator, FormatChecker
from rest_framework.renderers import JSONRenderer

from evaluation import Candidate, Weather, evaluate
from journey_inputs import parse_journey
from routing import MM_PER_MILE, Checkpoint, Progress, RoutePath

CONTRACTS = Path(__file__).resolve().parents[2] / "contracts"
INPUTS = json.loads((CONTRACTS / "three-route-input.json").read_text())
EXAMPLE = json.loads((CONTRACTS / "three-route.json").read_text())
CLOCK = datetime.fromisoformat(INPUTS["created_at"])
TRIP = parse_journey(INPUTS["request"], now=CLOCK)


def _candidates() -> list[Candidate]:
    routes = []
    for route in INPUTS["routes"]:
        geometry = tuple(tuple(point) for point in route["geometry"])
        progress = tuple(
            Progress(i, miles * MM_PER_MILE, minutes * 60) for i, (miles, minutes) in enumerate(route["progress"])
        )
        path = RoutePath(geometry, progress[-1].distance_mm, progress[-1].seconds, progress)
        routes.append(Candidate(route["route_id"], path))
    return routes


def _weather(points: Sequence[Checkpoint]) -> dict[Checkpoint, Weather]:
    readings = {
        (tuple(position), TRIP.departure_time + timedelta(minutes=minute)): (wind, rain, snow)
        for route in INPUTS["routes"]
        for position, (_, minute), (wind, rain, snow) in zip(
            route["geometry"], route["progress"], route["weather"], strict=True
        )
    }
    samples = {}
    for point in points:
        if point.eta is None:
            continue
        reading = readings.get((point.position, point.eta))
        if reading is not None:
            samples[point] = Weather(*reading, point.eta, CLOCK, "synthetic")
    return samples


def _result(**changes: Any) -> dict[str, Any]:
    journey = parse_journey({**INPUTS["request"], **changes}, now=CLOCK)
    payload = evaluate(journey, _candidates(), _weather, INPUTS["journey_id"], CLOCK)
    result: dict[str, Any] = json.loads(JSONRenderer().render(payload))
    return result


def test_full_journey() -> None:
    """Check generated output against every expected checkpoint and segment."""
    result = _result()
    schemas = yaml.safe_load((CONTRACTS / "openapi.yaml").read_text())["components"]
    Draft202012Validator(
        {"$ref": "#/components/schemas/JourneyResponse", "components": schemas}, format_checker=FormatChecker()
    ).validate(result)
    assert result["recommendation"]["recommended_route_ids"] == ["B"]
    assert "0 Severe miles" in result["recommendation"]["explanation"]
    assert "50 for Route A" in result["recommendation"]["explanation"]
    assert result["recommendation"]["ranked_route_ids"] == ["B", "A"]
    assert [item["route_id"] for item in result["recommendation"]["excluded_routes"]] == ["C"]
    for route, expected in zip(result["routes"], EXAMPLE["routes"], strict=True):
        assert route["route_id"] == expected["route_id"]
        for key, value in expected["summary"].items():
            if key != "eligibility_reasons":
                assert route["summary"][key] == value
        assert route["segments"] == expected["segments"]
        for point, expected_point in zip(route["checkpoints"], expected["checkpoints"], strict=True):
            assert point["eta"] == expected_point["eta"]
            assert point["weather"] == expected_point["weather"]
            assert point["risk"]["final_risk"] == expected_point["risk"]["final_risk"]


def test_load_changes_the_result() -> None:
    """With an empty load the shortest trip becomes eligible, but B still wins on Severe miles."""
    result = _result(load_weight_lbs=0)
    routes = result["routes"]
    assert routes[0]["summary"]["severe_miles"] == 0
    assert routes[2]["summary"]["no_travel_miles"] == 0
    assert routes[2]["summary"]["eligibility_status"] == "ELIGIBLE"
    assert result["recommendation"]["recommended_route_ids"] == ["B"]


def test_missing_samples_do_not_become_low() -> None:
    """A denser grid requests weather outside the finite sample set."""
    result = _result(checkpoint_interval_miles=10)
    assert result["recommendation"]["recommended_route_ids"] == []
    assert result["routes"][0]["checkpoints"][1]["risk"]["final_risk"] == "UNKNOWN"
    assert result["routes"][0]["summary"]["average_risk"] is None
