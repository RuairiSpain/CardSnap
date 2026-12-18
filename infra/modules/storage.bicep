// Storage account for scans/templates blobs, job queues, the Functions host and the Flex deployment package
// (ARCHITECTURE §8, ADR-0014, ADR-0015).

@description('Storage account name (3-24 lowercase alphanumerics).')
@minLength(3)
@maxLength(24)
param name string

@description('Azure region.')
param location string

@description('Resource tags.')
param tags object

@description('Storage SKU (Standard_LRS for dev/test, Standard_ZRS for prod).')
@allowed([
  'Standard_LRS'
  'Standard_ZRS'
  'Standard_GRS'
  'Standard_GZRS'
])
param skuName string

@description('Allow shared key (account key / SAS signed with keys). False in test/prod: everything uses Entra ID.')
param allowSharedKeyAccess bool

@description('Origins allowed to PUT/GET blobs directly with SAS URLs (the SWA origin, plus localhost in dev).')
param corsAllowedOrigins array

@description('Container for scan images and extraction JSON.')
param scansContainerName string

@description('Container for template reference images.')
param templatesContainerName string

@description('Container holding the Flex Consumption deployment package.')
param deploymentContainerName string

@description('Queue names to create (job queues and their poison queues).')
param queueNames array

@description('Lifecycle safety net: delete blobs in the scans container older than this many days (ADR-0015).')
@minValue(1)
param scanBlobRetentionDays int

@description('Blob soft-delete retention in days.')
@minValue(1)
@maxValue(365)
param blobSoftDeleteDays int = 7

@description('Log Analytics workspace resource id for diagnostics.')
param logAnalyticsWorkspaceId string

@description('Microsoft Defender for Storage (activity monitoring + malware scanning of uploads). ~USD 10/account/month + USD 0.15/GB scanned.')
param enableDefender bool = false

@description('Monthly cap (GB) for Defender malware scanning on upload.')
param defenderMalwareScanCapGb int = 50

@description('Days previous blob versions are kept. Short on purpose: the API overwrites each upload with a metadata-stripped copy (ADR-0025) and the original must not linger as a version.')
@minValue(1)
param previousVersionRetentionDays int = 1

var corsRules = [
  for origin in (empty(corsAllowedOrigins) ? [] : [corsAllowedOrigins]): {
    allowedOrigins: origin
    allowedMethods: [
      'GET'
      'HEAD'
      'PUT'
      'OPTIONS'
    ]
    // The SPA sends the upload ticket headers (x-ms-blob-type, Content-Type); the SDK-less PUT adds nothing else.
    allowedHeaders: [
      'content-type'
      'x-ms-*'
    ]
    exposedHeaders: [
      'x-ms-request-id'
      'etag'
    ]
    maxAgeInSeconds: 3600
  }
]

resource account 'Microsoft.Storage/storageAccounts@2023-05-01' = {
  name: name
  location: location
  tags: tags
  kind: 'StorageV2'
  sku: {
    name: skuName
  }
  properties: {
    accessTier: 'Hot'
    minimumTlsVersion: 'TLS1_2'
    supportsHttpsTrafficOnly: true
    allowBlobPublicAccess: false
    allowSharedKeyAccess: allowSharedKeyAccess
    allowCrossTenantReplication: false
    defaultToOAuthAuthentication: true
    // Public endpoint required: browsers PUT/GET blobs directly with user-delegation SAS (ADR-0014). Access is
    // Entra/SAS-only (no shared keys, no anonymous containers, TLS 1.2+, https only). With enablePrivateNetworking the
    // Function App reaches blob/queue/table through private endpoints, but the account stays reachable for browsers
    // (ADR-0026); proxying uploads through the API would be needed to close it completely.
    publicNetworkAccess: 'Enabled'
    networkAcls: {
      defaultAction: 'Allow'
      bypass: 'AzureServices'
    }
  }
}

resource blobService 'Microsoft.Storage/storageAccounts/blobServices@2023-05-01' = {
  parent: account
  name: 'default'
  properties: {
    cors: {
      corsRules: corsRules
    }
    isVersioningEnabled: true
    deleteRetentionPolicy: {
      enabled: true
      days: blobSoftDeleteDays
    }
    containerDeleteRetentionPolicy: {
      enabled: true
      days: blobSoftDeleteDays
    }
  }
}

resource containers 'Microsoft.Storage/storageAccounts/blobServices/containers@2023-05-01' = [
  for containerName in [scansContainerName, templatesContainerName, deploymentContainerName]: {
    parent: blobService
    name: containerName
    properties: {
      publicAccess: 'None'
    }
  }
]

resource queueService 'Microsoft.Storage/storageAccounts/queueServices@2023-05-01' = {
  parent: account
  name: 'default'
  properties: {}
}

resource queues 'Microsoft.Storage/storageAccounts/queueServices/queues@2023-05-01' = [
  for queueName in queueNames: {
    parent: queueService
    name: queueName
    properties: {}
  }
]

resource lifecycle 'Microsoft.Storage/storageAccounts/managementPolicies@2023-05-01' = {
  parent: account
  name: 'default'
  properties: {
    policy: {
      rules: [
        {
          // Versioning protects against accidental overwrites/deletes, but personal data must still disappear on
          // schedule (retention sweep, GDPR erase, EXIF-strip overwrite), so previous versions expire quickly.
          name: 'expire-previous-versions'
          enabled: true
          type: 'Lifecycle'
          definition: {
            filters: {
              blobTypes: [
                'blockBlob'
              ]
            }
            actions: {
              version: {
                delete: {
                  daysAfterCreationGreaterThan: previousVersionRetentionDays
                }
              }
            }
          }
        }
        {
          name: 'delete-old-scans-safety-net'
          enabled: true
          type: 'Lifecycle'
          definition: {
            filters: {
              blobTypes: [
                'blockBlob'
              ]
              prefixMatch: [
                '${scansContainerName}/'
              ]
            }
            actions: {
              baseBlob: {
                delete: {
                  daysAfterCreationGreaterThan: scanBlobRetentionDays
                }
              }
            }
          }
        }
      ]
    }
  }
}

resource defender 'Microsoft.Security/defenderForStorageSettings@2022-12-01-preview' = if (enableDefender) {
  name: 'current'
  scope: account
  properties: {
    isEnabled: true
    overrideSubscriptionLevelSettings: true
    malwareScanning: {
      onUpload: {
        isEnabled: true
        capGBPerMonth: defenderMalwareScanCapGb
      }
    }
    sensitiveDataDiscovery: {
      isEnabled: false
    }
  }
}

resource accountDiagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'to-log-analytics'
  scope: account
  properties: {
    workspaceId: logAnalyticsWorkspaceId
    metrics: [
      {
        category: 'Transaction'
        enabled: true
      }
    ]
  }
}

// Writes/deletes only: queue polling by the Functions host would make read logs expensive.
resource blobDiagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'to-log-analytics'
  scope: blobService
  properties: {
    workspaceId: logAnalyticsWorkspaceId
    logs: [
      {
        category: 'StorageWrite'
        enabled: true
      }
      {
        category: 'StorageDelete'
        enabled: true
      }
    ]
    metrics: [
      {
        category: 'Transaction'
        enabled: true
      }
    ]
  }
}

resource queueDiagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'to-log-analytics'
  scope: queueService
  properties: {
    workspaceId: logAnalyticsWorkspaceId
    metrics: [
      {
        category: 'Transaction'
        enabled: true
      }
    ]
  }
}

output name string = account.name
output id string = account.id
output deploymentContainerUrl string = '${account.properties.primaryEndpoints.blob}${deploymentContainerName}'
output blobEndpoint string = account.properties.primaryEndpoints.blob
