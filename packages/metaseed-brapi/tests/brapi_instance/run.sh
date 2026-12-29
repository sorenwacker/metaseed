#!/bin/bash
# Starts a throwaway BrAPI test server, runs the BrAPI plugin's tests against it
# (unit and live), and removes it again. Extra arguments go to pytest.
#   packages/metaseed-brapi/tests/brapi_instance/run.sh [pytest args]
# KEEP_BRAPI=1 leaves the server running afterwards.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/../../../.." && pwd)"
compose=(docker compose -f "$here/compose.yaml")

BRAPI_DB_PASSWORD="$(openssl rand -hex 16)"
export BRAPI_DB_PASSWORD
port="${BRAPI_LIVE_PORT:-8099}"

cleanup() {
    if [ "${KEEP_BRAPI:-0}" != "1" ]; then
        "${compose[@]}" down --volumes --remove-orphans >/dev/null 2>&1 || true
    fi
}
trap cleanup EXIT

"${compose[@]}" down --volumes --remove-orphans >/dev/null 2>&1 || true
"${compose[@]}" up --detach --wait --wait-timeout 600

cd "$root"
BRAPI_URL="http://127.0.0.1:$port/brapi/v2" \
    uv run python -m pytest packages/metaseed-brapi/tests -m "not selenium" -p no:randomly "$@"
