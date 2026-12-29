"""Development-only evaluation with deterministic road and weather inputs."""

import json
from collections.abc import Sequence
from datetime import datetime, timedelta
from pathlib import Path

from rest_framework.exceptions import ParseError
from rest_framework.parsers import JSONParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from evaluation import Candidate, Weather, evaluate
from journey_inputs import parse_journey
from routing import MM_PER_MILE, Checkpoint, Progress, RoutePath

_INPUTS = json.loads((Path(__file__).resolve().parents[1] / "contracts" / "three-route-input.json").read_text())
_CLOCK = datetime.fromisoformat(_INPUTS["created_at"])
_EXAMPLE = parse_journey(_INPUTS["request"], now=_CLOCK)


def _candidates() -> list[Candidate]:
    routes = []
    for route in _INPUTS["routes"]:
        geometry = tuple(tuple(point) for point in route["geometry"])
        progress = tuple(
            Progress(i, miles * MM_PER_MILE, minutes * 60) for i, (miles, minutes) in enumerate(route["progress"])
        )
        path = RoutePath(geometry, progress[-1].distance_mm, progress[-1].seconds, progress)
        routes.append(Candidate(route["route_id"], path))
    return routes


def _weather(points: Sequence[Checkpoint]) -> dict[Checkpoint, Weather]:
    readings = {
        (tuple(position), _EXAMPLE.departure_time + timedelta(minutes=minute)): (wind, rain, snow)
        for route in _INPUTS["routes"]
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
            samples[point] = Weather(*reading, point.eta, _CLOCK, "synthetic")
    return samples


class PreviewView(APIView):
    """Evaluate a synthetic journey without persisting or calling external services."""

    parser_classes = [JSONParser]

    def post(self, request: Request) -> Response:
        """Accept the example's places and departure with user-selected load and spacing."""
        try:
            journey = parse_journey(request.data, now=_CLOCK)
        except (ValueError, ParseError) as exc:
            return Response({"code": "INVALID_INPUT", "message": str(exc)}, status=400)
        if (journey.origin, journey.destination, journey.departure_time) != (
            _EXAMPLE.origin,
            _EXAMPLE.destination,
            _EXAMPLE.departure_time,
        ):
            return Response(
                {
                    "code": "UNSUPPORTED_PREVIEW",
                    "message": "Use the example locations and 1 January 2027 at 08:00 UTC.",
                },
                status=400,
            )
        return Response(evaluate(journey, _candidates(), _weather, _INPUTS["journey_id"], _CLOCK))
