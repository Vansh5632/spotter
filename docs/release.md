# Spotter release guide

Local verification used a dedicated Compose project, a self-signed certificate, loopback ports, synthetic credentials and a disposable PostgreSQL volume. The [performance report](performance-results.md) includes real provider measurements from development. An authorized EC2 host, DNS, TLS certificate and provider account permissions are required for public delivery.

## Application and API

Nginx serves the React build and forwards same-origin API traffic to Gunicorn. Django validates the trip and retrieves up to three distinct truck routes. A repeat evaluate with the same origin, destination and departure can reuse a 10-minute normalized route cache. The domain engine places checkpoints along the road geometry using cumulative distances and travel times. Open-Meteo supplies hourly readings. The engine applies cargo adjustment only to wind, takes the worse endpoint for each segment and compares eligible routes using exact quantities. Segment payloads carry vertex indices; the map rebuilds each road slice from the route LineString. See the [risk rules](02-core-algorithm.md) and [OpenAPI contract](../contracts/openapi.yaml).

| Endpoint | Use |
|---|---|
| `GET /api/v1/health/` | Check PostgreSQL readiness and set the CSRF cookie. |
| `GET /api/v1/locations/search/?q=Chicago` | Select a resolved location and timezone. |
| `POST /api/v1/journeys/` | Submit the two locations, UTC departure, pounds and spacing. Send the CSRF cookie and matching `X-CSRFToken`. A 201 response includes eligible and excluded routes. |
| `GET /api/v1/journeys/{id}/` | Retrieve a permitted snapshot from the originating browser before expiry. |
| `GET /api/v1/journeys/{id}/heatmap/` | Load the session's 49 forecast frames independently of its recommendation. |

The browser uses the server's recommendation. Missing data can make a route incomplete. The UI distinguishes an empty route set from a provider failure. A 404 also covers expired or inaccessible results. The 429 status indicates throttling. A 502 means an invalid upstream response and 503 indicates an unavailable provider or failed readiness check.

## Single EC2 release

Use an approved Ubuntu LTS EC2 instance with Docker Engine and Compose v2, private persistent disk, DNS and a certificate for the selected hostname. Allow inbound HTTP and HTTPS. Restrict administrative access to authorized sources. Keep the database and Gunicorn private. Review the [deployment requirements](06-deployment-and-monorepo.md) and [provider decisions](08-decisions-and-references.md) before making the application public.

Check out the approved revision. From the repository root, prepare an environment file outside the checkout under a private directory. Use the [template](../.env.example) with fresh secrets, a lowercase hostname in `DJANGO_ALLOWED_HOSTS`, an absolute `TLS_DIR` containing `fullchain.pem` and `privkey.pem`, and the authorized provider keys. Keep the TomTom key server-side. Restrict the public MapTiler key to the hostname. The Open-Meteo integration uses the free noncommercial endpoint. Leave `RETAIN_ROUTE_GEOMETRY` disabled unless the account permits snapshot storage, retrieval and backup. Disabling that flag stops snapshot geometry storage. It still leaves the 10-minute route cache, which stores normalized TomTom geometry until expiry. Keep the original database password across updates.

```sh
umask 077
export SPOTTER_ENV="$HOME/.config/spotter/production.env"
mkdir -p "$(dirname "$SPOTTER_ENV")"
cp -n .env.example "$SPOTTER_ENV"
chmod 600 "$SPOTTER_ENV"
```

Fill in that file locally. Use a clean shell without development overrides. Before an update, take a backup and record the current revision. Run the release script from the checkout.

```sh
infrastructure/scripts/deploy.sh "$SPOTTER_ENV"
docker compose --env-file "$SPOTTER_ENV" ps
docker compose --env-file "$SPOTTER_ENV" exec -T nginx nginx -t
```

The script builds both images, waits for PostgreSQL, runs Django's deployment checks, applies migrations and creates the shared throttle table before starting the application. Gunicorn uses two workers. Nginx redirects HTTP, enforces TLS and forwards the actual client IP. The API has a 64 KiB body limit and per-IP rate controls. Compose rotates container logs. Deployment checks report W005 and W021 because HSTS covers only the selected host without subdomain enforcement or preload.

Verify the public certificate and health endpoint, then submit a real trip. Inspect the map, ETA, risk totals, exclusions, forecast controls and browser console. Test retrieval in a second session and after expiry. Follow the [production cache check](06-deployment-and-monorepo.md#production-forecast-cache-verification) and record the original retrieval timestamp, expiry and provider calls. Review disk space, provider quotas and error rates. After renewing certificates, reload Nginx using `docker compose --env-file "$SPOTTER_ENV" exec -T nginx nginx -s reload`.

## Backup and recovery

Use a private directory on approved encrypted storage. Backups can contain session data, location data, unexpired snapshots and unexpired route-cache rows. Apply the permitted retention policy and keep a protected copy outside the instance. Use the backup command before each upgrade.

```sh
infrastructure/scripts/backup.sh "$SPOTTER_ENV" "$HOME/spotter-backups"
```

The command prints the archive path after checking its table of contents. For a restore drill, use a fresh database name and set `ARCHIVE` to the verified archive path.

```sh
docker compose --env-file "$SPOTTER_ENV" exec -T db sh -c 'createdb -U "$POSTGRES_USER" spotter_recovery'
docker compose --env-file "$SPOTTER_ENV" exec -T db sh -c 'pg_restore --exit-on-error --single-transaction -U "$POSTGRES_USER" -d spotter_recovery' < "$ARCHIVE"
docker compose --env-file "$SPOTTER_ENV" exec -T db sh -c 'psql -U "$POSTGRES_USER" -d spotter_recovery -c "SELECT count(*) FROM django_migrations"'
```

Check migrations and row counts before cutover. For recovery, stop writes, point `POSTGRES_DB` at the restored database in the private environment file, and run the compatible release. Verify health and session access before reopening traffic. For a compatible rollback, rebuild the previous verified revision with the same environment. For an incompatible schema, restore a matching backup first. Preserve the original volume. A single host has downtime during failures and some upgrades.

## Known limits

- A full snapshot requires verified storage rights. By default the current page retains the route while PostgreSQL holds derived summaries, the temporary forecast grid and a 10-minute normalized route cache. The server checks expiry on reads and prunes expired journeys, weather samples and route samples on subsequent evaluations. Periodically run `python manage.py clearsessions` in the backend container.
- The assessment model uses estimates and limited truck restriction information. Cargo weight alone cannot describe vehicle dimensions or gross weight. Fewer than three routes may be available. Forecast issuance time can be unknown.
- The single raster covers Web Mercator routes without an antimeridian crossing. The overlay is available separately for 49 hours. The route evaluation uses checkpoint ETAs and can extend beyond that display window.
- Missing map credentials or an unavailable basemap lead to a schematic diagram. Check the key and permitted origins. The [performance report](performance-results.md) records the live slider latency outlier and the large SDK chunk.

## Loom walkthrough outline

1. **0:00–0:45** Show the hosted planner, model limits and provider credits.
2. **0:45–2:00** Select Chicago and Detroit, choose a future Chicago departure, enter 45,000 lb and select 25 miles.
3. **2:00–3:30** Inspect alternatives, checkpoint local time, weather, load adjustment and risk miles. Explain the actual recommendation.
4. **3:30–4:45** On the live journey, show eligibility, Severe miles, High miles, average risk and duration. If a route is excluded, open it and explain why.
5. **4:45–6:00** Switch wind, rain and snow. Scrub to +24 and +48 hours and show the unchanged route scores.
6. **6:00–7:30** Explain the single-host architecture, tests, cache evidence, retention policy and known limitations.
