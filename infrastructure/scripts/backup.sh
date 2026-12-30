#!/bin/sh
set -eu
umask 077
env_file=${1:?Provide the production environment file}
directory=${2:?Provide a private backup directory}
mkdir -p "$directory"
archive=$(mktemp "$directory/spotter-XXXXXX")
docker compose -f docker-compose.yml --env-file "$env_file" exec -T db sh -c \
    'pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB"' > "$archive"
docker compose -f docker-compose.yml --env-file "$env_file" exec -T db pg_restore --list < "$archive" >/dev/null
printf '%s\n' "$archive"
