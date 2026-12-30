"""Store permitted snapshot fields without retaining raw provider payloads."""

import json
from datetime import timedelta
from typing import Any
from uuid import UUID

from django.db import transaction
from django.utils import timezone
from rest_framework.renderers import JSONRenderer

from journeys.models import Checkpoint, Journey, Route, RouteSample, Segment, WeatherSample


def purge_expired() -> None:
    """Remove expired records independently of the current journey."""
    now = timezone.now()
    Journey.objects.filter(expires_at__lte=now).delete()
    WeatherSample.objects.filter(expires_at__lte=now).delete()
    RouteSample.objects.filter(expires_at__lte=now).delete()


@transaction.atomic
def save(result: dict[str, object], owner: UUID, *, retain_geometry: bool, grid: dict[str, Any] | None) -> None:
    """Write each evaluation once, after all external calls have finished."""
    payload = json.loads(JSONRenderer().render(result))
    metadata = {
        key: payload[key]
        for key in ("status", "departure_time", "load_weight_lbs", "checkpoint_interval_miles", "warnings")
    }
    if retain_geometry:
        metadata.update(origin=payload["origin"], destination=payload["destination"])
    else:
        for row in payload["routes"]:
            row["summary"].pop("restricted_sections", None)
    journey = Journey.objects.create(
        id=payload["journey_id"],
        owner=owner,
        created_at=payload["created_at"],
        expires_at=timezone.now() + timedelta(minutes=15),
        metadata=metadata,
        corridor=grid,
        recommendation=payload["recommendation"],
    )
    routes = Route.objects.bulk_create(
        [
            Route(
                journey=journey,
                route_id=row["route_id"],
                summary=row["summary"],
                geometry=row["geometry"] if retain_geometry else None,
            )
            for row in payload["routes"]
        ]
    )
    if retain_geometry:
        pairs = list(zip(routes, payload["routes"], strict=True))
        Checkpoint.objects.bulk_create(
            [
                Checkpoint(route=route, sequence=i, data=item)
                for route, row in pairs
                for i, item in enumerate(row["checkpoints"])
            ]
        )
        Segment.objects.bulk_create(
            [
                Segment(route=route, sequence=i, data=item)
                for route, row in pairs
                for i, item in enumerate(row["segments"])
            ]
        )


def retrieve(identifier: UUID, owner: UUID) -> dict[str, Any] | None:
    """Return only a complete, unexpired snapshot owned by this session."""
    journey = (
        Journey.objects.filter(id=identifier, owner=owner, expires_at__gt=timezone.now())
        .prefetch_related("routes__checkpoints", "routes__segments")
        .first()
    )
    if journey is None or "origin" not in journey.metadata:
        return None
    return {
        **journey.metadata,
        "journey_id": str(journey.id),
        "snapshot_available": True,
        "created_at": journey.created_at,
        "recommendation": journey.recommendation,
        "routes": [
            {
                "route_id": route.route_id,
                "summary": route.summary,
                "geometry": route.geometry,
                "checkpoints": [point.data for point in route.checkpoints.all()],
                "segments": [segment.data for segment in route.segments.all()],
            }
            for route in journey.routes.all()
        ],
    }
