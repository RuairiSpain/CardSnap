#!/usr/bin/env bash
# Creates the contained database user for the Function App managed identity and grants db_datareader/db_datawriter
# by running sql-grant-mi.sql (idempotent). Requires an Azure CLI session whose identity is in the SQL admin group,
# and network access to the server (CD adds a temporary firewall rule for the runner IP).
#
# Usage: sql-grant-mi.sh <sql-server-fqdn> <database> <function-app-name> [function-app-resource-id]
set -euo pipefail

if [[ $# -lt 3 ]]; then
  sed -n '2,7p' "$0" >&2
  exit 2
fi

server="$1"
database="$2"
func_name="$3"
func_id="${4:-}"
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# The client id of a system-assigned identity isn't on the site resource, but ARM exposes it on the
# Microsoft.ManagedIdentity/identities/default extension resource. Using it avoids a Microsoft Graph lookup.
client_id=""
if [[ -n "$func_id" ]]; then
  for api in 2024-11-30 2023-01-31; do
    client_id="$(az rest --method get \
      --url "${func_id}/providers/Microsoft.ManagedIdentity/identities/default?api-version=${api}" \
      --query properties.clientId -o tsv 2>/dev/null || true)"
    [[ -n "$client_id" ]] && break
  done
fi
if [[ -z "$client_id" ]]; then
  echo "::warning::Could not resolve the managed identity client id; falling back to FROM EXTERNAL PROVIDER" \
       "(the SQL server identity needs the Entra 'Directory Readers' role)."
  client_id="none"
fi

bash "${script_dir}/sql-run.sh" -S "$server" -d "$database" \
  -i "${script_dir}/sql-grant-mi.sql" \
  -v "FUNC_MI_NAME=${func_name}" \
  -v "FUNC_MI_CLIENT_ID=${client_id}" \
  --retries 3 --delay 20
