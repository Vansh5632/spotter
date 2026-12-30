"""TomTom Maps v1 search and truck routing adapters."""

import logging
from dataclasses import replace
from fractions import Fraction
from urllib.parse import quote

from shapely.geometry import LineString, Point, box

from evaluation import Candidate
from journey_inputs import JourneyInput, Location, timezone_for
from provider_http import ProviderError, get_json
from routing import Position, Progress, RoutePath

_BASE = "https://api.tomtom.com"
logger = logging.getLogger(__name__)


def _malformed() -> ProviderError:
    return ProviderError(502, "BAD_PROVIDER_RESPONSE", "Invalid response from TomTom.")


def _object(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise _malformed()
    return value


def _array(value: object) -> list[object]:
    if not isinstance(value, list):
        raise _malformed()
    return value


def _text(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise _malformed()
    return value.strip()


def _coordinate(value: object, limit: int) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not -limit <= value <= limit:
        raise _malformed()
    return float(value)


def _location(value: object) -> Location:
    result = _object(value)
    position = _object(result.get("position"))
    lon = _coordinate(position.get("lon"), 180)
    lat = _coordinate(position.get("lat"), 90)
    name = _text(_object(result.get("address")).get("freeformAddress"))
    if "poi" in result:
        name = f"{_text(_object(result['poi']).get('name'))}, {name}"
    place_id = _text(result["id"]) if "id" in result else None
    return Location(name, lon, lat, timezone_for(lon, lat), place_id)


def search_locations(query: str, key: str) -> list[Location]:
    """Resolve candidate places, including timezones for non-POI results."""
    if not query.strip():
        raise ValueError("Enter a location to search.")
    url = f"{_BASE}/search/2/search/{quote(query.strip(), safe='')}.json"
    params = [("key", key), ("typeahead", "true"), ("timeZone", "iana"), ("limit", "5")]
    response = _object(get_json(url, params, provider="TomTom"))
    return [_location(result) for result in _array(response.get("results"))]


def _geometry(route: dict[str, object]) -> tuple[Position, ...]:
    legs = _array(route.get("legs"))
    if len(legs) != 1:
        raise _malformed()
    points = [_object(value) for value in _array(_object(legs[0]).get("points"))]
    geometry = tuple(
        (_coordinate(point.get("longitude"), 180), _coordinate(point.get("latitude"), 90)) for point in points
    )
    # Both sides of the antimeridian and all longitudes at a pole represent the same point.
    if len({(0 if abs(lat) == 90 else lon % 360, lat) for lon, lat in geometry}) < 2:
        raise _malformed()
    return geometry


def _progress(value: object) -> tuple[Progress, ...]:
    # A missing anchor invalidates timing for the whole route. Retain the road for inspection.
    if not isinstance(value, list):
        return ()
    anchors = []
    for point in value:
        if not isinstance(point, dict):
            return ()
        index = point.get("pointIndex")
        meters = point.get("distanceInMeters")
        seconds = point.get("travelTimeInSeconds")
        if type(index) is not int or type(meters) is not int or type(seconds) is not int:
            return ()
        anchors.append(Progress(index, meters * 1000, seconds))
    return tuple(anchors)


def _sections(route: dict[str, object], path: RoutePath, *, detour: bool) -> Candidate:
    """Preserve restricted geometry and require complete truck coverage for new detours."""
    reasons: list[str] = []
    spans: list[tuple[Position, ...]] = []
    truck_edges: set[int] = set()
    for value in _array(route.get("sections", [])):
        section = _object(value)
        kind = _text(section.get("sectionType"))
        start, end = section.get("startPointIndex"), section.get("endPointIndex")
        span: tuple[Position, ...] = ()
        if type(start) is int and type(end) is int and 0 <= start < end < len(path.geometry):
            span = path.geometry[start : end + 1]
            if detour and kind == "TRAVEL_MODE" and section.get("travelMode") == "truck":
                truck_edges.update(range(start, end))
        if kind == "TRAVEL_MODE" and _text(section.get("travelMode")) != "truck":
            reasons.append("Truck travel is unavailable on part of this route.")
        elif kind == "TRAFFIC" and section.get("simpleCategory") == "ROAD_CLOSURE":
            reasons.append("TomTom reports a road closure on this route.")
        else:
            continue
        if span:
            spans.append(span)
    if detour and len(truck_edges) != len(path.geometry) - 1:
        reasons.append("TomTom did not confirm truck access for the entire detour.")
    return Candidate("", path, tuple(dict.fromkeys(reasons)), tuple(spans), detour)


def _candidate(value: object, *, detour: bool) -> Candidate:
    route = _object(value)
    summary = _object(route.get("summary"))
    length = summary.get("lengthInMeters")
    if type(length) is not int or length <= 0:
        raise _malformed()
    seconds = summary.get("travelTimeInSeconds")
    duration = seconds if type(seconds) is int and seconds > 0 else None
    path = RoutePath(_geometry(route), length * 1000, duration, _progress(route.get("progress")))
    return _sections(route, path, detour=detour)


def _straight(a: Position, b: Position, c: Position) -> bool:
    # Compare decimal coordinates exactly so close parallel paths remain distinct.
    ax, ay, bx, by, cx, cy = (Fraction(str(value)) for point in (a, b, c) for value in point)
    return (bx - ax) * (cy - by) == (by - ay) * (cx - bx) and ((bx - ax) * (cx - bx) + (by - ay) * (cy - by) > 0)


def _path_key(geometry: tuple[Position, ...]) -> tuple[Position, ...]:
    points: list[Position] = []
    for point in geometry:
        if points and point == points[-1]:
            continue
        while len(points) >= 2 and _straight(points[-2], points[-1], point):
            points.pop()
        points.append(point)
    return tuple(points)


def _distinct(response: dict[str, object], *, detour: bool) -> dict[tuple[Position, ...], Candidate]:
    distinct: dict[tuple[Position, ...], Candidate] = {}
    for value in _array(response.get("routes")):
        route = _candidate(value, detour=detour)
        path = _path_key(route.path.geometry)
        if path in distinct:
            previous = distinct[path]
            reasons = tuple(dict.fromkeys(previous.restrictions + route.restrictions))
            spans = tuple(dict.fromkeys(previous.restricted_sections + route.restricted_sections))
            distinct[path] = replace(previous, restrictions=reasons, restricted_sections=spans)
        else:
            distinct[path] = route
    return distinct


def _detours(
    url: str, params: list[tuple[str, str]], originals: dict[tuple[Position, ...], Candidate], journey: JourneyInput
) -> list[Candidate]:
    """Request a bounded bypass around localized restrictions, preserving the original trip."""
    rectangles = []
    areas = []
    endpoints = [Point(p.longitude, p.latitude) for p in (journey.origin, journey.destination)]
    for route in originals.values():
        for span in route.restricted_sections:
            if span[0] == route.path.geometry[0] or span[-1] == route.path.geometry[-1]:
                continue
            # A narrow margin keeps the road inside the rectangle, including straight north/south spans.
            west, south, east, north = LineString(span).bounds
            area = box(west - 0.0001, south - 0.0001, east + 0.0001, north + 0.0001)
            west, south, east, north = area.bounds
            if east - west > 1 or north - south > 1 or south < -80 or north > 80 or west < -180 or east > 180:
                continue
            if any(area.intersects(p) for p in endpoints) or area in areas:
                continue
            areas.append(area)
            if len(areas) > 10:
                return []
            rectangles.append(
                {
                    "southWestCorner": {"latitude": south, "longitude": west},
                    "northEastCorner": {"latitude": north, "longitude": east},
                }
            )
    if not rectangles:
        return []
    try:
        response = get_json(url, params, provider="TomTom", body={"avoidAreas": {"rectangles": rectangles}})
        alternatives = _distinct(_object(response), detour=True)
    except ProviderError as exc:
        logger.warning("detour unavailable status=%d code=%s", exc.status, exc.code)
        return []
    return [
        route
        for path, route in alternatives.items()
        if path not in originals
        and not route.restrictions
        and not any(area.intersects(LineString(route.path.geometry)) for area in areas)
    ]


def truck_routes(journey: JourneyInput, key: str) -> list[Candidate]:
    """Request a truck route and two alternatives, retaining distinct provider paths."""
    start, end = journey.origin, journey.destination
    locations = f"{start.latitude},{start.longitude}:{end.latitude},{end.longitude}"
    url = f"{_BASE}/routing/1/calculateRoute/{locations}/json"
    params = [
        ("key", key),
        ("travelMode", "truck"),
        ("routeType", "fastest"),
        ("departAt", journey.departure_time.isoformat().replace("+00:00", "Z")),
        ("traffic", "true"),
        ("maxAlternatives", "2"),
        ("alternativeType", "anyRoute"),
        ("routeRepresentation", "polyline"),
        ("extendedRouteRepresentation", "distance"),
        ("extendedRouteRepresentation", "travelTime"),
        ("sectionType", "travelMode"),
        ("sectionType", "traffic"),
        ("sectionType", "ferry"),
        ("sectionType", "carTrain"),
    ]
    try:
        response = _object(get_json(url, params, provider="TomTom"))
    except ProviderError as exc:
        if exc.code == "NO_ROUTE_FOUND":
            return []
        raise

    distinct = _distinct(response, detour=False)
    routes = list(distinct.values())[:3]
    if any(route.restrictions for route in routes):
        for detour in _detours(url, params, distinct, journey):
            if len(routes) == 3:
                blocked = next((r for r in reversed(routes) if r.restrictions), None)
                if blocked is None:
                    break
                routes.remove(blocked)
            routes.append(detour)
    return [replace(route, route_id=chr(ord("A") + i)) for i, route in enumerate(routes)]
