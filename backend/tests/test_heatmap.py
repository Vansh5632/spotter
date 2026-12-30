"""Corridor projection and forecast alignment without external requests."""

import json
from datetime import UTC, datetime, timedelta, timezone
from typing import Any
from unittest.mock import patch

import pytest
from pyproj import Transformer

from evaluation import Weather
from heatmap import corridor, frames
from provider_http import ProviderError
from routing import Position

ROUTES = [
    [(-87.63, 41.88), (-86, 41.6), (-83.04, 42.33)],
    [(-87.63, 41.88), (-86, 43.2), (-83.04, 42.33)],
]
REFERENCE = datetime(2027, 1, 1, 9, tzinfo=UTC)


def test_grid_projects_pixel_centers_from_northwest_to_southeast() -> None:
    """Geographic bounds describe the raster edges, not the first and last samples."""
    grid = json.loads(json.dumps(corridor(ROUTES), allow_nan=False))
    assert set(grid) == {"bounds", "width", "height", "grid_points", "corridor_mask"}
    width, height = grid["width"], grid["height"]
    assert len(grid["grid_points"]) == len(grid["corridor_mask"]) == width * height <= 4096
    assert 200 <= sum(grid["corridor_mask"]) <= 400
    west, south, east, north = grid["bounds"]
    project = Transformer.from_crs(4326, 3857, always_xy=True)
    left, bottom = project.transform(west, south)
    right, top = project.transform(east, north)
    for index, point in enumerate(grid["grid_points"]):
        row, column = divmod(index, width)
        x, y = project.transform(*point)
        assert x == pytest.approx(left + (column + 0.5) * (right - left) / width, abs=0.001)
        assert y == pytest.approx(top - (row + 0.5) * (top - bottom) / height, abs=0.001)


def test_mask_includes_all_paths_and_excludes_the_space_between() -> None:
    """Only the buffered alternatives should contribute weather samples."""
    grid = corridor(ROUTES)
    points = grid["grid_points"]
    mask = grid["corridor_mask"]
    for latitude, expected in [(41.6, True), (43.2, True), (42.4, False)]:
        nearest = min(range(len(points)), key=lambda i: (points[i][0] + 86) ** 2 + (points[i][1] - latitude) ** 2)
        assert mask[nearest] is expected
    assert corridor([*ROUTES, ROUTES[0]]) == grid


@pytest.mark.parametrize(
    "path",
    [
        [(0, 0), (0.001, 0.001)],
        [(-123, 48), (-72, 30)],
        [(-76, 43), (-76, 41)],
        [(179.99, 84.99), (180, 85.05)],
    ],
)
def test_grid_is_bounded_across_distances_and_latitudes(path: list[Position]) -> None:
    """Even a long diagonal or a near-edge path has a bounded, nonempty grid."""
    grid = corridor([path])
    assert 0 < sum(grid["corridor_mask"]) <= 400
    assert grid["width"] * grid["height"] <= 4096
    west, south, east, north = grid["bounds"]
    assert -180 <= west < east <= 180
    assert -85.05113 <= south < north <= 85.05113


@pytest.mark.parametrize(
    "paths",
    [
        [],
        [[]],
        [[(0, 0)]],
        [[(0, 0), (0, 0)]],
        [[(0, 0), (0, 86)]],
        [[(0, 0), (181, 0)]],
        [[(0, 0), (float("nan"), 0)]],
        [[(0, 0), (0, float("inf"))]],
        [[(0, 0), (1,)]],
        [[(179, 0), (-179, 0)]],
    ],
)
def test_invalid_paths_rejected(paths: Any) -> None:
    """Avoid degenerate rasters and world-spanning artifacts."""
    with pytest.raises(ValueError):
        corridor(paths)


def test_frames_request_only_masked_centers_and_preserve_missing_data() -> None:
    """A partially available hour keeps known values and nulls independently."""
    grid = json.loads(json.dumps(corridor(ROUTES)))
    active = [tuple(p) for p, included in zip(grid["grid_points"], grid["corridor_mask"], strict=True) if included]
    sample = Weather(20, 0, None, REFERENCE, REFERENCE, "synthetic")
    data = {active[0]: {REFERENCE: sample}}
    with patch("open_meteo.hourly_series", return_value=data) as upstream:
        response = frames(grid, REFERENCE.astimezone(timezone(timedelta(hours=-6))))
    upstream.assert_called_once_with(active, REFERENCE, REFERENCE + timedelta(hours=48))
    assert response["units"] == {"wind": "mph", "rain": "in/hr", "snow": "in/hr"}
    assert response["reference_time"] == "2027-01-01T09:00:00Z"
    assert len(response["frames"]) == 49
    assert all(response[key] == value for key, value in grid.items())
    for hour, frame in enumerate(response["frames"]):
        assert frame["hour"] == hour
        assert datetime.fromisoformat(frame["time"]) == REFERENCE + timedelta(hours=hour)
        for variable in ("wind", "rain", "snow"):
            assert len(frame[variable]) == len(grid["grid_points"])
            values = [value for value in frame[variable] if value is not None]
            assert values == ({"wind": [20], "rain": [0], "snow": []}[variable] if hour == 0 else [])
    first = grid["corridor_mask"].index(True)
    assert response["frames"][0]["wind"][first] == 20
    json.dumps(response, allow_nan=False)


def test_complete_forecast_has_no_holes_inside_the_corridor() -> None:
    """All active positions share the same 49 timestamps and preserve their own weather."""
    grid = corridor(ROUTES)
    active = [tuple(p) for p, included in zip(grid["grid_points"], grid["corridor_mask"], strict=True) if included]
    data = {
        point: {
            REFERENCE + timedelta(hours=hour): Weather(
                float(index), hour / 100, 0, REFERENCE + timedelta(hours=hour), REFERENCE, "synthetic"
            )
            for hour in range(49)
        }
        for index, point in enumerate(active)
    }
    with patch("open_meteo.hourly_series", return_value=data):
        response = frames(grid, REFERENCE)
    for hour, frame in enumerate(response["frames"]):
        for index, included in enumerate(grid["corridor_mask"]):
            assert (frame["wind"][index] is not None) == included
            assert frame["rain"][index] == (hour / 100 if included else None)
            assert frame["snow"][index] == (0 if included else None)
        assert [value for value in frame["wind"] if value is not None] == list(range(len(active)))


@pytest.mark.parametrize(
    "invalid",
    [
        {"width": 0},
        {"height": 4097},
        {"corridor_mask": []},
        {"grid_points": [[0, 0]]},
        {"bounds": [0, 0, 0, 0]},
    ],
)
def test_invalid_grid_rejected_before_fetch(invalid: dict[str, object]) -> None:
    """Do not issue provider requests from malformed saved metadata."""
    with patch("open_meteo.hourly_series") as upstream, pytest.raises(ValueError):
        frames({**corridor(ROUTES), **invalid}, REFERENCE)
    upstream.assert_not_called()


def test_invalid_reference_rejected() -> None:
    """The reference must represent an exact UTC hour."""
    grid = corridor(ROUTES)
    with patch("open_meteo.hourly_series") as upstream:
        for reference in (REFERENCE.replace(tzinfo=None), REFERENCE.replace(minute=30)):
            with pytest.raises(ValueError):
                frames(grid, reference)
    upstream.assert_not_called()


def test_provider_failure_is_not_converted_to_fake_values() -> None:
    """Leave retry and error handling to the shared provider client."""
    failure = ProviderError(503, "PROVIDER_UNAVAILABLE", "Forecast unavailable.")
    with patch("open_meteo.hourly_series", side_effect=failure) as upstream, pytest.raises(ProviderError):
        frames(corridor(ROUTES), REFERENCE)
    upstream.assert_called_once()
