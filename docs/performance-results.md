# Local verification and performance

Measured on 30 December 2026 on Linux x86-64 with an Intel Core i7-14700HX, PostgreSQL 17, Django 5.2, DRF 3.18.3, Chromium and Playwright 1.61.1. The benchmark and Lighthouse results below are local. See the [test goals](05-performance-and-testing.md) and [production checks](06-deployment-and-monorepo.md#production-forecast-cache-verification).

## API benchmark

From the repository root, run `docker compose -f docker-compose.dev.yml exec -T backend python -m tests.benchmark`. The script creates a separate test database. It runs 20 serial trials for each journey, replacing only upstream HTTP responses. Times include SQL capture, evaluation and serialization. Cold trials clear the test weather and route caches. Warm trials repeat the inputs, then load the overlay twice. The snapshot column below is from the earlier run that still measured `GET /api/v1/journeys/{id}/`. That endpoint is no longer implemented.

Values are median and nearest-rank p95 in milliseconds. Sizes are uncompressed bytes. Each journey contains three alternatives. Segment payloads now store vertex indices instead of a second copy of the road coordinates.

| Miles / spacing | Points per route | Cold evaluation | Warm evaluation | Snapshot | Cold overlay | Warm overlay | Journey bytes | Overlay bytes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 100 / 25 | 5 | 26.32 / 29.47 | 16.90 / 21.90 | 5.52 / 8.47 | 163.79 / 195.47 | 32.57 / 35.53 | 17,834 | 783,580 |
| 500 / 25 | 21 | 54.48 / 57.94 | 30.20 / 32.41 | 7.64 / 9.02 | 177.86 / 236.75 | 36.03 / 37.34 | 71,654 | 976,145 |
| 1,500 / 25 | 61 | 136.08 / 151.57 | 60.33 / 98.42 | 12.95 / 19.86 | 187.20 / 305.13 | 36.07 / 39.31 | 206,659 | 976,143 |
| 3,000 / 10 | 301 | 432.41 / 627.76 | 223.84 / 380.95 | 38.27 / 45.91 | 189.95 / 354.73 | 35.09 / 36.23 | 926,502 | 978,438 |

Maximum SQL counts were 30 cold and 18 warm for evaluations, five for snapshot reads, nine cold and three warm for overlays. Cold checkpoint weather required 1, 2, 4 and 18 batches respectively. Each cold overlay needed seven batches. Warm evaluations reused cached weather and cached normalized routes. Provider billing depends on location counts and account rules.

Locust 2.49.0 ran four users for 15 seconds with a 0.5-second pause against the local synthetic preview. All 120 responses recommended B. Median latency was 5 ms and p95 was 16 ms at 8.13 requests per second. This measures the preview handler only. That Locust run was not repeated after the payload change.

## Open-Meteo connect timeouts

The earlier live heatmap logged two Open-Meteo attempts at `status=0` and about 3.2 s, matching the 3 s connect timeout. From the backend container on the same day:

- `api.open-meteo.com` and `api.tomtom.com` resolved to IPv4 only. AAAA lookups failed with `gaierror`, so the stalls were not IPv6 fallback.
- Eight TLS connects to Open-Meteo succeeded: TCP p50 206 ms, TLS p50 622 ms. Eight TomTom TLS connects succeeded with TLS p50 348 ms. A separate 20-connect Open-Meteo series succeeded 19 times (TLS p50 634 ms, max 1,779 ms) and once failed with `TimeoutError` at 5,211 ms.
- Four sequential Open-Meteo GETs that opened a new HTTPX client each time hit `ConnectTimeout` twice, at 3,282 ms and 3,228 ms. The next two completed in 876 ms and 924 ms.
- Four sequential GETs on one reused client completed in 820 ms, then 205 ms, 201 ms and 208 ms, with no errors.

Healthy connects stayed well under 3 s. The 3 s connect timeout was left unchanged. The process now keeps one HTTPX client so later batches can reuse the connection. Concurrent Open-Meteo batches were not added.

## Browser and live providers

Playwright passed at 1440 × 900 and 390 × 844 with intercepted providers and a tile-free SDK style. It covered keyboard selection, route comparison, 0/24/48 hours, missing snow, snapshot reload and error recovery. The same map retained its viewport and the forecast loaded once. That Playwright run was not repeated after the segment contract change. Snapshot reload is no longer part of the planner. A later local check evaluated a live Chicago–Detroit trip in the browser; the diagram fallback drew reconstructed segment polylines. The Cursor browser used for that check fell back from the MapTiler basemap.

For a 42 × 18 synthetic raster with 306 active cells, 48 consecutive updates took 32/35 ms desktop and 32/34 ms mobile at p50/p95. The probe waited for two animation frames per change. The browser scheduled about 62 frames per second. Main-page JS heap went from 14.41 to 20.86 MB desktop and 15.93 to 18.24 MB mobile. These snapshots exclude GPU memory and workers.

Live Chicago–Detroit, after clearing the weather and route caches, used departure `2026-12-30T18:00:44Z`, 25 mi spacing and 45,000 lb. One earlier attempt the same session failed when both Open-Meteo tries hit the 8 s overall timeout. The completed cold evaluation took 4,952 ms and returned 351,914 bytes for three routes with 4,522, 5,042 and 5,406 vertices. Segment objects no longer contained `geometry`. TomTom took 2,825 ms; the 39-checkpoint Open-Meteo batch took 1,595 ms. The immediate repeat took 173 ms, skipped TomTom, and reused all 39 weather samples. The cold heatmap took 4,983 ms for 49 frames and seven sequential Open-Meteo batches of 1,180, 1,132, 842, 592, 369, 413 and 210 ms, with no connect timeout on that run. The cached heatmap took 41 ms. Production Nginx still enables gzip for JSON; that setting was not changed. An earlier live overlay measurement took 9.56 s including one retry, with cached responses at 77 and 108 ms.

The Vite build produced 144.15 kB gzip for the entry script and 436.46 kB for the lazy-loaded SDK. Lighthouse 13.9.1 scored 100 for performance and accessibility on the initial static planner with the diagram fallback. Largest contentful paint was 0.9 s, blocking time 10 ms and layout shift zero. These scores cover the initial screen only and were not rerun after this change. Forecast issuance age remains unknown. See the production checks below.

## Hosted verification

On 30 December 2026, [the EC2 release](https://github.com/Vansh5632/spotter/actions/runs/52802348071) passed 240 backend tests, 12 frontend tests and both browser workflows. The live Chicago–Detroit journey used 45,000 lb, 25-mile spacing and a departure of 31 December at 08:00 Chicago time. The three eligible routes had 13, 14 and 15 checkpoints. Segment distances and risk miles reconciled with each route total. All three scored Low, and Route A won by 22 minutes 36 seconds over Route B.

On the live MapTiler basemap, one forecast request loaded all 49 positions. Moving to +48 hours and switching layers preserved the recommendation. A second browser session received HTTP 404 for the first session’s overlay. The mobile viewport measured 390 CSS pixels without horizontal page overflow.

The [upgrade](https://github.com/Vansh5632/spotter/actions/runs/52804344481) validated a PostgreSQL backup before switching images. The repeated trip reused the route, all 39 distinct weather samples and the corridor forecast. The raster changed at +48 hours. Nginx, Django and PostgreSQL reported healthy after the upgrade. The TLS renewal simulation passed and the Nginx reload hook ran.

### Production forecast cache

On 30 December 2026, the deployed Django service used a fixed Chicago checkpoint and ETA of 19:34:44 UTC. The five-minute read reused the original retrieval time. The upgrade restarted Django between the second and third reads. The same PostgreSQL cache entry retained its original expiry.

| UTC check | Cache | Open-Meteo calls | Retrieved UTC | Expires UTC |
|---|---|---:|---|---|
| 17:34:44 | Miss | 1 | 17:34:44 | 17:49:44 |
| 17:39:44 | Hit | 0 | 17:34:44 | 17:49:44 |
| 17:49:47 | Miss | 1 | 17:49:47 | 18:04:47 |

Both provider calls returned HTTP 200. The issuance field was null, so the model run age remains unknown.
