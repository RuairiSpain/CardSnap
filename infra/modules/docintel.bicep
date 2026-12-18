// Azure AI Document Intelligence (prebuilt-read / prebuilt-layout), ADR-0007. Keys are disabled: the Function App
// uses its managed identity (Cognitive Services User).

@description('Account name (also used as the custom subdomain).')
param name string

@description('Azure region.')
param location string

@description('Resource tags.')
param tags object

@description('SKU: F0 (free, one per subscription and region) for dev, S0 for test/prod.')
@allowed([
  'F0'
  'S0'
])
param skuName string

@description('Log Analytics workspace resource id for diagnostics.')
param logAnalyticsWorkspaceId string

@description('Public network access; Disabled with enablePrivateNetworking (private endpoint, ADR-0026).')
@allowed([
  'Enabled'
  'Disabled'
])
param publicNetworkAccess string = 'Enabled'

resource account 'Microsoft.CognitiveServices/accounts@2024-10-01' = {
  name: name
  location: location
  tags: tags
  kind: 'FormRecognizer'
  sku: {
    name: skuName
  }
  properties: {
    customSubDomainName: name
    publicNetworkAccess: publicNetworkAccess
    // Keys disabled: Entra ID (managed identity) only, so there is no static secret to leak (ADR-0025).
    disableLocalAuth: true
    networkAcls: {
      defaultAction: publicNetworkAccess == 'Enabled' ? 'Allow' : 'Deny'
      ipRules: []
      virtualNetworkRules: []
    }
  }
}

resource diagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'to-log-analytics'
  scope: account
  properties: {
    workspaceId: logAnalyticsWorkspaceId
    logs: [
      {
        categoryGroup: 'audit'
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

output name string = account.name
output id string = account.id
output endpoint string = account.properties.endpoint
