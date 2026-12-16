#!/usr/bin/env bash
# Smoke test for a running stack. Needs curl and docker; reads ports from .env.
#
#   scripts/smoke_test.sh
#
# Overrides: API_URL, WEB_URL, COMPOSE (default "docker compose").
set -u
cd "$(dirname "$0")/.."

env_value() { [ -f .env ] && sed -n "s/^$1=//p" .env | tail -1; }
API_URL="${API_URL:-http://localhost:$(env_value API_PORT || true)}"
WEB_URL="${WEB_URL:-http://localhost:$(env_value WEB_PORT || true)}"
case "$API_URL" in *:) API_URL="${API_URL}8100" ;; esac
case "$WEB_URL" in *:) WEB_URL="${WEB_URL}3100" ;; esac
COMPOSE="${COMPOSE:-docker compose}"
EXPECT_VERSION="$(sed -n 's/^APP_VERSION = "\(.*\)"/\1/p' backend/app/core/config.py)"

PASS=0
FAIL=0
pass() { PASS=$((PASS + 1)); printf '  PASS %s\n' "$1"; }
fail() { FAIL=$((FAIL + 1)); printf '  FAIL %s\n' "$1"; [ -n "${2:-}" ] && printf '       %s\n' "$2"; }

json_check() {
  # $1 name, $2 url, $3 python expression over `d` that must be truthy
  local body
  if ! body="$(curl -fsS --max-time 30 "$2" 2>&1)"; then
    fail "$1" "$2 -> $body"
    return
  fi
  if printf '%s' "$body" | $COMPOSE exec -T api python -c \
      "import json,sys; d=json.load(sys.stdin); sys.exit(0 if ($3) else 1)" >/dev/null 2>&1; then
    pass "$1"
  else
    fail "$1" "$2 -> $(printf '%s' "$body" | head -c 300)"
  fi
}

echo "== Containers"
for service in postgres api worker frontend; do
  if [ -n "$($COMPOSE ps --status running -q "$service" 2>/dev/null)" ]; then
    pass "$service running"
  else
    fail "$service running"
  fi
done

echo "== API ($API_URL)"
json_check "healthz reports v$EXPECT_VERSION" "$API_URL/healthz" "d.get('version') == '$EXPECT_VERSION'"
json_check "jobs list" "$API_URL/jobs?limit=5" "isinstance(d, list)"
json_check "jobs count" "$API_URL/jobs/count" "'total' in d"
json_check "relevance sort and filters" \
  "$API_URL/jobs?limit=5&sort=relevance&location_category=confirmed_shanghai,confirmed_yangtze_delta&category=sports_brand,internet_platform&min_score=30" \
  "isinstance(d, list)"
json_check "source registry" "$API_URL/sources/official" "d['operational'] > 0 and d['total'] >= d['operational']"
json_check "location counts" "$API_URL/jobs/locations" "'countries' in d"
if curl -fsS --max-time 20 "$API_URL/rss/all.xml" | grep -q "<rss"; then pass "RSS feed"; else fail "RSS feed"; fi

echo "== Data"
json_check "jobs collected" "$API_URL/jobs/count" "d['total'] > 0"
json_check "no job outside mainland China" "$API_URL/jobs/count?location_category=excluded" "d['total'] == 0"

echo "== Dashboard ($WEB_URL)"
if curl -fsS --max-time 30 "$WEB_URL/" | grep -q "Sports"; then pass "page renders"; else fail "page renders"; fi
json_check "dashboard proxy reaches the API" "$WEB_URL/api/backend/healthz" "d.get('status') == 'ok' or 'version' in d"

echo "== Worker"
if $COMPOSE logs --since 6h worker 2>/dev/null | grep -q "collector_run source="; then
  pass "collectors ran in the last 6 hours"
else
  fail "collectors ran in the last 6 hours" "a fresh worker needs a few minutes for its first runs"
fi

echo
echo "passed=$PASS failed=$FAIL"
[ "$FAIL" -eq 0 ]
