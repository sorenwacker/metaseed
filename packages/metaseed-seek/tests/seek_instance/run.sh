#!/bin/bash
# Starts a throwaway SEEK, prepares it, runs the SEEK plugin's tests against it
# (unit and live), and removes it again. Extra arguments go to pytest.
#   packages/metaseed-seek/tests/seek_instance/run.sh [pytest args]
# KEEP_SEEK=1 leaves the instance running afterwards. SEEK_LIVE_TESTS names
# other tests to run against it, with their own markers, such as the SEEK
# tutorial's walk: SEEK_LIVE_TESTS="-m selenium tests/test_ui/...".
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/../../../.." && pwd)"
compose=(docker compose -f "$here/compose.yaml")

SEEK_DB_PASSWORD="$(openssl rand -hex 16)"
SEEK_ADMIN_PASSWORD="$(openssl rand -hex 16)"
export SEEK_DB_PASSWORD SEEK_ADMIN_PASSWORD
port="${SEEK_LIVE_PORT:-3344}"

cleanup() {
    if [ "${KEEP_SEEK:-0}" != "1" ]; then
        "${compose[@]}" down --volumes --remove-orphans >/dev/null 2>&1 || true
    fi
}
trap cleanup EXIT

"${compose[@]}" down --volumes --remove-orphans >/dev/null 2>&1 || true
"${compose[@]}" up --detach --wait --wait-timeout 1200
token="$("${compose[@]}" exec -T -e SEEK_ADMIN_PASSWORD seek \
    bundle exec rails runner /seek/live/bootstrap.rb | sed -n 's/^SEEK_API_KEY=//p')"
test -n "$token"

cd "$root"
SEEK_URL="http://127.0.0.1:$port" SEEK_API_KEY="$token" \
SEEK_AUTH="admin:$SEEK_ADMIN_PASSWORD" \
    uv run python -m pytest ${SEEK_LIVE_TESTS:-packages/metaseed-seek/tests -m "not selenium"} -p no:randomly "$@"
