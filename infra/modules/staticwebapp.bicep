// Static Web App hosting the Vue PWA (ADR-0012, ADR-0013). Content is uploaded by CD with a deployment token,
// so no repository link or generated workflow is configured.

@description('Static Web App name.')
param name string

@description('Region (SWA is not offered in swedencentral; westeurope is used).')
param location string

@description('Resource tags.')
param tags object

@description('SKU: Free for dev/test, Standard for prod (custom domain + SLA).')
@allowed([
  'Free'
  'Standard'
])
param skuName string

resource staticSite 'Microsoft.Web/staticSites@2024-04-01' = {
  name: name
  location: location
  tags: tags
  sku: {
    name: skuName
    tier: skuName
  }
  properties: {
    allowConfigFileUpdates: true
    stagingEnvironmentPolicy: 'Disabled'
    buildProperties: {
      skipGithubActionWorkflowGeneration: true
    }
  }
}

output name string = staticSite.name
output defaultHostname string = staticSite.properties.defaultHostname
