#!/usr/bin/env bash
# One-time bootstrap per environment (IMPLEMENTATION_PLAN OPS-02). Idempotent; safe to re-run.
#
# Creates, for each environment (default: dev test prod):
#   - resource group rg-cardsnap-<env> (swedencentral)
#   - Entra app registration + service principal "gh-cardsnap-deploy-<env>" used by GitHub Actions via OIDC,
#     with a federated credential for subject repo:<owner>/<repo>:environment:<env>
#   - role assignments on the resource group: Contributor + User Access Administrator (for Bicep RBAC assignments)
#   - Entra security group "sg-cardsnap-sql-admins-<env>" (SQL admin, ADR-0017) containing the deploy SP
#   - GitHub Environment <env> and its Azure variables (when the gh CLI is authenticated and SET_GH_VARS=true)
# It also registers the resource providers used by main.bicep.
#
# Prerequisites: `az login` as a subscription Owner who can create app registrations and groups
# (Application Administrator + Groups Administrator, or equivalent); optionally `gh auth login`.
#
# Usage: bash infra/scripts/bootstrap.sh <github-owner>/<repo> [env ...]
#   LOCATION=swedencentral  SET_GH_VARS=true  ALSO_ADD_USER_OBJECT_ID=<your object id, optional SQL admin member>
set -euo pipefail

repo="${1:?usage: bootstrap.sh <github-owner>/<repo> [env ...]}"
shift
envs=("$@")
if [[ ${#envs[@]} -eq 0 ]]; then envs=(dev test prod); fi
location="${LOCATION:-swedencentral}"
set_gh_vars="${SET_GH_VARS:-true}"

subscription_id="$(az account show --query id -o tsv)"
tenant_id="$(az account show --query tenantId -o tsv)"
echo "Subscription ${subscription_id} / tenant ${tenant_id} / repo ${repo}"

for ns in Microsoft.Web Microsoft.Sql Microsoft.Storage Microsoft.KeyVault Microsoft.CognitiveServices Microsoft.Network \
          Microsoft.Communication Microsoft.Insights Microsoft.OperationalInsights Microsoft.Consumption \
          Microsoft.ManagedIdentity; do
  az provider register --namespace "$ns" --wait -o none
done

ensure_role() {
  local assignee="$1" role="$2" scope="$3"
  if [[ -z "$(az role assignment list --assignee "$assignee" --role "$role" --scope "$scope" --query '[0].id' -o tsv)" ]]; then
    az role assignment create --assignee-object-id "$assignee" --assignee-principal-type ServicePrincipal \
      --role "$role" --scope "$scope" -o none
  fi
}

for env in "${envs[@]}"; do
  echo "=== ${env}"
  rg="rg-cardsnap-${env}"
  az group create --name "$rg" --location "$location" --tags app=cardsnap "env=${env}" -o none
  rg_id="$(az group show --name "$rg" --query id -o tsv)"

  app_name="gh-cardsnap-deploy-${env}"
  app_id="$(az ad app list --display-name "$app_name" --query '[0].appId' -o tsv)"
  if [[ -z "$app_id" ]]; then
    app_id="$(az ad app create --display-name "$app_name" --sign-in-audience AzureADMyOrg --query appId -o tsv)"
  fi
  sp_id="$(az ad sp show --id "$app_id" --query id -o tsv 2>/dev/null || true)"
  if [[ -z "$sp_id" ]]; then
    sp_id="$(az ad sp create --id "$app_id" --query id -o tsv)"
    sleep 20 # let the new service principal replicate before assigning roles
  fi

  fic_name="github-environment-${env}"
  if [[ -z "$(az ad app federated-credential list --id "$app_id" --query "[?name=='${fic_name}'].name" -o tsv)" ]]; then
    az ad app federated-credential create --id "$app_id" -o none --parameters "{
      \"name\": \"${fic_name}\",
      \"issuer\": \"https://token.actions.githubusercontent.com\",
      \"subject\": \"repo:${repo}:environment:${env}\",
      \"audiences\": [\"api://AzureADTokenExchange\"],
      \"description\": \"GitHub Actions deployments to the ${env} environment\"
    }"
  fi

  ensure_role "$sp_id" "Contributor" "$rg_id"
  ensure_role "$sp_id" "User Access Administrator" "$rg_id"

  group_name="sg-cardsnap-sql-admins-${env}"
  group_id="$(az ad group list --display-name "$group_name" --query '[0].id' -o tsv)"
  if [[ -z "$group_id" ]]; then
    group_id="$(az ad group create --display-name "$group_name" --mail-nickname "sg-cardsnap-sql-admins-${env}" \
      --description "Azure SQL Entra admin for CardSnap ${env}" --query id -o tsv)"
  fi
  for member in "$sp_id" ${ALSO_ADD_USER_OBJECT_ID:-}; do
    if [[ "$(az ad group member check --group "$group_id" --member-id "$member" --query value -o tsv)" != "true" ]]; then
      az ad group member add --group "$group_id" --member-id "$member"
    fi
  done

  echo "GitHub Environment '${env}' variables:"
  gh_vars=(
    "AZURE_CLIENT_ID=${app_id}"
    "AZURE_TENANT_ID=${tenant_id}"
    "AZURE_SUBSCRIPTION_ID=${subscription_id}"
    "AZURE_RESOURCE_GROUP=${rg}"
    "SQL_ADMIN_GROUP_OBJECT_ID=${group_id}"
    "SQL_ADMIN_GROUP_NAME=${group_name}"
  )
  for pair in "${gh_vars[@]}"; do echo "  ${pair}"; done

  if [[ "$set_gh_vars" == "true" ]] && command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then
    gh api --method PUT "repos/${repo}/environments/${env}" --silent
    for pair in "${gh_vars[@]}"; do
      gh variable set "${pair%%=*}" --env "$env" --repo "$repo" --body "${pair#*=}"
    done
    echo "  (written to GitHub Environment ${env})"
  fi
done

cat <<'NEXT'

Next steps (see infra/README.md):
  - Set the remaining GitHub Environment vars: AUTH_ISSUER, AUTH_AUDIENCE, AUTH_JWKS_URL, ENTRA_CLIENT_ID,
    ENTRA_AUTHORITY, ENTRA_KNOWN_AUTHORITY, ENTRA_API_SCOPE, ALERT_EMAILS (and optional API_BASE_URL, APP_BASE_URL).
  - Add required reviewers to the 'test' and 'prod' environments and restrict 'prod' to the main branch.
  - After the first deployment, create the Key Vault secrets STRIPE-SECRET-KEY and STRIPE-WEBHOOK-SECRET.
NEXT
