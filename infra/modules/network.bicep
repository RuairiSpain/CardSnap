// Optional private networking (ADR-0026): one VNet with a Flex Consumption integration subnet and a private-endpoint
// subnet, plus the private DNS zones the Function App needs to reach Storage, SQL, Key Vault, Azure OpenAI and
// Document Intelligence over private endpoints. Deployed only when main.bicep enablePrivateNetworking = true.

@description('VNet name.')
param name string

@description('Azure region.')
param location string

@description('Resource tags.')
param tags object

@description('VNet address space.')
param addressPrefix string = '10.40.0.0/16'

@description('Subnet delegated to Microsoft.App/environments for Flex Consumption VNet integration.')
param functionSubnetPrefix string = '10.40.1.0/24'

@description('Subnet hosting the private endpoints.')
param privateEndpointSubnetPrefix string = '10.40.2.0/24'

// Private DNS zone names are cloud-specific; environment() keeps the SQL/storage suffixes correct outside public Azure.
// Order matters: the zoneIds output indexes this array.
var zoneNames = [
  'privatelink.blob.${environment().suffixes.storage}'
  'privatelink.queue.${environment().suffixes.storage}'
  'privatelink.table.${environment().suffixes.storage}'
  'privatelink${environment().suffixes.sqlServerHostname}'
  'privatelink.vaultcore.azure.net'
  'privatelink.openai.azure.com'
  'privatelink.cognitiveservices.azure.com'
]

resource nsg 'Microsoft.Network/networkSecurityGroups@2024-05-01' = {
  name: 'nsg-${name}'
  location: location
  tags: tags
  properties: {
    // Default rules only: inbound from the internet is denied; the subnets host no public listeners.
    securityRules: []
  }
}

resource vnet 'Microsoft.Network/virtualNetworks@2024-05-01' = {
  name: name
  location: location
  tags: tags
  properties: {
    addressSpace: {
      addressPrefixes: [
        addressPrefix
      ]
    }
    subnets: [
      {
        name: 'snet-func'
        properties: {
          addressPrefix: functionSubnetPrefix
          // Outbound internet (Stripe, ACS, customer webhooks) keeps working after Azure's "private subnet by default"
          // change; swap for a NAT gateway (~EUR 30/month) when a static egress IP is needed.
          defaultOutboundAccess: true
          networkSecurityGroup: {
            id: nsg.id
          }
          delegations: [
            {
              name: 'flex'
              properties: {
                serviceName: 'Microsoft.App/environments'
              }
            }
          ]
        }
      }
      {
        name: 'snet-pe'
        properties: {
          addressPrefix: privateEndpointSubnetPrefix
          networkSecurityGroup: {
            id: nsg.id
          }
          privateEndpointNetworkPolicies: 'Enabled'
        }
      }
    ]
  }
}

resource zones 'Microsoft.Network/privateDnsZones@2024-06-01' = [
  for zone in zoneNames: {
    name: zone
    location: 'global'
    tags: tags
  }
]

resource zoneLinks 'Microsoft.Network/privateDnsZones/virtualNetworkLinks@2024-06-01' = [
  for i in range(0, length(zoneNames)): {
    parent: zones[i]
    name: 'link-${name}'
    location: 'global'
    tags: tags
    properties: {
      registrationEnabled: false
      virtualNetwork: {
        id: vnet.id
      }
    }
  }
]

output vnetId string = vnet.id
output functionSubnetId string = vnet.properties.subnets[0].id
output privateEndpointSubnetId string = vnet.properties.subnets[1].id
output zoneIds object = {
  blob: zones[0].id
  queue: zones[1].id
  table: zones[2].id
  sql: zones[3].id
  vault: zones[4].id
  openai: zones[5].id
  cognitive: zones[6].id
}
