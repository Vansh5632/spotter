# Spotter release guide

Local verification used a dedicated Compose project, a self-signed certificate, loopback ports, synthetic credentials and a disposable PostgreSQL volume. The [performance report](performance-results.md) includes real provider measurements from development. An authorized EC2 host, DNS, TLS certificate and provider account permissions are required for public delivery.

## Application and API

Nginx serves the React build and forwards same-origin API traffic to Gunicorn. Django validates the trip and retrieves up to three distinct truck routes. A repeat evaluate with the same origin, destination and departure can reuse a 10-minute normalized route cache. The domain engine places checkpoints along the road geometry using cumulative distances and travel times. Open-Meteo supplies hourly readings. The engine applies cargo adjustment only to wind, takes the worse endpoint for each segment and compares eligible routes using exact quantities. Segment payloads carry vertex indices; the map rebuilds each road slice from the route LineString. See the [risk rules](02-core-algorithm.md) and [OpenAPI contract](../contracts/openapi.yaml).

| Endpoint | Use |
|---|---|
| `GET /api/v1/health/` | Check PostgreSQL readiness and set the CSRF cookie. |
| `GET /api/v1/locations/search/?q=Chicago` | Select a resolved location and timezone. |
| `POST /api/v1/journeys/` | Submit the two locations, UTC departure, pounds and spacing. Send the CSRF cookie and matching `X-CSRFToken`. A 201 response includes eligible and excluded routes. |
| `GET /api/v1/journeys/{id}/heatmap/` | Load the session's 49 forecast frames independently of its recommendation. |

The browser uses the server's recommendation. Missing data can make a route incomplete. The UI distinguishes an empty route set from a provider failure. A 404 also covers expired or inaccessible results. The 429 status indicates throttling. A 502 means an invalid upstream response and 503 indicates an unavailable provider or failed readiness check.

## Single EC2 release

The planned target is one Ubuntu LTS `t3.small` in Ohio (`us-east-2`) with 2 GiB RAM. Confirm storage, spending, DNS, TLS and [provider permissions](08-decisions-and-references.md) before provisioning. Install Docker Engine, Compose v2, curl and flock. Allow inbound HTTP and HTTPS. Restrict SSH to the operator's IP. Keep the database and Gunicorn private.

### Prepare the host

Copy only the [environment template](../.env.example) to the EC2 user's home directory. On EC2, create the private file and edit it locally. Set fresh secrets, a lowercase hostname in `DJANGO_ALLOWED_HOSTS`, an absolute `TLS_DIR` containing `fullchain.pem` and `privkey.pem`, and the authorized provider keys. Keep the TomTom key server-side and restrict the public MapTiler key to the hostname. Preserve the original database password across updates.

```sh
umask 077
export SPOTTER_ENV="$HOME/.config/spotter/production.env"
mkdir -p "$(dirname "$SPOTTER_ENV")"
cp -n .env.example "$SPOTTER_ENV"
chmod 600 "$SPOTTER_ENV"
```

### Release from the public GitHub repository

Use a trusted operator workstation with Bash, Git, GitHub CLI and OpenSSH. Configure `~/.ssh/config` for the operator account. Verify the EC2 host key fingerprint through an independent trusted channel and pin the key in `known_hosts`. The SSH user needs Docker access and the private environment file above.

```text
Host spotter-ec2
    HostName <public-hostname>
    User ubuntu
    IdentityFile ~/.ssh/spotter-deploy
    IdentitiesOnly yes
```

Review the exact `main` revision and limit repository write access to trusted operators. From the repository, dispatch [Verify Spotter release](../.github/workflows/deploy.yml). The workflow runs CI on GitHub-hosted infrastructure and prints the release command after CI passes.

```sh
gh workflow run deploy.yml --ref main
```

After CI passes, compare the SHA in the run summary with the reviewed checkout. Run the command on the workstation from that checkout. The script checks GitHub for a successful manual release run on `main` for the exact commit before opening SSH.

```sh
infrastructure/scripts/publish.sh "$(git rev-parse HEAD)"
```

The workstation sends a tracked source archive over SSH. EC2 extracts it into `~/spotter/releases/`, builds the two images sequentially and tags them with the commit SHA. The host locks the release, waits for PostgreSQL, runs Django deployment checks, backs up the database on updates, applies migrations and creates the shared throttle table. The script checks Nginx, the frontend script tag and the API over HTTPS before recording the active SHA.

On EC2, inspect the running release from its extracted directory with `SPOTTER_ENV` set as above.

```sh
cat "$HOME/.config/spotter/current-release"
docker compose --env-file "$SPOTTER_ENV" ps
docker compose --env-file "$SPOTTER_ENV" exec -T nginx nginx -t
```

Gunicorn uses two workers. Nginx redirects HTTP, enforces TLS and forwards the actual client IP. The API has a 64 KiB body limit and per-IP rate controls. Compose rotates container logs. Deployment checks report W005 and W021 because HSTS covers only the selected host without subdomain enforcement or preload.

**Local release drill** — On 30 December 2026, a loopback SSH server accepted the test archive. The first release and a subsequent upgrade served the frontend and returned `{"status":"ok"}`. An update with the frontend script removed failed as expected. The script restored both previous image tags and the health endpoint recovered. PostgreSQL backup listings passed. The GitHub-hosted run, actual EC2 capacity and public TLS remain unverified.

Verify the public certificate and health endpoint, then submit a real trip. Inspect the map, ETA, risk totals, exclusions, forecast controls and browser console. Confirm a second session cannot load the first session's heatmap, and that heatmap access ends after expiry. Follow the [production cache check](06-deployment-and-monorepo.md#production-forecast-cache-verification) and record the original retrieval timestamp, expiry and provider calls. Review disk space, provider quotas and error rates. After renewing certificates, reload Nginx using `docker compose --env-file "$SPOTTER_ENV" exec -T nginx nginx -s reload`.

## Backup and recovery

The release script saves update backups under `~/.config/spotter/backups/`. Use approved encrypted storage. Backups can contain session data, location data, unexpired snapshots and unexpired route-cache rows. Apply the permitted retention policy and keep a protected copy outside the instance. Monitor free disk space and retain the previous images and release directory for recovery.

If activation fails and Django confirmed no pending migrations, the script restarts the previous image pair using the current Compose file and repeats the checks. The workflow still reports failure. For a first release, changed schema, failed rollback or incompatible Compose change, inspect the running services and use the matching backup and release configuration for manual recovery.

For an additional manual backup, run the following from the extracted release.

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

- The current page retains the route while PostgreSQL holds derived summaries, the temporary forecast grid and a 10-minute normalized route cache. Snapshot geometry is not stored, and a refresh requires a new evaluation. The server checks expiry on reads and prunes expired journeys, weather samples and route samples on subsequent evaluations. Periodically run `python manage.py clearsessions` in the backend container.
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
