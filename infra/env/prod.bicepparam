using '../main.bicep'

// prod: SWA Standard, ZRS storage, Key Vault purge protection and SQL auditing (defaults derived from environmentName).
param environmentName = 'prod'
param docIntelSku = 'S0'
param sqlUseFreeLimit = false
param sqlMinCapacity = '0.5'
param sqlAutoPauseDelay = 60
// SPEC NFR-3 (higher precedence than the ARCHITECTURE §8 table): 50K TPM in prod.
param openAiCapacity = 50
param functionMaxInstances = 40
// IMPLEMENTATION_PLAN R5: one always-ready HTTP instance avoids morning cold starts.
param functionAlwaysReadyHttpInstances = 1
param budgetAmount = 150
param logDailyQuotaGb = -1
param emailCustomDomainName = readEnvironmentVariable('EMAIL_CUSTOM_DOMAIN', '')
param emailUseCustomDomain = readEnvironmentVariable('EMAIL_USE_CUSTOM_DOMAIN', 'false') == 'true'

// Security (ADR-0025/0026). Private networking is recommended for prod (~EUR 50/month for 7 private endpoints); it is
// switched on with the GitHub Environment variable ENABLE_PRIVATE_NETWORKING=true once WEBHOOK-SECRET-KEYS exists
// (Key Vault becomes private, so the CD runner can no longer create secrets). Defender plans are on by default.
param enablePrivateNetworking = readEnvironmentVariable('ENABLE_PRIVATE_NETWORKING', 'false') == 'true'
param enableDefenderForStorage = readEnvironmentVariable('ENABLE_DEFENDER', 'true') == 'true'
param enableDefenderForSql = readEnvironmentVariable('ENABLE_DEFENDER', 'true') == 'true'
param enableResourceLocks = true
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
