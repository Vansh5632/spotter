# TomTom requirements and feasibility

This is the provider review for [P0 and P2](IMPLEMENTATION_PLAN.md). The [assignment](docs/01-requirements.md) needs three route options and weather at each estimated checkpoint arrival. The [approved design](docs/03-architecture-and-api.md) adds truck mode, cumulative timing and restriction handling. Live Search and Routing access is verified for the samples below. Usage rights remain open.

## Routing version

**Test TomTom Maps v1 first.** Its Calculate Route API documents truck mode, alternatives and cumulative distance and time. TomTom recommends Orbis for new integrations, but the Orbis v3 REST travel-mode list contains car and taxi. Its progress fields alone cannot satisfy the truck requirement. If v1 access is unavailable, report the blocker for owner review before changing the routing mode or provider.

[Maps v1 introduction](https://docs.tomtom.com/routing-api/documentation/tomtom-maps/v1/product-information/introduction) · [Maps v1 Calculate Route](https://docs.tomtom.com/routing-api/documentation/tomtom-maps/v1/calculate-route) · [Orbis v3 Calculate Route](https://docs.tomtom.com/routing-api/documentation/tomtom-orbis-maps/v3/calculate-route)

## Search and departure

Use Fuzzy Search with `typeahead=true` for suggestions. Require a resolved selection for each endpoint. Keep the display name, place ID where available and validated `position.lat` and `position.lon`. Distinguish places with the same name by their address context.

The live `timeZone=iana` search returned `America/Chicago` for Willis Tower. Chicago and the street address lacked `poi.timeZone.ianaId`. Use the [approved local coordinate lookup and DST rules](docs/08-decisions-and-references.md) for all places and checkpoints. Treat any provider timezone as a cross-check.

[Fuzzy Search](https://docs.tomtom.com/search-api/documentation/search-service/fuzzy-search) · [Project time and data rules](docs/02-core-algorithm.md)

## Proposed Maps v1 request

The Django backend sends one HTTPS GET for the resolved origin and destination. Keep the key server-side and redact the query from logs. TomTom's path uses latitude followed by longitude. Convert the response to longitude followed by latitude for GeoJSON.

```text
GET https://api.tomtom.com/routing/1/calculateRoute/{originLat},{originLon}:{destinationLat},{destinationLon}/json
key={server-side key}
travelMode=truck
routeType=fastest
departAt={ISO 8601 timestamp with explicit UTC offset}
traffic=true
maxAlternatives=2
alternativeType=anyRoute
routeRepresentation=polyline
extendedRouteRepresentation=distance
extendedRouteRepresentation=travelTime
sectionType=travelMode
sectionType=traffic
sectionType=ferry
sectionType=carTrain
```

Preserve both repeated query keys when encoding the request. The two alternatives are additional to the primary route. TomTom can return fewer. Keep distinct available routes, disclose a shortfall and handle zero results. Duplicate paths are removed by the approved geometry comparison in the decision log.

The input is cargo in pounds. Omit `vehicleWeight`, which describes the vehicle in kilograms. The app lacks gross weight, axle limits and dimensions. State the limits of truck restriction coverage. Cargo affects wind classification in the backend.

[Maps v1 request parameters and response schema](https://docs.tomtom.com/routing-api/documentation/tomtom-maps/v1/calculate-route)

## Required response mapping

| TomTom v1 field per route | Use in Spotter |
|---|---|
| `legs[].points[]` | Ordered road geometry for checkpoints, segments, map and corridor. The two-endpoint request has one leg. |
| `summary.lengthInMeters` and `summary.travelTimeInSeconds` | Provider totals for distance, duration and destination ETA. |
| `progress[].pointIndex` | Zero-based index into the route geometry. |
| `progress[].distanceInMeters` and `progress[].travelTimeInSeconds` | Cumulative distance and elapsed time from the route start at each anchor. |
| `sections[]` with `startPointIndex` and `endPointIndex` | Locate restrictions and inspect ferry or rail spans. |

Check that anchors cover both endpoints, reference valid vertices, progress monotonically and agree with the summary. Interpolate between surrounding anchors using traveled length along the intervening road vertices. Add elapsed seconds to the UTC departure to get each checkpoint ETA. If usable timing is missing, flag the route incomplete. A total trip duration alone cannot establish intermediate ETAs.

For a `TRAVEL_MODE` section with `travelMode=other`, the requested mode is unavailable there. Treat it as a known restriction. A `TRAFFIC` section with `simpleCategory=ROAD_CLOSURE` identifies a closure. Preserve the affected span and exclusion reason. Inspect ferry, rail and waiting times in sample responses before deciding how to handle ambiguous timing anchors. Ordinary delays affect duration. Weather risk comes from Open-Meteo at the checkpoint location and ETA.

[Maps v1 progress and section definitions](https://docs.tomtom.com/routing-api/documentation/tomtom-maps/v1/calculate-route) · [Approved eligibility rules](docs/02-core-algorithm.md)

## Live checks on 2026-12-29

The [curl checks](check-tomtom.sh) returned HTTP 200 for three place searches and three truck trips. Chicago–Detroit and the short Chicago trip each returned three distinct point sequences. All six passed geometry, cumulative timing and endpoint checks. The Golden Gate Bridge trip returned one route. All seven reported truck mode throughout. No sample exercised a closure or a restricted section.

The first Chicago–Detroit route had 4,522 vertices and 49 progress anchors. Using known zones, Python `zoneinfo` converted 08:46:17 Chicago time to 14:46:17 UTC. Adding 15,450 seconds gave 14:03:47 Detroit time, matching TomTom. Coordinate lookup and DST cases now have unit tests. Hosted verification remains pending.

## Localized detours

When TomTom reports an interior restricted section, the adapter can send one additional Calculate Route POST with the original truck settings, departure and endpoints. It uses `avoidAreas.rectangles` around the affected geometry, with a 0.0001° margin and a maximum of ten rectangles. The adapter skips missing or invalid spans, spans touching an endpoint, boxes larger than one degree on either axis and unsupported coordinates. It requires complete truck-mode coverage on the returned detours and rejects closures, duplicates and paths crossing an avoidance area. The display keeps up to three distinct options, prioritizing unrestricted alternatives. Normal timing, weather and eligibility checks apply to every candidate. Failed avoidance keeps the original exclusions. See the [TomTom request format](https://docs.tomtom.com/routing-api/documentation/tomtom-maps/v1/calculate-route).

A controlled Chicago–Detroit test used a live route and injected a simulated closure at its midpoint in memory. The live avoidance response returned three distinct truck routes, each outside the marked rectangle. The evaluation used synthetic weather. This confirms the request format and bypass behavior for that test, with actual truck restrictions dependent on provider coverage. The API includes restricted sections for display. Journey snapshot storage omits their geometry.

## Evidence required before integration

1. **Coordinator** — Verify regional coverage, quotas and usage accounting. Check permission to display TomTom geometry on MapTiler, attribution, caching and snapshot retention before storing provider data. [TomTom account plans](https://docs.tomtom.com/platform/documentation/my-tomtom/plans-balance-and-top-ups)
2. **Integration** — Verify local coordinate-to-zone lookup and the repeated and skipped local time cases. Inspect permitted samples for ferry and waiting behavior.
3. **Core and integration** — Use synthetic fixtures for unsupported truck sections, closures, duplicate geometry, missing anchors, nonuniform speeds and timezone crossings. Confirm the destination ETA matches the provider total and that incomplete or restricted routes cannot win.
4. **Coordinator** — Record the version decision and outstanding blockers in the [decision log](docs/08-decisions-and-references.md) once verified. Keep the agreed scoring and route ranking independent of TomTom's route order.
