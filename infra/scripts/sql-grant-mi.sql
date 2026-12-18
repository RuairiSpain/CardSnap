-- Grants the Function App's system-assigned managed identity runtime access to the CardSnap database
-- (ARCHITECTURE §8, ADR-0017). Idempotent: safe to run on every deployment.
--
-- sqlcmd variables:
--   FUNC_MI_NAME       Function App name (= display name of its managed identity), e.g. func-cardsnap-dev-ab12c
--   FUNC_MI_CLIENT_ID  Client (application) id of that identity, or 'none'.
--                      With a client id the user is created from its SID, so no Microsoft Graph lookup is needed.
--                      With 'none' it falls back to CREATE USER ... FROM EXTERNAL PROVIDER, which requires the SQL
--                      server identity to hold the Entra "Directory Readers" role.
--
-- The runtime identity only gets DML rights; DDL stays with the CD identity (SQL admin group) running Alembic.

SET NOCOUNT ON;
SET XACT_ABORT ON;

DECLARE @name sysname = N'$(FUNC_MI_NAME)';
DECLARE @clientId nvarchar(64) = N'$(FUNC_MI_CLIENT_ID)';
DECLARE @sql nvarchar(max);

IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = @name)
BEGIN
    IF TRY_CONVERT(uniqueidentifier, @clientId) IS NOT NULL
        SET @sql = N'CREATE USER ' + QUOTENAME(@name)
                 + N' WITH SID = ' + CONVERT(nvarchar(max), CONVERT(varbinary(16), CONVERT(uniqueidentifier, @clientId)), 1)
                 + N', TYPE = E;';
    ELSE
        SET @sql = N'CREATE USER ' + QUOTENAME(@name) + N' FROM EXTERNAL PROVIDER;';

    EXEC sys.sp_executesql @sql;
    PRINT N'Created database user ' + @name;
END
ELSE
    PRINT N'Database user ' + @name + N' already exists';

DECLARE @role sysname;
DECLARE role_cursor CURSOR LOCAL FAST_FORWARD FOR
    SELECT role_name FROM (VALUES (N'db_datareader'), (N'db_datawriter')) AS r(role_name);
OPEN role_cursor;
FETCH NEXT FROM role_cursor INTO @role;
WHILE @@FETCH_STATUS = 0
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM sys.database_role_members AS rm
        JOIN sys.database_principals AS r ON r.principal_id = rm.role_principal_id
        JOIN sys.database_principals AS m ON m.principal_id = rm.member_principal_id
        WHERE r.name = @role AND m.name = @name
    )
    BEGIN
        SET @sql = N'ALTER ROLE ' + QUOTENAME(@role) + N' ADD MEMBER ' + QUOTENAME(@name) + N';';
        EXEC sys.sp_executesql @sql;
        PRINT N'Added ' + @name + N' to ' + @role;
    END
    FETCH NEXT FROM role_cursor INTO @role;
END
CLOSE role_cursor;
DEALLOCATE role_cursor;
GO

-- Append-only audit log (ADR-0025): the runtime identity may INSERT and (for GDPR redaction of a golfer's entries)
-- UPDATE audit rows, but never DELETE them. Applied once the table exists (after `alembic upgrade head`).
IF OBJECT_ID(N'dbo.audit_log', N'U') IS NOT NULL
BEGIN
    DECLARE @deny nvarchar(max) = N'DENY DELETE ON OBJECT::dbo.audit_log TO ' + QUOTENAME(N'$(FUNC_MI_NAME)') + N';';
    EXEC sys.sp_executesql @deny;
    PRINT N'Denied DELETE on dbo.audit_log to $(FUNC_MI_NAME)';
END
GO
