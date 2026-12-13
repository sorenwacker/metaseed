#!/bin/bash
# Loads SEEK's schema into the empty database, then hands over to the image's
# own entrypoint. MYSQL_DATABASE is unset, so its MySQL setup is skipped.
set -e
export PGPASSWORD="$POSTGRES_PASSWORD"
until pg_isready -q -h db -U "$POSTGRES_USER" -d "$POSTGRES_DB"; do sleep 2; done
if ! psql -h db -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c 'SELECT 1 FROM users LIMIT 1' >/dev/null 2>&1; then
    bundle exec rake db:setup
fi
exec docker/entrypoint.sh
