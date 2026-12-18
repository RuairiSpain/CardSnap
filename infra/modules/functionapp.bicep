// Function App on Flex Consumption (ADR-0002): Linux, Python 3.12, 2048 MB instances (OpenCV), system-assigned
// managed identity, identity-based AzureWebJobsStorage and identity-based deployment storage.
// Flex manages the runtime through functionAppConfig, so FUNCTIONS_EXTENSION_VERSION / FUNCTIONS_WORKER_RUNTIME
// must NOT be set (the platform rejects them).
// Platform CORS is deliberately left empty: FastAPI's CORSMiddleware owns CORS (ADR-0013).

@description('Function App name.')
param name string

@description('Flex Consumption plan name.')
param planName string

@description('Azure region.')
param location string

@description('Resource tags.')
param tags object

@description('Storage account used for AzureWebJobsStorage (identity-based).')
param storageAccountName string

@description('Blob container URL holding the deployment package.')
param deploymentContainerUrl string

@description('Application Insights connection string.')
param appInsightsConnectionString string

@description('Maximum instance count per function group.')
@minValue(1)
@maxValue(1000)
param maximumInstanceCount int

@description('Instance memory in MB (2048 needed for OpenCV).')
@allowed([
  512
  2048
  4096
])
param instanceMemoryMB int = 2048

@description('Always-ready instances for the HTTP function group (0 = scale to zero).')
@minValue(0)
param alwaysReadyHttpInstances int = 0

@description('Python version.')
param pythonVersion string = '3.12'

@description('Application settings (ARCHITECTURE §3) as a flat object of strings.')
param appSettings object

@description('Public API base URL; empty = https://<default hostname>.')
param publicApiBaseUrl string = ''

@description('Log Analytics workspace resource id for diagnostics.')
param logAnalyticsWorkspaceId string

@description('Subnet for VNet integration (delegated to Microsoft.App/environments); empty = no VNet (ADR-0026).')
param virtualNetworkSubnetId string = ''

var runtimeSettings = {
  AzureWebJobsStorage__accountName: storageAccountName
  APPLICATIONINSIGHTS_CONNECTION_STRING: appInsightsConnectionString
}

var alwaysReady = [
  for instances in (alwaysReadyHttpInstances > 0 ? [alwaysReadyHttpInstances] : []): {
    name: 'http'
    instanceCount: instances
  }
]

resource plan 'Microsoft.Web/serverfarms@2024-04-01' = {
  name: planName
  location: location
  tags: tags
  kind: 'functionapp'
  sku: {
    name: 'FC1'
    tier: 'FlexConsumption'
  }
  properties: {
    reserved: true
  }
}

resource site 'Microsoft.Web/sites@2024-04-01' = {
  name: name
  location: location
  tags: tags
  kind: 'functionapp,linux'
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    // The API must stay internet-facing (browsers call it); authentication is the app's Entra JWT validation.
    // App Service Authentication ("Easy Auth") is not used: it would duplicate the JWT checks and break CORS
    // preflights (docs/SECURITY.md). Client certificates are not required (public SPA clients cannot hold them).
    publicNetworkAccess: 'Enabled'
    clientCertEnabled: false
    // Flex Consumption routes all outbound traffic through the integrated VNet (private endpoints + DNS zones).
    virtualNetworkSubnetId: empty(virtualNetworkSubnetId) ? null : virtualNetworkSubnetId
    siteConfig: {
      minTlsVersion: '1.2'
      scmMinTlsVersion: '1.2'
      ftpsState: 'Disabled'
      remoteDebuggingEnabled: false
      http20Enabled: true
      appSettings: [
        for setting in items(runtimeSettings): {
          name: setting.key
          value: setting.value
        }
      ]
    }
    functionAppConfig: {
      deployment: {
        storage: {
          type: 'blobContainer'
          value: deploymentContainerUrl
          authentication: {
            type: 'SystemAssignedIdentity'
          }
        }
      }
      scaleAndConcurrency: {
        maximumInstanceCount: maximumInstanceCount
        instanceMemoryMB: instanceMemoryMB
        alwaysReady: alwaysReady
      }
      runtime: {
        name: 'python'
        version: pythonVersion
      }
    }
  }
}

// No FTP/SCM basic-auth publishing: CD deploys with the OIDC service principal (Azure/functions-action + az login).
resource ftpPublishing 'Microsoft.Web/sites/basicPublishingCredentialsPolicies@2024-04-01' = {
  parent: site
  name: 'ftp'
  properties: {
    allow: false
  }
}

resource scmPublishing 'Microsoft.Web/sites/basicPublishingCredentialsPolicies@2024-04-01' = {
  parent: site
  name: 'scm'
  properties: {
    allow: false
  }
}

// The full settings set is applied after the site exists so PUBLIC_API_BASE_URL can use the real hostname.
resource siteAppSettings 'Microsoft.Web/sites/config@2024-04-01' = {
  parent: site
  name: 'appsettings'
  properties: union(appSettings, runtimeSettings, {
    PUBLIC_API_BASE_URL: empty(publicApiBaseUrl) ? 'https://${site.properties.defaultHostName}' : publicApiBaseUrl
  })
}

resource diagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'to-log-analytics'
  scope: site
  properties: {
    workspaceId: logAnalyticsWorkspaceId
    logs: [
      {
        category: 'FunctionAppLogs'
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

output name string = site.name
output id string = site.id
output principalId string = site.identity.principalId
output defaultHostname string = site.properties.defaultHostName
