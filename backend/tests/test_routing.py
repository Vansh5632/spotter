"""Geometry and ETA tests with deterministic provider-style progress anchors."""

from datetime import UTC, datetime, timedelta

import pytest
from pyproj import Geod

from routing import MM_PER_MILE, Progress, RoutePath, checkpoints

DEPARTURE = datetime(2027, 1, 1, 23, 50, tzinfo=UTC)
GEOD = Geod(ellps="WGS84")


@pytest.mark.parametrize(
    ("miles", "interval", "distances"),
    [
        (15, 25, [0, 15]),
        (100, 25, [0, 25, 50, 75, 100]),
        (120, 25, [0, 25, 50, 75, 100, 120]),
        (20, 10, [0, 10, 20]),
        (51, 50, [0, 50, 51]),
    ],
)
def test_spacing(miles: int, interval: int, distances: list[int]) -> None:
    """Include each endpoint once and preserve the short final segment."""
    length = miles * MM_PER_MILE
    path = RoutePath(((0, 0), (1, 1)), length, 3600, (Progress(0, 0, 0), Progress(1, length, 3600)))
    points, segments = checkpoints(path, DEPARTURE, interval)
    assert [p.distance_mm for p in points] == [d * MM_PER_MILE for d in distances]
    assert sum(s.length_mm for s in segments) == length
    assert points[-1].eta == DEPARTURE + timedelta(hours=1)
    assert points[-1].position == (1, 1)


def test_curved_path_and_uneven_speed() -> None:
    """Interpolate by length along a bend, with different speeds across anchors."""
    geometry = ((0.0, 0.0), (0.1, 0.0), (0.1, 1.0), (0.1, 2.0))
    length = 100 * MM_PER_MILE
    path = RoutePath(
        geometry, length, 4200, (Progress(0, 0, 0), Progress(2, length // 2, 600), Progress(3, length, 4200))
    )
    points, segments = checkpoints(path, DEPARTURE, 25)
    assert [p.elapsed_seconds for p in points] == [0, 300, 600, 2400, 4200]
    assert points[3].eta == datetime(2027, 1, 2, 0, 30, tzinfo=UTC)
    assert points[1].position[0] == pytest.approx(0.1)
    assert points[1].position[1] == pytest.approx(0.45, abs=0.01)
    assert segments[0].geometry[1] == geometry[1]
    assert points[2].position == geometry[2]
    assert all(a.geometry[-1] == b.geometry[0] for a, b in zip(segments, segments[1:], strict=False))
    for segment, start, end in zip(segments, points, points[1:], strict=False):
        rebuilt = (start.position, *geometry[segment.vertex_start : segment.vertex_end], end.position)
        assert rebuilt == segment.geometry
    segment_lons, segment_lats = zip(*segments[0].geometry, strict=True)
    span_lons, span_lats = zip(*geometry[:3], strict=True)
    assert GEOD.line_length(segment_lons, segment_lats) == pytest.approx(GEOD.line_length(span_lons, span_lats) / 2)


def test_sparse_anchors_with_repeated_vertex() -> None:
    """A repeated point must not create a zero-length checkpoint segment."""
    length = 50 * MM_PER_MILE
    path = RoutePath(((0, 0), (0, 0), (1, 0)), length, 60, (Progress(0, 0, 0), Progress(2, length, 60)))
    points, segments = checkpoints(path, DEPARTURE, 25)
    assert points[1].position == pytest.approx((0.5, 0))
    assert [s.length_mm for s in segments] == [length // 2, length // 2]


@pytest.mark.parametrize(
    "anchors",
    [
        (),
        (Progress(0, 0, 0), Progress(2, 50 * MM_PER_MILE, 120)),
        (Progress(0, 0, 0), Progress(1, 25 * MM_PER_MILE, 130), Progress(2, 50 * MM_PER_MILE, 60)),
        (Progress(0, 0, 0), Progress(1, 0, 15), Progress(2, 50 * MM_PER_MILE, 60)),
        (Progress(0, 0, 0), Progress(3, 50 * MM_PER_MILE, 60)),
    ],
)
def test_bad_progress_preserves_geometry_without_guessing_time(anchors: tuple[Progress, ...]) -> None:
    """Incomplete timing must leave the route inspectable and ineligible."""
    path = RoutePath(((0, 0), (0, 1), (1, 1)), 50 * MM_PER_MILE, 60, anchors)
    points, segments = checkpoints(path, DEPARTURE, 25)
    assert len(points) == 3
    assert points[0].eta == DEPARTURE
    assert all(p.eta is None and p.elapsed_seconds is None for p in points[1:])
    assert sum(s.length_mm for s in segments) == path.length_mm


@pytest.mark.parametrize("geometry", [(), ((1, 2),), ((0, 0), (0, 0)), ((0, 0), (181, 1)), ((0, 0), (float("nan"), 1))])
def test_invalid_geometry(geometry: tuple[tuple[float, float], ...]) -> None:
    """Reject missing, degenerate and invalid coordinates."""
    with pytest.raises(ValueError):
        checkpoints(RoutePath(geometry, 1, None, ()), DEPARTURE, 25)
