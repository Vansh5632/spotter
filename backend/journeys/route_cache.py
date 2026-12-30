"""Cache normalized truck routes for a short TTL, keyed by the routing inputs."""

import hashlib
import logging
from datetime import timedelta
from typing import Any

from django.utils import timezone

import tomtom
from evaluation import Candidate
from journey_inputs import JourneyInput
from journeys.models import RouteSample
from routing import Progress, RoutePath

logger = logging.getLogger(__name__)
TTL = timedelta(minutes=10)
_PARAMS = (
    "travelMode=truck:routeType=fastest:traffic=true:maxAlternatives=2:"
    "alternativeType=anyRoute:polyline:distance:travelTime:travelMode:traffic:ferry:carTrain"
)


def _key(journey: JourneyInput) -> str:
    origin, destination = journey.origin, journey.destination
    material = (
        f"tomtom:routes:v1:{_PARAMS}:"
        f"{origin.latitude}:{origin.longitude}:{destination.latitude}:{destination.longitude}:"
        f"{journey.departure_time.isoformat()}"
    )
    return hashlib.sha256(material.encode()).hexdigest()


def _dump(routes: list[Candidate]) -> list[dict[str, Any]]:
    return [
        {
            "route_id": route.route_id,
            "geometry": route.path.geometry,
            "length_mm": route.path.length_mm,
            "duration_seconds": route.path.duration_seconds,
            "progress": [(point.index, point.distance_mm, point.seconds) for point in route.path.progress],
            "restrictions": route.restrictions,
            "restricted_sections": route.restricted_sections,
            "detour": route.detour,
        }
        for route in routes
    ]


def _restore(rows: list[dict[str, Any]]) -> list[Candidate]:
    routes = []
    for row in rows:
        geometry = tuple((float(lon), float(lat)) for lon, lat in row["geometry"])
        progress = tuple(
            Progress(int(index), int(distance), int(seconds)) for index, distance, seconds in row["progress"]
        )
        duration = row["duration_seconds"]
        path = RoutePath(geometry, int(row["length_mm"]), int(duration) if duration is not None else None, progress)
        sections = tuple(
            tuple((float(lon), float(lat)) for lon, lat in section) for section in row["restricted_sections"]
        )
        routes.append(
            Candidate(
                str(row["route_id"]),
                path,
                tuple(str(reason) for reason in row["restrictions"]),
                sections,
                bool(row["detour"]),
            )
        )
    return routes


def cached_routes(journey: JourneyInput, key: str) -> list[Candidate]:
    """Reuse a fresh normalized route list, otherwise fetch and store usable results."""
    cache_key = _key(journey)
    cached = RouteSample.objects.filter(key=cache_key, expires_at__gt=timezone.now()).first()
    if cached is not None:
        logger.info("route_cache hit=true")
        return _restore(cached.data)
    routes = tomtom.truck_routes(journey, key)
    logger.info("route_cache hit=false stored=%s", bool(routes))
    if routes:
        RouteSample.objects.update_or_create(
            key=cache_key, defaults={"data": _dump(routes), "expires_at": timezone.now() + TTL}
        )
    return routes
