"""Validate resolved places and departure times before evaluating a journey."""

import math
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from timezonefinder import timezone_at_land


@dataclass(frozen=True)
class Location:
    """A selected place, with a nullable display timezone."""

    name: str
    longitude: float
    latitude: float
    timezone: str | None
    place_id: str | None = None


@dataclass(frozen=True)
class JourneyInput:
    """Resolved journey inputs with the departure normalized to UTC."""

    origin: Location
    destination: Location
    departure_time: datetime
    load_weight_lbs: float
    checkpoint_interval_miles: int


def _number(value: object, field: str) -> float:
    if isinstance(value, (float, int)) and not isinstance(value, bool):
        try:
            if math.isfinite(value):
                return float(value)
        except OverflowError as exc:
            raise ValueError(f"{field} must be a finite number.") from exc
    raise ValueError(f"{field} must be a finite number.")


def _coordinate(value: object, field: str, limit: int) -> float:
    number = _number(value, field)
    if not -limit <= number <= limit:
        raise ValueError(f"{field} must be between -{limit} and {limit}.")
    return number


def timezone_for(longitude: float, latitude: float) -> str | None:
    """Resolve a land timezone, leaving unmatched coordinates unknown."""
    return timezone_at_land(
        lng=_coordinate(longitude, "Longitude", 180),
        lat=_coordinate(latitude, "Latitude", 90),
    )


def _zone(name: str) -> ZoneInfo:
    if name in {"localtime", "posixrules"} or name.startswith(("posix/", "right/")):
        raise ValueError("Choose a valid IANA timezone.")
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
        raise ValueError("Choose a valid IANA timezone.") from exc


def local_departure(local: datetime, zone: str, fold: int | None = None) -> datetime:
    """Resolve a wall-clock departure, requiring a choice for a repeated time."""
    if local.tzinfo is not None:
        raise ValueError("Enter the departure in local time without an offset.")
    if fold not in (None, 0, 1):
        raise ValueError("Choose the first or second occurrence of the departure time.")
    tz = _zone(zone)
    # Round-tripping both folds distinguishes a skipped hour from a repeated one.
    try:
        instants = [local.replace(tzinfo=tz, fold=i).astimezone(UTC) for i in (0, 1)]
    except OverflowError as exc:
        raise ValueError("Departure cannot be represented in UTC.") from exc
    if instants[0].astimezone(tz).replace(tzinfo=None) != local:
        raise ValueError("This local departure time does not exist. Choose a different time.")
    if instants[0] != instants[1] and fold is None:
        raise ValueError("This local departure time occurs twice. Choose a UTC offset.")
    return instants[fold or 0]


def _location(value: object, label: str) -> Location:
    if not isinstance(value, dict) or value.keys() - {"name", "latitude", "longitude", "timezone", "place_id"}:
        raise ValueError(f"Select a valid {label} location.")
    name = value.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ValueError(f"Select a named {label} location.")
    place_id = value.get("place_id")
    if "place_id" in value and (not isinstance(place_id, str) or not place_id.strip()):
        raise ValueError(f"Invalid {label} place ID.")
    zone = value.get("timezone")
    if zone is None and label == "origin":
        raise ValueError("The origin timezone is required to determine departure time.")
    if zone is not None:
        if not isinstance(zone, str):
            raise ValueError(f"Invalid {label} timezone.")
        _zone(zone)
    return Location(
        name=name.strip(),
        longitude=_coordinate(value.get("longitude"), "Longitude", 180),
        latitude=_coordinate(value.get("latitude"), "Latitude", 90),
        timezone=zone,
        place_id=place_id,
    )


def _departure(value: object) -> datetime:
    pattern = r"[0-9]{4}-[0-9]{2}-[0-9]{2}[Tt][0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?(?:[Zz]|[+-][0-2][0-9]:[0-5][0-9])"
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise ValueError("Enter a departure timestamp with a UTC offset.")
    try:
        return datetime.fromisoformat(value.upper()).astimezone(UTC)
    except (ValueError, OverflowError) as exc:
        raise ValueError("Enter a valid departure date and time.") from exc


def parse_journey(data: object, *, now: datetime, coverage_end: datetime | None = None) -> JourneyInput:
    """Validate the journey request against the supplied clock and forecast horizon."""
    if not isinstance(data, dict) or data.keys() - {
        "origin",
        "destination",
        "departure_time",
        "load_weight_lbs",
        "checkpoint_interval_miles",
    }:
        raise ValueError("Unexpected journey input.")
    origin = _location(data.get("origin"), "origin")
    destination = _location(data.get("destination"), "destination")
    same_meridian = abs(origin.longitude - destination.longitude) in (0, 360)
    if origin.latitude == destination.latitude and (same_meridian or abs(origin.latitude) == 90):
        raise ValueError("Choose different origin and destination locations.")
    departure = _departure(data.get("departure_time"))
    if now.utcoffset() is None or (coverage_end is not None and coverage_end.utcoffset() is None):
        raise ValueError("The evaluation clock and coverage end require a timezone.")
    if departure < now:
        raise ValueError("Departure must not be in the past.")
    if coverage_end is not None and departure > coverage_end:
        raise ValueError("Departure is outside forecast coverage.")
    load = _number(data.get("load_weight_lbs"), "Cargo weight")
    if load < 0:
        raise ValueError("Cargo weight must be nonnegative.")
    interval = data.get("checkpoint_interval_miles", 25)
    if not isinstance(interval, int) or interval not in (10, 25, 50):
        raise ValueError("Choose 10, 25 or 50 miles between checkpoints.")
    return JourneyInput(origin, destination, departure, load, interval)
