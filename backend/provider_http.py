"""Bounded provider requests with sanitized errors and redacted logging."""

import logging
import random
import time

import httpx

logger = logging.getLogger(__name__)


class ProviderError(Exception):
    """A safe upstream failure suitable for the public API."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def get_json(
    url: str, params: list[tuple[str, str]], *, provider: str, body: dict[str, object] | None = None
) -> object:
    """Retry a transient GET once. An optional routing POST has a single attempt."""
    with httpx.Client(timeout=httpx.Timeout(8, connect=3), follow_redirects=False) as client:
        for attempt in range(2):
            started = time.monotonic()
            try:
                if body is None:
                    response = client.get(url, params=tuple(params))
                else:
                    response = client.post(url, params=tuple(params), json=body)
            except (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError):
                response = None
            except httpx.DecodingError as exc:
                raise ProviderError(502, "BAD_PROVIDER_RESPONSE", f"Invalid response from {provider}.") from exc
            status = response.status_code if response is not None else 0
            logger.info(
                "provider=%s attempt=%d status=%d elapsed_ms=%.0f",
                provider,
                attempt + 1,
                status,
                (time.monotonic() - started) * 1000,
            )
            if (
                status not in (0, 502, 503, 504)
                or body is not None
                or attempt
                or (response is not None and "Retry-After" in response.headers)
            ):
                break
            time.sleep(random.uniform(0.1, 0.3))
    if status == 429:
        raise ProviderError(429, "RATE_LIMIT", f"{provider} is rate limited. Try again later.")
    if response is None or status in (401, 403) or status >= 500:
        raise ProviderError(503, "PROVIDER_UNAVAILABLE", f"{provider} is unavailable. Try again later.")
    try:
        result: object = response.json()
    except ValueError as exc:
        raise ProviderError(502, "BAD_PROVIDER_RESPONSE", f"Invalid response from {provider}.") from exc
    if status == 400 and isinstance(result, dict) and "NO_ROUTE_FOUND" in str(result.get("detailedError", "")):
        raise ProviderError(400, "NO_ROUTE_FOUND", "No route found.")
    if not response.is_success:
        raise ProviderError(502, "BAD_PROVIDER_RESPONSE", f"{provider} could not process this request.")
    return result
