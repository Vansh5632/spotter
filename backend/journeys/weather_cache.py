"""Cache only complete, normalized weather samples for their exact positions and ETAs."""

import hashlib
import json
import logging
from collections.abc import Sequence
from dataclasses import asdict
from datetime import datetime, timedelta
from typing import Any

from django.utils import timezone

import heatmap
import open_meteo
from evaluation import Weather
from journeys.models import WeatherSample
from provider_http import ProviderError
from routing import Checkpoint

logger = logging.getLogger(__name__)
TTL = timedelta(minutes=15)


def cached_frames(grid: dict[str, Any], reference: datetime) -> dict[str, Any]:
    """Share complete forecasts for identical grids and UTC reference hours."""
    material = f"open-meteo:heatmap:v1:best_match:mph-in/hr:UTC:{reference}:{json.dumps(grid, sort_keys=True)}"
    key = hashlib.sha256(material.encode()).hexdigest()
    cached = WeatherSample.objects.filter(key=key, expires_at__gt=timezone.now()).first()
    if cached is not None:
        logger.info("corridor_cache hit=true")
        return dict(cached.data)
    result = heatmap.frames(grid, reference)
    complete = all(
        value is not None
        for frame in result["frames"]
        for variable in result["units"]
        for included, value in zip(grid["corridor_mask"], frame[variable], strict=True)
        if included
    )
    logger.info("corridor_cache hit=false complete=%s", complete)
    if complete:
        WeatherSample.objects.update_or_create(key=key, defaults={"data": result, "expires_at": timezone.now() + TTL})
    return result


def _key(point: Checkpoint) -> str:
    material = f"open-meteo:v1:best_match:wind10m-rain-showers-snowfall:mph-in/hr:UTC:{point.position}:{point.eta}"
    return hashlib.sha256(material.encode()).hexdigest()


def _restore(data: dict[str, object]) -> Weather:
    for field in (
        "forecast_time",
        "forecast_issued_at",
        "precipitation_period_start",
        "precipitation_period_end",
        "retrieved_at",
    ):
        value = data[field]
        if isinstance(value, str):
            data[field] = datetime.fromisoformat(value)
    return Weather(**data)  # type: ignore[arg-type]


def cached_forecast(points: Sequence[Checkpoint]) -> dict[Checkpoint, Weather]:
    """Read the fresh set in bulk, then fetch and upsert only the missing samples."""
    now = timezone.now()
    keys = {point: _key(point) for point in points}
    fresh = WeatherSample.objects.filter(expires_at__gt=now).in_bulk(keys.values())
    result = {point: _restore(fresh[key].data) for point, key in keys.items() if key in fresh}
    missing = {key: point for point, key in keys.items() if key not in fresh}
    logger.info("forecast_cache hits=%d misses=%d", len(fresh), len(missing))
    if not missing:
        return result
    try:
        samples = open_meteo.forecast(list(missing.values()))
    except ProviderError as exc:
        if not fresh or exc.status != 503:
            raise
        logger.warning("forecast_cache partial=true status=503")
        return result
    rows: list[WeatherSample] = []
    for key, point in missing.items():
        sample = samples.get(point)
        if sample is None or sample.retrieved_at is None:
            continue
        if None in (sample.wind_speed_mph, sample.rain_intensity_in_hr, sample.snow_intensity_in_hr):
            continue
        if not rows:
            logger.info(
                "forecast_cache stored retrieved_at=%s expires_at=%s", sample.retrieved_at, sample.retrieved_at + TTL
            )
        data = {k: v.isoformat() if isinstance(v, datetime) else v for k, v in asdict(sample).items()}
        rows.append(WeatherSample(key=key, data=data, expires_at=sample.retrieved_at + TTL))
    WeatherSample.objects.bulk_create(
        rows, update_conflicts=True, unique_fields=["key"], update_fields=["data", "expires_at"]
    )
    for point, key in keys.items():
        if key in missing and missing[key] in samples:
            result[point] = samples[missing[key]]
    return result
