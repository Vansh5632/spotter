# Local verification and performance

Measured on 30 December 2026 on Linux x86-64 with an Intel Core i7-14700HX, PostgreSQL 17, Django 5.2, DRF 3.18.3, Chromium and Playwright 1.61.1. These are local results. See the [test goals](05-performance-and-testing.md) and [production checks](06-deployment-and-monorepo.md#production-forecast-cache-verification).

## API benchmark

From the repository root, run `docker compose -f docker-compose.dev.yml exec -T backend python -m tests.benchmark`. The script creates a separate test database with synthetic snapshot retention enabled. It runs 20 serial trials for each journey, replacing only upstream HTTP responses. Times include SQL capture, evaluation and serialization. Cold trials clear the test weather cache. Warm trials repeat the inputs, then read the snapshot and load the overlay twice.

Values are median and nearest-rank p95 in milliseconds. Sizes are uncompressed bytes. Each journey contains three alternatives.

| Miles / spacing | Points per route | Cold evaluation | Warm evaluation | Snapshot | Cold overlay | Warm overlay | Journey bytes | Overlay bytes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 100 / 25 | 5 | 21.97 / 30.70 | 17.70 / 24.68 | 5.66 / 8.64 | 167.10 / 197.13 | 33.24 / 36.17 | 20,765 | 783,580 |
| 500 / 25 | 21 | 50.95 / 56.26 | 37.88 / 41.31 | 8.65 / 9.15 | 179.95 / 254.12 | 36.12 / 37.72 | 87,175 | 976,145 |
| 1,500 / 25 | 61 | 133.17 / 157.56 | 84.92 / 92.00 | 15.52 / 16.27 | 183.55 / 290.73 | 36.06 / 38.98 | 253,097 | 976,143 |
| 3,000 / 10 | 301 | 425.56 / 594.45 | 408.09 / 466.43 | 47.90 / 193.35 | 180.41 / 192.41 | 35.19 / 38.40 | 1,070,079 | 978,438 |

Maximum SQL counts were 20 cold and 14 warm for evaluations, five for snapshot reads, nine cold and three warm for overlays. Cold checkpoint weather required 1, 2, 4 and 18 batches respectively. Each cold overlay needed seven batches. All warm weather requests reused cached samples. Routing still runs on repeat evaluations. Provider billing depends on location counts and account rules.

Locust 2.49.0 ran four users for 15 seconds with a 0.5-second pause against the local synthetic preview. All 120 responses recommended B. Median latency was 5 ms and p95 was 16 ms at 8.13 requests per second. This measures the preview handler only.

## Browser and live providers

Playwright passed at 1440 × 900 and 390 × 844 with intercepted providers and a tile-free SDK style. It covered keyboard selection, route comparison, 0/24/48 hours, missing snow, snapshot reload and error recovery. The same map retained its viewport and the forecast loaded once.

For a 42 × 18 synthetic raster with 306 active cells, 48 consecutive updates took 32/35 ms desktop and 32/34 ms mobile at p50/p95. The probe waited for two animation frames per change. The browser scheduled about 62 frames per second. Main-page JS heap went from 14.41 to 20.86 MB desktop and 15.93 to 18.24 MB mobile. These snapshots exclude GPU memory and workers.

Live Chicago–Detroit yielded 49 frames for 306 locations. The first completed request took 9.56 s including one retry. Cached responses took 77 and 108 ms. The same two-frame probe with live tiles and software rendering measured p50/p95 of 55.6/89.8 ms and 48.1/136.7 ms. The second run exceeded the 100 ms goal. Local drawing began within 19 ms at p95 in the controlled run. Tile loading and rendering conditions differ across runs. Neither run issued new API calls while scrubbing.

The Vite build with a public map key produced 141.29 kB gzip for the entry script and 436.46 kB for the lazy-loaded SDK. Lighthouse 13.9.1 scored 100 for performance and accessibility on the initial static planner with the diagram fallback. Largest contentful paint was 0.9 s, blocking time 10 ms and layout shift zero. These scores cover the initial screen only. Hosted latency, forecast issuance age and cache expiry still require verification.
