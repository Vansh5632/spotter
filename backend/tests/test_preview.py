"""Exercise the real evaluation through the preview endpoint without providers."""

import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from django.test import Client
from django.urls import path
from jsonschema import Draft202012Validator, FormatChecker

from preview import PreviewView

CONTRACTS = Path(__file__).resolve().parents[2] / "contracts"
EXAMPLE = json.loads((CONTRACTS / "three-route.json").read_text())
REQUEST = {
    key: EXAMPLE[key]
    for key in ("origin", "destination", "departure_time", "load_weight_lbs", "checkpoint_interval_miles")
}
URL = "/api/v1/preview/evaluate/"
urlpatterns = [path("api/v1/preview/evaluate/", PreviewView.as_view())]
pytestmark = pytest.mark.urls(__name__)


def test_full_journey(client: Client) -> None:
    """Check generated output against every expected checkpoint and segment."""
    response = client.post(URL, REQUEST, content_type="application/json")
    assert response.status_code == 200
    result = response.json()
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


def test_load_changes_the_result(client: Client) -> None:
    """With an empty load the shortest trip becomes eligible, but B still wins on Severe miles."""
    response = client.post(URL, {**REQUEST, "load_weight_lbs": 0}, content_type="application/json")
    assert response.status_code == 200
    routes = response.json()["routes"]
    assert routes[0]["summary"]["severe_miles"] == 0
    assert routes[2]["summary"]["no_travel_miles"] == 0
    assert routes[2]["summary"]["eligibility_status"] == "ELIGIBLE"
    assert response.json()["recommendation"]["recommended_route_ids"] == ["B"]


def test_missing_samples_do_not_become_low(client: Client) -> None:
    """A denser grid requests weather outside the finite sample set."""
    response = client.post(URL, {**REQUEST, "checkpoint_interval_miles": 10}, content_type="application/json")
    assert response.status_code == 200
    result = response.json()
    assert result["recommendation"]["recommended_route_ids"] == []
    assert result["routes"][0]["checkpoints"][1]["risk"]["final_risk"] == "UNKNOWN"
    assert result["routes"][0]["summary"]["average_risk"] is None


@pytest.mark.parametrize(
    "change",
    [
        {"load_weight_lbs": -1},
        {"departure_time": "2027-01-01T09:00:00Z"},
        {"origin": EXAMPLE["destination"]},
        {"risk_score": 1},
    ],
)
def test_invalid_preview_requests(client: Client, change: dict[str, Any]) -> None:
    """Disallow client scores, invalid inputs and journeys outside the example."""
    response = client.post(URL, {**REQUEST, **change}, content_type="application/json")
    assert response.status_code == 400
    assert response.json()["message"]
