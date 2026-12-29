"""Versioned public API routes."""

from django.urls import path

from health import HealthView

urlpatterns = [path("api/v1/health/", HealthView.as_view(), name="health")]
