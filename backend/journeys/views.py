"""HTTP boundaries for place resolution and anonymous journey evaluation."""

from dataclasses import asdict
from uuid import UUID, uuid4

from django.conf import settings
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework.exceptions import APIException
from rest_framework.parsers import JSONParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

import open_meteo
import tomtom
from evaluation import evaluate
from journey_inputs import parse_journey, timezone_for
from journeys import storage
from journeys.weather_cache import cached_forecast
from provider_http import ProviderError
from routing import MM_PER_MILE


class ProviderView(APIView):
    """Expose only sanitized provider failures and rate-limit costly endpoints."""

    throttle_classes = [ScopedRateThrottle]

    def handle_exception(self, exc: Exception) -> Response:
        """Translate known exceptions into the public error contract."""
        if isinstance(exc, ProviderError):
            return Response({"code": exc.code, "message": exc.message}, status=exc.status)
        if isinstance(exc, APIException):
            response = super().handle_exception(exc)
            response.data = {"code": exc.default_code.upper(), "message": str(exc.detail)}
            return response
        return super().handle_exception(exc)

    @property
    def key(self) -> str:
        """Check availability before making a provider request."""
        if not settings.TOMTOM_API_KEY:
            raise ProviderError(503, "ROUTING_UNAVAILABLE", "Routing is unavailable. Try again later.")
        return str(settings.TOMTOM_API_KEY)


class SearchView(ProviderView):
    """Look up selected locations without exposing the routing key to the browser."""

    throttle_scope = "search"

    def get(self, request: Request) -> Response:
        """Return candidate locations with their resolved timezones."""
        query = request.query_params.get("q", "").strip()
        if not 3 <= len(query) <= 200:
            return Response({"code": "INVALID_QUERY", "message": "Enter 3 to 200 characters."}, status=400)
        matches = tomtom.search_locations(query, self.key)
        return Response(
            [{k: v for k, v in asdict(item).items() if k != "place_id" or v is not None} for item in matches]
        )


@method_decorator(csrf_protect, name="dispatch")
class JourneyView(ProviderView):
    """Evaluate one live journey and associate the result with the browser session."""

    throttle_scope = "journey"
    parser_classes = [JSONParser]

    def post(self, request: Request) -> Response:
        """Validate input, retrieve the required forecasts and store a coherent result."""
        now = timezone.now()
        try:
            journey = parse_journey(request.data, now=now, coverage_end=open_meteo.coverage_end(now))
            for place in (journey.origin, journey.destination):
                if timezone_for(place.longitude, place.latitude) != place.timezone:
                    raise ValueError("Select a location with a matching timezone.")
        except ValueError as exc:
            return Response({"code": "INVALID_INPUT", "message": str(exc)}, status=400)
        storage.purge_expired()
        routes = tomtom.truck_routes(journey, self.key)
        spacing = journey.checkpoint_interval_miles * MM_PER_MILE
        if sum((r.path.length_mm + spacing - 1) // spacing + 1 for r in routes) > 1000:
            return Response({"code": "TRIP_TOO_LONG", "message": "Choose wider spacing or a shorter trip."}, status=400)
        identifier = uuid4()
        result = evaluate(journey, routes, cached_forecast, str(identifier), now)
        owner = request.session.setdefault("journey_owner", str(uuid4()))
        retain = settings.RETAIN_ROUTE_GEOMETRY
        result["snapshot_available"] = retain
        storage.save(result, UUID(owner), retain_geometry=retain)
        return Response(result, status=201)


class SnapshotView(APIView):
    """Retrieve an unexpired evaluation only from the originating session."""

    def get(self, request: Request, id: UUID) -> Response:
        """Use the same response for missing, expired and inaccessible journeys."""
        owner = request.session.get("journey_owner")
        result = storage.retrieve(id, UUID(owner)) if owner else None
        if result is None:
            return Response({"code": "NOT_FOUND", "message": "This saved journey is unavailable."}, status=404)
        return Response(result)
