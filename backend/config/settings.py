"""Development settings and the HTTPS-only production configuration."""

import os

from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.core.validators import DomainNameValidator

PRODUCTION = os.environ.get("DJANGO_PRODUCTION") == "1"
SECRET_KEY = os.environ["DJANGO_SECRET_KEY"]
DEBUG = not PRODUCTION and os.environ.get("DJANGO_DEBUG") == "1"
SPOTTER_PREVIEW = not PRODUCTION and os.environ.get("SPOTTER_PREVIEW") == "1"
TOMTOM_API_KEY = os.environ.get("TOMTOM_API_KEY", "")
CSRF_TRUSTED_ORIGINS = list(filter(None, os.environ.get("CSRF_TRUSTED_ORIGINS", "").split(",")))
RETAIN_ROUTE_GEOMETRY = os.environ.get("RETAIN_ROUTE_GEOMETRY") == "1"
DATA_UPLOAD_MAX_MEMORY_SIZE = 64 * 1024
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "backend"]
ROOT_URLCONF = "config.urls"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
WSGI_APPLICATION = "config.wsgi.application"
USE_TZ = True
TIME_ZONE = "UTC"

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "rest_framework",
    "journeys",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
]
REST_FRAMEWORK = {
    "NUM_PROXIES": 1 if PRODUCTION else None,
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_THROTTLE_RATES": {"search": "60/min", "journey": "10/min", "heatmap": "4/min"},
}
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {
        "provider_http": {"handlers": ["console"], "level": "INFO", "propagate": False},
        "journeys": {"handlers": ["console"], "level": "INFO", "propagate": False},
        "httpx": {"level": "WARNING"},
    },
}
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("POSTGRES_DB", "spotter"),
        "USER": os.environ.get("POSTGRES_USER", "spotter"),
        "PASSWORD": os.environ["POSTGRES_PASSWORD"],
        "HOST": os.environ.get("DB_HOST", "db"),
        "PORT": "5432",
        "OPTIONS": {"connect_timeout": 3},
    }
}

if PRODUCTION:
    host = os.environ.get("DJANGO_ALLOWED_HOSTS", "").lower()
    try:
        DomainNameValidator(accept_idna=False)(host)
    except ValidationError as exc:
        raise ImproperlyConfigured("DJANGO_ALLOWED_HOSTS must contain one domain name.") from exc
    if host.endswith(".") or [f"https://{host}"] != CSRF_TRUSTED_ORIGINS:
        raise ImproperlyConfigured("Provide one hostname and its matching HTTPS origin.")
    if len(SECRET_KEY) < 50 or not DATABASES["default"]["PASSWORD"]:
        raise ImproperlyConfigured("Set a strong Django secret and a database password.")
    ALLOWED_HOSTS = [host]

    # Only the private Nginx proxy can reach Gunicorn. It replaces both forwarded headers.
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 31_536_000
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    MIDDLEWARE.append("django.middleware.clickjacking.XFrameOptionsMiddleware")
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.db.DatabaseCache",
            "LOCATION": "spotter_throttle",
        }
    }
