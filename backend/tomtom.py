"""TomTom Maps v1 search and truck routing adapters."""

from dataclasses import replace
from fractions import Fraction
from urllib.parse import quote

from evaluation import Candidate
from journey_inputs import JourneyInput, Location, timezone_for
from provider_http import ProviderError, get_json
from routing import Position, Progress, RoutePath

_BASE = "https://api.tomtom.com"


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


def _restrictions(route: dict[str, object]) -> tuple[str, ...]:
    reasons = []
    for value in _array(route.get("sections", [])):
        section = _object(value)
        kind = _text(section.get("sectionType"))
        if kind == "TRAVEL_MODE" and _text(section.get("travelMode")) != "truck":
            reasons.append("Truck travel is unavailable on part of this route.")
        if kind == "TRAFFIC" and section.get("simpleCategory") == "ROAD_CLOSURE":
            reasons.append("TomTom reports a road closure on this route.")
    return tuple(dict.fromkeys(reasons))


def _candidate(value: object, route_id: str) -> Candidate:
    route = _object(value)
    summary = _object(route.get("summary"))
    length = summary.get("lengthInMeters")
    if type(length) is not int or length <= 0:
        raise _malformed()
    seconds = summary.get("travelTimeInSeconds")
    duration = seconds if type(seconds) is int and seconds > 0 else None
    path = RoutePath(_geometry(route), length * 1000, duration, _progress(route.get("progress")))
    return Candidate(route_id, path, _restrictions(route))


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

    distinct: dict[tuple[Position, ...], Candidate] = {}
    for value in _array(response.get("routes")):
        route = _candidate(value, chr(ord("A") + len(distinct)))
        path = _path_key(route.path.geometry)
        if path in distinct:
            previous = distinct[path]
            reasons = tuple(dict.fromkeys(previous.restrictions + route.restrictions))
            distinct[path] = replace(previous, restrictions=reasons)
        else:
            distinct[path] = route
    return list(distinct.values())[:3]
