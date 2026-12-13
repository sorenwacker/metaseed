#!/bin/bash
# Starts SEEK's background workers once the schema is there; the image's own
# docker/start_workers.sh waits for MySQL instead.
. docker/shared_functions.sh
export PGPASSWORD="$POSTGRES_PASSWORD"
until psql -h db -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c 'SELECT 1 FROM users LIMIT 1' >/dev/null 2>&1; do sleep 2; done
setup_and_start_cron
bundle exec rake seek:workers:start
while [ ! -f log/production.log ]; do sleep 0.2; done
tail -f log/production.log
