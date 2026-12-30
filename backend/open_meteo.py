"""Open-Meteo forecast retrieval and UTC matching in assessment units."""

import logging
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from math import isfinite

from evaluation import Weather
from provider_http import ProviderError, get_json
from routing import Checkpoint, Position

_URL = "https://api.open-meteo.com/v1/forecast"
_PROVIDER = "Open-Meteo"
logger = logging.getLogger(__name__)
_HOUR = timedelta(hours=1)
_DAYS = 16
_BATCH_SIZE = 50
_WIND = {
    "km/h": Decimal("1.609344"),
    "mph": Decimal(1),
    "m/s": Decimal("0.44704"),
    "kn": Decimal("1.609344") / Decimal("1.852"),
}
_DEPTH = {"mm": Decimal("25.4"), "cm": Decimal("2.54"), "inch": Decimal(1)}


def _now() -> datetime:
    return datetime.now(UTC)


def _utc(value: datetime) -> datetime:
    if value.utcoffset() is None:
        raise ValueError("Forecast timestamps require a timezone.")
    return value.astimezone(UTC)


def coverage_end(now: datetime) -> datetime:
    """Return the last potentially available UTC hour in the 16-day forecast window."""
    return _utc(now).replace(hour=23, minute=0, second=0, microsecond=0) + timedelta(days=_DAYS - 1)


def _hour_start(value: datetime) -> datetime:
    return _utc(value).replace(minute=0, second=0, microsecond=0)


def _hour_end(value: datetime) -> datetime:
    hour = _hour_start(value)
    return hour if value == hour else hour + _HOUR


def _bad_response() -> ProviderError:
    return ProviderError(502, "BAD_PROVIDER_RESPONSE", "Invalid hourly forecast response from Open-Meteo.")


def _number(values: object, index: int) -> Decimal | None:
    if not isinstance(values, list) or index >= len(values):
        return None
    value = values[index]
    if isinstance(value, bool) or not isinstance(value, (float, int)) or value < 0:
        return None
    try:
        return Decimal(str(value)) if isfinite(value) else None
    except OverflowError:
        return None


def _measure(values: object, unit: object, index: int, divisors: dict[str, Decimal]) -> Decimal | None:
    value = _number(values, index)
    if value is None or not isinstance(unit, str) or unit not in divisors:
        return None
    return value / divisors[unit]


def _parse_hour(value: object) -> datetime:
    if not isinstance(value, str):
        raise _bad_response()
    try:
        hour = datetime.fromisoformat(value)
    except ValueError as exc:
        raise _bad_response() from exc
    if hour.utcoffset() not in (None, timedelta()) or hour.minute or hour.second or hour.microsecond:
        raise _bad_response()
    return hour.replace(tzinfo=UTC)


def _series(payload: object, start: datetime, end: datetime, retrieved: datetime) -> dict[datetime, Weather]:
    if not isinstance(payload, dict) or payload.get("utc_offset_seconds", 0) != 0:
        raise _bad_response()
    hourly = payload.get("hourly")
    units = payload.get("hourly_units", {})
    if not isinstance(hourly, dict) or not isinstance(hourly.get("time"), list) or not isinstance(units, dict):
        raise _bad_response()
    result: dict[datetime, Weather] = {}
    for index, raw in enumerate(hourly["time"]):
        hour = _parse_hour(raw)
        if not start <= hour <= end:
            continue
        if hour in result:
            raise _bad_response()
        wind = _measure(hourly.get("wind_speed_10m"), units.get("wind_speed_10m"), index, _WIND)
        rain = _measure(hourly.get("rain"), units.get("rain"), index, _DEPTH)
        showers = _measure(hourly.get("showers"), units.get("showers"), index, _DEPTH)
        snow = _measure(hourly.get("snowfall"), units.get("snowfall"), index, _DEPTH)
        result[hour] = Weather(
            wind_speed_mph=float(wind) if wind is not None else None,
            rain_intensity_in_hr=float(rain + showers) if rain is not None and showers is not None else None,
            snow_intensity_in_hr=float(snow) if snow is not None else None,
            forecast_time=hour,
            retrieved_at=retrieved,
            provider=_PROVIDER,
            precipitation_period_start=hour - _HOUR,
            precipitation_period_end=hour,
        )
    return result


def _batch(positions: Sequence[Position], start: datetime, end: datetime) -> dict[Position, dict[datetime, Weather]]:
    params = [
        ("latitude", ",".join(str(lat) for _, lat in positions)),
        ("longitude", ",".join(str(lon) for lon, _ in positions)),
        ("hourly", "wind_speed_10m,rain,showers,snowfall"),
        ("timezone", "UTC"),
        ("start_hour", start.strftime("%Y-%m-%dT%H:%M")),
        ("end_hour", end.strftime("%Y-%m-%dT%H:%M")),
    ]
    payload = get_json(_URL, params, provider=_PROVIDER)
    retrieved = _now()
    entries = payload if isinstance(payload, list) else [payload]
    # The returned grid centers can differ from the requested points. Only order identifies them.
    if len(entries) != len(positions):
        raise _bad_response()
    return {position: _series(entry, start, end, retrieved) for position, entry in zip(positions, entries, strict=True)}


def hourly_series(
    positions: Sequence[Position], start: datetime, end: datetime
) -> dict[Position, dict[datetime, Weather]]:
    """Return available exact UTC hours within the requested inclusive time window."""
    start, end = _utc(start), _utc(end)
    if end < start or end - start >= timedelta(days=_DAYS):
        raise ValueError("Forecast window must be ordered and shorter than 16 days.")
    now = _now()
    start = max(_hour_end(start), now.replace(hour=0, minute=0, second=0, microsecond=0))
    end = min(_hour_start(end), coverage_end(now))
    unique = list(dict.fromkeys(positions))
    if start > end:
        return {position: {} for position in unique}
    result: dict[Position, dict[datetime, Weather]] = {}
    for offset in range(0, len(unique), _BATCH_SIZE):
        result.update(_batch(unique[offset : offset + _BATCH_SIZE], start, end))
    return result


def _match(series: dict[datetime, Weather], eta: datetime) -> Weather:
    end = _hour_end(eta)
    upper = series.get(end)
    if upper is None:
        return Weather(None, None, None, None, None, _PROVIDER)
    if end == eta:
        return upper
    lower = series.get(end - _HOUR)
    wind = None
    if lower is not None and lower.wind_speed_mph is not None and upper.wind_speed_mph is not None:
        # Preserve exact threshold values such as the midpoint of 8.7 and 41.3 mph.
        elapsed = Decimal((eta - (end - _HOUR)) // timedelta(microseconds=1))
        span = Decimal(_HOUR // timedelta(microseconds=1))
        before = Decimal(str(lower.wind_speed_mph))
        after = Decimal(str(upper.wind_speed_mph))
        wind = float((before * (span - elapsed) + after * elapsed) / span)
    return replace(upper, wind_speed_mph=wind, forecast_time=eta)


def forecast(points: Sequence[Checkpoint]) -> dict[Checkpoint, Weather]:
    """Match each timed checkpoint independently, sharing requests for identical coordinates."""
    now = _now()
    first = now.replace(hour=0, minute=0, second=0, microsecond=0)
    last = coverage_end(now)
    by_position: dict[Position, list[tuple[Checkpoint, datetime]]] = {}
    result: dict[Checkpoint, Weather] = {}
    for point in points:
        if point.eta is None:
            continue
        eta = _utc(point.eta)
        if not first <= eta <= last:
            result[point] = Weather(None, None, None, None, None, _PROVIDER)
            continue
        by_position.setdefault(point.position, []).append((point, eta))
    positions = list(by_position)
    for offset in range(0, len(positions), _BATCH_SIZE):
        batch = positions[offset : offset + _BATCH_SIZE]
        times = [eta for position in batch for _, eta in by_position[position]]
        try:
            series = hourly_series(batch, _hour_start(min(times)), _hour_end(max(times)))
        except ProviderError as exc:
            if not offset or exc.status != 503:
                raise
            logger.warning("forecast partial=true status=503 completed_batches=%d", offset // _BATCH_SIZE)
            break
        for position in batch:
            for point, eta in by_position[position]:
                result[point] = _match(series[position], eta)
    return result
