// One private endpoint + DNS zone group (ADR-0026). ~EUR 7/month per endpoint plus traffic (infra/README.md §5).

@description('Private endpoint name.')
param name string

@description('Azure region.')
param location string

@description('Resource tags.')
param tags object

@description('Subnet id for the endpoint NIC.')
param subnetId string

@description('Resource id of the target (storage account, SQL server, vault, Cognitive Services account).')
param targetResourceId string

@description('Sub-resource (group id): blob, queue, table, sqlServer, vault, account.')
param groupId string

@description('Private DNS zone id that receives the A record.')
param privateDnsZoneId string

resource endpoint 'Microsoft.Network/privateEndpoints@2024-05-01' = {
  name: name
  location: location
  tags: tags
  properties: {
    subnet: {
      id: subnetId
    }
    privateLinkServiceConnections: [
      {
        name: name
        properties: {
          privateLinkServiceId: targetResourceId
          groupIds: [
            groupId
          ]
        }
      }
    ]
  }
}

resource dnsGroup 'Microsoft.Network/privateEndpoints/privateDnsZoneGroups@2024-05-01' = {
  parent: endpoint
  name: 'default'
  properties: {
    privateDnsZoneConfigs: [
      {
        name: groupId
        properties: {
          privateDnsZoneId: privateDnsZoneId
        }
      }
    ]
  }
}

output id string = endpoint.id
