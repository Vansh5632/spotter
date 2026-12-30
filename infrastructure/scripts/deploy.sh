#!/bin/sh
set -eu

# Run from the repository root with an explicit production environment file.
compose() {
    docker compose -f docker-compose.yml --env-file "$SPOTTER_ENV" "$@"
}
SPOTTER_ENV=${1:?Provide the path to the production environment file}
compose config --quiet
compose build
compose up -d --wait db
compose run --rm --no-deps backend python manage.py check --deploy
compose run --rm --no-deps backend python manage.py migrate --noinput
compose run --rm --no-deps backend python manage.py createcachetable
compose up -d --wait --no-build
