// CardSnap Golf – one environment (dev | test | prod) in resource group rg-cardsnap-<env> (ARCHITECTURE §8).
// Resource groups, the deploy identity and the SQL admin group are created by infra/scripts/bootstrap.sh.
targetScope = 'resourceGroup'

metadata description = 'CardSnap Golf environment: Functions (Flex), Static Web App, Azure SQL, Storage, AI, Key Vault, monitoring.'

// ---------------------------------------------------------------------------------------------------------------
// Parameters (ARCHITECTURE §8 table, plus operational knobs)
// ---------------------------------------------------------------------------------------------------------------

@description('Environment name.')
@allowed([
  'dev'
  'test'
  'prod'
])
param environmentName string

@description('Region for everything except the Static Web App.')
param location string = 'swedencentral'

@description('Static Web App region (SWA is not available in swedencentral).')
param staticWebAppLocation string = 'westeurope'

@description('Name prefix used in every resource name.')
@minLength(3)
@maxLength(10)
param namePrefix string = 'cardsnap'

@description('Azure OpenAI deployment name (AZURE_OPENAI_DEPLOYMENT).')
param openAiDeploymentName string = 'vision'

@description('Azure OpenAI model name.')
param openAiModelName string = 'gpt-4.1-mini'

@description('Azure OpenAI model version.')
param openAiModelVersion string = '2025-04-14'

@description('Azure OpenAI deployment SKU (DataZoneStandard = EU data zone, ADR-0020).')
@allowed([
  'DataZoneStandard'
  'GlobalStandard'
  'Standard'
])
param openAiSkuName string = 'DataZoneStandard'

@description('Azure OpenAI capacity in 1K TPM units.')
@minValue(1)
param openAiCapacity int = 30

@description('Azure OpenAI API version used by the backend.')
param openAiApiVersion string = '2024-10-21'

@description('Document Intelligence SKU (F0 in dev).')
@allowed([
  'F0'
  'S0'
])
param docIntelSku string = 'S0'

@description('Use the Azure SQL free offer (dev/test). Only valid for General Purpose serverless SKUs (GP_S_*); ignored otherwise.')
param sqlUseFreeLimit bool = false

@description('Object id of the SQL admin Entra group (contains the CD deploy service principal).')
param sqlAdminGroupObjectId string

@description('Display name of the SQL admin Entra group.')
param sqlAdminGroupName string

@description('Serverless SKU.')
param sqlSkuName string = 'GP_S_Gen5_2'

@description('Serverless minimum vCores (string because Bicep has no decimals).')
param sqlMinCapacity string = '0.5'

@description('Serverless auto-pause delay in minutes.')
param sqlAutoPauseDelay int = 60

@description('SQL backup storage redundancy.')
@allowed([
  'Local'
  'Zone'
  'Geo'
  'GeoZone'
])
param sqlBackupStorageRedundancy string = environmentName == 'prod' ? 'Geo' : 'Local'

@description('Send SQL auditing (authentication, permission changes, batches) to Log Analytics.')
param sqlAuditingEnabled bool = true

@description('Flex Consumption maximum instance count.')
@minValue(1)
@maxValue(1000)
param functionMaxInstances int = 40

@description('Always-ready instances for the HTTP function group (prod: 1, see IMPLEMENTATION_PLAN R5).')
@minValue(0)
param functionAlwaysReadyHttpInstances int = 0

@description('Extra browser origins for CORS (the SWA origin and appBaseUrl are always added). Empty strings are ignored.')
param corsAllowedOrigins array = []

@description('Frontend origin used in invite links/Stripe redirects; empty = https://<SWA default hostname>.')
param appBaseUrl string = ''

@description('Public API base URL; empty = https://<Function App default hostname>.')
param apiBaseUrl string = ''

@description('Entra External ID token issuer (AUTH_ISSUER).')
param authIssuer string

@description('API app registration client id (AUTH_AUDIENCE).')
param authAudience string

@description('Entra External ID JWKS URL (AUTH_JWKS_URL).')
param authJwksUrl string

@description('Required delegated scope (AUTH_REQUIRED_SCOPE).')
param authRequiredScope string = 'access_as_user'

@description('Application version reported by /health (set by CD).')
param appVersion string = '0.0.0'

@description('Backend log level.')
@allowed([
  'DEBUG'
  'INFO'
  'WARNING'
  'ERROR'
])
param logLevel string = 'INFO'

@description('Monthly budget amount (billing currency, EUR expected).')
@minValue(1)
param budgetAmount int = 50

@description('Budget and alert email recipients. Empty strings are ignored.')
param budgetContactEmails array

@description('Budget start date (first of a month). Keep stable; changing it recreates the budget period.')
param budgetStartDate string = '2026-12-01T00:00:00Z'

@description('Lifecycle safety net: delete scan blobs older than this many days (ADR-0015; per-club retention is enforced by retention_sweep).')
@minValue(1)
param scanBlobRetentionDays int = 400

@description('Storage SKU.')
@allowed([
  'Standard_LRS'
  'Standard_ZRS'
  'Standard_GRS'
  'Standard_GZRS'
])
param storageSkuName string = environmentName == 'prod' ? 'Standard_ZRS' : 'Standard_LRS'

@description('Allow storage shared-key access. False everywhere: the host, deployment storage and SAS all use Entra ID (ADR-0014).')
param storageAllowSharedKeyAccess bool = false

@description('Key Vault purge protection (irreversible; test and prod by default).')
param keyVaultPurgeProtection bool = environmentName != 'dev'

@description('Static Web App SKU.')
@allowed([
  'Free'
  'Standard'
])
param staticWebAppSku string = environmentName == 'prod' ? 'Standard' : 'Free'

@description('Log Analytics retention (days).')
@minValue(30)
param logRetentionDays int = 30

@description('Log Analytics daily cap in GB (-1 = unlimited).')
param logDailyQuotaGb int = -1

@description('Deploy Azure Communication Services Email (EMAIL_BACKEND=acs). When false the app uses EMAIL_BACKEND=console.')
param deployCommunication bool = true

@description('Optional customer-managed email domain (prod).')
param emailCustomDomainName string = ''

@description('Send from the custom email domain (only after its DNS records are verified).')
param emailUseCustomDomain bool = false

// ---- Security hardening (ADR-0025, ADR-0026, docs/SECURITY.md) --------------------------------------------------

@description('Private networking: VNet + Function VNet integration + private endpoints/DNS for Storage, SQL, Key Vault, Azure OpenAI and Document Intelligence; closes the public endpoints of Key Vault, OpenAI and Document Intelligence and removes the SQL "Azure services" rule. ~EUR 50/month (7 endpoints). Recommended for prod.')
param enablePrivateNetworking bool = false

@description('VNet address space used when enablePrivateNetworking is true (/16; subnets .1.0/24 Functions, .2.0/24 endpoints).')
param vnetAddressPrefix string = '10.40.0.0/16'

@description('Microsoft Defender for Storage incl. malware scanning of uploads (~USD 10/month + USD 0.15/GB scanned).')
param enableDefenderForStorage bool = false

@description('Microsoft Defender for SQL (~USD 15/server/month).')
param enableDefenderForSql bool = false

@description('CanNotDelete locks on Storage, Key Vault, SQL database and Log Analytics (prod by default).')
param enableResourceLocks bool = environmentName == 'prod'

@description('Grant the deploying identity "Key Vault Secrets Officer" so deploy.yml can create WEBHOOK-SECRET-KEYS once.')
param grantDeployerSecretsOfficer bool = true

@description('Comma-separated Entra object ids that are platform admins (PLATFORM_ADMIN_SUBJECTS); prefer the app role.')
param platformAdminSubjects string = ''

@description('Entra app role (in the API registration) whose members are platform admins.')
param platformAdminAppRole string = 'CardSnap.PlatformAdmin'

@description('Extra/overriding app settings (strings), e.g. tuned CONFIDENCE_* thresholds.')
param appSettingsOverrides object = {}

@description('Resource tags.')
param tags object = {
  app: 'cardsnap'
  env: environmentName
}

// ---------------------------------------------------------------------------------------------------------------
// Naming: <abbr>-<namePrefix>-<env>-<suffix>
// ---------------------------------------------------------------------------------------------------------------

var suffix = substring(uniqueString(resourceGroup().id), 0, 5)
var baseName = '${namePrefix}-${environmentName}-${suffix}'
var names = {
  logAnalytics: 'log-${baseName}'
  appInsights: 'appi-${baseName}'
  actionGroup: 'ag-${baseName}'
  storage: take(toLower('st${namePrefix}${environmentName}${suffix}'), 24)
  keyVault: take('kv-${baseName}', 24)
  sqlServer: 'sql-${baseName}'
  sqlDatabase: 'sqldb-${namePrefix}'
  openAi: 'oai-${baseName}'
  docIntel: 'di-${baseName}'
  functionPlan: 'asp-${baseName}'
  functionApp: 'func-${baseName}'
  staticWebApp: 'swa-${baseName}'
  communication: 'acs-${baseName}'
  emailService: 'ecs-${baseName}'
  budget: 'budget-${baseName}'
  vnet: 'vnet-${baseName}'
}

var scansContainerName = 'scans'
var templatesContainerName = 'templates'
var deploymentContainerName = 'app-package'
var scanQueueName = 'scan-jobs'
var webhookQueueName = 'webhook-jobs'

var contactEmails = filter(map(budgetContactEmails, e => trim(string(e))), e => !empty(e))
var extraOrigins = filter(map(corsAllowedOrigins, o => trim(string(o))), o => !empty(o))

// ---------------------------------------------------------------------------------------------------------------
// Modules
// ---------------------------------------------------------------------------------------------------------------

module monitoring 'modules/monitoring.bicep' = {
  name: 'monitoring'
  params: {
    logAnalyticsName: names.logAnalytics
    appInsightsName: names.appInsights
    actionGroupName: names.actionGroup
    location: location
    tags: tags
    environmentName: environmentName
    retentionInDays: logRetentionDays
    dailyQuotaGb: logDailyQuotaGb
    alertEmails: contactEmails
  }
}

module network 'modules/network.bicep' = if (enablePrivateNetworking) {
  name: 'network'
  params: {
    name: names.vnet
    location: location
    tags: tags
    addressPrefix: vnetAddressPrefix
    functionSubnetPrefix: cidrSubnet(vnetAddressPrefix, 24, 1)
    privateEndpointSubnetPrefix: cidrSubnet(vnetAddressPrefix, 24, 2)
  }
}

var privateAccess = enablePrivateNetworking ? 'Disabled' : 'Enabled'

module staticWebApp 'modules/staticwebapp.bicep' = {
  name: 'staticwebapp'
  params: {
    name: names.staticWebApp
    location: staticWebAppLocation
    tags: tags
    skuName: staticWebAppSku
  }
}

var swaOrigin = 'https://${staticWebApp.outputs.defaultHostname}'
var effectiveAppBaseUrl = empty(appBaseUrl) ? swaOrigin : appBaseUrl
var localDevOrigins = environmentName == 'dev' ? ['http://localhost:5173'] : []
var browserOrigins = union([swaOrigin, effectiveAppBaseUrl], extraOrigins, localDevOrigins)

module storage 'modules/storage.bicep' = {
  name: 'storage'
  params: {
    name: names.storage
    location: location
    tags: tags
    skuName: storageSkuName
    allowSharedKeyAccess: storageAllowSharedKeyAccess
    corsAllowedOrigins: browserOrigins
    scansContainerName: scansContainerName
    templatesContainerName: templatesContainerName
    deploymentContainerName: deploymentContainerName
    queueNames: [
      scanQueueName
      '${scanQueueName}-poison'
      webhookQueueName
      '${webhookQueueName}-poison'
    ]
    scanBlobRetentionDays: scanBlobRetentionDays
    logAnalyticsWorkspaceId: monitoring.outputs.workspaceId
    enableDefender: enableDefenderForStorage
  }
}

module keyVault 'modules/keyvault.bicep' = {
  name: 'keyvault'
  params: {
    name: names.keyVault
    location: location
    tags: tags
    enablePurgeProtection: keyVaultPurgeProtection
    softDeleteRetentionInDays: environmentName == 'prod' ? 90 : 7
    logAnalyticsWorkspaceId: monitoring.outputs.workspaceId
    publicNetworkAccess: privateAccess
  }
}

module sql 'modules/sql.bicep' = {
  name: 'sql'
  params: {
    serverName: names.sqlServer
    databaseName: names.sqlDatabase
    location: location
    tags: tags
    adminGroupObjectId: sqlAdminGroupObjectId
    adminGroupName: sqlAdminGroupName
    skuName: sqlSkuName
    minCapacity: sqlMinCapacity
    autoPauseDelay: sqlAutoPauseDelay
    useFreeLimit: sqlUseFreeLimit
    backupStorageRedundancy: sqlBackupStorageRedundancy
    maxSizeBytes: 34359738368
    enableAuditing: sqlAuditingEnabled
    logAnalyticsWorkspaceId: monitoring.outputs.workspaceId
    actionGroupId: monitoring.outputs.actionGroupId
    allowAzureServices: !enablePrivateNetworking
    enableDefender: enableDefenderForSql
    defenderAlertEmails: contactEmails
  }
}

module openAi 'modules/openai.bicep' = {
  name: 'openai'
  params: {
    name: names.openAi
    location: location
    tags: tags
    deploymentName: openAiDeploymentName
    modelName: openAiModelName
    modelVersion: openAiModelVersion
    skuName: openAiSkuName
    capacity: openAiCapacity
    logAnalyticsWorkspaceId: monitoring.outputs.workspaceId
    publicNetworkAccess: privateAccess
  }
}

module docIntel 'modules/docintel.bicep' = {
  name: 'docintel'
  params: {
    name: names.docIntel
    location: location
    tags: tags
    skuName: docIntelSku
    logAnalyticsWorkspaceId: monitoring.outputs.workspaceId
    publicNetworkAccess: privateAccess
  }
}

module communication 'modules/communication.bicep' = if (deployCommunication) {
  name: 'communication'
  params: {
    communicationServiceName: names.communication
    emailServiceName: names.emailService
    tags: tags
    customDomainName: emailCustomDomainName
    useCustomDomain: emailUseCustomDomain
    logAnalyticsWorkspaceId: monitoring.outputs.workspaceId
  }
}

// ---- Private endpoints (ADR-0026) -------------------------------------------------------------------------------
// A for-expression must be computable at the start of the deployment (BCP178), so targets use resourceId() over the
// deterministic names instead of module outputs; dependsOn orders the endpoints after their target resources.
var privateEndpointTargets = [
  {
    target: resourceId('Microsoft.Storage/storageAccounts', names.storage)
    resourceName: names.storage
    group: 'blob'
    zone: 'blob'
  }
  {
    target: resourceId('Microsoft.Storage/storageAccounts', names.storage)
    resourceName: names.storage
    group: 'queue'
    zone: 'queue'
  }
  {
    target: resourceId('Microsoft.Storage/storageAccounts', names.storage)
    resourceName: names.storage
    group: 'table'
    zone: 'table'
  }
  {
    target: resourceId('Microsoft.Sql/servers', names.sqlServer)
    resourceName: names.sqlServer
    group: 'sqlServer'
    zone: 'sql'
  }
  {
    target: resourceId('Microsoft.KeyVault/vaults', names.keyVault)
    resourceName: names.keyVault
    group: 'vault'
    zone: 'vault'
  }
  {
    target: resourceId('Microsoft.CognitiveServices/accounts', names.openAi)
    resourceName: names.openAi
    group: 'account'
    zone: 'openai'
  }
  {
    target: resourceId('Microsoft.CognitiveServices/accounts', names.docIntel)
    resourceName: names.docIntel
    group: 'account'
    zone: 'cognitive'
  }
]

module privateEndpoints 'modules/privateendpoint.bicep' = [
  for pe in (enablePrivateNetworking ? privateEndpointTargets : []): {
    name: 'pe-${pe.zone}'
    dependsOn: [
      storage
      sql
      keyVault
      openAi
      docIntel
    ]
    params: {
      name: 'pe-${pe.resourceName}-${pe.group}'
      location: location
      tags: tags
      subnetId: network!.outputs.privateEndpointSubnetId
      targetResourceId: pe.target
      groupId: pe.group
      privateDnsZoneId: network!.outputs.zoneIds[pe.zone]
    }
  }
]

// Key Vault secrets are created (empty) by ops; the app answers 503 billing_not_configured while they are empty.
var stripeSecretKeyRef = '@Microsoft.KeyVault(SecretUri=${keyVault.outputs.uri}secrets/STRIPE-SECRET-KEY/)'
var stripeWebhookSecretRef = '@Microsoft.KeyVault(SecretUri=${keyVault.outputs.uri}secrets/STRIPE-WEBHOOK-SECRET/)'
// AES-256-GCM keyring for webhook secrets at rest (ADR-0025); created once by deploy.yml, rotated by ops.
var webhookSecretKeysRef = '@Microsoft.KeyVault(SecretUri=${keyVault.outputs.uri}secrets/WEBHOOK-SECRET-KEYS/)'
var databaseUrl = 'mssql+pyodbc://@${sql.outputs.serverFqdn}:1433/${sql.outputs.databaseName}?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no'

// ARCHITECTURE §3. APPLICATIONINSIGHTS_CONNECTION_STRING, AzureWebJobsStorage__accountName and PUBLIC_API_BASE_URL
// are added by the functionapp module. Local-only variables (LOCAL_BLOB_*, STORAGE_CONNECTION_STRING) and key-based
// AI settings (DOCINTEL_KEY, AZURE_OPENAI_API_KEY) are intentionally absent: Azure uses managed identity.
var baseAppSettings = {
  APP_ENV: environmentName
  APP_VERSION: appVersion
  LOG_LEVEL: logLevel
  AUTH_MODE: 'entra'
  AUTH_ISSUER: authIssuer
  AUTH_AUDIENCE: authAudience
  AUTH_JWKS_URL: authJwksUrl
  AUTH_REQUIRED_SCOPE: authRequiredScope
  DATABASE_URL: databaseUrl
  DATABASE_AUTH: 'entra_token'
  DATABASE_ECHO: 'false'
  BLOB_BACKEND: 'azure'
  QUEUE_BACKEND: 'azure'
  OCR_BACKEND: 'azure'
  VISION_BACKEND: 'azure_openai'
  BILLING_BACKEND: 'stripe'
  EMAIL_BACKEND: deployCommunication ? 'acs' : 'console'
  STORAGE_ACCOUNT_NAME: storage.outputs.name
  BLOB_CONTAINER_SCANS: scansContainerName
  BLOB_CONTAINER_TEMPLATES: templatesContainerName
  SCAN_QUEUE_NAME: scanQueueName
  WEBHOOK_QUEUE_NAME: webhookQueueName
  APP_BASE_URL: effectiveAppBaseUrl
  CORS_ALLOWED_ORIGINS: join(browserOrigins, ',')
  DOCINTEL_ENDPOINT: docIntel.outputs.endpoint
  DOCINTEL_READ_MODEL: 'prebuilt-read'
  DOCINTEL_LAYOUT_MODEL: 'prebuilt-layout'
  AZURE_OPENAI_ENDPOINT: openAi.outputs.endpoint
  AZURE_OPENAI_DEPLOYMENT: openAi.outputs.deploymentName
  AZURE_OPENAI_API_VERSION: openAiApiVersion
  AZURE_OPENAI_LOGPROBS: 'false'
  STRIPE_SECRET_KEY: stripeSecretKeyRef
  STRIPE_WEBHOOK_SECRET: stripeWebhookSecretRef
  STRIPE_TAX_ENABLED: 'true'
  ACS_EMAIL_ENDPOINT: deployCommunication ? communication!.outputs.endpoint : ''
  EMAIL_SENDER_ADDRESS: deployCommunication ? communication!.outputs.senderAddress : ''
  CONFIDENCE_GREEN_THRESHOLD: '0.85'
  CONFIDENCE_AMBER_THRESHOLD: '0.60'
  NAME_MATCH_AUTOLINK_THRESHOLD: '0.92'
  NAME_MATCH_AUTOLINK_MARGIN: '0.05'
  QUALITY_BLUR_REJECT: '25'
  QUALITY_BLUR_WARN: '50'
  QUALITY_GLARE_WARN: '0.03'
  QUALITY_GLARE_REJECT: '0.15'
  ALIGN_MIN_INLIERS: '25'
  ALIGN_WEAK_INLIERS: '60'
  DUPLICATE_HAMMING_MAX: '6'
  DUPLICATE_LOOKBACK_DAYS: '30'
  SCAN_MAX_ATTEMPTS: '5'
  SAS_UPLOAD_TTL_MINUTES: '10'
  SAS_READ_TTL_MINUTES: '10'
  // Security (ADR-0025). The runtime guard refuses to start if any of these is weakened.
  WEBHOOK_SECRET_KEYS: webhookSecretKeysRef
  UPLOAD_IMAGE_VALIDATION: 'strict'
  RATE_LIMIT_ENABLED: 'true'
  PLATFORM_ADMIN_SUBJECTS: platformAdminSubjects
  AUTH_PLATFORM_ADMIN_ROLE: platformAdminAppRole
  AUTH_LEEWAY_SECONDS: '30'
}

var functionAppSettings = union(baseAppSettings, appSettingsOverrides)

module functionApp 'modules/functionapp.bicep' = {
  name: 'functionapp'
  params: {
    name: names.functionApp
    planName: names.functionPlan
    location: location
    tags: tags
    storageAccountName: storage.outputs.name
    deploymentContainerUrl: storage.outputs.deploymentContainerUrl
    appInsightsConnectionString: monitoring.outputs.appInsightsConnectionString
    maximumInstanceCount: functionMaxInstances
    instanceMemoryMB: 2048
    alwaysReadyHttpInstances: functionAlwaysReadyHttpInstances
    pythonVersion: '3.12'
    appSettings: functionAppSettings
    publicApiBaseUrl: apiBaseUrl
    logAnalyticsWorkspaceId: monitoring.outputs.workspaceId
    virtualNetworkSubnetId: enablePrivateNetworking ? network!.outputs.functionSubnetId : ''
  }
}

module rbac 'modules/rbac.bicep' = {
  name: 'rbac'
  params: {
    principalId: functionApp.outputs.principalId
    storageAccountName: storage.outputs.name
    keyVaultName: keyVault.outputs.name
    openAiName: openAi.outputs.name
    docIntelName: docIntel.outputs.name
    assignCommunicationRole: deployCommunication
    communicationServiceName: deployCommunication ? communication!.outputs.name : names.communication
    deployerObjectId: grantDeployerSecretsOfficer ? deployer().objectId : ''
  }
}

module locks 'modules/locks.bicep' = if (enableResourceLocks) {
  name: 'locks'
  params: {
    storageAccountName: storage.outputs.name
    keyVaultName: keyVault.outputs.name
    sqlServerName: sql.outputs.serverName
    sqlDatabaseName: sql.outputs.databaseName
    logAnalyticsName: names.logAnalytics
  }
}

module budget 'modules/budget.bicep' = {
  name: 'budget'
  params: {
    name: names.budget
    amount: budgetAmount
    contactEmails: contactEmails
    startDate: budgetStartDate
  }
}

// ---------------------------------------------------------------------------------------------------------------
// Outputs consumed by .github/workflows/deploy.yml
// ---------------------------------------------------------------------------------------------------------------

output functionAppName string = functionApp.outputs.name
output functionAppId string = functionApp.outputs.id
output functionAppHostname string = functionApp.outputs.defaultHostname
output functionAppPrincipalId string = functionApp.outputs.principalId
output apiBaseUrl string = empty(apiBaseUrl) ? 'https://${functionApp.outputs.defaultHostname}' : apiBaseUrl
output staticWebAppName string = staticWebApp.outputs.name
output staticWebAppHostname string = staticWebApp.outputs.defaultHostname
output appBaseUrl string = effectiveAppBaseUrl
output storageAccountName string = storage.outputs.name
output storageBlobEndpoint string = storage.outputs.blobEndpoint
output sqlServerName string = sql.outputs.serverName
output sqlServerFqdn string = sql.outputs.serverFqdn
output sqlDatabaseName string = sql.outputs.databaseName
output keyVaultName string = keyVault.outputs.name
output appInsightsConnectionString string = monitoring.outputs.appInsightsConnectionString
output openAiEndpoint string = openAi.outputs.endpoint
output docIntelEndpoint string = docIntel.outputs.endpoint
output budgetName string = budget.outputs.name
output privateNetworking bool = enablePrivateNetworking
