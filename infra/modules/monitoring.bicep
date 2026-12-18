// Log Analytics + workspace-based Application Insights + action group + log-query alerts (ARCHITECTURE §8, §10).
// Log alerts only need the App Insights scope, so they live here and the module has no dependency on the Function App.

@description('Log Analytics workspace name.')
param logAnalyticsName string

@description('Application Insights component name.')
param appInsightsName string

@description('Action group name used by every alert in the environment.')
param actionGroupName string

@description('Azure region.')
param location string

@description('Resource tags.')
param tags object

@description('Environment name (dev|test|prod), used in alert display names.')
param environmentName string

@description('Log Analytics retention in days.')
@minValue(30)
@maxValue(730)
param retentionInDays int = 30

@description('Daily ingestion cap in GB (-1 = unlimited).')
param dailyQuotaGb int = -1

@description('Email addresses that receive alert notifications.')
param alertEmails array

resource workspace 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: logAnalyticsName
  location: location
  tags: tags
  properties: {
    sku: {
      name: 'PerGB2018'
    }
    retentionInDays: retentionInDays
    workspaceCapping: {
      dailyQuotaGb: dailyQuotaGb
    }
    features: {
      enableLogAccessUsingOnlyResourcePermissions: true
    }
    publicNetworkAccessForIngestion: 'Enabled'
    publicNetworkAccessForQuery: 'Enabled'
  }
}

resource appInsights 'Microsoft.Insights/components@2020-02-02' = {
  name: appInsightsName
  location: location
  tags: tags
  kind: 'web'
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: workspace.id
    IngestionMode: 'LogAnalytics'
    publicNetworkAccessForIngestion: 'Enabled'
    publicNetworkAccessForQuery: 'Enabled'
  }
}

resource actionGroup 'Microsoft.Insights/actionGroups@2023-01-01' = {
  name: actionGroupName
  location: 'global'
  tags: tags
  properties: {
    groupShortName: take('cardsnap${environmentName}', 12)
    enabled: true
    emailReceivers: [
      for (email, i) in alertEmails: {
        name: 'email-${i}'
        emailAddress: email
        useCommonAlertSchema: true
      }
    ]
  }
}

// Each query returns rows only when the condition is breached; the rule fires on "row count > 0".
var logAlerts = [
  {
    name: 'alert-${appInsightsName}-api-5xx'
    displayName: 'CardSnap ${environmentName}: API 5xx rate > 2% (15 min)'
    severity: 2
    evaluationFrequency: 'PT5M'
    windowSize: 'PT15M'
    query: '''
requests
| summarize total = count(), failed = countif(toint(resultCode) >= 500)
| extend pct = iif(total == 0, 0.0, 100.0 * todouble(failed) / todouble(total))
| where total >= 20 and pct > 2.0
'''
  }
  {
    name: 'alert-${appInsightsName}-poison-queue'
    displayName: 'CardSnap ${environmentName}: message moved to a poison queue'
    severity: 2
    evaluationFrequency: 'PT5M'
    windowSize: 'PT15M'
    query: '''
traces
| where message contains "-poison"
| where message contains "scan-jobs" or message contains "webhook-jobs"
'''
  }
  {
    // ADR-0025: credential stuffing / forged-token probing shows up as a burst of 401s.
    name: 'alert-${appInsightsName}-auth-failures'
    displayName: 'CardSnap ${environmentName}: authentication failures spike (> 50 in 15 min)'
    severity: 2
    evaluationFrequency: 'PT5M'
    windowSize: 'PT15M'
    query: '''
requests
| where resultCode == "401"
| summarize failures = count()
| where failures > 50
'''
  }
  {
    // Cross-tenant probing (IDOR attempts) and role escalation attempts: 403s and audited authorisation denials.
    name: 'alert-${appInsightsName}-authz-denied'
    displayName: 'CardSnap ${environmentName}: authorisation denials spike (> 30 in 15 min)'
    severity: 2
    evaluationFrequency: 'PT5M'
    windowSize: 'PT15M'
    query: '''
requests
| where resultCode == "403"
| summarize denied = count()
| where denied > 30
'''
  }
  {
    name: 'alert-${appInsightsName}-rate-limited'
    displayName: 'CardSnap ${environmentName}: rate limiting spike (> 100 x 429 in 15 min)'
    severity: 3
    evaluationFrequency: 'PT5M'
    windowSize: 'PT15M'
    query: '''
requests
| where resultCode == "429"
| summarize limited = count()
| where limited > 100
'''
  }
  {
    name: 'alert-${appInsightsName}-failed-scans'
    displayName: 'CardSnap ${environmentName}: failed scans > 5% (1 h)'
    severity: 2
    evaluationFrequency: 'PT15M'
    windowSize: 'PT1H'
    query: '''
customMetrics
| where name == "scans.completed"
| extend status = tostring(customDimensions["status"])
| summarize total = sum(valueSum), failed = sumif(valueSum, status == "failed")
| extend pct = iif(total == 0, 0.0, 100.0 * failed / total)
| where total >= 10 and pct > 5.0
'''
  }
]

resource alerts 'Microsoft.Insights/scheduledQueryRules@2023-12-01' = [
  for alert in logAlerts: {
    name: alert.name
    location: location
    tags: tags
    kind: 'LogAlert'
    properties: {
      displayName: alert.displayName
      severity: alert.severity
      enabled: true
      evaluationFrequency: alert.evaluationFrequency
      windowSize: alert.windowSize
      scopes: [
        appInsights.id
      ]
      skipQueryValidation: true
      autoMitigate: true
      criteria: {
        allOf: [
          {
            query: alert.query
            timeAggregation: 'Count'
            operator: 'GreaterThan'
            threshold: 0
            failingPeriods: {
              numberOfEvaluationPeriods: 1
              minFailingPeriodsToAlert: 1
            }
          }
        ]
      }
      actions: {
        actionGroups: [
          actionGroup.id
        ]
      }
    }
  }
]

output workspaceId string = workspace.id
output appInsightsName string = appInsights.name
output appInsightsConnectionString string = appInsights.properties.ConnectionString
output actionGroupId string = actionGroup.id
