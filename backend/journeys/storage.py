"""Store permitted snapshot fields without retaining raw provider payloads."""

import json
from datetime import timedelta
from typing import Any
from uuid import UUID

from django.db import transaction
from django.utils import timezone
from rest_framework.renderers import JSONRenderer

from journeys.models import Journey, Route, RouteSample, WeatherSample


def purge_expired() -> None:
    """Remove expired records independently of the current journey."""
    now = timezone.now()
    Journey.objects.filter(expires_at__lte=now).delete()
    WeatherSample.objects.filter(expires_at__lte=now).delete()
    RouteSample.objects.filter(expires_at__lte=now).delete()


@transaction.atomic
def save(result: dict[str, object], owner: UUID, *, grid: dict[str, Any] | None) -> None:
    """Write each evaluation once, after all external calls have finished."""
    payload = json.loads(JSONRenderer().render(result))
    metadata = {
        key: payload[key]
        for key in ("status", "departure_time", "load_weight_lbs", "checkpoint_interval_miles", "warnings")
    }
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
    Route.objects.bulk_create(
        [
            Route(
                journey=journey,
                route_id=row["route_id"],
                summary=row["summary"],
                geometry=None,
            )
            for row in payload["routes"]
        ]
    )
