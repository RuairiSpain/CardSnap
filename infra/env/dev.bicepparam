using '../main.bicep'

// dev: free tiers where possible (SPEC NFR-10): SQL free offer, Document Intelligence F0, SWA Free.
param environmentName = 'dev'
param docIntelSku = 'F0'
param sqlUseFreeLimit = true
param openAiCapacity = 10
param functionMaxInstances = 10
param functionAlwaysReadyHttpInstances = 0
param budgetAmount = 30
param logDailyQuotaGb = 1

// Security (ADR-0025/0026): public endpoints (Entra/SAS-only) to keep dev/test cheap; opt in per environment.
param enablePrivateNetworking = readEnvironmentVariable('ENABLE_PRIVATE_NETWORKING', 'false') == 'true'
param enableDefenderForStorage = readEnvironmentVariable('ENABLE_DEFENDER', 'false') == 'true'
param enableDefenderForSql = readEnvironmentVariable('ENABLE_DEFENDER', 'false') == 'true'
param platformAdminSubjects = readEnvironmentVariable('PLATFORM_ADMIN_SUBJECTS', '')

// Tenant-specific values come from GitHub Environment variables (see infra/README.md), so no IDs are committed.
// readEnvironmentVariable is evaluated when the CLI compiles this file; the defaults keep CI builds working.
param sqlAdminGroupObjectId = readEnvironmentVariable('SQL_ADMIN_GROUP_OBJECT_ID', '')
param sqlAdminGroupName = readEnvironmentVariable('SQL_ADMIN_GROUP_NAME', '')
param authIssuer = readEnvironmentVariable('AUTH_ISSUER', '')
param authAudience = readEnvironmentVariable('AUTH_AUDIENCE', '')
param authJwksUrl = readEnvironmentVariable('AUTH_JWKS_URL', '')
param budgetContactEmails = split(readEnvironmentVariable('ALERT_EMAILS', ''), ',')
param corsAllowedOrigins = split(readEnvironmentVariable('CORS_EXTRA_ORIGINS', ''), ',')
param appBaseUrl = readEnvironmentVariable('APP_BASE_URL', '')
param apiBaseUrl = readEnvironmentVariable('API_BASE_URL', '')
param appVersion = readEnvironmentVariable('APP_VERSION', '0.0.0')
