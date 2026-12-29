"""Versioned public API routes."""

from django.conf import settings
from django.urls import path

from health import HealthView

urlpatterns = [path("api/v1/health/", HealthView.as_view(), name="health")]

if settings.SPOTTER_PREVIEW:
    from preview import PreviewView

    urlpatterns.append(path("api/v1/preview/evaluate/", PreviewView.as_view(), name="preview"))
