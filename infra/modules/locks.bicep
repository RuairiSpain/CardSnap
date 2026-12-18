// CanNotDelete locks on stateful prod resources (ADR-0025). Locks block control-plane deletes only (data-plane blob and
// row operations keep working). The SQL lock sits on the *database*, not the server, so CD can still add and remove
// its temporary firewall rule (a server lock would be inherited by firewall rules).

@description('Storage account name.')
param storageAccountName string

@description('Key Vault name.')
param keyVaultName string

@description('SQL server name.')
param sqlServerName string

@description('SQL database name.')
param sqlDatabaseName string

@description('Log Analytics workspace name (audit trail).')
param logAnalyticsName string

var notes = 'CardSnap prod data: remove deliberately (see infra/README.md) before deleting.'

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' existing = {
  name: storageAccountName
}

resource vault 'Microsoft.KeyVault/vaults@2023-07-01' existing = {
  name: keyVaultName
}

resource sqlServer 'Microsoft.Sql/servers@2023-08-01' existing = {
  name: sqlServerName
}

resource database 'Microsoft.Sql/servers/databases@2023-08-01' existing = {
  parent: sqlServer
  name: sqlDatabaseName
}

resource workspace 'Microsoft.OperationalInsights/workspaces@2023-09-01' existing = {
  name: logAnalyticsName
}

resource storageLock 'Microsoft.Authorization/locks@2020-05-01' = {
  name: 'lock-no-delete'
  scope: storage
  properties: {
    level: 'CanNotDelete'
    notes: notes
  }
}

resource vaultLock 'Microsoft.Authorization/locks@2020-05-01' = {
  name: 'lock-no-delete'
  scope: vault
  properties: {
    level: 'CanNotDelete'
    notes: notes
  }
}

resource databaseLock 'Microsoft.Authorization/locks@2020-05-01' = {
  name: 'lock-no-delete'
  scope: database
  properties: {
    level: 'CanNotDelete'
    notes: notes
  }
}

resource workspaceLock 'Microsoft.Authorization/locks@2020-05-01' = {
  name: 'lock-no-delete'
  scope: workspace
  properties: {
    level: 'CanNotDelete'
    notes: notes
  }
}
