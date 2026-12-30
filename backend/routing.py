"""Checkpoint placement and timing on a normalized road polyline."""

from bisect import bisect_right
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from math import isfinite

from pyproj import Geod

MM_PER_MILE = 1_609_344
_GEOD = Geod(ellps="WGS84")
type Position = tuple[float, float]


@dataclass(frozen=True)
class Progress:
    """Distance and elapsed time at a zero-based geometry index."""

    index: int
    distance_mm: int
    seconds: int


@dataclass(frozen=True)
class RoutePath:
    """Provider totals and progress anchors, independent of the provider format."""

    geometry: tuple[Position, ...]
    length_mm: int
    duration_seconds: int | None
    progress: tuple[Progress, ...]


@dataclass(frozen=True)
class Checkpoint:
    """A position along the road and its estimated arrival, when available."""

    position: Position
    distance_mm: int
    elapsed_seconds: float | None
    eta: datetime | None


@dataclass(frozen=True)
class Segment:
    """An original polyline slice between two adjacent checkpoints."""

    geometry: tuple[Position, ...]
    length_mm: int
    vertex_start: int
    vertex_end: int


def _lengths(geometry: tuple[Position, ...]) -> list[float]:
    if len(geometry) < 2 or any(not (-180 <= lon <= 180 and -90 <= lat <= 90) for lon, lat in geometry):
        raise ValueError("Route geometry must contain valid longitude and latitude pairs.")
    result = [0.0]
    for start, end in zip(geometry, geometry[1:], strict=False):
        distance = _GEOD.inv(*start, *end)[2]
        result.append(result[-1] + distance)
    if not isfinite(result[-1]) or result[-1] <= 0:
        raise ValueError("The route has no usable length.")
    return result


def _valid_timing(path: RoutePath, lengths: list[float]) -> bool:
    anchors = path.progress
    if not path.duration_seconds or path.duration_seconds < 0 or len(anchors) < 2:
        return False
    if anchors[0] != Progress(0, 0, 0) or anchors[-1] != Progress(
        len(lengths) - 1, path.length_mm, path.duration_seconds
    ):
        return False
    return all(
        0 <= a.index < b.index < len(lengths)
        and a.distance_mm < b.distance_mm
        and a.seconds <= b.seconds
        and lengths[a.index] < lengths[b.index]
        for a, b in zip(anchors, anchors[1:], strict=False)
    )


def _position(geometry: tuple[Position, ...], lengths: list[float], target: float) -> Position:
    index = bisect_right(lengths, target) - 1
    if lengths[index] == target or index == len(lengths) - 1:
        return geometry[index]
    start = geometry[index]
    azimuth = _GEOD.inv(*start, *geometry[index + 1])[0]
    lon, lat, _ = _GEOD.fwd(*start, azimuth, target - lengths[index])
    return lon, lat


def checkpoints(path: RoutePath, departure: datetime, interval_miles: int) -> tuple[list[Checkpoint], list[Segment]]:
    """Sample the route at a fixed spacing and retain every intervening vertex."""
    if path.length_mm <= 0 or interval_miles not in (10, 25, 50) or departure.utcoffset() is None:
        raise ValueError("Provide a positive distance, supported interval and timezone-aware departure.")
    departure = departure.astimezone(UTC)
    lengths = _lengths(path.geometry)
    max_seconds = (datetime.max.replace(tzinfo=UTC) - departure).total_seconds()
    timed = _valid_timing(path, lengths) and (path.duration_seconds or 0) < max_seconds
    # Preserve the shape when timing is unavailable. Only the origin has a known ETA.
    anchors = path.progress if timed else (Progress(0, 0, 0), Progress(len(lengths) - 1, path.length_mm, 0))
    distances = [p.distance_mm for p in anchors]
    targets = [*range(0, path.length_mm, interval_miles * MM_PER_MILE), path.length_mm]
    points: list[Checkpoint] = []
    segments: list[Segment] = []
    previous = 0.0
    for target in targets:
        index = min(bisect_right(distances, target) - 1, len(anchors) - 2)
        start, end = anchors[index], anchors[index + 1]
        fraction = (target - start.distance_mm) / (end.distance_mm - start.distance_mm)
        offset = lengths[start.index] + fraction * (lengths[end.index] - lengths[start.index])
        if target == end.distance_mm:
            offset = lengths[end.index]
        position = _position(path.geometry, lengths, offset)
        elapsed = start.seconds + fraction * (end.seconds - start.seconds) if timed or target == 0 else None
        eta = departure + timedelta(seconds=elapsed) if elapsed is not None else None
        if points:
            vertex_start = bisect_right(lengths, previous)
            vertex_end = bisect_right(lengths, offset)
            vertices = path.geometry[vertex_start:vertex_end]
            if vertices and vertices[-1] == position:
                vertices = vertices[:-1]
                vertex_end -= 1
            geometry = (points[-1].position, *vertices, position)
            segments.append(Segment(geometry, target - points[-1].distance_mm, vertex_start, vertex_end))
        points.append(Checkpoint(position, target, elapsed, eta))
        previous = offset
    return points, segments
