#!/bin/sh
set -eu

# Run from the extracted release with an explicit production environment file.
umask 077
SPOTTER_ENV=${1:?Provide the path to the production environment file}
export SPOTTER_RELEASE=${2:-local}
state=$(dirname "$SPOTTER_ENV")
exec 9>"$state/deploy.lock"
flock -n 9 || { echo "Another release is running." >&2; exit 1; }

compose() {
    docker compose -f docker-compose.yml --env-file "$SPOTTER_ENV" "$@"
}

activate() {
    compose up -d --wait --wait-timeout 120 --no-build || return 1
    compose exec -T nginx nginx -t || return 1
    host=$(compose exec -T backend printenv DJANGO_ALLOWED_HOSTS) || return 1
    binding=$(compose port nginx 443) || return 1
    port=${binding##*:}
    url="https://$host:$port"
    curl --silent --show-error --fail --max-time 15 --resolve "$host:$port:127.0.0.1" "$url/" |
        grep -q '<script' || return 1
    curl --silent --show-error --fail --max-time 15 --resolve "$host:$port:127.0.0.1" "$url/api/v1/health/" |
        grep -q '"status":"ok"'
}

previous=
if [ -f "$state/current-release" ]; then
    previous=$(cat "$state/current-release")
fi
compose config --quiet
# Keep the Python and Node builds from competing for the t3.small's 2 GiB.
compose build backend
compose build nginx
compose up -d --wait db
compose run --rm --no-deps backend python manage.py check --deploy
if [ -n "$previous" ]; then
    infrastructure/scripts/backup.sh "$SPOTTER_ENV" "$state/backups"
fi
can_rollback=no
if [ -n "$previous" ] && [ "$previous" != "$SPOTTER_RELEASE" ] &&
    compose run --rm --no-deps backend python manage.py migrate --check; then
    can_rollback=yes
fi
compose run --rm --no-deps backend python manage.py migrate --noinput
compose run --rm --no-deps backend python manage.py createcachetable
if ! activate; then
    echo "Release $SPOTTER_RELEASE failed its health checks." >&2
    if [ "$can_rollback" = yes ]; then
        echo "Restoring $previous" >&2
        SPOTTER_RELEASE=$previous
        activate || { echo "Rollback failed. Manual recovery required." >&2; exit 1; }
        echo "Previous release restored." >&2
    else
        echo "Manual recovery required. Check migration compatibility before restoring." >&2
    fi
    exit 1
fi
printf '%s\n' "$SPOTTER_RELEASE" > "$state/current-release.tmp"
mv "$state/current-release.tmp" "$state/current-release"
echo "Healthy release $SPOTTER_RELEASE"
