"""Independent corridor forecasts on a north-up Web Mercator grid."""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from math import cos, pi, radians, sqrt
from typing import Any

from pyproj import Transformer
from shapely import contains_xy
from shapely.geometry import MultiLineString

import open_meteo
from routing import Position

_PROJECT = Transformer.from_crs(4326, 3857, always_xy=True)
_UNPROJECT = Transformer.from_crs(3857, 4326, always_xy=True)
_EDGE = pi * 6_378_137
_MAX_LAT = 85.0511287798066
_MAX_CELLS = 4096
_MAX_ACTIVE = 400
_HOURS = 48


def _position(value: object) -> Position:
    if not isinstance(value, (tuple, list)) or len(value) != 2:
        raise ValueError("Expected a longitude and latitude pair.")
    lon, lat = value
    if not all(type(number) in (int, float) for number in value) or not (
        -180 <= lon <= 180 and -_MAX_LAT <= lat <= _MAX_LAT
    ):
        raise ValueError("Coordinates are outside Web Mercator coverage.")
    return lon, lat


def _project_path(path: Sequence[Position]) -> list[Position]:
    if not isinstance(path, Sequence) or len(path) < 2:
        raise ValueError("Each route must contain at least two positions.")
    points = [_position(point) for point in path]
    if len(set(points)) < 2:
        raise ValueError("A route must have positive length.")
    # shortcut: a single rectangular raster cannot wrap the antimeridian, use split rasters for those trips.
    if any(abs(a[0] - b[0]) > 180 for a, b in zip(points, points[1:], strict=False)):
        raise ValueError("A corridor crossing the antimeridian requires a split map.")
    return [_PROJECT.transform(*point) for point in points]


def corridor(paths: Sequence[Sequence[Position]]) -> dict[str, Any]:
    """Sample the buffered union of candidate paths, retaining only grid metadata."""
    if not isinstance(paths, Sequence) or not paths:
        raise ValueError("A corridor requires at least one route.")
    lines = MultiLineString([_project_path(path) for path in paths])
    left, bottom, right, top = lines.bounds
    scale = 1 / cos(radians(_UNPROJECT.transform(0, (top + bottom) / 2)[1]))
    # Keep a visible band on long trips, with a 10 km minimum radius near the middle latitude.
    radius = max(10_000 * scale, max(right - left, top - bottom) / 32)
    area = lines.buffer(radius)
    left, bottom, right, top = area.bounds
    left, bottom = max(left, -_EDGE), max(bottom, -_EDGE)
    right, top = min(right, _EDGE), min(top, _EDGE)
    span_x, span_y = right - left, top - bottom
    spacing = max(4_000 * scale, sqrt(area.area / 300), sqrt(span_x * span_y / _MAX_CELLS))
    while True:
        width, height = max(1, round(span_x / spacing)), max(1, round(span_y / spacing))
        if width * height <= _MAX_CELLS:
            xs = [left + (column + 0.5) * span_x / width for column in range(width)]
            ys = [top - (row + 0.5) * span_y / height for row in range(height)]
            centers = [(x, y) for y in ys for x in xs]
            mask = contains_xy(area, *zip(*centers, strict=True)).tolist()
            if sum(mask) <= _MAX_ACTIVE:
                break
        spacing *= 1.1
    if not any(mask):
        raise ValueError("No weather samples fit the route corridor.")
    return {
        "bounds": [*_UNPROJECT.transform(left, bottom), *_UNPROJECT.transform(right, top)],
        "width": width,
        "height": height,
        "grid_points": [list(_UNPROJECT.transform(*point)) for point in centers],
        "corridor_mask": mask,
    }


def _grid_points(grid: dict[str, Any]) -> list[Position]:
    width, height = grid.get("width"), grid.get("height")
    bounds, points, mask = grid.get("bounds"), grid.get("grid_points"), grid.get("corridor_mask")
    if (
        type(width) is not int
        or type(height) is not int
        or width <= 0
        or height <= 0
        or width * height > _MAX_CELLS
        or not isinstance(points, list)
        or not isinstance(mask, list)
        or len(points) != len(mask)
        or len(points) != width * height
        or not all(isinstance(item, bool) for item in mask)
        or not 0 < sum(mask) <= _MAX_ACTIVE
        or not isinstance(bounds, list)
        or len(bounds) != 4
    ):
        raise ValueError("Invalid corridor grid.")
    west, south = _position(bounds[:2])
    east, north = _position(bounds[2:])
    positions = [_position(point) for point in points]
    if not all(west < lon < east and south < lat < north for lon, lat in positions):
        raise ValueError("Grid points must be inside the corridor bounds.")
    return positions


def frames(grid: dict[str, Any], reference: datetime) -> dict[str, Any]:
    """Request only masked centers for hours 0–48, keeping unavailable readings null."""
    if reference.utcoffset() is None:
        raise ValueError("The forecast reference must include a timezone.")
    reference = reference.astimezone(UTC)
    if reference.minute or reference.second or reference.microsecond:
        raise ValueError("The forecast reference must be an exact UTC hour.")
    points = _grid_points(grid)
    active = [point for point, included in zip(points, grid["corridor_mask"], strict=True) if included]
    data = open_meteo.hourly_series(active, reference, reference + timedelta(hours=_HOURS))
    series = [
        data.get(point, {}) if included else {} for point, included in zip(points, grid["corridor_mask"], strict=True)
    ]
    result = []
    for hour in range(_HOURS + 1):
        timestamp = reference + timedelta(hours=hour)
        readings = [values.get(timestamp) for values in series]
        result.append(
            {
                "hour": hour,
                "time": timestamp.isoformat().replace("+00:00", "Z"),
                "wind": [w.wind_speed_mph if w else None for w in readings],
                "rain": [w.rain_intensity_in_hr if w else None for w in readings],
                "snow": [w.snow_intensity_in_hr if w else None for w in readings],
            }
        )
    return {
        **grid,
        "reference_time": result[0]["time"],
        "units": {"wind": "mph", "rain": "in/hr", "snow": "in/hr"},
        "frames": result,
    }
