// Azure OpenAI account + vision model deployment (ADR-0007, ADR-0020). Keys are disabled: the Function App uses its
// managed identity (Cognitive Services OpenAI User).

@description('Account name (also used as the custom subdomain).')
param name string

@description('Azure region.')
param location string

@description('Resource tags.')
param tags object

@description('Deployment name the backend calls (AZURE_OPENAI_DEPLOYMENT).')
param deploymentName string

@description('Model name.')
param modelName string

@description('Model version.')
param modelVersion string

@description('Deployment SKU (DataZoneStandard keeps processing in the EU data zone).')
@allowed([
  'DataZoneStandard'
  'GlobalStandard'
  'Standard'
])
param skuName string

@description('Capacity in 1K tokens-per-minute units.')
@minValue(1)
param capacity int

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
  kind: 'OpenAI'
  sku: {
    name: 'S0'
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

resource modelDeployment 'Microsoft.CognitiveServices/accounts/deployments@2024-10-01' = {
  parent: account
  name: deploymentName
  sku: {
    name: skuName
    capacity: capacity
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: modelName
      version: modelVersion
    }
    versionUpgradeOption: 'OnceCurrentVersionExpired'
    raiPolicyName: 'Microsoft.DefaultV2'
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
output deploymentName string = modelDeployment.name
