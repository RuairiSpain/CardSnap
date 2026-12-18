// Monthly cost budget for the resource group: 80% and 100% actual, 100% forecast (ARCHITECTURE §8).
// The amount is in the subscription's billing currency (EUR expected).

@description('Budget name.')
param name string

@description('Monthly amount.')
@minValue(1)
param amount int

@description('Email recipients (resource group Owners are always notified too).')
param contactEmails array

@description('Budget start date: first day of a month, ISO 8601. Keep it stable across deployments.')
param startDate string

var notification = {
  enabled: true
  operator: 'GreaterThanOrEqualTo'
  contactEmails: contactEmails
  contactRoles: [
    'Owner'
  ]
}

resource budget 'Microsoft.Consumption/budgets@2023-11-01' = {
  name: name
  properties: {
    category: 'Cost'
    amount: amount
    timeGrain: 'Monthly'
    timePeriod: {
      startDate: startDate
    }
    notifications: {
      actual80: union(notification, {
        threshold: 80
        thresholdType: 'Actual'
      })
      actual100: union(notification, {
        threshold: 100
        thresholdType: 'Actual'
      })
      forecast100: union(notification, {
        threshold: 100
        thresholdType: 'Forecasted'
      })
    }
  }
}

output name string = budget.name
