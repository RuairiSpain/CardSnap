// Key Vault in RBAC mode. Holds STRIPE-SECRET-KEY, STRIPE-WEBHOOK-SECRET and WEBHOOK-SECRET-KEYS (created by ops /
// deploy.yml, never by Bicep, so redeployments never overwrite real values). The Function App reads them through Key Vault references.

@description('Key Vault name (3-24 chars).')
@minLength(3)
@maxLength(24)
param name string

@description('Azure region.')
param location string

@description('Resource tags.')
param tags object

@description('Enable purge protection (irreversible; prod only).')
param enablePurgeProtection bool

@description('Soft-delete retention in days (immutable after creation).')
@minValue(7)
@maxValue(90)
param softDeleteRetentionInDays int

@description('Log Analytics workspace resource id for diagnostics.')
param logAnalyticsWorkspaceId string

@description('Public network access. Disabled with enablePrivateNetworking (the Function App resolves Key Vault references through its VNet and a private endpoint, ADR-0026).')
@allowed([
  'Enabled'
  'Disabled'
])
param publicNetworkAccess string = 'Enabled'

resource vault 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: name
  location: location
  tags: tags
  properties: {
    tenantId: subscription().tenantId
    sku: {
      family: 'A'
      name: 'standard'
    }
    enableRbacAuthorization: true
    enableSoftDelete: true
    softDeleteRetentionInDays: softDeleteRetentionInDays
    // Purge protection can't be turned off once enabled, so leave it unset (not false) outside prod.
    enablePurgeProtection: enablePurgeProtection ? true : null
    // Without VNet integration, Key Vault references resolve over the public endpoint (App Service is not a "trusted
    // service" for the firewall bypass), so the network stays open; access is RBAC-only, soft-delete protected and
    // audited. enablePrivateNetworking closes the public endpoint (ADR-0026).
    publicNetworkAccess: publicNetworkAccess
    networkAcls: {
      defaultAction: publicNetworkAccess == 'Enabled' ? 'Allow' : 'Deny'
      bypass: 'AzureServices'
    }
  }
}

resource diagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'to-log-analytics'
  scope: vault
  properties: {
    workspaceId: logAnalyticsWorkspaceId
    logs: [
      {
        category: 'AuditEvent'
        enabled: true
      }
    ]
    metrics: [
      {
        category: 'AllMetrics'
        enabled: true
      }
    ]
  }
}

output name string = vault.name
output id string = vault.id
output uri string = vault.properties.vaultUri
