"""Versioned public API routes."""

from django.conf import settings
from django.urls import path

from health import HealthView
from journeys.views import HeatmapView, JourneyView, SearchView, SnapshotView

urlpatterns = [
    path("api/v1/health/", HealthView.as_view(), name="health"),
    path("api/v1/locations/search/", SearchView.as_view(), name="location-search"),
    path("api/v1/journeys/", JourneyView.as_view(), name="journeys"),
    path("api/v1/journeys/<uuid:id>/", SnapshotView.as_view(), name="journey"),
    path("api/v1/journeys/<uuid:id>/heatmap/", HeatmapView.as_view(), name="heatmap"),
]

if settings.SPOTTER_PREVIEW:
    from preview import PreviewView

    urlpatterns.append(path("api/v1/preview/evaluate/", PreviewView.as_view(), name="preview"))
