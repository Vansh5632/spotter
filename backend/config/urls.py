"""Versioned public API routes."""

from django.urls import path

from health import HealthView
from journeys.views import HeatmapView, JourneyView, SearchView

urlpatterns = [
    path("api/v1/health/", HealthView.as_view(), name="health"),
    path("api/v1/locations/search/", SearchView.as_view(), name="location-search"),
    path("api/v1/journeys/", JourneyView.as_view(), name="journeys"),
    path("api/v1/journeys/<uuid:id>/heatmap/", HeatmapView.as_view(), name="heatmap"),
]
