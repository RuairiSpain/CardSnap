#!/usr/bin/env bash
# Post-deployment smoke tests (IMPLEMENTATION_PLAN §2.4 step 6).
#
# Usage: smoke-test.sh <api-base-url> <app-url> <environment> [--placeholder]
#   --placeholder  the placeholder backend is deployed: skip /meta/plans (it has no real routes yet)
set -euo pipefail

api="${1:?usage: smoke-test.sh <api-base-url> <app-url> <environment> [--placeholder]}"
app="${2:?missing app url}"
environment="${3:?missing environment}"
placeholder="${4:-}"
api="${api%/}"
app="${app%/}"

# get_with_retries <url> <attempts> <delay-seconds> -> prints body, fails after the last attempt
get_with_retries() {
  local url="$1" attempts="$2" delay="$3" i body
  for ((i = 1; i <= attempts; i++)); do
    if body="$(curl -fsS --max-time 30 "$url")"; then
      printf '%s' "$body"
      return 0
    fi
    echo "GET ${url} failed (attempt ${i}/${attempts}); retrying in ${delay}s" >&2
    sleep "$delay"
  done
  echo "::error::GET ${url} failed after ${attempts} attempts" >&2
  return 1
}

echo "== API liveness"
get_with_retries "${api}/api/v1/health" 10 10 | jq .

# A serverless database that was auto-paused needs about a minute to resume (ADR-0004).
echo "== API readiness"
get_with_retries "${api}/api/v1/health/ready" 12 15 | jq -e '.status == "ok"' >/dev/null
echo "ready"

echo "== Frontend runtime config"
get_with_retries "${app}/config.json" 10 10 | jq -e --arg env "$environment" '.environment == $env' >/dev/null
echo "config.json OK"

if [[ "$placeholder" != "--placeholder" ]]; then
  echo "== Meta plans"
  plans="$(get_with_retries "${api}/api/v1/meta/plans" 5 10 | jq '.items | length')"
  if [[ "$plans" != "5" ]]; then
    echo "::error::/api/v1/meta/plans returned ${plans} plans, expected 5" >&2
    exit 1
  fi
  echo "5 plans"
fi

echo "Smoke tests passed for ${environment}"
