"""Immutable evaluations and short-lived forecast samples."""

from django.db import models


class Journey(models.Model):
    """An evaluation owned by an anonymous browser session."""

    id = models.UUIDField(primary_key=True)
    owner = models.UUIDField(db_index=True)
    created_at = models.DateTimeField()
    expires_at = models.DateTimeField(db_index=True)
    metadata = models.JSONField()
    corridor = models.JSONField(null=True)
    recommendation = models.JSONField()


class Route(models.Model):
    """A route summary and, where permitted, its road geometry."""

    journey = models.ForeignKey(Journey, on_delete=models.CASCADE, related_name="routes", db_index=False)
    route_id = models.CharField(max_length=64)
    summary = models.JSONField()
    geometry = models.JSONField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["journey", "route_id"], name="unique_journey_route")]
        ordering = ["pk"]


class Checkpoint(models.Model):
    """Ordered, resolved weather and risk information."""

    route = models.ForeignKey(Route, on_delete=models.CASCADE, related_name="checkpoints", db_index=False)
    sequence = models.PositiveIntegerField()
    data = models.JSONField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["route", "sequence"], name="unique_route_checkpoint")]
        ordering = ["sequence"]


class Segment(models.Model):
    """A saved segment linking neighboring checkpoints."""

    route = models.ForeignKey(Route, on_delete=models.CASCADE, related_name="segments", db_index=False)
    sequence = models.PositiveIntegerField()
    data = models.JSONField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["route", "sequence"], name="unique_route_segment")]
        ordering = ["sequence"]


class WeatherSample(models.Model):
    """Normalized weather, keyed by provider, location, time and units."""

    key = models.CharField(max_length=64, primary_key=True)
    data = models.JSONField()
    expires_at = models.DateTimeField(db_index=True)


class RouteSample(models.Model):
    """Normalized truck routes, keyed by the routing inputs that produced them."""

    key = models.CharField(max_length=64, primary_key=True)
    data = models.JSONField()
    expires_at = models.DateTimeField(db_index=True)
