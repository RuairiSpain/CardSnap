#!/usr/bin/env bash
# Writes the frontend runtime config (/config.json, ADR-0012) for one environment into a built SPA folder, and fills
# the CSP placeholders of staticwebapp.config.json with the exact origins of that environment (ARCHITECTURE §6):
#   https://<api-host>     origin of API_BASE_URL (Function App default hostname or custom domain; ADR-0013, no SWA
#                          linked backend)
#   https://<blob-host>    origin of BLOB_ENDPOINT (direct SAS PUT uploads and SAS image reads, ADR-0014)
#   https://<auth-host>    ENTRA_KNOWN_AUTHORITY (Entra External ID, <tenant>.ciamlogin.com or a custom URL domain)
#   <telemetry-origins>    App Insights IngestionEndpoint origin from APPINSIGHTS_CONNECTION_STRING, or nothing
# The deployment fails if a placeholder would stay in the file.
#
# Usage: generate-swa-config.sh <site-dir>
#
# Inputs (environment variables; CD maps them from GitHub Environment vars and Bicep outputs):
#   ENVIRONMENT_NAME              dev | test | prod           (required)
#   API_BASE_URL                  Bicep output apiBaseUrl     (required)
#   BLOB_ENDPOINT                 Bicep output storageBlobEndpoint, https://<account>.blob.core.windows.net/ (required)
#   AUTH_MODE                     entra (default) | dev
#   ENTRA_CLIENT_ID               SPA app registration client id
#   ENTRA_AUTHORITY               https://<tenant>.ciamlogin.com/<tenant-id>
#   ENTRA_KNOWN_AUTHORITY         <tenant>.ciamlogin.com
#   ENTRA_API_SCOPE               api://<api-client-id>/access_as_user
#   APPINSIGHTS_CONNECTION_STRING optional
set -euo pipefail

site_dir="${1:?usage: generate-swa-config.sh <site-dir>}"
[[ -d "$site_dir" ]] || { echo "Site directory not found: $site_dir" >&2; exit 2; }

: "${ENVIRONMENT_NAME:?ENVIRONMENT_NAME is required}"
: "${API_BASE_URL:?API_BASE_URL is required}"
: "${BLOB_ENDPOINT:?BLOB_ENDPOINT is required}"
auth_mode="${AUTH_MODE:-entra}"
api_base_url="${API_BASE_URL%/}"

if [[ "$auth_mode" != "entra" && "$auth_mode" != "dev" ]]; then
  echo "AUTH_MODE must be 'entra' or 'dev' (got '$auth_mode')" >&2
  exit 2
fi
if [[ "$auth_mode" == "dev" && "$ENVIRONMENT_NAME" =~ ^(dev|test|prod)$ ]]; then
  echo "AUTH_MODE=dev is not allowed in Azure environments (ADR-0006)" >&2
  exit 2
fi

if [[ "$auth_mode" == "entra" ]]; then
  missing=()
  for var in ENTRA_CLIENT_ID ENTRA_AUTHORITY ENTRA_KNOWN_AUTHORITY ENTRA_API_SCOPE; do
    [[ -n "$(printenv "$var" || true)" ]] || missing+=("$var")
  done
  if (( ${#missing[@]} > 0 )); then
    if [[ "$ENVIRONMENT_NAME" == "prod" ]]; then
      echo "::error::Missing GitHub Environment vars for prod config.json: ${missing[*]}"
      exit 1
    fi
    echo "::warning::config.json for ${ENVIRONMENT_NAME} is missing: ${missing[*]} (sign-in will not work)"
  fi
fi

jq -n \
  --arg apiBaseUrl "$api_base_url" \
  --arg authMode "$auth_mode" \
  --arg entraClientId "${ENTRA_CLIENT_ID:-}" \
  --arg entraAuthority "${ENTRA_AUTHORITY:-}" \
  --arg entraKnownAuthority "${ENTRA_KNOWN_AUTHORITY:-}" \
  --arg entraApiScope "${ENTRA_API_SCOPE:-}" \
  --arg appInsightsConnectionString "${APPINSIGHTS_CONNECTION_STRING:-}" \
  --arg environment "$ENVIRONMENT_NAME" \
  '{apiBaseUrl: $apiBaseUrl, authMode: $authMode, entraClientId: $entraClientId, entraAuthority: $entraAuthority,
    entraKnownAuthority: $entraKnownAuthority, entraApiScope: $entraApiScope,
    appInsightsConnectionString: $appInsightsConnectionString, environment: $environment}' \
  > "${site_dir}/config.json"
echo "Wrote ${site_dir}/config.json:"
jq 'del(.appInsightsConnectionString)' "${site_dir}/config.json"

origin_of() { printf '%s' "$1" | sed -E 's#^(https://[^/?#]+).*#\1#'; }

swa_config="${site_dir}/staticwebapp.config.json"
if [[ -f "$swa_config" ]]; then
  api_origin="$(origin_of "$api_base_url")"
  blob_origin="$(origin_of "$BLOB_ENDPOINT")"
  auth_host="${ENTRA_KNOWN_AUTHORITY:-}"
  auth_host="${auth_host#https://}"
  auth_host="${auth_host%%/*}"
  # Without a known authority (dev mode or a non-prod environment missing its vars) fall back to the CIAM wildcard.
  auth_origin="https://${auth_host:-*.ciamlogin.com}"
  telemetry=""
  ingestion="$(printf '%s' "${APPINSIGHTS_CONNECTION_STRING:-}" | tr ';' '\n' | sed -n 's/^IngestionEndpoint=//p' | head -n 1)"
  if [[ -n "$ingestion" ]]; then
    telemetry=" $(origin_of "$ingestion")"
  fi
  for origin in "$api_origin" "$blob_origin" "$auth_origin"; do
    if [[ ! "$origin" =~ ^https://[A-Za-z0-9.*:-]+$ ]]; then
      echo "Refusing to write an invalid CSP origin: '${origin}'" >&2
      exit 2
    fi
  done
  sed -i \
    -e "s#https://<api-host>#${api_origin}#g" \
    -e "s#https://<blob-host>#${blob_origin}#g" \
    -e "s#https://<auth-host>#${auth_origin}#g" \
    -e "s#<telemetry-origins>#${telemetry}#g" \
    "$swa_config"
  if grep -qE '<(api|blob|auth)-host>|<telemetry-origins>' "$swa_config"; then
    echo "CSP placeholders left in ${swa_config}" >&2
    exit 1
  fi
  # ADR-0025: scripts may never be inline or eval'd, and the hardening headers must be present.
  csp="$(jq -r '.globalHeaders["Content-Security-Policy"] // ""' "$swa_config")"
  script_src="$(printf '%s' "$csp" | tr ';' '\n' | grep -E '^\s*script-src ' || true)"
  if [[ -z "$script_src" || "$script_src" == *"'unsafe-inline'"* || "$script_src" == *"'unsafe-eval'"* || "$csp" == *"'unsafe-eval'"* ]]; then
    echo "CSP must have a script-src without 'unsafe-inline'/'unsafe-eval': ${csp}" >&2
    exit 1
  fi
  for header in Strict-Transport-Security X-Frame-Options X-Content-Type-Options Referrer-Policy Permissions-Policy; do
    if [[ -z "$(jq -r --arg h "$header" '.globalHeaders[$h] // ""' "$swa_config")" ]]; then
      echo "Missing security header ${header} in ${swa_config}" >&2
      exit 1
    fi
  done
  echo "CSP: $(jq -r '.globalHeaders["Content-Security-Policy"]' "$swa_config")"
fi
