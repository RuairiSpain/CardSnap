// Azure Communication Services + Email Communication Service (ADR-0021).
// An Azure-managed domain (xxxx.azurecomm.net) is always created. A customer-managed domain can be added for prod;
// link it (useCustomDomain=true) only after its DNS records are verified, otherwise linking fails.

@description('Communication Services resource name.')
param communicationServiceName string

@description('Email Communication Service resource name.')
param emailServiceName string

@description('Resource tags.')
param tags object

@description('Data location for ACS (EU residency).')
param dataLocation string = 'Europe'

@description('Optional customer-managed sender domain, e.g. mail.cardsnap.golf.')
param customDomainName string = ''

@description('Link and send from the custom domain (set true after DNS verification).')
param useCustomDomain bool = false

@description('Log Analytics workspace resource id for diagnostics (e-mail send/delivery logs).')
param logAnalyticsWorkspaceId string

var linkCustomDomain = useCustomDomain && !empty(customDomainName)

resource emailService 'Microsoft.Communication/emailServices@2023-04-01' = {
  name: emailServiceName
  location: 'global'
  tags: tags
  properties: {
    dataLocation: dataLocation
  }
}

resource managedDomain 'Microsoft.Communication/emailServices/domains@2023-04-01' = {
  parent: emailService
  name: 'AzureManagedDomain'
  location: 'global'
  tags: tags
  properties: {
    domainManagement: 'AzureManaged'
    userEngagementTracking: 'Disabled'
  }
}

resource customDomain 'Microsoft.Communication/emailServices/domains@2023-04-01' = if (!empty(customDomainName)) {
  parent: emailService
  name: empty(customDomainName) ? 'unused' : customDomainName
  location: 'global'
  tags: tags
  properties: {
    domainManagement: 'CustomerManaged'
    userEngagementTracking: 'Disabled'
  }
}

resource communicationService 'Microsoft.Communication/communicationServices@2023-04-01' = {
  name: communicationServiceName
  location: 'global'
  tags: tags
  properties: {
    dataLocation: dataLocation
    linkedDomains: [
      linkCustomDomain ? customDomain.id : managedDomain.id
    ]
  }
}


resource diagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: 'to-log-analytics'
  scope: communicationService
  properties: {
    workspaceId: logAnalyticsWorkspaceId
    logs: [
      {
        categoryGroup: 'allLogs'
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

output name string = communicationService.name
output endpoint string = 'https://${communicationService.properties.hostName}'
output senderAddress string = 'DoNotReply@${linkCustomDomain ? customDomainName : managedDomain.properties.mailFromSenderDomain}'
