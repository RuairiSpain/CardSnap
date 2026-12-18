// Role assignments for the Function App's system-assigned managed identity (ARCHITECTURE §8 "RBAC for the Function MI").
// SQL access is granted inside the database by the CD script infra/scripts/sql-grant-mi.sql.

@description('Principal (object) id of the Function App managed identity.')
param principalId string

@description('Storage account name.')
param storageAccountName string

@description('Key Vault name.')
param keyVaultName string

@description('Azure OpenAI account name.')
param openAiName string

@description('Document Intelligence account name.')
param docIntelName string

@description('Assign the ACS role (false when Communication Services is not deployed).')
param assignCommunicationRole bool

@description('Communication Services resource name (ignored when assignCommunicationRole is false).')
param communicationServiceName string

@description('Object id of the deploying identity that may create Key Vault secrets (empty = none).')
param deployerObjectId string = ''

@description('Fallback: grant Storage Blob Data Owner instead of Contributor (only if the Functions host ever needs it).')
param storageBlobDataOwnerFallback bool = false

var roleIds = {
  storageBlobDataOwner: 'b7e6dc6d-f1e8-4753-8033-0f276bb0955b'
  storageBlobDataContributor: 'ba92f5b4-2d11-453d-a403-e96b0029c9fe'
  storageBlobDelegator: 'db58b8e5-c6ad-4a2a-8342-4190687cbf4a'
  storageQueueDataContributor: '974c5e8b-45b9-4653-ba55-5f855dd0fb88'
  storageQueueDataMessageProcessor: '8a0f0c08-91a1-4084-bc3d-661d67233fed'
  storageTableDataContributor: '0a9a7e1f-b9d0-4cc4-a60d-0319b160aaa3'
  cognitiveServicesUser: 'a97b65f3-24c7-4388-baec-2e87135dc908'
  cognitiveServicesOpenAiUser: '5e0bd9bd-7b93-4f28-af87-19fc36ad61bd'
  keyVaultSecretsUser: '4633458b-17de-408a-b874-0445c86b69e6'
  keyVaultSecretsOfficer: 'b86a8fe4-44ce-4948-aee5-eccb2c155cd7'
  communicationAndEmailServiceOwner: '09976791-48a7-449e-bb21-39d1a415f350'
}

// Least privilege (ADR-0025): Blob Data Contributor covers the Functions host containers, scans/templates and the
// Flex deployment package; Owner would additionally allow managing POSIX ACLs/ownership, which nothing needs.
// Storage Blob Delegator is the explicit right to request user-delegation keys for SAS (Contributor contains it too,
// so the Contributor assignment can later be narrowed to containers without breaking SAS issuance).
var storageRoleIds = [
  storageBlobDataOwnerFallback ? roleIds.storageBlobDataOwner : roleIds.storageBlobDataContributor
  roleIds.storageBlobDelegator
  roleIds.storageQueueDataContributor
  roleIds.storageQueueDataMessageProcessor
  roleIds.storageTableDataContributor
]

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' existing = {
  name: storageAccountName
}

resource keyVault 'Microsoft.KeyVault/vaults@2023-07-01' existing = {
  name: keyVaultName
}

resource openAi 'Microsoft.CognitiveServices/accounts@2024-10-01' existing = {
  name: openAiName
}

resource docIntel 'Microsoft.CognitiveServices/accounts@2024-10-01' existing = {
  name: docIntelName
}

resource communication 'Microsoft.Communication/communicationServices@2023-04-01' existing = {
  name: communicationServiceName
}

resource storageAssignments 'Microsoft.Authorization/roleAssignments@2022-04-01' = [
  for roleId in storageRoleIds: {
    name: guid(storage.id, principalId, roleId)
    scope: storage
    properties: {
      principalId: principalId
      principalType: 'ServicePrincipal'
      roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roleId)
    }
  }
]

resource keyVaultSecretsUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(keyVault.id, principalId, roleIds.keyVaultSecretsUser)
  scope: keyVault
  properties: {
    principalId: principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roleIds.keyVaultSecretsUser)
  }
}

// The CD identity creates WEBHOOK-SECRET-KEYS once (deploy.yml); it never reads application secrets otherwise.
resource deployerSecretsOfficer 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (!empty(deployerObjectId)) {
  name: guid(keyVault.id, deployerObjectId, roleIds.keyVaultSecretsOfficer)
  scope: keyVault
  properties: {
    principalId: deployerObjectId
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roleIds.keyVaultSecretsOfficer)
  }
}

resource openAiUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(openAi.id, principalId, roleIds.cognitiveServicesOpenAiUser)
  scope: openAi
  properties: {
    principalId: principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roleIds.cognitiveServicesOpenAiUser)
  }
}

resource docIntelUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(docIntel.id, principalId, roleIds.cognitiveServicesUser)
  scope: docIntel
  properties: {
    principalId: principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roleIds.cognitiveServicesUser)
  }
}

resource communicationSender 'Microsoft.Authorization/roleAssignments@2022-04-01' = if (assignCommunicationRole) {
  name: guid(communication.id, principalId, roleIds.communicationAndEmailServiceOwner)
  scope: communication
  properties: {
    principalId: principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', roleIds.communicationAndEmailServiceOwner)
  }
}
