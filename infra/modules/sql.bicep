// Azure SQL logical server (Entra-only auth) + serverless General Purpose database (ADR-0004, ADR-0017).

@description('Logical server name.')
param serverName string

@description('Database name.')
param databaseName string

@description('Azure region.')
param location string

@description('Resource tags.')
param tags object

@description('Object id of the Entra group that is SQL admin (contains the CD deploy service principal).')
param adminGroupObjectId string

@description('Display name of the SQL admin Entra group.')
param adminGroupName string

@description('Serverless SKU, e.g. GP_S_Gen5_2.')
param skuName string

@description('Minimum vCores while online (serverless), as a string because Bicep has no decimal type.')
param minCapacity string

@description('Auto-pause delay in minutes (-1 disables auto-pause).')
param autoPauseDelay int

@description('Use the Azure SQL Database free offer (dev/test). Only applied to General Purpose serverless SKUs.')
param useFreeLimit bool

@description('Backup storage redundancy.')
@allowed([
  'Local'
  'Zone'
  'Geo'
  'GeoZone'
])
param backupStorageRedundancy string

@description('Maximum database size in bytes (32 GB = free-offer limit).')
param maxSizeBytes int

@description('Send SQL auditing events to Log Analytics (prod).')
param enableAuditing bool

@description('Log Analytics workspace resource id for diagnostics/auditing.')
param logAnalyticsWorkspaceId string

@description('Action group for the CPU alert.')
param actionGroupId string

@description('Allow the "Azure services" firewall rule (0.0.0.0). False with enablePrivateNetworking: the Function App uses the private endpoint and only CD adds a temporary per-runner rule (ADR-0026).')
param allowAzureServices bool = true

@description('Microsoft Defender for SQL (Advanced Threat Protection + alerts; express vulnerability assessment comes with the plan). ~USD 15/server/month.')
param enableDefender bool = false

@description('Emails for Defender for SQL alerts (in addition to subscription admins).')
param defenderAlertEmails array = []

// The free offer exists only for General Purpose serverless (GP_S_Gen5_*) databases up to 32 GB.
var freeLimit = useFreeLimit && startsWith(skuName, 'GP_S_') && maxSizeBytes <= 34359738368

resource server 'Microsoft.Sql/servers@2023-08-01' = {
  name: serverName
  location: location
  tags: tags
  // Lets ops grant "Directory Readers" if CREATE USER ... FROM EXTERNAL PROVIDER is ever needed (see infra/README).
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    minimalTlsVersion: '1.2'
    // Public endpoint with firewall: only Azure services (the Function App without VNet) or, with private networking,
    // nothing but the temporary CD runner rule (the app uses the private endpoint). The public endpoint stays enabled
    // so GitHub-hosted runners can run migrations; use a self-hosted runner in the VNet to disable it completely.
    // Authentication is Entra-only (azureADOnlyAuthentication), there are no SQL logins; TLS 1.2 minimum.
    publicNetworkAccess: 'Enabled'
    restrictOutboundNetworkAccess: 'Disabled'
    administrators: {
      administratorType: 'ActiveDirectory'
      azureADOnlyAuthentication: true
      login: adminGroupName
      sid: adminGroupObjectId
      tenantId: subscription().tenantId
      principalType: 'Group'
    }
  }
}

resource azureServicesRule 'Microsoft.Sql/servers/firewallRules@2023-08-01' = if (allowAzureServices) {
  parent: server
  name: 'AllowAllWindowsAzureIps'
  properties: {
    startIpAddress: '0.0.0.0'
    endIpAddress: '0.0.0.0'
  }
}

resource database 'Microsoft.Sql/servers/databases@2023-08-01' = {
  parent: server
  name: databaseName
  location: location
  tags: tags
  sku: {
    name: skuName
    tier: 'GeneralPurpose'
  }
  properties: {
    collation: 'SQL_Latin1_General_CP1_CI_AS'
    maxSizeBytes: maxSizeBytes
    autoPauseDelay: autoPauseDelay
    minCapacity: json(minCapacity)
    zoneRedundant: false
    requestedBackupStorageRedundancy: backupStorageRedundancy
    useFreeLimit: freeLimit
    freeLimitExhaustionBehavior: freeLimit ? 'AutoPause' : null
  }
}

resource databaseDiagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'to-log-analytics'
  scope: database
  properties: {
    workspaceId: logAnalyticsWorkspaceId
    logs: [
      {
        category: 'Errors'
        enabled: true
      }
      {
        category: 'Timeouts'
        enabled: true
      }
      {
        category: 'Blocks'
        enabled: true
      }
      {
        category: 'Deadlocks'
        enabled: true
      }
    ]
    metrics: [
      {
        category: 'Basic'
        enabled: true
      }
    ]
  }
}

resource auditing 'Microsoft.Sql/servers/auditingSettings@2023-08-01' = if (enableAuditing) {
  parent: server
  name: 'default'
  properties: {
    state: 'Enabled'
    isAzureMonitorTargetEnabled: true
    auditActionsAndGroups: [
      'SUCCESSFUL_DATABASE_AUTHENTICATION_GROUP'
      'FAILED_DATABASE_AUTHENTICATION_GROUP'
      'DATABASE_PERMISSION_CHANGE_GROUP'
      'DATABASE_PRINCIPAL_CHANGE_GROUP'
      'DATABASE_ROLE_MEMBER_CHANGE_GROUP'
      'SCHEMA_OBJECT_PERMISSION_CHANGE_GROUP'
    ]
  }
}

resource advancedThreatProtection 'Microsoft.Sql/servers/advancedThreatProtectionSettings@2023-08-01' = if (enableDefender) {
  parent: server
  name: 'Default'
  properties: {
    state: 'Enabled'
  }
}

resource securityAlerts 'Microsoft.Sql/servers/securityAlertPolicies@2023-08-01' = if (enableDefender) {
  parent: server
  name: 'Default'
  properties: {
    state: 'Enabled'
    emailAccountAdmins: true
    emailAddresses: defenderAlertEmails
  }
}

resource masterDatabase 'Microsoft.Sql/servers/databases@2023-08-01' existing = {
  parent: server
  name: 'master'
}

resource auditDiagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = if (enableAuditing) {
  name: 'sql-audit-to-log-analytics'
  scope: masterDatabase
  properties: {
    workspaceId: logAnalyticsWorkspaceId
    logs: [
      {
        category: 'SQLSecurityAuditEvents'
        enabled: true
      }
    ]
  }
  dependsOn: [
    auditing
  ]
}

resource cpuAlert 'Microsoft.Insights/metricAlerts@2018-03-01' = {
  name: 'alert-${serverName}-cpu'
  location: 'global'
  tags: tags
  properties: {
    description: 'Azure SQL CPU > 80% (15 min average)'
    severity: 3
    enabled: true
    scopes: [
      database.id
    ]
    evaluationFrequency: 'PT5M'
    windowSize: 'PT15M'
    targetResourceType: 'Microsoft.Sql/servers/databases'
    criteria: {
      'odata.type': 'Microsoft.Azure.Monitor.SingleResourceMultipleMetricCriteria'
      allOf: [
        {
          criterionType: 'StaticThresholdCriterion'
          name: 'cpu-percent'
          metricNamespace: 'Microsoft.Sql/servers/databases'
          metricName: 'cpu_percent'
          operator: 'GreaterThan'
          threshold: 80
          timeAggregation: 'Average'
        }
      ]
    }
    actions: [
      {
        actionGroupId: actionGroupId
      }
    ]
  }
}

output serverName string = server.name
output serverId string = server.id
output serverFqdn string = server.properties.fullyQualifiedDomainName
output databaseName string = database.name
