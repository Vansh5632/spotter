"""Evaluate a journey from resolved routes and checkpoint weather."""

from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from datetime import datetime

from journey_inputs import JourneyInput, timezone_for
from risk import CheckpointRisk, Risk, RouteSummary, classify, recommend, segment_risk, summarize
from routing import MM_PER_MILE, Checkpoint, Position, RoutePath, Segment, checkpoints


@dataclass(frozen=True)
class Candidate:
    """A normalized road path with any known truck restrictions."""

    route_id: str
    path: RoutePath
    restrictions: tuple[str, ...] = ()
    restricted_sections: tuple[tuple[Position, ...], ...] = ()
    detour: bool = False


@dataclass(frozen=True)
class Weather:
    """Weather matched to a checkpoint in the assessment units."""

    wind_speed_mph: float | None
    rain_intensity_in_hr: float | None
    snow_intensity_in_hr: float | None
    forecast_time: datetime | None
    retrieved_at: datetime | None
    provider: str
    precipitation_period_start: datetime | None = None
    precipitation_period_end: datetime | None = None
    forecast_issued_at: datetime | None = None


def _point_data(
    identifier: str, index: int, point: Checkpoint, weather: Weather, risk: CheckpointRisk
) -> dict[str, object]:
    lon, lat = point.position
    values = (weather.wind_speed_mph, weather.rain_intensity_in_hr, weather.snow_intensity_in_hr)
    status = "COMPLETE" if None not in values else "UNAVAILABLE" if values == (None, None, None) else "PARTIAL"
    return {
        "id": f"{identifier}-{index}",
        "sequence": index,
        "longitude": lon,
        "latitude": lat,
        "timezone": timezone_for(lon, lat),
        "distance_from_origin_miles": point.distance_mm / MM_PER_MILE,
        "elapsed_seconds": point.elapsed_seconds,
        "eta": point.eta,
        "weather": {**asdict(weather), "data_status": status},
        "risk": {**asdict(risk), "risk_score": risk.risk_score},
    }


def _segment_data(identifier: str, index: int, segment: Segment, level: Risk) -> dict[str, object]:
    return {
        "id": f"{identifier}-segment-{index}",
        "start_checkpoint_id": f"{identifier}-{index}",
        "end_checkpoint_id": f"{identifier}-{index + 1}",
        "distance_miles": segment.length_mm / MM_PER_MILE,
        "vertex_start": segment.vertex_start,
        "vertex_end": segment.vertex_end,
        "risk_level": level,
        "risk_score": level.score,
    }


def _route_data(
    candidate: Candidate, points: list[Checkpoint], segments: list[Segment], weather: list[Weather], load: float
) -> tuple[dict[str, object], RouteSummary]:
    identifier = candidate.route_id
    ratings = [classify(w.wind_speed_mph, w.rain_intensity_in_hr, w.snow_intensity_in_hr, load) for w in weather]
    risks = [r.final_risk for r in ratings]
    duration = candidate.path.duration_seconds if points[-1].eta is not None else None
    # A known No Travel measurement takes precedence over missing readings.
    complete = all(Risk.UNKNOWN not in (r.wind_risk, r.rain_risk, r.snow_risk) for r in ratings)
    summary = summarize(
        identifier, risks, [s.length_mm for s in segments], duration, candidate.restrictions, weather_complete=complete
    )
    return {
        "route_id": identifier,
        "geometry": {"type": "LineString", "coordinates": candidate.path.geometry},
        "checkpoints": [
            _point_data(identifier, i, p, w, r)
            for i, (p, w, r) in enumerate(zip(points, weather, ratings, strict=True))
        ],
        "segments": [
            _segment_data(identifier, i, s, segment_risk(risks[i], risks[i + 1])) for i, s in enumerate(segments)
        ],
        "summary": {
            "total_distance_miles": candidate.path.length_mm / MM_PER_MILE,
            "total_duration_seconds": duration,
            "arrival_time": points[-1].eta,
            **{f"{risk.value.lower()}_miles": float(miles) for risk, miles in summary.miles.items()},
            "average_risk": float(summary.average_risk) if summary.average_risk is not None else None,
            "weather_complete": summary.weather_complete,
            "eligibility_status": summary.eligibility_status,
            "eligibility_reasons": summary.eligibility_reasons,
            "restricted_sections": [
                {"type": "LineString", "coordinates": section} for section in candidate.restricted_sections
            ],
            "detour": candidate.detour,
        },
    }, summary


def evaluate(
    journey: JourneyInput,
    candidates: Sequence[Candidate],
    forecast: Callable[[Sequence[Checkpoint]], dict[Checkpoint, Weather]],
    journey_id: str,
    created_at: datetime,
) -> dict[str, object]:
    """Generate checkpoints, match a single batch of weather and rank eligible routes."""
    paths = [checkpoints(c.path, journey.departure_time, journey.checkpoint_interval_miles) for c in candidates]
    samples = forecast([p for points, _ in paths for p in points if p.eta is not None])
    routes = []
    summaries = []
    missing = Weather(None, None, None, None, None, "unavailable")
    for candidate, (points, segments) in zip(candidates, paths, strict=True):
        data, summary = _route_data(
            candidate, points, segments, [samples.get(p, missing) for p in points], journey.load_weight_lbs
        )
        routes.append(data)
        summaries.append(summary)
    recommendation = recommend(summaries)
    excluded = [{"route_id": s.route_id, "reasons": s.eligibility_reasons} for s in summaries if s.eligibility_reasons]
    warnings = []
    if len(routes) < 3:
        warnings.append(f"{len(routes)} distinct routes available.")
    if any(not s.weather_complete for s in summaries):
        warnings.append("Some checkpoints have unavailable weather.")
    request_data = asdict(journey)
    for key in ("origin", "destination"):
        if request_data[key]["place_id"] is None:
            del request_data[key]["place_id"]
    return {
        **request_data,
        "journey_id": journey_id,
        "created_at": created_at,
        "status": "COMPLETED" if routes else "NO_ROUTES",
        "routes": routes,
        "recommendation": {**asdict(recommendation), "excluded_routes": excluded},
        "warnings": warnings,
    }
